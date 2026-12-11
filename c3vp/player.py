"""Pilotage du lecteur : mpv via son interface JSON IPC (processus séparé,
redémarré automatiquement s'il plante), ou lecteur factice pour le dev."""
from __future__ import annotations

import asyncio
import collections
import itertools
import json
import logging
import os
import re
import shutil
from pathlib import Path
from typing import Callable

from .config import RUN_DIR

log = logging.getLogger("c3vp.player")


class BasePlayer:
    """Interface commune. Les rappels sont fixés par le moteur."""

    def __init__(self):
        self.on_eof: Callable[[], None] | None = None
        self.on_restart: Callable[[], None] | None = None  # mpv relancé après plantage
        self.current: str | None = None
        self.paused = False
        self.width, self.height = 1920, 1080

    async def start(self, settings: dict) -> None: ...
    async def stop(self) -> None: ...
    async def load(self, path: str, loop: bool, volume: int, timeout: float = 15) -> bool: ...
    async def set_brightness(self, value: int) -> None: ...
    async def set_volume(self, value: int) -> None: ...
    async def set_pause(self, paused: bool) -> None: ...
    async def show_overlay(self, bgra: Path) -> None: ...
    async def show_countdown(self, bgra: Path, x: int, y: int, w: int, h: int) -> None: ...
    async def hide_countdown(self) -> None: ...
    async def show_banner(self, bgra: Path, x: int, y: int, w: int, h: int) -> None: ...
    async def hide_banner(self) -> None: ...
    async def hide_overlay(self) -> None: ...
    async def stats(self) -> dict: return {}
    async def time_remaining(self) -> float | None: return None
    async def position(self) -> float | None: return None
    async def kill_stuck(self) -> None: ...
    async def rewind(self, timeout: float = 10) -> bool: return False


class FakePlayer(BasePlayer):
    """Simule la lecture (dev sous Windows, tests). Les vidéos durent
    `fake_duration` secondes."""

    def __init__(self, fake_duration: float = 8.0):
        super().__init__()
        self.fake_duration = fake_duration
        self.brightness = 0
        self.volume = 100
        self.overlay: Path | None = None
        self.loop = False
        self.log: list[tuple] = []
        self._timer: asyncio.Task | None = None
        self._elapsed = 0.0
        self.frozen = False             # essais : image bloquée

    async def start(self, settings: dict) -> None:
        self.log.append(("start",))

    async def load(self, path, loop, volume, timeout=15):
        self.log.append(("load", path, loop))
        self.current, self.loop, self.paused = path, loop, False
        self._elapsed = 0.0
        if self._timer:
            self._timer.cancel()
        self._timer = asyncio.create_task(self._run())
        return True

    async def _run(self):
        try:
            while True:
                await asyncio.sleep(0.05)
                if self.paused or self.frozen:
                    continue
                self._elapsed += 0.05
                if self._elapsed >= self.fake_duration:
                    if self.loop:
                        self._elapsed = 0
                        continue
                    self.paused = True
                    if self.on_eof:
                        self.on_eof()
                    return
        except asyncio.CancelledError:
            pass

    async def set_brightness(self, value):
        self.brightness = value

    async def time_remaining(self):
        return max(0.0, self.fake_duration - self._elapsed) if self.current else None

    async def position(self):
        return self._elapsed if self.current else None

    async def kill_stuck(self):
        self.log.append(("kill_stuck",))
        self.frozen = False
        if self.on_restart:
            self.on_restart()

    async def rewind(self, timeout=10):
        self.log.append(("rewind",))
        self._elapsed, self.paused = 0.0, False
        if self._timer is None or self._timer.done():
            self._timer = asyncio.create_task(self._run())
        return True

    async def set_volume(self, value):
        self.volume = value

    async def set_pause(self, paused):
        self.paused = paused
        self.log.append(("pause", paused))

    async def show_countdown(self, bgra, x, y, w, h):
        self.log.append(("countdown", Path(bgra).name))

    async def hide_countdown(self):
        self.log.append(("countdown_off",))

    async def show_banner(self, bgra, x, y, w, h):
        self.log.append(("banner", Path(bgra).name))

    async def hide_banner(self):
        self.log.append(("banner_off",))

    async def show_overlay(self, bgra):
        self.overlay = bgra
        self.log.append(("overlay", str(bgra)))

    async def hide_overlay(self):
        self.overlay = None
        self.log.append(("overlay_off",))

    async def stop(self):
        if self._timer:
            self._timer.cancel()

    async def stats(self):
        return {"backend": "fake", "position": round(self._elapsed, 1)}


