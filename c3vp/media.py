"""Lecture du contenu de la clé USB, analyse des codecs, vignettes."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import subprocess
from pathlib import Path

from .config import DATA_DIR, IMAGE_EXT, MEDIA_ROOT, VIDEO_EXT

log = logging.getLogger("c3vp.media")

JUNK_DIRS = {"System Volume Information", "$RECYCLE.BIN", ".Trashes", ".Spotlight-V100",
             ".fseventsd", ".TemporaryItems", "LOST.DIR", "lost+found"}
THUMB_DIR = DATA_DIR / "thumbs"
PROBE_CACHE = DATA_DIR / "probe-cache.json"

# Analyses et vignettes en priorité basse, sur un seul cœur : la lecture
# vidéo reste prioritaire sur le Pi 3B+.
LOW = (["nice", "-n", "19"] if shutil.which("nice") else [])

# Ce que le Raspberry Pi 3B+ décode en matériel : H.264 jusqu'au 1080p.
HW_CODECS = {"h264"}


def usb_mounted(root: Path = MEDIA_ROOT) -> bool:
    if not root.exists():
        return False
    if os.name != "posix":
        return True  # dev sous Windows : le dossier suffit
    return os.path.ismount(root)


def usb_label(root: Path = MEDIA_ROOT) -> str | None:
    by_label = Path("/dev/disk/by-label")
    try:
        src = None
        with open("/proc/mounts", encoding="utf-8") as f:
            for line in f:
                parts = line.split()
                if len(parts) > 1 and parts[1] == str(root):
                    src = os.path.realpath(parts[0])
                    break
        if src and by_label.exists():
            for p in by_label.iterdir():
                if os.path.realpath(p) == src:
                    return p.name.replace("\\x20", " ")
    except OSError:
        pass
    return None


def resolve(rel: str, root: Path = MEDIA_ROOT) -> Path | None:
    """Chemin absolu sûr d'un fichier de la clé (refuse toute sortie du dossier)."""
    if not rel:
        return None
    base = root.resolve()
    p = (base / rel).resolve()
    if base != p and base not in p.parents:
        return None
    return p


def scan(root: Path = MEDIA_ROOT) -> dict:
    """Liste vidéos et images de la clé (chemins relatifs)."""
    videos, images = [], []
    if not usb_mounted(root):
        return {"videos": videos, "images": images}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in JUNK_DIRS and not d.startswith("."))
        for name in sorted(filenames, key=str.lower):
            if name.startswith("._") or name.startswith("."):
                continue
            ext = os.path.splitext(name)[1].lower()
            full = Path(dirpath) / name
            rel = full.relative_to(root).as_posix()
            try:
                size = full.stat().st_size
            except OSError:
                continue
            if ext in VIDEO_EXT:
                videos.append({"path": rel, "name": name, "size": size})
            elif ext in IMAGE_EXT:
                images.append({"path": rel, "name": name, "size": size})
    return {"videos": videos, "images": images}


