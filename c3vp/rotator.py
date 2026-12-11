"""Copies pivotées des vidéos pour un écran en portrait.

Le Pi prépare chaque vidéo utilisée une seule fois, en arrière-plan, pendant
que la lecture continue. Décodage par le processeur, encodage par le bloc
matériel. Ne JAMAIS demander à ffmpeg le décodeur matériel h264_v4l2m2m :
pendant que mpv décode, il fait planter le pilote vidéo du noyau (Pi 3B+)."""
from __future__ import annotations

import asyncio
import collections
import hashlib
import json
import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable

log = logging.getLogger("c3vp.rotator")

RECIPE = 1                      # à changer si la commande ffmpeg change
BOX_W, BOX_H = 1080, 1920       # écran vu par le public
RESERVE = 1_000_000_000         # place toujours laissée libre (mises à jour...)
STALL_S = 180                   # sans progression : conversion abandonnée
PASSING = {"failed", "stalled", "incomplete"}   # échecs peut-être passagers : un second essai
HW_ENCODER_DEVICE = Path("/dev/video11")
KEY_FOLDER = ".c3vp-portrait"   # dossier caché des copies, sur la clé USB
KEY_RESERVE = 50_000_000
FAT_LIMIT = 4_000_000_000       # taille maximale d'un fichier en FAT32
SAMPLE = 65536


_signatures: dict[tuple, str] = {}


def signature(full: Path) -> str:
    """Empreinte rapide d'un fichier : taille, début et fin. La date n'entre
    pas en compte : en FAT elle change d'un fuseau horaire à l'autre, et les
    copies doivent suivre la clé d'un lecteur à l'autre."""
    st = full.stat()
    key = (str(full), st.st_size, st.st_mtime_ns)
    if key not in _signatures:
        digest = hashlib.sha1(str(st.st_size).encode())
        with open(full, "rb") as f:
            digest.update(f.read(SAMPLE))
            if st.st_size > SAMPLE:
                f.seek(-SAMPLE, os.SEEK_END)
                digest.update(f.read(SAMPLE))
        _signatures[key] = digest.hexdigest()
    return _signatures[key]


def output_name(rel: str, full: Path, turn: int) -> str:
    key = f"{rel}|{signature(full)}|{turn}|{RECIPE}"
    return hashlib.sha1(key.encode()).hexdigest()[:20] + ".mp4"