ALSA_CARDS = Path("/proc/asound/cards")
DRM_CLASS = Path("/sys/class/drm")


def default_audio_device(cards: Path = ALSA_CARDS, drm: Path = DRM_CLASS) -> str | None:
    """Sortie son en mode « automatique » : le HDMI du Pi. Sans cela, ALSA
    choisit la prise casque et la TV reste muette.

    Les Pi 3 ont une carte son « vc4hdmi » ; les Pi 4 et 5, à deux prises
    HDMI, ont « vc4hdmi0 » et « vc4hdmi1 » : on prend celle de la prise où
    la TV est branchée."""
    try:
        text = cards.read_text(errors="replace")
    except OSError:
        return None
    ids = sorted(i for i in re.findall(r"^\s*\d+\s+\[(\S+)\s*\]", text, re.M)
                 if i.startswith("vc4hdmi"))
    if not ids:
        return None
    card = ids[0]
    if "vc4hdmi" in ids:
        card = "vc4hdmi"
    else:
        for status in sorted(drm.glob("card*-HDMI-A-*/status"), key=lambda p: p.parent.name.rsplit("-", 1)[1]):
            try:
                connected = status.read_text().strip() == "connected"
            except OSError:
                continue
            # prise HDMI-A-1 -> vc4hdmi0, HDMI-A-2 -> vc4hdmi1
            wanted = f"vc4hdmi{int(status.parent.name.rsplit('-', 1)[1]) - 1}"
            if connected and wanted in ids:
                card = wanted
                break
    return f"alsa/default:CARD={card}"


# Décodage sans copie sur le Pi 3B+ : la vidéo part sur un plan matériel placé
# SOUS la couche dessinée par mpv, qui reste transparente. Sans l'inversion
# des plans, on obtient un écran noir ; avec le décodage "-copy", deux images
# sur trois sont perdues en 1080p.
PLANE_OPTIONS = [
    "--gpu-hwdec-interop=drmprime-overlay",
    "--drm-draw-plane=overlay", "--drm-drmprime-video-plane=primary",
    "--background=none", "--background-color=#00000000",
]


def fade_veil(level: float) -> tuple:
    """Commande mpv d'un voile noir plein écran ; level 0 = invisible,
    1 = noir. La luminosité de mpv n'agit pas sur le plan vidéo matériel."""
    if level <= 0:
        return ("osd-overlay", 1, "none", "", 1920, 1080)
    alpha = 255 - round(min(level, 1.0) * 255)
    # Rectangle débordant légèrement : aucun liseré sur les bords
    shape = r"{\an7\pos(0,0)\bord0\shad0\1c&H000000&\1a&H" + f"{alpha:02X}" + r"&\p1}m -20 -20 l 1940 -20 1940 1100 -20 1100{\p0}"
    return ("osd-overlay", 1, "ass-events", shape, 1920, 1080)


class MpvError(RuntimeError):
    pass


