"""Fiche Wi-Fi gardée sur la carte : écrite au premier démarrage d'un lecteur
installé depuis l'image, ou après une remise à zéro de l'accès.

Le mot de passe n'est montré à l'écran que pendant le réglage (aucune vidéo
stand alone choisie) ; après une remise à zéro, une fois au démarrage même si
une vidéo est réglée. La fiche est supprimée dès qu'une vidéo est choisie."""
from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path

from .config import DATA_DIR

log = logging.getLogger("c3vp.wificard")

ADDRESS = "http://10.42.0.1"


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


if __name__ == "__main__":      # python3 -m c3vp.wificard SSID [once], mot de passe sur l'entrée
    WifiCard().save(sys.argv[1], sys.stdin.readline().strip(), once="once" in sys.argv[2:])