class KeyWriter:
    """La clé USB reste en lecture seule ; l'écriture n'est ouverte que le
    temps d'une préparation."""

    def __init__(self, root: Path):
        self.root = root
        self.folder = root / KEY_FOLDER
        self.opened = False

    async def _unit(self, mode: str) -> bool:
        if not sys.platform.startswith("linux"):
            return True                       # poste de développement
        proc = await asyncio.create_subprocess_exec(
            "systemctl", "start", f"c3vp-usb-{mode}.service",
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        return await asyncio.wait_for(proc.wait(), 60) == 0

    async def open(self) -> bool:
        """Vrai si le dossier des copies est prêt à recevoir un fichier."""
        try:
            if not self.opened:
                self.opened = True
                await self._unit("rw")
            if self.folder.is_symlink():
                raise OSError("le dossier des copies est un lien")
            self.folder.mkdir(exist_ok=True)
            probe = self.folder / ".essai"
            probe.unlink(missing_ok=True)       # un lien posé là est retiré, pas suivi
            with open(probe, "xb") as f:
                f.write(b"ok")
            probe.unlink()
            for part in self.folder.glob("*.part"):      # restes d'une coupure
                part.unlink(missing_ok=True)
            return True
        except (OSError, asyncio.TimeoutError) as e:
            log.warning("écriture impossible sur la clé (%s) : copie sur la carte", e)
            return False

    async def close(self):
        if not self.opened:
            return
        self.opened = False
        try:
            if not await self._unit("ro"):
                log.error("la clé n'a pas pu être remise en lecture seule")
        except (OSError, asyncio.TimeoutError) as e:
            log.error("remise en lecture seule de la clé impossible : %s", e)

    async def remove(self, paths: list[Path]) -> None:
        """Efface des fichiers de la clé : écriture ouverte le temps de la
        suppression, puis refermée. Une préparation en cours garde la main."""
        if self.opened:
            raise OSError("préparation en cours sur la clé")
        self.opened = True
        try:
            if not await self._unit("rw"):
                raise OSError("écriture impossible sur la clé")
            for p in paths:
                await asyncio.to_thread(p.unlink, True)
        finally:
            await self.close()

    def fits(self, need: int) -> bool:
        if need > FAT_LIMIT and self.filesystem() == "vfat":
            return False
        return shutil.disk_usage(self.folder).free > need + KEY_RESERVE

    def filesystem(self) -> str:
        try:
            with open("/proc/mounts", encoding="utf-8") as f:
                for line in f:
                    parts = line.split()
                    if len(parts) > 2 and parts[1] == str(self.root):
                        return parts[2]
        except OSError:
            pass
        return ""


def fitted_size(width: int, height: int) -> tuple[int, int]:
    """Taille vue par le public : ajustée à l'écran vertical, sans agrandir,
    dimensions paires."""
    if width <= 0 or height <= 0:
        return BOX_W, BOX_H
    ratio = min(1.0, BOX_W / width, BOX_H / height)
    return max(2, int(width * ratio / 2) * 2), max(2, int(height * ratio / 2) * 2)


def video_filter(turn: int, width: int, height: int) -> str:
    """Met la vidéo (paysage ou portrait) à la taille voulue puis la pivote.
    L'encodeur du Pi reçoit des largeurs multiples de 32 et des hauteurs
    multiples de 16 (1080 au plus), complétées de noir."""
    w, h = fitted_size(width, height)
    out_w, out_h = -(-h // 32) * 32, min(1080, -(-w // 16) * 16)     # après le quart de tour
    return (f"scale={w}:{h},setsar=1,transpose={2 if turn == 90 else 1},"
            f"pad={out_w}:{out_h}:{(out_w - h) // 2}:{(out_h - w) // 2},format=yuv420p")


def video_bitrate(width: int, height: int) -> int:
    """8 Mbit/s pour un plein écran, moins pour une petite image : la carte SD
    et le temps d'écriture sont comptés."""
    w, h = fitted_size(width, height)
    return max(1_500_000, min(8_000_000, int(8_000_000 * w * h / (BOX_W * BOX_H))))


def command(src: Path, dst: Path, turn: int, info: dict, hardware: bool) -> list[str]:
    low = ["nice", "-n", "19"] if shutil.which("nice") else []
    if shutil.which("ionice"):
        low += ["ionice", "-c", "3"]
    rate = video_bitrate(info.get("width", 0), info.get("height", 0))
    encoder = ["-c:v", "h264_v4l2m2m"] if hardware else ["-c:v", "libx264", "-preset", "veryfast"]
    audio = ["-c:a", "copy"] if info.get("audio") == "aac" else ["-c:a", "aac", "-b:a", "192k"]
    fps = ["-r", "30"] if info.get("fps", 0) > 31 else []
    # Aucune option de décodeur avant -i : voir l'avertissement en tête
    return [*low, "ffmpeg", "-hide_banner", "-nostdin", "-v", "error", "-y", "-i", str(src),
            "-map", "0:v:0", "-map", "0:a:0?",
            "-vf", video_filter(turn, info.get("width", 0), info.get("height", 0)), *fps,
            *encoder, "-b:v", str(rate), *audio,
            "-progress", "pipe:1", "-nostats", "-f", "mp4", str(dst)]


def inspect(src: Path) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(src)],
        capture_output=True, text=True, timeout=60)
    data = json.loads(out.stdout or "{}")
    streams = data.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"
              and not s.get("disposition", {}).get("attached_pic")), {})
    a = next((s for s in streams if s.get("codec_type") == "audio"), {})
    try:
        num, den = (v.get("avg_frame_rate") or "0/1").split("/")
        fps = float(num) / float(den) if float(den) else 0.0
    except ValueError:
        fps = 0.0
    width, height = int(v.get("width") or 0), int(v.get("height") or 0)
    try:                                     # pixels non carrés (vieux formats)
        num, den = (v.get("sample_aspect_ratio") or "1:1").split(":")
        if int(num) > 0 and int(den) > 0:
            width = round(width * int(num) / int(den))
    except ValueError:
        pass
    # Vidéo de téléphone filmée « couchée » avec une consigne de rotation
    if any(abs(int(d.get("rotation", 0))) % 180 == 90 for d in v.get("side_data_list", [])):
        width, height = height, width
    try:
        duration = float(data.get("format", {}).get("duration") or 0)
    except ValueError:
        duration = 0.0
    return {"width": width, "height": height, "fps": fps, "duration": duration,
            "audio": a.get("codec_name")}


