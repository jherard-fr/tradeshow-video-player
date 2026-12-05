"""Écrans d'attente composés sur le Pi (1920 x 1080) : logo à gauche, et à
droite ce qu'il faut faire selon la connexion détectée."""
from __future__ import annotations

import hashlib
import logging
import os
from pathlib import Path

from .config import LOGO_SCREEN, STATIC_DIR
from .orientation import rotate
from .wificard import ADDRESS, join_payload

log = logging.getLogger("c3vp.screens")

SETUP = STATIC_DIR / "img" / "idle-screen-setup.png"      # logo sans QR code
COLUMN = 1320                                             # milieu de la colonne de droite
PORTRAIT_COLUMN, PORTRAIT_DROP = 540, 700   # en portrait : consignes sous le logo
INK, PAPER, MIST, GREEN = (11, 16, 14), (236, 239, 234), (170, 182, 175), (78, 196, 150)


def access_lines(address: str) -> tuple[str, str]:
    """Consigne d'accès à l'administration sur l'écran habituel."""
    if address.startswith("10.42."):       # pas de câble : Wi-Fi du lecteur seul
        return ("Connect to the player Wi-Fi, then enter",
                f"http://{address} in your browser to manage the setup.")
    return ("If the player is connected with a cable, enter",
            f"http://{address} in your browser to manage the setup.")


def layout(setup: bool, card: dict | None, wifi_client: bool, address: str | None):
    """(fond, éléments). Éléments : ("text", texte, taille, y, couleur) ou
    ("qr", contenu, côté, y). setup : le lecteur reste à régler."""
    cable = address if address and not address.startswith("10.42.") else None
    if setup and wifi_client:
        return SETUP, [("text", "Phone connected over Wi-Fi", 54, 100, GREEN),
                       ("text", "Scan this code to open the setup page,", 36, 185, PAPER),
                       ("qr", ADDRESS, 520, 265),
                       ("text", f"or enter {ADDRESS} in your browser.", 40, 840, PAPER)]
    if setup and cable:
        url = f"http://{cable}"
        items = [("text", "Network cable detected", 54, 100, GREEN),
                 ("text", "Scan this code from a device on the same network,", 36, 185, PAPER),
                 ("qr", url, 500, 265),
                 ("text", f"or enter {url} in your browser.", 40, 815, PAPER)]
        if card:
            items.append(("text", f"Player Wi-Fi also available: {card['ssid']}", 28, 925, MIST))
            items.append(("text", f"Password: {card['password']}", 28, 968, MIST))
        return SETUP, items
    if card:
        return SETUP, [("text", "To set up this player, scan this code", 42, 80, PAPER),
                       ("text", "with your phone to join its Wi-Fi,", 42, 133, PAPER),
                       ("qr", join_payload(card["ssid"], card["password"]), 470, 220),
                       ("text", "or enter the info manually:", 30, 730, MIST),
                       ("text", f"Wi-Fi: {card['ssid']}", 42, 785, PAPER),
                       ("text", f"Password: {card['password']}", 42, 845, PAPER),
                       ("text", "You can also plug in an Ethernet cable.", 32, 950, MIST)]
    if address:
        first, second = access_lines(address)
        return LOGO_SCREEN, [("text", first, 33, 925, PAPER), ("text", second, 33, 971, PAPER)]
    return LOGO_SCREEN, []


def preparing_layout(address: str | None):
    """Écran de préparation portrait : le logo, puis sous le panneau de
    progression (posé à part) l'adresse où suivre le travail."""
    url = f"http://{address or ADDRESS}"
    return SETUP, [("text", "Please wait, and do not unplug the USB key.", 32, 880, MIST),
                   ("text", f"Follow progress at {url}", 34, 935, PAPER)]


def test_layout(address: str | None):
    """Mire de confirmation du sens, sous le logo : une flèche qui doit pointer
    vers le haut, et le code qui ouvre la page de réglage."""
    url = f"http://{address or ADDRESS}"
    return SETUP, [("arrow", 150, 75, GREEN),
                   ("text", "TOP", 64, 240, PAPER),
                   ("text", "Is this upright? Confirm on the setup page.", 34, 345, PAPER),
                   ("qr", url, 380, 420),
                   ("text", url, 36, 830, MIST),
                   ("text", "Nothing is converted before you confirm.", 30, 900, MIST)]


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


def render(base: Path, items: list, out_dir: Path, turn: int = 0) -> Path:
    """Image PNG de l'écran ; le fond lui-même s'il n'y a rien à ajouter.
    En portrait (turn), l'écran est composé en 1080 x 1920 sur un fond dédié,
    puis pivoté vers la sortie vidéo."""
    column, drop = COLUMN, 0
    if turn:
        base = base.with_name(f"{base.stem}-portrait.png")
        column, drop = PORTRAIT_COLUMN, PORTRAIT_DROP
    elif not items:
        return base
    st = base.stat()
    # La date du fond entre dans le nom : après une mise à jour, un écran
    # modifié ne doit pas être masqué par une ancienne copie
    key = f"{base.name}|{st.st_mtime_ns}|{st.st_size}|{items!r}" + (f"|{turn}" if turn else "")
    out = out_dir / f"{base.stem}-{hashlib.sha1(key.encode()).hexdigest()[:16]}.png"
    if out.exists():
        return out
    from PIL import Image, ImageDraw, ImageFont
    out_dir.mkdir(parents=True, exist_ok=True)
    with Image.open(base) as original:
        im = original.convert("RGB")
    draw = ImageDraw.Draw(im)
    for item in items:
        if item[0] == "qr":
            _, payload, side, y = item
            qr = _qr_image(payload, side)
            if qr:
                im.paste(qr, (column - qr.width // 2, y + drop + (side - qr.height) // 2))
            continue
        if item[0] == "arrow":
            _, size, y, colour = item
            top, half = y + drop, size // 2
            draw.polygon([(column, top), (column + half, top + half), (column + half // 3, top + half),
                          (column + half // 3, top + size), (column - half // 3, top + size),
                          (column - half // 3, top + half), (column - half, top + half)], fill=colour)
            continue
        _, text, size, y, colour = item
        try:
            font = ImageFont.load_default(size=size)
        except TypeError:                    # Pillow ancien : petite police fixe
            font = ImageFont.load_default()
        draw.text((column - draw.textlength(text, font=font) / 2, y + drop), text, font=font,
                  fill=colour)
    im = rotate(im, turn)
    # Un écran peut contenir le mot de passe : lisible par le seul lecteur
    tmp = out.with_suffix(".tmp")
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
        im.save(f, "PNG", compress_level=1)
    os.replace(tmp, out)
    return out
