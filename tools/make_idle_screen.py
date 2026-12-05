"""Génère l'écran d'attente 1920x1080 : logo Crystal Trois sur fond obsidienne
et QR code vers le site du lecteur. Le coin inférieur droit reste libre
(adresse IP ajoutée par le lecteur).
Usage : pip install pillow numpy segno && python tools/make_idle_screen.py"""
from pathlib import Path

import segno
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
IMG = ROOT / "c3vp" / "static" / "img"
W, H = 1920, 1080
SITE = "video-player.crystal-trois.com"
INK, PAPER = (11, 16, 14), (236, 239, 234)

bg = Image.new("RGB", (W, H), (11, 16, 14))  # --obsidian
glow = Image.new("L", (W, H), 0)
ImageDraw.Draw(glow).ellipse((W / 2 - 520, H / 2 - 470, W / 2 + 520, H / 2 + 430), fill=90)
glow = glow.filter(ImageFilter.GaussianBlur(180))
bg.paste(Image.new("RGB", (W, H), (14, 94, 69)), (0, 0), glow)  # --emerald-deep

logo = Image.open(IMG / "logo-mark.png").convert("RGBA")
# Adaptation au fond sombre : traits noirs -> clairs, aplats blancs -> verre translucide
import numpy as np
px = np.array(logo).astype(np.float32)
rgb, alpha = px[..., :3], px[..., 3]
dark = rgb.max(axis=2) < 110
white = (rgb.min(axis=2) > 225)
rgb[dark] = (236, 239, 234)
alpha[white] *= 0.10
px[..., :3], px[..., 3] = rgb, alpha
logo = Image.fromarray(px.clip(0, 255).astype("uint8"), "RGBA")
web = logo.copy(); web.thumbnail((192, 192), Image.LANCZOS); web.save(IMG / "logo-on-dark.png", optimize=True)
logo.thumbnail((430, 430), Image.LANCZOS)
LEFT, RIGHT = 460, 1320      # milieux des deux colonnes (voir c3vp/media.py)
bg.paste(logo, (LEFT - logo.width // 2, 215 + (430 - logo.height) // 2), logo)

d = ImageDraw.Draw(bg)


def centered(text, name, size, y, fill, middle):
    try:
        font = ImageFont.truetype(name, size)
    except OSError:
        font = ImageFont.load_default(size)
    d.text((middle - d.textlength(text, font=font) / 2, y), text, fill=fill, font=font)


centered("Crystal Trois", "georgia.ttf", 68, 690, PAPER, LEFT)
centered("TRADESHOW VIDEO PLAYER", "georgia.ttf", 30, 790, (78, 196, 150), LEFT)

# Variante sans QR code : colonne de droite remplie par la fiche Wi-Fi
bg.save(IMG / "idle-screen-setup.png", optimize=True)

# QR code sombre sur pavé clair (marge de 4 modules) : lisible par tout téléphone
qr = segno.make("https://" + SITE, error="q", micro=False)
rows = [[bool(v) for v in row] for row in qr.matrix_iter(scale=1, border=4)]
n, step = len(rows), 11
side = n * step
x0, y0 = RIGHT - side // 2, 230
d.rounded_rectangle((x0 - 6, y0 - 6, x0 + side + 5, y0 + side + 5), radius=24, fill=PAPER)
for j, row in enumerate(rows):
    for i, dark_module in enumerate(row):
        if dark_module:
            d.rectangle((x0 + i * step, y0 + j * step, x0 + (i + 1) * step - 1, y0 + (j + 1) * step - 1), fill=INK)
centered(SITE, "georgia.ttf", 36, y0 + side + 34, (170, 182, 175), RIGHT)
bg.save(IMG / "idle-screen.png", optimize=True)
print("écrit :", IMG / "idle-screen.png")

# ---------- portrait (1080 x 1920) : logo en haut, colonne de droite dessous ----------
PW, PH, MIDDLE, DROP = 1080, 1920, 540, 700     # voir c3vp/screens.py
tall = Image.new("RGB", (PW, PH), (11, 16, 14))
glow = Image.new("L", (PW, PH), 0)
ImageDraw.Draw(glow).ellipse((MIDDLE - 520, PH / 2 - 700, MIDDLE + 520, PH / 2 + 640), fill=90)
glow = glow.filter(ImageFilter.GaussianBlur(180))
tall.paste(Image.new("RGB", (PW, PH), (14, 94, 69)), (0, 0), glow)
tall.paste(logo, (MIDDLE - logo.width // 2, 140 + (430 - logo.height) // 2), logo)
d = ImageDraw.Draw(tall)
centered("Crystal Trois", "georgia.ttf", 68, 615, PAPER, MIDDLE)
centered("TRADESHOW VIDEO PLAYER", "georgia.ttf", 30, 715, (78, 196, 150), MIDDLE)
tall.save(IMG / "idle-screen-setup-portrait.png", optimize=True)
x0, y0 = MIDDLE - side // 2, 230 + DROP
d.rounded_rectangle((x0 - 6, y0 - 6, x0 + side + 5, y0 + side + 5), radius=24, fill=PAPER)
for j, row in enumerate(rows):
    for i, dark_module in enumerate(row):
        if dark_module:
            d.rectangle((x0 + i * step, y0 + j * step, x0 + (i + 1) * step - 1, y0 + (j + 1) * step - 1), fill=INK)
centered(SITE, "georgia.ttf", 36, y0 + side + 34, (170, 182, 175), MIDDLE)
tall.save(IMG / "idle-screen-portrait.png", optimize=True)
print("écrit :", IMG / "idle-screen-portrait.png")