class MpvPlayer(BasePlayer):
    OVERLAY_ID = 1
    COUNTDOWN_ID = 2
    BANNER_ID = 3

    def __init__(self):
        super().__init__()
        self.sock_path = RUN_DIR / "mpv.sock"
        self.proc: asyncio.subprocess.Process | None = None
        self.reader: asyncio.StreamReader | None = None
        self.writer: asyncio.StreamWriter | None = None
        self._ids = itertools.count(1)
        self._pending: dict[int, asyncio.Future] = {}
        self._restart_evt = asyncio.Event()
        self._settings: dict = {}
        self._watch_task: asyncio.Task | None = None
        self._read_task: asyncio.Task | None = None
        self._stopping = False
        self._loading = False
        self._ready = asyncio.Event()
        self._start_done = False
        self._failures = 0
        self.last_error: str | None = None
        self.stderr_tail: collections.deque[str] = collections.deque(maxlen=40)

    # ---------- processus ----------
    def _args(self) -> list[str]:
        s = self._settings
        args = [
            shutil.which("mpv") or "mpv",
            "--idle=yes", "--keep-open=yes", "--fullscreen=yes", "--no-terminal",
            "--input-ipc-server=" + str(self.sock_path),
            "--no-osc", "--osd-level=0", "--no-input-default-bindings", "--input-vo-keyboard=no",
            "--cursor-autohide=always", "--image-display-duration=inf",
            # Réglages légers (équivalent du profil "fast", sans dépendre de sa présence)
            "--scale=bilinear", "--dscale=bilinear", "--dither=no", "--correct-downscaling=no",
            "--deband=no", "--hr-seek=no", "--video-sync=audio",
            "--background-color=#000000", "--sub-auto=no", "--audio-display=no",
            "--cache=yes", "--demuxer-max-bytes=50MiB",
            f"--vo={s.get('vo') or 'gpu'}",
            f"--hwdec={s.get('hwdec') or 'auto-safe'}",
        ]
        if (s.get("vo") or "gpu") == "gpu":
            context = s.get("gpu_context") or "drm"
            args.append(f"--gpu-context={context}")
            if context == "drm" and s.get("hwdec") == "v4l2m2m":
                args += PLANE_OPTIONS   # remplace le fond noir opaque ci-dessus
        if s.get("drm_mode"):
            args.append(f"--drm-mode={s['drm_mode']}")
        device = s.get("audio_device") or "auto"
        if device == "auto":
            device = default_audio_device()
        if device:
            args.append(f"--audio-device={device}")
        return args

    async def start(self, settings: dict) -> None:
        """Lance mpv sans jamais bloquer l'application : si mpv ne démarre
        pas (option refusée, écran absent...), le chien de garde réessaie en
        arrière-plan et l'interface web reste disponible pour le diagnostic."""
        self._settings = dict(settings)
        RUN_DIR.mkdir(parents=True, exist_ok=True)
        self._watch_task = asyncio.create_task(self._watchdog())
        try:
            await asyncio.wait_for(self._ready.wait(), 20)
        except asyncio.TimeoutError:
            log.error("mpv ne démarre pas, l'interface reste disponible (voir le diagnostic)")
        self._start_done = True

    async def restart_with(self, settings: dict) -> None:
        """Relance mpv (changement de réglage matériel)."""
        self._settings = dict(settings)
        self._failures = 0
        if self.proc and self.proc.returncode is None:
            self.proc.terminate()  # le chien de garde relance

    async def _spawn(self) -> None:
        try:
            self.sock_path.unlink()
        except FileNotFoundError:
            pass
        args = self._args()
        log.info("lancement : %s", " ".join(args))
        self.proc = await asyncio.create_subprocess_exec(
            *args, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
        asyncio.create_task(self._drain_stderr(self.proc))
        for _ in range(100):
            if self.proc.returncode is not None:
                raise MpvError(f"mpv s'est arrêté au démarrage (code {self.proc.returncode})")
            if self.sock_path.exists():
                try:
                    self.reader, self.writer = await asyncio.open_unix_connection(str(self.sock_path))
                    break
                except OSError:
                    pass
            await asyncio.sleep(0.1)
        else:
            self.proc.kill()
            raise MpvError("socket IPC de mpv introuvable")
        self._read_task = asyncio.create_task(self._read_loop())
        await self.command("observe_property", 1, "eof-reached")
        await self.command("observe_property", 2, "pause")
        await self.command("observe_property", 3, "osd-dimensions")
        await self.set_brightness(-100)   # démarrage au noir

    async def _drain_stderr(self, proc):
        assert proc.stderr
        async for line in proc.stderr:
            txt = line.decode(errors="replace").rstrip()
            if txt:
                self.stderr_tail.append(txt)
                log.info("mpv: %s", txt)

    async def _watchdog(self):
        while not self._stopping:
            if self.proc is None or self.proc.returncode is not None:
                try:
                    await self._spawn()
                except Exception as e:
                    self._failures += 1
                    self.last_error = str(e)
                    log.error("démarrage de mpv impossible (%s) : %s", self._failures, e)
                    if self._failures == 3:
                        # Repli prudent : décodage automatique, mode d'affichage de la TV
                        log.warning("repli sur hwdec=auto-safe et le mode d'affichage de la TV")
                        self._settings.update(hwdec="auto-safe", drm_mode="")
                    await asyncio.sleep(min(30, 2 * self._failures))
                    continue
                self._failures = 0
                self.last_error = None
                self._ready.set()
                if self._start_done and self.on_restart:
                    self.on_restart()
            code = await self.proc.wait()
            if self._stopping:
                return
            log.warning("mpv s'est arrêté (code %s), relance", code)
            self.last_error = f"mpv arrêté (code {code})"
            for fut in self._pending.values():
                if not fut.done():
                    fut.set_exception(MpvError("mpv arrêté"))
            self._pending.clear()
            self.writer = None
            await asyncio.sleep(1)

    async def stop(self) -> None:
        self._stopping = True
        if self.proc and self.proc.returncode is None:
            self.proc.terminate()

    # ---------- IPC ----------
    async def _read_loop(self):
        assert self.reader
        while True:
            line = await self.reader.readline()
            if not line:
                return
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            rid = msg.get("request_id")
            if rid and rid in self._pending:
                fut = self._pending.pop(rid)
                if not fut.done():
                    if msg.get("error") == "success":
                        fut.set_result(msg.get("data"))
                    else:
                        fut.set_exception(MpvError(msg.get("error")))
                continue
            self._on_event(msg)

    def _on_event(self, msg: dict):
        ev = msg.get("event")
        if ev == "playback-restart":
            self._restart_evt.set()
        elif ev == "property-change":
            name, data = msg.get("name"), msg.get("data")
            if name == "eof-reached" and data is True and not self._loading:
                if self.on_eof:
                    self.on_eof()
            elif name == "pause":
                self.paused = bool(data)
            elif name == "osd-dimensions" and isinstance(data, dict):
                if data.get("w") and data.get("h"):
                    self.width, self.height = int(data["w"]), int(data["h"])

    async def command(self, *args, timeout: float = 5):
        if not self.writer:
            raise MpvError("mpv non connecté")
        rid = next(self._ids)
        fut = asyncio.get_running_loop().create_future()
        self._pending[rid] = fut
        try:
            self.writer.write((json.dumps({"command": list(args), "request_id": rid}) + "\n").encode())
            await self.writer.drain()
            return await asyncio.wait_for(fut, timeout)
        except asyncio.TimeoutError:
            raise MpvError(f"pas de réponse de mpv à {args[0]}")
        except (OSError, ConnectionError) as e:
            raise MpvError(f"liaison mpv perdue : {e}")
        finally:
            self._pending.pop(rid, None)

    async def _set(self, name, value):
        try:
            await self.command("set_property", name, value)
        except MpvError as e:
            log.debug("set %s=%s : %s", name, value, e)

    # ---------- API lecteur ----------
    async def load(self, path, loop, volume, timeout=15):
        self._loading = True
        try:
            # Options fixées AVANT loadfile : l'ordre des arguments de loadfile
            # a changé avec mpv 0.38, on n'utilise que la forme à 3 arguments.
            await self._set("loop-file", "inf" if loop else "no")
            await self._set("volume", volume)
            await self._set("pause", False)
            self._restart_evt.clear()
            await self.command("loadfile", path, "replace")
            try:
                await asyncio.wait_for(self._restart_evt.wait(), timeout)
            except asyncio.TimeoutError:
                log.warning("chargement trop long : %s", path)
                return False
            # À la fin d'un fichier, keep-open remet mpv en pause : cela peut
            # survenir après la première levée de pause, et la nouvelle vidéo
            # resterait figée sur sa première image.
            await self._set("pause", False)
            self.current = path
            return True
        except MpvError as e:
            log.error("chargement impossible %s : %s", path, e)
            return False
        finally:
            self._loading = False

    async def set_brightness(self, value):
        """-100 = noir, 0 = image visible."""
        if self._settings.get("fade_method") == "brightness":
            await self._set("brightness", int(value))
            return
        try:
            await self.command(*fade_veil(-int(value) / 100))
        except MpvError as e:
            log.debug("voile de fondu : %s", e)

    async def set_volume(self, value):
        await self._set("volume", int(value))

    async def set_pause(self, paused):
        await self._set("pause", bool(paused))

    async def time_remaining(self) -> float | None:
        try:
            v = await self.command("get_property", "time-remaining", timeout=1)
            return float(v) if v is not None else None
        except (MpvError, TypeError, ValueError):
            return None

    async def position(self) -> float | None:
        try:
            v = await self.command("get_property", "time-pos", timeout=2)
            return float(v) if v is not None else None
        except (MpvError, TypeError, ValueError):
            return None

    async def kill_stuck(self) -> None:
        """mpv figé : arrêt forcé, un arrêt demandé poliment resterait sans
        effet. Le chien de garde le relance."""
        if self.proc and self.proc.returncode is None:
            self.proc.kill()

    async def rewind(self, timeout: float = 10) -> bool:
        """Retour au début du fichier en cours (boucle avec fondu)."""
        self._loading = True
        try:
            self._restart_evt.clear()
            await self.command("seek", 0, "absolute")
            await self._set("pause", False)
            await asyncio.wait_for(self._restart_evt.wait(), timeout)
            return True
        except (MpvError, asyncio.TimeoutError) as e:
            log.warning("retour au début impossible : %s", e)
            return False
        finally:
            self._loading = False

    async def show_overlay(self, bgra: Path):
        w, h = self.width, self.height
        try:
            await self.command("overlay-add", self.OVERLAY_ID, 0, 0, str(bgra), 0, "bgra", w, h, w * 4)
        except MpvError as e:
            log.error("overlay impossible : %s", e)

    async def hide_overlay(self):
        try:
            await self.command("overlay-remove", self.OVERLAY_ID)
        except MpvError:
            pass

    async def show_countdown(self, bgra: Path, x: int, y: int, w: int, h: int):
        try:
            await self.command("overlay-add", self.COUNTDOWN_ID, x, y, str(bgra), 0, "bgra", w, h, w * 4)
        except MpvError as e:
            log.warning("compte à rebours impossible : %s", e)

    async def show_banner(self, bgra: Path, x: int, y: int, w: int, h: int):
        try:
            await self.command("overlay-add", self.BANNER_ID, x, y, str(bgra), 0, "bgra", w, h, w * 4)
        except MpvError as e:
            log.warning("bandeau impossible : %s", e)

    async def hide_banner(self):
        try:
            await self.command("overlay-remove", self.BANNER_ID)
        except MpvError:
            pass

    async def hide_countdown(self):
        try:
            await self.command("overlay-remove", self.COUNTDOWN_ID)
        except MpvError:
            pass

    async def stats(self):
        out = {"backend": "mpv", "last_error": self.last_error, "stderr": list(self.stderr_tail)[-30:]}
        for prop in ("hwdec-current", "frame-drop-count", "vo-delayed-frame-count",
                     "estimated-vf-fps", "video-codec", "width", "height", "time-pos", "mpv-version"):
            try:
                out[prop] = await self.command("get_property", prop, timeout=1)
            except (MpvError, asyncio.TimeoutError):
                out[prop] = None
        return out


def make_player(backend: str) -> BasePlayer:
    if backend == "mpv":
        return MpvPlayer()
    return FakePlayer(float(os.environ.get("C3VP_FAKE_DURATION", "8")))