class ConversionError(RuntimeError):
    def __init__(self, message: str, code: str = "failed"):
        super().__init__(message)
        self.code = code                # "failed" | "stalled" | "incomplete" | "unreadable"


class Rotator:
    """File d'attente des conversions : une seule à la fois."""

    def __init__(self, out_dir: Path, on_change: Callable[[], None] | None = None,
                 on_failure: Callable[[str, str, str], None] | None = None,
                 root: Path | None = None):
        self.out_dir = out_dir                        # secours : la carte SD
        self.key = KeyWriter(root) if root else None
        self.on_change = on_change or (lambda: None)
        self.on_failure = on_failure or (lambda rel, reason, detail: None)
        self.turn = 0
        self.jobs: list[tuple[str, Path, str]] = []   # (nom sur la clé, source, copie)
        self.failed: dict[str, str] = {}              # copie -> "space" | "failed"
        self.retried: set[str] = set()                # copies qui ont eu leur second essai
        self.active: tuple[str, Path, str] | None = None
        self.progress = 0
        self.batch: list[str] = []                    # copies de la préparation en cours
        self.weights: dict[str, float] = {}           # part estimée de chaque copie
        self._task: asyncio.Task | None = None
        self._stopping: set[asyncio.Task] = set()     # annulées, encodeur pas encore rendu
        for part in out_dir.glob("*.part"):           # restes d'une coupure de courant
            part.unlink(missing_ok=True)

    def _find(self, name: str) -> Path | None:
        """La copie, sur la clé de préférence, sinon sur la carte."""
        folders = ([self.key.folder] if self.key else []) + [self.out_dir]
        return next((d / name for d in folders
                     if not d.is_symlink() and not (d / name).is_symlink() and (d / name).is_file()), None)

    def copies_of(self, rel: str, full: Path) -> list[Path]:
        """Copies pivotées d'un fichier, dans les deux sens, sur la carte et la clé."""
        try:
            names = [output_name(rel, full, turn) for turn in (90, 270)]
        except OSError:
            return []
        folders = ([self.key.folder] if self.key else []) + [self.out_dir]
        return [d / n for d in folders for n in names if (d / n).is_file() and not (d / n).is_symlink()]

    def copies_size(self) -> dict:
        """Place prise par les copies pivotées, sur la carte et sur la clé."""
        def total(folder: Path | None) -> int:
            try:
                return sum(p.stat().st_size for p in folder.glob("*.mp4")) if folder and folder.is_dir() else 0
            except OSError:
                return 0
        return {"card": total(self.out_dir), "key": total(self.key.folder if self.key else None)}

    def ready(self, rel: str, full: Path, turn: int) -> Path | None:
        try:
            return self._find(output_name(rel, full, turn))
        except OSError:
            return None

    def sync(self, wanted: list[tuple[str, Path]], turn: int):
        """Liste des vidéos utilisées, la plus urgente d'abord."""
        jobs = []
        for rel, full in wanted if turn else []:
            try:
                jobs.append((rel, full, output_name(rel, full, turn)))
            except OSError:
                continue
        names = [j[2] for j in jobs]
        if names != [j[2] for j in self.jobs]:
            self.failed = {n: r for n, r in self.failed.items() if n in names and r != "space"}
            self.retried &= set(names)
        self.turn, self.jobs = turn, jobs
        pending = [j[2] for j in self.pending()]
        self.batch = [n for n in names if n in self.batch or n in pending] if pending else []
        if self.active and self.active[2] not in names:
            self._cancel()
        if (self._task is None or self._task.done()) and self._next():
            self._task = asyncio.create_task(self._work())

    def retry_space(self):
        """De la place vient d'être libérée : les copies qui en manquaient
        sont de nouveau à faire."""
        self.failed = {n: r for n, r in self.failed.items() if r != "space"}

    def pending(self) -> list:
        """Copies encore à fabriquer (hors échecs)."""
        return [j for j in self.jobs if j[2] not in self.failed and not self._find(j[2])]

    def state(self) -> dict | None:
        """Ce que l'interface doit montrer ; None quand tout est prêt."""
        if not self.turn:
            return None
        pending = self.pending()
        failed = [{"path": rel, "reason": self.failed[name]}
                  for rel, _, name in self.jobs if name in self.failed]
        if not (pending or failed):
            return None
        items, done, total = [], 0.0, 0.0
        for job in self.jobs:
            rel, _, name = job
            if name not in self.batch and job not in pending and name not in self.failed:
                continue                      # copie faite lors d'une préparation passée
            if name in self.failed:
                state, percent = "failed", 100
            elif job == self.active:
                state, percent = "active", self.progress
            elif job in pending:
                state, percent = "waiting", 0
            else:
                state, percent = "done", 100
            weight = self.weights.get(name, 1.0)
            done, total = done + weight * percent, total + weight
            items.append({"path": rel, "state": state, "percent": percent})
        return {"active": self.active and self.active[0], "progress": self.progress,
                "waiting": sum(i["state"] == "waiting" for i in items), "failed": failed,
                "items": items, "total": int(done / total) if total else 0,
                "pending": bool(pending)}

    async def _weigh(self):
        """Estime la durée de chaque copie (durée x taille de l'image) pour
        que la progression globale avance régulièrement."""
        for _, src, name in self.pending():
            if name in self.weights:
                continue
            try:
                info = await asyncio.to_thread(inspect, src)
                weight = info["duration"] * max(info["width"] * info["height"], 300_000)
            except Exception:                 # illisible : la conversion le dira
                weight = 0
            self.weights[name] = weight or 1.0

    def _next(self):
        return next(iter(self.pending()), None)

    def _cancel(self):
        if self._task and not self._task.done():
            self._task.cancel()
            self._stopping.add(self._task)
            self._task.add_done_callback(self._stopping.discard)
        self._task = None
        self.active = None

    async def stop(self):
        self._cancel()
        if self._stopping:
            await asyncio.wait(set(self._stopping))
        if self.key:
            await self.key.close()

    async def _work(self):
        me = asyncio.current_task()
        if self._stopping:              # un seul encodage à la fois
            await asyncio.wait(set(self._stopping))
        try:
            await self._run_jobs(me)
        finally:                    # fin, annulation ou erreur : clé refermée
            if self.key:
                await self.key.close()
            if self._task is me:
                self.on_change()

    async def _run_jobs(self, me):
        await self._weigh()
        while job := self._next():
            await self._weigh()               # vidéos ajoutées entre-temps
            if job not in self.jobs:
                continue
            self.active, self.progress = job, 0
            self.on_change()
            rel, src, name = job
            try:
                # Vidéo de la carte : sa copie y reste (la clé peut partir)
                await self._convert(src, self.out_dir / name, self.turn,
                                    on_key=not rel.startswith("sd:"))
                log.info("copie pivotée prête : %s", rel)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                if isinstance(e, OSError) and e.errno == 28:
                    reason = "space"
                else:
                    reason = getattr(e, "code", "failed")
                if reason in PASSING and name not in self.retried:
                    self.retried.add(name)
                    log.warning("conversion de %s en échec, nouvel essai : %s", rel, e)
                else:
                    self.failed[name] = reason
                    log.error("conversion impossible de %s : %s", rel, e)
                    self.on_failure(rel, reason, str(e)[:300])
            if self._task is me:
                self.active = None
                self.on_change()

    def _make_room(self, folder: Path, need: int, reserve: int):
        """Efface les copies les plus anciennes qui ne servent plus."""
        keep = {j[2] for j in self.jobs}
        spare = sorted((p for p in folder.glob("*.mp4") if p.name not in keep),
                       key=lambda p: p.stat().st_mtime)
        while shutil.disk_usage(folder).free < need + reserve:
            if not spare:
                raise OSError(28, "place insuffisante")
            spare.pop(0).unlink(missing_ok=True)

    async def _convert(self, src: Path, dst: Path, turn: int, on_key: bool = True):
        """dst : copie prévue sur la carte ; la clé est préférée pour une
        vidéo de la clé."""
        info = await asyncio.to_thread(inspect, src)
        if not info["width"]:
            raise ConversionError("aucun flux vidéo", "unreadable")
        rate = video_bitrate(info["width"], info["height"])
        need = int(info["duration"] * (rate + 200_000) / 8 * 1.15)
        if on_key and self.key and await self.key.open():
            try:
                if need > FAT_LIMIT and self.key.filesystem() == "vfat":
                    raise OSError(28, "fichier trop grand pour la clé")
                self._make_room(self.key.folder, need, KEY_RESERVE)
                await self._produce(src, self.key.folder / dst.name, turn, info)
                return
            except OSError as e:
                log.warning("copie impossible sur la clé (%s) : copie sur la carte", e)
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self._make_room(self.out_dir, need, RESERVE)
        await self._produce(src, dst, turn, info)

    async def _produce(self, src: Path, dst: Path, turn: int, info: dict):
        part = dst.with_suffix(".part")
        hardware = sys.platform.startswith("linux") and HW_ENCODER_DEVICE.exists()
        try:
            try:
                await self._ffmpeg(command(src, part, turn, info, hardware), info["duration"])
            except ConversionError as e:
                if not hardware:
                    raise
                log.warning("encodeur matériel en échec (%s), essai par le processeur", e)
                await self._ffmpeg(command(src, part, turn, info, False), info["duration"])
            done = (await asyncio.to_thread(inspect, part))["duration"]
            if done < info["duration"] * 0.95 - 1:
                raise ConversionError(f"copie incomplète ({done:.0f} s sur {info['duration']:.0f})",
                                      "incomplete")
            with open(part, "rb+") as f:
                os.fsync(f.fileno())
            os.replace(part, dst)
        finally:
            try:
                part.unlink(missing_ok=True)
            except OSError:                   # clé retirée pendant l'écriture
                pass

    async def _ffmpeg(self, args: list[str], duration: float):
        proc = await asyncio.create_subprocess_exec(
            *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        errors: collections.deque[str] = collections.deque(maxlen=5)

        async def drain():
            async for line in proc.stderr:
                errors.append(line.decode(errors="replace").strip())

        reader = asyncio.create_task(drain())
        clock = asyncio.get_running_loop().time
        position, advanced = -1, clock()
        try:
            while True:
                try:
                    line = await asyncio.wait_for(proc.stdout.readline(),
                                                  max(0.1, advanced + STALL_S - clock()))
                except asyncio.TimeoutError:
                    raise ConversionError(f"plus aucune progression depuis {STALL_S} s", "stalled")
                if not line:
                    break
                key, _, value = line.decode(errors="replace").strip().partition("=")
                if key == "out_time_us" and value.isdigit() and int(value) > position:
                    position, advanced = int(value), clock()
                elif clock() - advanced >= STALL_S:
                    raise ConversionError(f"plus aucune progression depuis {STALL_S} s", "stalled")
                if key == "out_time_us" and value.isdigit() and duration > 0:
                    percent = min(99, int(int(value) / 1e6 / duration * 100))
                    if percent != self.progress:
                        self.progress = percent
                        self.on_change()
            code = await proc.wait()
            await reader
            if code:
                raise ConversionError(f"ffmpeg code {code} : {' | '.join(errors)}")
        finally:
            if proc.returncode is None:
                # Arrêt en douceur : ffmpeg rend proprement l'encodeur
                proc.terminate()
                try:
                    await asyncio.wait_for(proc.wait(), 10)
                except asyncio.TimeoutError:
                    proc.kill()
                    await proc.wait()
            reader.cancel()
