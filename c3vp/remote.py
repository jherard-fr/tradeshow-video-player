"""Lecture de la télécommande via evdev (Linux).

Une télécommande Bluetooth ou à dongle 2,4 GHz apparaît comme un clavier :
on lit tous les périphériques d'entrée qui ont des touches, et on les
re-détecte en continu car une télécommande Bluetooth se met en veille et
réapparaît sous un nouveau /dev/input/eventX."""
from __future__ import annotations

import asyncio
import logging
import os
from typing import Awaitable, Callable

log = logging.getLogger("c3vp.remote")

try:  # evdev n'existe que sous Linux
    import evdev
    from evdev import ecodes
except ImportError:  # pragma: no cover - dev sous Windows
    evdev = None
    ecodes = None

KeyDown = Callable[[int, str], Awaitable[None]]
KeyUp = Callable[[int], Awaitable[None]]

# Périphériques à ignorer (bouton d'alimentation, etc.). Le HDMI-CEC (vc4-hdmi) est gardé :
# la télécommande du téléviseur peut alors servir, si le téléviseur le permet.
IGNORED_NAMES = ("pwr_button", "gpio-keys")

# Une télécommande Bluetooth qui se réveille crée ses périphériques au moment
# même de l'appui : il faut les ouvrir sans attendre pour ne pas perdre la suite.
INPUT_DIR = "/dev/input"
SCAN_TICK = 0.1     # surveillance de la liste des périphériques
SCAN_BURST = 3.0    # après un changement : détection répétée (droits posés par udev)
SCAN_IDLE = 2.0     # filet de sécurité quand rien ne bouge


def input_nodes() -> frozenset[str]:
    try:
        return frozenset(os.listdir(INPUT_DIR))
    except OSError:
        return frozenset()


def key_name(code: int) -> str:
    if ecodes is None:
        return f"KEY_{code}"
    name = ecodes.KEY.get(code) or ecodes.BTN.get(code)
    if isinstance(name, (list, tuple)):
        # Certains codes ont des alias techniques (113 : KEY_MIN_INTERESTING, KEY_MUTE)
        name = next((n for n in name if "_MIN_" not in n), name[0])
    return name or f"KEY_{code}"


class RemoteManager:
    def __init__(self, on_down: KeyDown, on_up: KeyUp, on_repeat: KeyUp | None = None):
        self.on_down = on_down
        self.on_up = on_up
        self.on_repeat = on_repeat
        self.devices: dict[str, "evdev.InputDevice"] = {}
        self._tasks: dict[str, asyncio.Task] = {}
        self.available = evdev is not None

    def describe(self) -> list[dict]:
        return [{"path": p, "name": d.name, "phys": d.phys or "", "uniq": d.uniq or ""}
                for p, d in self.devices.items()]

    async def run(self):
        if not self.available:
            log.warning("evdev indisponible : télécommande physique désactivée")
            return
        loop = asyncio.get_running_loop()
        seen, last_scan, burst_until = None, 0.0, 0.0
        while True:
            now = loop.time()
            nodes = input_nodes()
            if nodes != seen:
                seen, burst_until = nodes, now + SCAN_BURST
            if now < burst_until or now - last_scan >= SCAN_IDLE:
                last_scan = now
                try:
                    self._rescan()
                except Exception:
                    log.exception("détection des périphériques")
            await asyncio.sleep(SCAN_TICK)

    def _rescan(self):
        for path in evdev.list_devices():
            if path in self.devices:
                continue
            try:
                dev = evdev.InputDevice(path)
            except OSError:
                continue
            caps = dev.capabilities().get(ecodes.EV_KEY, [])
            if not caps or any(n in (dev.name or "") for n in IGNORED_NAMES):
                dev.close()
                continue
            try:
                dev.grab()  # les touches ne vont plus à la console
            except OSError:
                pass
            self.devices[path] = dev
            self._tasks[path] = asyncio.create_task(self._read(path, dev))
            log.info("télécommande détectée : %s (%s)", dev.name, path)

    async def _read(self, path: str, dev):
        try:
            async for ev in dev.async_read_loop():
                if ev.type != ecodes.EV_KEY:
                    continue
                if ev.value == 1:      # appui
                    await self.on_down(ev.code, key_name(ev.code))
                elif ev.value == 0:    # relâchement
                    await self.on_up(ev.code)
                elif ev.value == 2 and self.on_repeat:  # touche maintenue
                    await self.on_repeat(ev.code)
        except (OSError, asyncio.CancelledError):
            pass
        finally:
            log.info("télécommande déconnectée : %s", path)
            self.devices.pop(path, None)
            self._tasks.pop(path, None)
            try:
                dev.close()
            except Exception:
                pass
