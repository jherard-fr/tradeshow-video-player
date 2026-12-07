"""Chemins, réglages par défaut et stockage atomique de l'état."""
from __future__ import annotations

import copy
import json
import os
import secrets
import sys
import time
import tempfile
import threading
from pathlib import Path

from .orientation import ORIENTATIONS

IS_LINUX = sys.platform.startswith("linux")

# Répertoires (surchargés par variables d'environnement pour le dev sous Windows)
DATA_DIR = Path(os.environ.get("C3VP_DATA", "/var/lib/c3vp" if IS_LINUX else "./dev-data"))
MEDIA_ROOT = Path(os.environ.get("C3VP_MEDIA", "/media/c3vp-usb" if IS_LINUX else "./dev-media"))
# Fichiers envoyés depuis l'interface : sur la carte SD, à côté de l'état
# (par défaut <dossier de state.json>/media)
SD_MEDIA = os.environ.get("C3VP_SD_MEDIA")
RUN_DIR = Path(os.environ.get("C3VP_RUN", "/run/c3vp" if IS_LINUX else "./dev-data/run"))
STATIC_DIR = Path(__file__).parent / "static"
LOGO_SCREEN = STATIC_DIR / "img" / "idle-screen.png"
BOOT_SPLASH_S = 15          # écran d'accueil au démarrage, avec compte à rebours

# "fake" = aucun lecteur réel (dev / tests), "mpv" = lecteur réel
PLAYER_BACKEND = os.environ.get("C3VP_PLAYER", "mpv" if IS_LINUX else "fake")
HTTP_HOST = os.environ.get("C3VP_HOST", "0.0.0.0")
HTTP_PORT = int(os.environ.get("C3VP_PORT") or os.environ.get("PORT") or ("80" if IS_LINUX else "8080"))

