"""Écran posé en portrait. Le Pi 3B+ ne sait pas tourner sa sortie d'un quart
de tour : tout est composé dans le repère de l'écran tel que le public le voit
(« logique »), puis pivoté une fois vers celui de la sortie vidéo, qui reste
en paysage (« physique »)."""
from __future__ import annotations

# Réglage -> rotation appliquée au contenu, en degrés dans le sens inverse des
# aiguilles d'une montre. « portrait_right » : écran tourné vers la droite
# (sens horaire), le contenu doit donc tourner dans l'autre sens.
ORIENTATIONS = {"landscape": 0, "portrait_right": 90, "portrait_left": 270}


def turn_of(settings: dict) -> int:
    return ORIENTATIONS.get(settings.get("orientation"), 0)


def logical_size(width: int, height: int, turn: int) -> tuple[int, int]:
    return (height, width) if turn else (width, height)


def physical_rect(x: int, y: int, w: int, h: int, lw: int, lh: int, turn: int) -> tuple:
    """Rectangle du repère logique (lw x lh) placé dans la sortie vidéo."""
    if turn == 90:
        return y, lw - x - w, h, w
    if turn == 270:
        return lh - y - h, x, h, w
    return x, y, w, h


def rotate(image, turn: int):
    """Image Pillow pivotée de 0, 90 ou 270 degrés (sens inverse horaire)."""
    if not turn:
        return image
    from PIL import Image
    return image.transpose(Image.Transpose.ROTATE_90 if turn == 90 else Image.Transpose.ROTATE_270)
