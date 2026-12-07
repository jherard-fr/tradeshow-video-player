"""Lecture du contenu de la clé USB et des fichiers envoyés sur la carte SD,
analyse des codecs, vignettes."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import subprocess
from pathlib import Path

from .config import DATA_DIR, IMAGE_EXT, MEDIA_ROOT, VIDEO_EXT
from .orientation import logical_size, physical_rect, rotate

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


SD_PREFIX = "sd:"     # fichiers envoyés sur la carte SD (« : » est interdit sur une clé)


def is_sd(rel: str | None) -> bool:
    return bool(rel) and rel.startswith(SD_PREFIX)


def resolve(rel: str, root: Path = MEDIA_ROOT, sd_root: Path | None = None) -> Path | None:
    """Chemin absolu sûr d'un fichier (refuse toute sortie du dossier).
    Préfixe sd: : dossier des fichiers envoyés sur la carte ; sinon la clé."""
    if not rel:
        return None
    if is_sd(rel):
        if sd_root is None:
            return None
        root, rel = sd_root, rel[len(SD_PREFIX):]
        if not rel:
            return None
    base = root.resolve()
    p = (base / rel).resolve()
    if base != p and base not in p.parents:
        return None
    return p


def _walk(root: Path, prefix: str, videos: list, images: list):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in JUNK_DIRS and not d.startswith("."))
        for name in sorted(filenames, key=str.lower):
            if name.startswith("._") or name.startswith("."):
                continue
            ext = os.path.splitext(name)[1].lower()
            full = Path(dirpath) / name
            rel = prefix + full.relative_to(root).as_posix()
            try:
                size = full.stat().st_size
            except OSError:
                continue
            item = {"path": rel, "name": name, "size": size,
                    "source": "sd" if prefix else "usb"}
            if ext in VIDEO_EXT:
                videos.append(item)
            elif ext in IMAGE_EXT:
                images.append(item)


def scan(root: Path = MEDIA_ROOT, sd_root: Path | None = None) -> dict:
    """Liste vidéos et images de la carte SD puis de la clé (chemins relatifs,
    préfixés sd: pour la carte)."""
    videos, images = [], []
    if sd_root is not None and sd_root.is_dir():
        _walk(sd_root, SD_PREFIX, videos, images)
    if usb_mounted(root):
        _walk(root, "", videos, images)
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

    def probe(self, rel: str, root: Path = MEDIA_ROOT, sd_root: Path | None = None) -> dict:
        full = resolve(rel, root, sd_root)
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


def thumbnail(rel: str, root: Path = MEDIA_ROOT, sd_root: Path | None = None) -> Path | None:
    """Vignette JPEG 480 px (première image utile pour une vidéo)."""
    full = resolve(rel, root, sd_root)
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
                   root: Path = MEDIA_ROOT, turn: int = 0,
                   sd_root: Path | None = None) -> Path | None:
    """Prépare une image plein écran au format BGRA brut pour la commande
    mpv overlay-add (affichage instantané par-dessus la vidéo). width et
    height sont ceux de la sortie vidéo ; turn pivote pour le portrait."""
    full = resolve(rel, root, sd_root)
    if not full or not full.is_file():
        return None
    out_dir.mkdir(parents=True, exist_ok=True)
    st = full.stat()
    key = f"{full}|{st.st_size}|{int(st.st_mtime)}|{width}x{height}" + (f"|{turn}" if turn else "")
    out = out_dir / f"{hashlib.sha1(key.encode()).hexdigest()[:20]}.bgra"
    if out.exists():
        return out
    from PIL import Image, ImageOps
    lw, lh = logical_size(width, height, turn)
    with Image.open(full) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        ratio = min(lw / im.width, lh / im.height)
        if abs(ratio - 1) > 0.001:
            im = im.resize((max(1, round(im.width * ratio)), max(1, round(im.height * ratio))),
                           Image.LANCZOS)
        canvas = Image.new("RGB", (lw, lh), (0, 0, 0))
        canvas.paste(im, ((lw - im.width) // 2, (lh - im.height) // 2))
        canvas = rotate(canvas, turn)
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
        font = ImageFont.load_default(size=max(12, min(width, height) // 54))
    except TypeError:                    # Pillow ancien : petite police fixe
        font = ImageFont.load_default()
    _, _, right, bottom = font.getbbox(text)
    w, h = min(width, right + 2), min(height, bottom + 2)
    # Marge : certains téléviseurs rognent les bords
    x, y = max(0, width - w - width // 50), max(0, height - h - height // 50)
    return font, (x, y, w, h)


def _place(rgba, x: int, y: int, width: int, height: int, turn: int, out: Path):
    """Écrit une vignette BGRA pivotée ; rend (fichier, x, y, l, h) sur la sortie."""
    px, py, pw, ph = physical_rect(x, y, rgba.width, rgba.height,
                                   *logical_size(width, height, turn), turn)
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(".tmp")
        tmp.write_bytes(rotate(rgba, turn).tobytes())
        os.replace(tmp, out)
    return out, px, py, pw, ph


def countdown_patch(seconds: int, width: int, height: int, out_dir: Path, turn: int = 0):
    """Vignette « 15 s » à poser en bas à gauche : (fichier BGRA, x, y, l, h).
    Une image plutôt qu'un texte de mpv : aucune police système requise."""
    from PIL import Image, ImageDraw, ImageFont
    lw, lh = logical_size(width, height, turn)
    try:
        font = ImageFont.load_default(size=max(16, min(width, height) // 22))
    except TypeError:                    # Pillow ancien : petite police fixe
        font = ImageFont.load_default()
    box = font.getbbox("00 s")           # largeur fixe : le chiffre ne danse pas
    w, h = box[2] + 4, box[3] + 4
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).text((0, 0), f"{seconds} s", font=font, fill=255)
    # Couleur multipliée par l'opacité (attendu par overlay-add), ordre B,G,R,A
    channels = [mask.point(lambda a, c=c: a * c // 255) for c in (175, 182, 170)]
    name = f"{seconds}-{width}x{height}" + (f"-{turn}" if turn else "")
    return _place(Image.merge("RGBA", (*channels, mask)), lw // 30, max(0, lh - h - lh // 30),
                  width, height, turn, out_dir / f"{name}.bgra")


def banner_patch(lines: tuple[str, ...], width: int, height: int, out_dir: Path, turn: int = 0):
    """Bandeau d'information posé en bas de l'écran : (fichier BGRA, x, y, l, h)."""
    from PIL import Image, ImageDraw, ImageFont
    lw, lh = logical_size(width, height, turn)
    size = max(16, min(width, height) // 30)
    try:
        font = ImageFont.load_default(size=size)
    except TypeError:
        font = ImageFont.load_default()
    w = lw                   # bande sur toute la largeur
    h = int(size * 1.5) * len(lines) + size
    key = hashlib.sha1(f"{lines}|{width}x{height}|{turn}".encode()).hexdigest()[:16]
    im = Image.new("RGB", (w, h), (11, 16, 14))
    draw = ImageDraw.Draw(im)
    draw.line((0, 1, w, 1), fill=(23, 176, 118), width=3)
    draw.line((0, h - 2, w, h - 2), fill=(23, 176, 118), width=3)
    for i, text in enumerate(lines):
        draw.text(((w - font.getlength(text)) / 2, size // 2 + i * int(size * 1.5)), text,
                  font=font, fill=(236, 239, 234))
    r, g, b = im.split()               # opaque, octets dans l'ordre B,G,R,A
    return _place(Image.merge("RGBA", (b, g, r, Image.new("L", im.size, 255))),
                  0, lh - h - lh // 40, width, height, turn, out_dir / f"banner-{key}.bgra")


PROGRESS_ROWS = 5
PAPER, MIST, GREEN = (236, 239, 234), (170, 182, 175), (23, 176, 118)
AMBER, RED, TRACK, INK = (226, 164, 55), (222, 86, 72), (44, 62, 54), (11, 16, 14)
TEMP_SCALE = (30, 90)           # degrés affichés sur la jauge
TEMP_WARM, TEMP_HOT = 70, 80    # seuil orange par défaut ; à 80 le Pi se bride fortement
REASONS = {"space": "Not enough space on the SD card", "stalled": "Conversion stopped progressing",
           "incomplete": "The rotated copy is incomplete", "unreadable": "The file cannot be read",
           "failed": "Conversion failed"}


class _Panel:
    """Panneau de la TV, dessiné pour un écran de 1080 de large."""

    def __init__(self, width: int, height: int, turn: int):
        self.width, self.height, self.turn = width, height, turn
        self.lw, self.lh = logical_size(width, height, turn)
        self.unit = min(self.lw, self.lh) / 1080

    def px(self, value) -> int:
        return max(1, round(value * self.unit))

    def font(self, size):
        from PIL import ImageFont
        try:
            return ImageFont.load_default(size=self.px(size))
        except TypeError:
            return ImageFont.load_default()

    @staticmethod
    def fit(text, face, room):
        if face.getlength(text) <= room:
            return text
        while text and face.getlength(text + "...") > room:
            text = text[:-1]
        return text + "..."

    def new(self, height: int):
        from PIL import Image, ImageDraw
        im = Image.new("RGB", (self.px(960), self.px(height)), INK)
        return im, ImageDraw.Draw(im)

    def place(self, im, out: Path):
        from PIL import Image
        r, g, b = im.split()                        # opaque, octets dans l'ordre B,G,R,A
        return _place(Image.merge("RGBA", (b, g, r, Image.new("L", im.size, 255))),
                      (self.lw - im.width) // 2, min(round(self.lh * 0.415), self.lh - im.height),
                      self.width, self.height, self.turn, out)


def temperature_colour(temp: int, warm: int = TEMP_WARM):
    return RED if temp >= TEMP_HOT else AMBER if temp >= warm else GREEN


def _single(out_dir: Path, prefix: str, key: str) -> Path:
    """Un seul panneau de chaque sorte gardé en mémoire vive."""
    out = out_dir / f"{prefix}-{hashlib.sha1(key.encode()).hexdigest()[:16]}.bgra"
    for old in out_dir.glob(f"{prefix}-*.bgra"):
        if old != out:
            old.unlink(missing_ok=True)
    return out


def report_patch(entries: list[dict], width: int, height: int, out_dir: Path, turn: int = 0):
    """Rapport d'erreurs : (fichier BGRA, x, y, l, h)."""
    panel = _Panel(width, height, turn)
    px, shown = panel.px, entries[-4:]
    out = _single(out_dir, "report", f"{shown}|{len(entries)}|{width}x{height}|{turn}")
    im, draw = panel.new(170 + 100 * len(shown))
    draw.rectangle((0, 0, im.width - 1, im.height - 1), outline=RED, width=px(5))
    left, inner = px(40), im.width - px(80)
    title, text, small = panel.font(40), panel.font(28), panel.font(26)
    draw.text((left, px(28)), "Video preparation problem", font=title, fill=RED)
    y = px(104)
    for entry in shown:
        draw.text((left, y), panel.fit(entry["path"].rsplit("/", 1)[-1], text, inner), font=text, fill=PAPER)
        draw.text((left, y + px(42)), REASONS.get(entry["reason"], REASONS["failed"]), font=small, fill=MIST)
        y += px(100)
    draw.text((left, y + px(6)), "Details on the setup page.", font=small, fill=MIST)
    return panel.place(im, out)


def progress_patch(state: dict, width: int, height: int, out_dir: Path, turn: int = 0,
                   health: dict | None = None):
    """Panneau de préparation des vidéos : barre globale, une ligne par vidéo,
    puis charge du processeur et température. Rend (fichier BGRA, x, y, l, h)."""
    panel = _Panel(width, height, turn)
    px = panel.px
    items = state["items"]
    # Les vidéos les plus utiles à voir : à partir de celle en cours
    current = next((n for n, i in enumerate(items) if i["state"] == "active"), 0)
    first = max(0, min(current - 1, len(items) - PROGRESS_ROWS))
    shown = items[first:first + PROGRESS_ROWS]
    cpu, temp = (health or {}).get("cpu"), (health or {}).get("temp")
    warm = (health or {}).get("warm") or TEMP_WARM
    gauges = [g for g in (("cpu", cpu), ("temp", temp)) if g[1] is not None]
    more = len(items) - len(shown)
    out = _single(out_dir, "progress",
                  f"{shown}|{state['total']}|{len(items)}|{gauges}|{warm}|{width}x{height}|{turn}")
    im, draw = panel.new(190 + 82 * len(shown) + (44 if more else 0) + (62 * len(gauges) + 14 if gauges else 0))
    w = im.width

    def bar(x, y, length, thick, percent, colour=GREEN):
        draw.rectangle((x, y, x + length, y + thick), fill=TRACK)
        if percent:
            draw.rectangle((x, y, x + length * percent // 100, y + thick), fill=colour)

    left, inner = px(40), w - px(80)
    title, big, small = panel.font(40), panel.font(46), panel.font(28)
    draw.text((left, px(24)), "Preparing videos for portrait", font=title, fill=PAPER)
    total = f"{state['total']}%"
    draw.text((w - left - big.getlength(total), px(84)), total, font=big, fill=PAPER)
    bar(left, px(100), inner - px(150), px(24), state["total"])
    y = px(170)
    for item in shown:
        status = {"done": "Ready", "waiting": "Waiting", "failed": "Failed",
                  "active": f"{item['percent']}%"}[item["state"]]
        name = panel.fit(item["path"].rsplit("/", 1)[-1], small, inner - px(150))
        colour = MIST if item["state"] == "waiting" else RED if item["state"] == "failed" else PAPER
        draw.text((left, y), name, font=small, fill=colour)
        draw.text((w - left - small.getlength(status), y), status, font=small, fill=colour)
        bar(left, y + px(44), inner, px(10), 0 if item["state"] == "failed" else item["percent"])
        y += px(82)
    if more:
        draw.text((left, y), f"{more} more video(s)", font=small, fill=MIST)
        y += px(44)
    y += px(14)
    for kind, value in gauges:
        label, shown_value = ("Processor", f"{value}%") if kind == "cpu" else ("Temperature", f"{value} C")
        draw.text((left, y), label, font=small, fill=MIST)
        draw.text((w - left - small.getlength(shown_value), y), shown_value, font=small, fill=PAPER)
        x, length = left + px(220), inner - px(360)
        if kind == "cpu":
            bar(x, y + px(8), length, px(18), value)
        else:                                       # échelle graduée vert, orange, rouge
            low, high = TEMP_SCALE
            at = lambda t: x + length * (min(high, max(low, t)) - low) // (high - low)
            for start, end, colour in ((low, warm, GREEN), (warm, TEMP_HOT, AMBER),
                                       (TEMP_HOT, high, RED)):
                draw.rectangle((at(start), y + px(14), at(end), y + px(20)), fill=colour)
            draw.rectangle((at(value) - px(5), y + px(3), at(value) + px(5), y + px(31)),
                           fill=temperature_colour(value, warm), outline=PAPER)
        y += px(62)
    return panel.place(im, out)


def stamp_overlay(src: Path, width: int, height: int, text: str, out_dir: Path,
                  turn: int = 0) -> Path:
    """Copie d'une image préparée avec un texte discret (adresse IP) en bas à
    droite. Seules les lignes du texte sont réécrites. La copie va en mémoire
    vive (out_dir) : la carte SD n'est pas sollicitée à chaque appui."""
    key = hashlib.sha1(f"{src.name}|{text}|{turn}".encode()).hexdigest()[:20]
    out = out_dir / f"{key}.bgra"
    if out.exists():
        return out
    from PIL import Image, ImageDraw
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.bgra"):   # une seule copie gardée
        old.unlink(missing_ok=True)
    lw, lh = logical_size(width, height, turn)
    font, (lx, ly, lw_, lh_) = _corner_text(text, lw, lh)
    x, y, w, h = physical_rect(lx, ly, lw_, lh_, lw, lh, turn)
    tmp = out.with_suffix(".tmp")
    shutil.copyfile(src, tmp)
    with open(tmp, "r+b") as f:
        rows = []
        for i in range(h):
            f.seek(((y + i) * width + x) * 4)
            rows.append(f.read(w * 4))
        patch = Image.frombytes("RGBA", (w, h), b"".join(rows))
        patch = rotate(patch, (360 - turn) % 360)   # remis à l'endroit pour écrire
        # Un gris a les mêmes valeurs en BGRA et en RGBA
        ImageDraw.Draw(patch).text((0, 0), text, font=font, fill=(STAMP_GREY,) * 3 + (255,))
        data = rotate(patch, turn).tobytes()
        for i in range(h):
            f.seek(((y + i) * width + x) * 4)
            f.write(data[i * w * 4:(i + 1) * w * 4])
    os.replace(tmp, out)
    return out
