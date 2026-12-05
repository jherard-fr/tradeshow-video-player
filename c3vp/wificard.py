"""Fiche Wi-Fi affichée sur la TV d'un lecteur installé depuis l'image prête à
l'emploi : nom du réseau, mot de passe propre à ce lecteur et QR code de
connexion.

Le fichier n'est écrit qu'au premier démarrage (ou après une remise à zéro de
l'accès). Il est supprimé dès qu'une vidéo stand alone est choisie : le mot de
passe ne revient pas à l'écran, même si la vidéo est retirée ensuite."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import sys
from pathlib import Path

from .config import DATA_DIR, STATIC_DIR

log = logging.getLogger("c3vp.wificard")

BACKGROUND = STATIC_DIR / "img" / "idle-screen-setup.png"   # logo sans QR code
ADDRESS = "http://10.42.0.1"
INK, PAPER, MIST = (11, 16, 14), (236, 239, 234), (170, 182, 175)


class WifiCard:
    def __init__(self, path: Path | None = None):
        self.path = path or (DATA_DIR / "wifi-card.json")

    def load(self) -> dict | None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return data if data.get("ssid") and data.get("password") else None

    def save(self, ssid: str, password: str, once: bool = False) -> None:
        """once : après une remise à zéro, montrée pendant un seul écran de
        démarrage même si une vidéo stand alone est réglée."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"ssid": ssid, "password": password, "once": once}, f)

    def dismiss(self) -> None:
        try:
            self.path.unlink(missing_ok=True)
        except OSError as e:
            log.warning("fiche Wi-Fi non effacée : %s", e)


def join_payload(ssid: str, password: str) -> str:
    """Texte du QR code qui connecte un téléphone au réseau."""
    def esc(value: str) -> str:
        for char in '\\;,:"':
            value = value.replace(char, "\\" + char)
        return value
    return f"WIFI:T:WPA;S:{esc(ssid)};P:{esc(password)};;"


def _qr_image(payload: str, side: int):
    """None si la bibliothèque QR manque : le texte suffit alors."""
    try:
        import qrcode
    except ImportError:
        return None
    from PIL import Image
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=1, border=4)
    qr.add_data(payload)
    qr.make(fit=True)
    rows = qr.get_matrix()
    im = Image.new("RGB", (len(rows), len(rows)), PAPER)
    for y, row in enumerate(rows):
        for x, dark in enumerate(row):
            if dark:
                im.putpixel((x, y), INK)
    step = max(1, side // len(rows))
    return im.resize((len(rows) * step, len(rows) * step), Image.NEAREST)


def render(card: dict, out_dir: Path) -> Path:
    """Écran d'attente avec la fiche Wi-Fi (1920 x 1080)."""
    from PIL import Image, ImageDraw, ImageFont
    key = f"v4|{card['ssid']}|{card['password']}|{BACKGROUND.stat().st_mtime_ns}"
    out = out_dir / f"wifi-{hashlib.sha1(key.encode()).hexdigest()[:12]}.png"
    if out.exists():
        return out
    out_dir.mkdir(parents=True, exist_ok=True)
    with Image.open(BACKGROUND) as original:
        im = original.convert("RGB")
    draw = ImageDraw.Draw(im)

    def font(size: int):
        try:
            return ImageFont.load_default(size=size)
        except TypeError:
            return ImageFont.load_default()

    def centered(text: str, size: int, y: int, fill, middle: int = 1320):
        f = font(size)
        draw.text((middle - draw.textlength(text, font=f) / 2, y), text, fill=fill, font=f)

    # Colonne de droite (le logo occupe la gauche). Deux codes à scanner l'un
    # après l'autre : rejoindre le Wi-Fi, puis ouvrir l'interface
    centered("Scan these QR codes with your phone to connect,", 38, 92, PAPER)
    centered("or enter the info manually.", 38, 140, PAPER)
    codes = ((join_payload(card["ssid"], card["password"]), "1. Wi-Fi", 1100),
             (ADDRESS, "2. Interface", 1540))
    for payload, caption, middle in codes:
        qr = _qr_image(payload, 370)
        if qr:
            im.paste(qr, (middle - qr.width // 2, 230 + (370 - qr.height) // 2))
        centered(caption, 34, 625, PAPER, middle)
    centered(f"Wi-Fi: {card['ssid']}", 42, 705, PAPER)
    centered(f"Password: {card['password']}", 42, 765, PAPER)
    centered(f"Interface: {ADDRESS}", 34, 833, MIST)
    # Le fichier contient le mot de passe : lisible par le seul lecteur
    tmp = out.with_suffix(".tmp")
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
        im.save(f, "PNG", compress_level=1)
    os.replace(tmp, out)
    return out


if __name__ == "__main__":      # python3 -m c3vp.wificard SSID [once], mot de passe sur l'entrée
    WifiCard().save(sys.argv[1], sys.stdin.readline().strip(), once="once" in sys.argv[2:])
