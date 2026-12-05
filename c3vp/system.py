"""Bluetooth (bluetoothctl), hotspot Wi-Fi (NetworkManager / nmcli) et
alimentation. Tout passe par des commandes système avec délai maximal ;
sous Windows (dev) ces fonctions renvoient des données de démonstration."""
from __future__ import annotations

import asyncio
from pathlib import Path
import logging
import re
import shutil

from . import btpair
from .config import IS_LINUX

log = logging.getLogger("c3vp.system")

HOTSPOT_CON = "c3vp-hotspot"
MAC_RE = re.compile(r"^([0-9A-F]{2}:){5}[0-9A-F]{2}$", re.I)


async def run(*args: str, timeout: float = 20, input_text: str | None = None) -> tuple[int, str]:
    if not IS_LINUX or not shutil.which(args[0]):
        return 127, f"{args[0]} indisponible"
    proc = await asyncio.create_subprocess_exec(
        *args, stdin=asyncio.subprocess.PIPE if input_text else None,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    try:
        out, _ = await asyncio.wait_for(
            proc.communicate(input_text.encode() if input_text else None), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        return 124, "délai dépassé"
    return proc.returncode or 0, out.decode(errors="replace")


# ---------------- Bluetooth ----------------

def _check_mac(mac: str) -> str:
    if not MAC_RE.match(mac or ""):
        raise ValueError("Adresse Bluetooth invalide")
    return mac.upper()


async def bt_devices() -> list[dict]:
    if not IS_LINUX:
        return [{"mac": "AA:BB:CC:DD:EE:01", "name": "Télécommande démo", "paired": True,
                 "connected": True, "trusted": True}]
    code, out = await run("bluetoothctl", "devices", timeout=8)
    devices = []
    for line in out.splitlines():
        m = re.match(r"Device ([0-9A-F:]{17}) (.*)", line.strip(), re.I)
        if not m:
            continue
        mac, name = m.group(1), m.group(2)
        _, info = await run("bluetoothctl", "info", mac, timeout=5)
        devices.append({
            "mac": mac, "name": name,
            "paired": "Paired: yes" in info, "connected": "Connected: yes" in info,
            "trusted": "Trusted: yes" in info,
            "icon": (re.search(r"Icon: (\S+)", info) or [None, ""])[1],
        })
    return devices


async def bt_scan(seconds: int = 12) -> list[dict]:
    await run("bluetoothctl", "power", "on", timeout=5)
    await run("bluetoothctl", "--timeout", str(seconds), "scan", "on", timeout=seconds + 5)
    return await bt_devices()


async def bt_pair(mac: str, report) -> dict:
    """Appaire en signalant chaque étape (voir btpair)."""
    mac = _check_mac(mac)
    if not IS_LINUX:                      # démonstration sur PC
        for step in ("searching", "pairing", "connecting", "done"):
            report(step, "Télécommande démo")
            await asyncio.sleep(1)
        return {"ok": True}
    return await btpair.pair(mac, report)


async def bt_remove(mac: str) -> dict:
    mac = _check_mac(mac)
    code, out = await run("bluetoothctl", "remove", mac, timeout=10)
    return {"ok": code == 0, "out": out[-400:]}


# ---------------- Adresse réseau ----------------

def pick_address(output: str) -> str | None:
    """Adresse à afficher d'après « ip -4 -o addr show » : celle du réseau
    local (câble), à défaut celle du hotspot."""
    found = [(name, ip) for name, ip in re.findall(r"^\d+:\s+(\S+)\s+inet\s+([\d.]+)/", output, re.M)
             if name != "lo" and not ip.startswith(("127.", "169.254."))]
    found.sort(key=lambda item: (item[1].startswith("10.42."), not item[0].startswith("e")))
    return found[0][1] if found else None


async def lan_address() -> str | None:
    code, out = await run("ip", "-4", "-o", "addr", "show", timeout=3)
    return pick_address(out) if code == 0 else None


async def hotspot_credentials() -> dict | None:
    """Nom et mot de passe actuels du Wi-Fi du lecteur, pour l'écran de
    réglage."""
    if not IS_LINUX:
        return None
    values = []
    for extra, field in (((), "802-11-wireless.ssid"), (("-s",), "802-11-wireless-security.psk")):
        code, out = await run("nmcli", "-e", "no", *extra, "-g", field,
                              "connection", "show", HOTSPOT_CON, timeout=8)
        if code != 0 or not out.strip():
            return None
        values.append(out.strip("\r\n"))
    return {"ssid": values[0], "password": values[1]}


async def wifi_client() -> bool:
    """Un appareil est-il connecté au Wi-Fi du lecteur ?"""
    code, out = await run("iw", "dev", "wlan0", "station", "dump", timeout=3)
    return code == 0 and "Station " in out


# ---------------- Hotspot ----------------

async def hotspot_info() -> dict:
    if not IS_LINUX:
        return {"ssid": "Crystal-Trois-Player", "band": "bg", "channel": "6", "address": "10.42.0.1",
                "active": True}
    code, out = await run("nmcli", "-g",
                          "802-11-wireless.ssid,802-11-wireless.band,802-11-wireless.channel,"
                          "ipv4.addresses,GENERAL.STATE",
                          "connection", "show", HOTSPOT_CON, timeout=8)
    lines = out.splitlines() + [""] * 5
    return {"ssid": lines[0], "band": lines[1] or "bg", "channel": lines[2],
            "address": (lines[3].split("/")[0] or "10.42.0.1"), "active": "activ" in lines[4]}


async def hotspot_update(ssid: str | None, password: str | None, band: str | None) -> dict:
    """Modifie le hotspot. La connexion du téléphone sera coupée : la réponse
    HTTP est envoyée avant la réactivation (voir l'appelant)."""
    args = []
    if ssid:
        ssid = ssid.strip()
        if not (1 <= len(ssid) <= 32) or any(ord(c) < 32 for c in ssid):
            raise ValueError("Nom de réseau invalide (1 à 32 caractères)")
        args += ["802-11-wireless.ssid", ssid]
    if password:
        if not (8 <= len(password) <= 63) or any(ord(c) < 32 for c in password):
            raise ValueError("Mot de passe Wi-Fi : 8 à 63 caractères")
        args += ["wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk", password]
    if band:
        if band not in ("bg", "a"):
            raise ValueError("Bande invalide")
        args += ["802-11-wireless.band", band, "802-11-wireless.channel", "36" if band == "a" else "6"]
    if not args:
        return {"ok": True}
    code, out = await run("nmcli", "connection", "modify", HOTSPOT_CON, *args, timeout=15)
    if code != 0:
        raise RuntimeError(out.strip() or "nmcli a échoué")
    return {"ok": True}


async def hotspot_reapply():
    await asyncio.sleep(1.5)
    await run("nmcli", "connection", "up", HOTSPOT_CON, timeout=30)


async def power(action: str):
    await asyncio.sleep(1)
    if action == "reboot":
        await run("systemctl", "reboot", timeout=10)
    elif action == "poweroff":
        await run("systemctl", "poweroff", timeout=10)


async def audio_devices() -> list[dict]:
    if not IS_LINUX or not shutil.which("mpv"):
        return [{"id": "auto", "label": "Automatique"}]
    code, out = await run("mpv", "--audio-device=help", timeout=10)
    devs = [{"id": "auto", "label": "Automatique"}]
    for line in out.splitlines():
        m = re.match(r"\s*'([^']+)'\s*\((.*)\)", line)
        if m and m.group(1) != "auto":
            devs.append({"id": m.group(1), "label": m.group(2)})
    return devs


THERMAL = Path("/sys/class/thermal/thermal_zone0/temp")
CPU_STAT = Path("/proc/stat")
MODEL = Path("/proc/device-tree/model")


def warm_threshold(model: Path = MODEL) -> int:
    """Température à partir de laquelle le Pi commence à ralentir : 60 degrés
    sur les 3B+ et 3A+ (limite douce du processeur), davantage ailleurs."""
    try:
        name = model.read_text(errors="replace")
    except OSError:
        return 70
    return 60 if "3 Model B Plus" in name or "3 Model A Plus" in name else 70


class Health:
    """Charge du processeur (depuis la mesure précédente) et température."""

    def __init__(self, stat: Path = CPU_STAT, thermal: Path = THERMAL, model: Path = MODEL):
        self.stat, self.thermal = stat, thermal
        self.warm = warm_threshold(model)
        self._last: tuple[int, int] | None = None

    def sample(self) -> dict:
        cpu = temp = None
        try:
            with open(self.stat, encoding="ascii") as f:
                values = [int(v) for v in f.readline().split()[1:9]]
            total, idle = sum(values), values[3] + values[4]
            if self._last and total > self._last[0]:
                busy = 1 - (idle - self._last[1]) / (total - self._last[0])
                cpu = max(0, min(100, round(busy * 100)))
            self._last = (total, idle)
        except (OSError, ValueError, IndexError):
            pass
        try:
            temp = round(int(self.thermal.read_text()) / 1000)
        except (OSError, ValueError):
            pass
        return {"cpu": cpu, "temp": temp, "warm": self.warm}


def storage(path: Path) -> dict | None:
    """Occupation d'un support, en octets ; None s'il ne répond pas."""
    try:
        usage = shutil.disk_usage(path)
    except OSError:
        return None
    return {"total": usage.total, "used": usage.used, "free": usage.free}