VIDEO_EXT = {".mp4", ".m4v", ".mkv", ".mov", ".avi", ".webm", ".ts", ".m2ts", ".mts",
             ".mpg", ".mpeg", ".wmv", ".flv", ".ogv", ".3gp"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff"}

DEFAULT_SETTINGS = {
    "fade_s": 1.0,              # durée du fondu au noir (dans chaque sens)
    "end_pause_s": 2.0,         # pause sur la dernière image d'une vidéo manuelle
    "mute_all": False,          # couper le son de toutes les vidéos
    "image_mode": "hold",       # "hold" = tant que le bouton est enfoncé, "toggle" = appui/appui
    "image_pauses_video": True, # la vidéo en dessous est mise en pause pendant l'image
    "same_button_restarts": True,
    "volume": 100,
    "orientation": "landscape", # ou "portrait_right" / "portrait_left" (écran tourné)
    "orientation_confirmed": True,  # faux tant que la mire n'est pas validée
    # Avancé (matériel)
    "hwdec": "v4l2m2m",        # sans copie : seul réglage fluide en 1080p sur le Pi 3B+
    "vo": "gpu",
    "gpu_context": "drm",
    "audio_device": "auto",
    "drm_mode": "",             # ex. "1920x1080@60" ; vide = mode courant de la TV
    "fade_method": "overlay",  # "overlay" (voile noir), "brightness" ou "none" (coupure sèche)
}

STATE_VERSION = 2

DEFAULT_STATE = {
    "version": STATE_VERSION,
    "settings": DEFAULT_SETTINGS,
    "standalone": None,   # {"path": "dossier/video.mp4", "mute": False}
    "bindings": [],       # [{"key_code", "key_name", "action", "target", "label", "mute"}]
    "known_files": [],    # fichiers déjà vus lors des relectures précédentes
    "profiles": [],       # configurations enregistrées sous un nom (voir PROFILE_SETTINGS)
}

# Réglages repris par une configuration enregistrée. Les réglages matériels
# tiennent au Pi et à la TV branchée, pas au contenu diffusé.
PROFILE_SETTINGS = ("fade_s", "end_pause_s", "mute_all", "volume", "same_button_restarts",
                    "image_mode", "image_pauses_video", "orientation")
PROFILE_MAX = 30
PROFILE_NAME_MAX = 60

# Actions possibles d'un bouton
ACTIONS = ("video", "image", "pause", "home")


def _migrate(data: dict) -> dict:
    """Reprend un état écrit par une version antérieure."""
    if int(data.get("version") or 1) < 2 and isinstance(data.get("settings"), dict):
        # v1 : l'ancien réglage vidéo perdait deux images sur trois en 1080p
        s = dict(data["settings"])
        if s.get("hwdec") == "v4l2m2m-copy":
            s["hwdec"] = "v4l2m2m"
        if s.get("fade_method") == "brightness":
            s["fade_method"] = "overlay"
        data = {**data, "settings": s}
    return {**data, "version": STATE_VERSION}


def _merge_defaults(data: dict) -> dict:
    out = copy.deepcopy(DEFAULT_STATE)
    data = _migrate(data)
    for k, v in data.items():
        if k == "settings" and isinstance(v, dict):
            out["settings"].update({sk: sv for sk, sv in v.items() if sk in DEFAULT_SETTINGS})
        elif k in out:
            out[k] = v
    return out


class Store:
    """État persistant (réglages, affectations). Écriture atomique : le boîtier
    peut être débranché à tout moment sans corrompre le fichier."""

    def __init__(self, path: Path | None = None):
        self.path = path or (DATA_DIR / "state.json")
        self._lock = threading.RLock()
        self.data = self._load()

    def _load(self) -> dict:
        for candidate in (self.path, self.path.with_suffix(".json.bak")):
            try:
                with open(candidate, encoding="utf-8") as f:
                    return _merge_defaults(json.load(f))
            except FileNotFoundError:
                continue
            except (json.JSONDecodeError, OSError):
                continue
        return copy.deepcopy(DEFAULT_STATE)

    def save(self) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(self.data, ensure_ascii=False, indent=2)
            fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".state-", suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    f.write(payload)
                    f.flush()
                    os.fsync(f.fileno())
                if self.path.exists():
                    try:
                        os.replace(self.path, self.path.with_suffix(".json.bak"))
                    except OSError:
                        pass
                os.replace(tmp, self.path)
                if hasattr(os, "O_DIRECTORY"):
                    dfd = os.open(self.path.parent, os.O_DIRECTORY)
                    try:
                        os.fsync(dfd)
                    finally:
                        os.close(dfd)
            finally:
                if os.path.exists(tmp):
                    os.unlink(tmp)

    # Accès pratiques
    @property
    def settings(self) -> dict:
        return self.data["settings"]

    @property
    def bindings(self) -> list[dict]:
        return self.data["bindings"]

    @property
    def standalone(self) -> dict | None:
        return self.data["standalone"]

    def binding_for(self, key_code: int) -> dict | None:
        for b in self.bindings:
            if b["key_code"] == key_code:
                return b
        return None

    def update_settings(self, values: dict) -> dict:
        with self._lock:
            clean = validate_settings(values)
            self.settings.update(clean)
            self.save()
            return self.settings

    def set_standalone(self, path: str | None, mute: bool = False) -> None:
        with self._lock:
            self.data["standalone"] = {"path": path, "mute": bool(mute)} if path else None
            self.save()

    def add_binding(self, binding: dict) -> dict:
        with self._lock:
            if self.binding_for(binding["key_code"]):
                raise KeyError("Ce bouton est déjà affecté")
            self.bindings.append(binding)
            self.save()
            return binding

    def update_binding(self, key_code: int, values: dict) -> dict:
        with self._lock:
            b = self.binding_for(key_code)
            if not b:
                raise LookupError("Bouton inconnu")
            for k in ("label", "mute", "target"):
                if k in values:
                    b[k] = values[k]
            self.save()
            return b

    def remove_binding(self, key_code: int) -> bool:
        with self._lock:
            before = len(self.bindings)
            self.data["bindings"] = [b for b in self.bindings if b["key_code"] != key_code]
            changed = len(self.bindings) != before
            if changed:
                self.save()
            return changed

    # Configurations enregistrées : copies profondes dans les deux sens, pour
    # qu'une modification du réglage en cours ne touche jamais une configuration
    @property
    def profiles(self) -> list[dict]:
        return self.data["profiles"]

    def profile(self, profile_id: str) -> dict | None:
        return next((p for p in self.profiles if p.get("id") == profile_id), None)

    def snapshot(self) -> dict:
        return {"standalone": copy.deepcopy(self.standalone),
                "bindings": copy.deepcopy(self.bindings),
                "settings": {k: self.settings[k] for k in PROFILE_SETTINGS}}

    def save_profile(self, name: str) -> dict:
        """Enregistre le réglage en cours ; un nom déjà pris est remplacé."""
        name = " ".join(str(name or "").split())
        if not name:
            raise ValueError("Donnez un nom à la configuration")
        if len(name) > PROFILE_NAME_MAX:
            raise ValueError("Nom trop long")
        if any(ord(c) < 32 or ord(c) == 127 for c in name):
            raise ValueError("Nom invalide")
        with self._lock:
            same = next((p for p in self.profiles if p["name"].casefold() == name.casefold()), None)
            if not same and len(self.profiles) >= PROFILE_MAX:
                raise ValueError("Trop de configurations : supprimez-en une")
            entry = {"id": same["id"] if same else secrets.token_hex(4), "name": name,
                     "saved_at": int(time.time()), **self.snapshot()}
            if same:
                self.profiles[self.profiles.index(same)] = entry
            else:
                self.profiles.append(entry)
            self.save()
            return entry

    def load_profile(self, profile_id: str) -> tuple[dict, bool]:
        """Remplace stand alone, boutons, réglages de lecture et orientation, en
        une écriture. Rend aussi vrai si l'orientation a changé : un passage en
        portrait attend alors la validation de la mire, comme depuis les réglages."""
        with self._lock:
            p = self.profile(profile_id)
            if not p:
                raise LookupError("Configuration inconnue")
            settings = validate_settings({k: v for k, v in (p.get("settings") or {}).items()
                                          if k in PROFILE_SETTINGS})
            self.data["standalone"] = copy.deepcopy(p.get("standalone"))
            self.data["bindings"] = copy.deepcopy(p.get("bindings") or [])
            turned = settings.get("orientation", self.settings["orientation"]) != self.settings["orientation"]
            self.settings.update(settings)
            if turned:
                self.settings["orientation_confirmed"] = self.settings["orientation"] == "landscape"
            self.save()
            return p, turned

    def delete_profile(self, profile_id: str) -> bool:
        with self._lock:
            before = len(self.profiles)
            self.data["profiles"] = [p for p in self.profiles if p.get("id") != profile_id]
            changed = len(self.profiles) != before
            if changed:
                self.save()
            return changed

    def remember_files(self, paths: list[str]) -> None:
        with self._lock:
            known = set(self.data["known_files"])
            if not set(paths) <= known:
                self.data["known_files"] = sorted(known | set(paths))
                self.save()


def validate_settings(values: dict) -> dict:
    out: dict = {}
    for k, v in values.items():
        if k not in DEFAULT_SETTINGS:
            continue
        default = DEFAULT_SETTINGS[k]
        if isinstance(default, bool):
            out[k] = bool(v)
        elif isinstance(default, (int, float)) and not isinstance(default, bool):
            try:
                num = float(v)
            except (TypeError, ValueError):
                raise ValueError(f"Valeur invalide pour {k}")
            limits = {"fade_s": (0, 10), "end_pause_s": (0, 600), "volume": (0, 130)}
            lo, hi = limits.get(k, (0, 1e9))
            num = min(max(num, lo), hi)
            out[k] = int(num) if isinstance(default, int) else round(num, 2)
        else:
            s = str(v).strip()
            if k == "orientation" and s not in ORIENTATIONS:
                raise ValueError("Orientation invalide")
            if k == "image_mode" and s not in ("hold", "toggle"):
                raise ValueError("Mode image invalide")
            if k == "fade_method" and s not in ("overlay", "brightness", "none"):
                raise ValueError("Méthode de fondu invalide")
            if any(c in s for c in "\n\r\0"):
                raise ValueError(f"Valeur invalide pour {k}")
            out[k] = s
    return out