class Prober:
    """Analyse ffprobe avec cache (clé = chemin + taille + date)."""

    def __init__(self):
        self._cache: dict = {}
        try:
            self._cache = json.loads(PROBE_CACHE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pass
        self.available = shutil.which("ffprobe") is not None

    def _key(self, full: Path) -> str:
        st = full.stat()
        return f"{full}|{st.st_size}|{int(st.st_mtime)}"

    def probe(self, rel: str, root: Path = MEDIA_ROOT) -> dict:
        full = resolve(rel, root)
        if not full or not full.exists():
            return {"ok": False, "error": "absent"}
        key = self._key(full)
        if key in self._cache:
            return self._cache[key]
        info = self._run(full)
        self._cache[key] = info
        try:
            PROBE_CACHE.parent.mkdir(parents=True, exist_ok=True)
            PROBE_CACHE.write_text(json.dumps(self._cache), encoding="utf-8")
        except OSError:
            pass
        return info

    def _run(self, full: Path) -> dict:
        if not self.available:
            return {"ok": True, "unknown": True, "compat": "unknown"}
        try:
            out = subprocess.run(
                LOW + ["ffprobe", "-v", "error", "-print_format", "json", "-show_format",
                 "-show_streams", str(full)],
                capture_output=True, text=True, timeout=30,
            )
            data = json.loads(out.stdout or "{}")
        except (subprocess.SubprocessError, json.JSONDecodeError, OSError) as e:
            return {"ok": False, "error": str(e), "compat": "unknown"}
        v = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
        a = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
        if not v:
            return {"ok": False, "error": "aucun flux vidéo", "compat": "ko"}
        w, h = int(v.get("width") or 0), int(v.get("height") or 0)
        fps = 0.0
        try:
            num, den = (v.get("avg_frame_rate") or "0/1").split("/")
            fps = round(float(num) / float(den), 2) if float(den) else 0.0
        except (ValueError, ZeroDivisionError):
            pass
        codec = (v.get("codec_name") or "").lower()
        profile = (v.get("profile") or "")
        pix = v.get("pix_fmt") or ""
        reasons = []
        if codec not in HW_CODECS:
            reasons.append(f"codec {codec.upper()} décodé par le processeur")
        if w * h > 1920 * 1088:
            reasons.append(f"résolution {w}x{h} supérieure au 1080p")
        if fps > 31 and w * h > 1280 * 720:
            reasons.append(f"{fps:g} images/s en haute définition")
        if codec == "h264" and ("10" in pix or "High 10" in profile):
            reasons.append("H.264 10 bits non accéléré")
        if not reasons:
            compat = "ok"
        elif codec not in HW_CODECS and w * h <= 1280 * 720 and fps <= 31:
            compat = "warn"  # du logiciel en 720p peut passer
        else:
            compat = "ko"
        dur = 0.0
        try:
            dur = float(data.get("format", {}).get("duration") or 0)
        except ValueError:
            pass
        return {
            "ok": True, "codec": codec, "width": w, "height": h, "fps": fps,
            "duration": round(dur, 1), "audio": (a or {}).get("codec_name"),
            "compat": compat, "reasons": reasons,
        }


def _thumb_name(full: Path) -> str:
    st = full.stat()
    h = hashlib.sha1(f"{full}|{st.st_size}|{int(st.st_mtime)}".encode()).hexdigest()[:20]
    return f"{h}.jpg"


def thumbnail(rel: str, root: Path = MEDIA_ROOT) -> Path | None:
    """Vignette JPEG 480 px (première image utile pour une vidéo)."""
    full = resolve(rel, root)
    if not full or not full.is_file():
        return None
    THUMB_DIR.mkdir(parents=True, exist_ok=True)
    out = THUMB_DIR / _thumb_name(full)
    if out.exists():
        return out
    ext = full.suffix.lower()
    try:
        if ext in IMAGE_EXT:
            from PIL import Image, ImageOps
            with Image.open(full) as im:
                im = ImageOps.exif_transpose(im).convert("RGB")
                im.thumbnail((480, 480))
                im.save(out, "JPEG", quality=78)
            return out
        if ext in VIDEO_EXT and shutil.which("ffmpeg"):
            for ss in ("5", "1", "0"):
                subprocess.run(
                    LOW + ["ffmpeg", "-v", "error", "-threads", "1", "-y", "-ss", ss, "-an",
                     "-i", str(full), "-frames:v", "1",
                     "-vf", "scale=480:-2", "-q:v", "5", str(out)],
                    capture_output=True, timeout=40,
                )
                if out.exists() and out.stat().st_size > 0:
                    return out
    except Exception as e:  # vignette = confort, jamais bloquant
        log.warning("vignette impossible pour %s : %s", rel, e)
    return None


def render_overlay(rel: str, width: int, height: int, out_dir: Path,
                   root: Path = MEDIA_ROOT) -> Path | None:
    """Prépare une image plein écran au format BGRA brut pour la commande
    mpv overlay-add (affichage instantané par-dessus la vidéo)."""
    full = resolve(rel, root)
    if not full or not full.is_file():
        return None
    out_dir.mkdir(parents=True, exist_ok=True)
    st = full.stat()
    h = hashlib.sha1(f"{full}|{st.st_size}|{int(st.st_mtime)}|{width}x{height}".encode()).hexdigest()[:20]
    out = out_dir / f"{h}.bgra"
    if out.exists():
        return out
    from PIL import Image, ImageOps
    with Image.open(full) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        ratio = min(width / im.width, height / im.height)
        if abs(ratio - 1) > 0.001:
            im = im.resize((max(1, round(im.width * ratio)), max(1, round(im.height * ratio))),
                           Image.LANCZOS)
        canvas = Image.new("RGB", (width, height), (0, 0, 0))
        canvas.paste(im, ((width - im.width) // 2, (height - im.height) // 2))
        r, g, b = canvas.split()
        alpha = Image.new("L", canvas.size, 255)
        bgra = Image.merge("RGBA", (b, g, r, alpha))  # octets dans l'ordre B,G,R,A
        tmp = out.with_suffix(".tmp")
        tmp.write_bytes(bgra.tobytes())
        os.replace(tmp, out)
    return out


STAMP_GREY = 128    # lisible sur fond noir comme sur fond blanc, sans attirer l'oeil


def _corner_text(text: str, width: int, height: int):
    """Police, taille et position d'un texte discret en bas à droite."""
    from PIL import ImageFont
    try:
        font = ImageFont.load_default(size=max(12, height // 54))
    except TypeError:                    # Pillow ancien : petite police fixe
        font = ImageFont.load_default()
    _, _, right, bottom = font.getbbox(text)
    w, h = min(width, right + 2), min(height, bottom + 2)
    # Marge : certains téléviseurs rognent les bords
    x, y = max(0, width - w - width // 50), max(0, height - h - height // 50)
    return font, (x, y, w, h)


def countdown_patch(seconds: int, width: int, height: int, out_dir: Path):
    """Vignette « 15 s » à poser en bas à gauche : (fichier BGRA, x, y, l, h).
    Une image plutôt qu'un texte de mpv : aucune police système requise."""
    from PIL import Image, ImageDraw, ImageFont
    try:
        font = ImageFont.load_default(size=max(16, height // 22))
    except TypeError:                    # Pillow ancien : petite police fixe
        font = ImageFont.load_default()
    box = font.getbbox("00 s")           # largeur fixe : le chiffre ne danse pas
    w, h = box[2] + 4, box[3] + 4
    out = out_dir / f"{seconds}-{width}x{height}.bgra"
    if not out.exists():
        out_dir.mkdir(parents=True, exist_ok=True)
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).text((0, 0), f"{seconds} s", font=font, fill=255)
        # Couleur multipliée par l'opacité (attendu par overlay-add), ordre B,G,R,A
        channels = [mask.point(lambda a, c=c: a * c // 255) for c in (175, 182, 170)]
        tmp = out.with_suffix(".tmp")
        tmp.write_bytes(Image.merge("RGBA", (*channels, mask)).tobytes())
        os.replace(tmp, out)
    return out, width // 30, max(0, height - h - height // 30), w, h


def access_lines(address: str) -> tuple[str, str]:
    """Consigne affichée sur la TV pour ouvrir l'administration."""
    if address.startswith("10.42."):       # pas de câble : Wi-Fi du lecteur seul
        return ("Connect to the player Wi-Fi, then enter",
                f"http://{address} in your browser to manage the setup.")
    return ("If the player is connected with a cable, enter",
            f"http://{address} in your browser to manage the setup.")


def stamp_picture(src: Path, address: str, out_dir: Path) -> Path:
    """Copie PNG d'un écran d'attente avec la consigne d'accès en bas de la
    colonne de droite."""
    # La date du fichier source entre dans le nom : après une mise à jour, un
    # écran logo modifié ne doit pas être masqué par l'ancienne copie
    stamp = f"v2|{address}|{src.stat().st_mtime_ns}|{src.stat().st_size}"
    out = out_dir / f"{src.stem}-{hashlib.sha1(stamp.encode()).hexdigest()[:12]}.png"
    if out.exists():
        return out
    from PIL import Image, ImageDraw, ImageFont
    out_dir.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as original:
        im = original.convert("RGB")
    draw = ImageDraw.Draw(im)
    try:
        font = ImageFont.load_default(size=max(12, im.height // 32))
    except TypeError:                    # Pillow ancien : petite police fixe
        font = ImageFont.load_default()
    middle = im.width * 1320 / 1920
    for i, line in enumerate(access_lines(address)):
        x = middle - draw.textlength(line, font=font) / 2
        draw.text((x, im.height * (925 + 46 * i) / 1080), line, font=font, fill=(236, 239, 234))
    tmp = out.with_suffix(".tmp")
    tmp.touch(mode=0o600)
    im.save(tmp, "PNG", compress_level=1)
    os.replace(tmp, out)
    return out


def stamp_overlay(src: Path, width: int, height: int, text: str, out_dir: Path) -> Path:
    """Copie d'une image préparée avec un texte discret (adresse IP) en bas à
    droite. Seules les lignes du texte sont réécrites. La copie va en mémoire
    vive (out_dir) : la carte SD n'est pas sollicitée à chaque appui."""
    key = hashlib.sha1(f"{src.name}|{text}".encode()).hexdigest()[:20]
    out = out_dir / f"{key}.bgra"
    if out.exists():
        return out
    from PIL import Image, ImageDraw
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.bgra"):   # une seule copie gardée
        old.unlink(missing_ok=True)
    font, (x, y, w, h) = _corner_text(text, width, height)
    tmp = out.with_suffix(".tmp")
    shutil.copyfile(src, tmp)
    with open(tmp, "r+b") as f:
        rows = []
        for i in range(h):
            f.seek(((y + i) * width + x) * 4)
            rows.append(f.read(w * 4))
        patch = Image.frombytes("RGBA", (w, h), b"".join(rows))
        # Un gris a les mêmes valeurs en BGRA et en RGBA
        ImageDraw.Draw(patch).text((0, 0), text, font=font, fill=(STAMP_GREY,) * 3 + (255,))
        data = patch.tobytes()
        for i in range(h):
            f.seek(((y + i) * width + x) * 4)
            f.write(data[i * w * 4:(i + 1) * w * 4])
    os.replace(tmp, out)
    return out
