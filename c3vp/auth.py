"""Mot de passe facultatif de l'administration web.

Aucun par défaut. Il se crée dans l'interface ; seule son empreinte (PBKDF2,
sel aléatoire) est enregistrée. La session est un témoin signé, sans liste à
conserver : changer le mot de passe déconnecte tous les appareils.
Mot de passe oublié : supprimer le fichier auth.json (par SSH)."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path

MIN_LENGTH, MAX_LENGTH = 6, 128
ITERATIONS = 200_000        # environ une demi-seconde sur un Pi 3B+
SESSION_S = 30 * 86400
MAX_FAILURES, FAILURE_WINDOW_S = 5, 60


class Auth:
    def __init__(self, path: Path):
        self.path = path
        self._failures: dict[str, list[float]] = {}

    def _read(self) -> dict | None:
        """None : pas de mot de passe. Relu à chaque fois : supprimer le
        fichier suffit à lever la protection."""
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            return {}       # fichier abîmé : on reste fermé

    def is_set(self) -> bool:
        return self._read() is not None

    @staticmethod
    def _digest(password: str, salt: str) -> str:
        return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ITERATIONS).hex()

    def check(self, password: str) -> bool:
        data = self._read()
        if not data or "hash" not in data:
            return False
        return hmac.compare_digest(self._digest(password, data["salt"]), data["hash"])

    def set_password(self, password: str) -> None:
        if not MIN_LENGTH <= len(password) <= MAX_LENGTH:
            raise ValueError("Mot de passe : 6 à 128 caractères")
        salt = secrets.token_hex(16)
        data = {"salt": salt, "hash": self._digest(password, salt), "secret": secrets.token_hex(32)}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.path)

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)

    # ---------- sessions ----------
    @staticmethod
    def _sign(secret: str, expires: str) -> str:
        return hmac.new(bytes.fromhex(secret), expires.encode(), "sha256").hexdigest()

    def make_token(self) -> str:
        expires = str(int(time.time()) + SESSION_S)
        return f"{expires}.{self._sign(self._read()['secret'], expires)}"

    def valid_token(self, token: str | None) -> bool:
        data = self._read()
        expires, _, signature = (token or "").partition(".")
        if not data or "secret" not in data or not expires.isdigit() or int(expires) < time.time():
            return False
        return hmac.compare_digest(signature.encode(), self._sign(data["secret"], expires).encode())

    # ---------- essais répétés ----------
    def blocked(self, client: str) -> bool:
        recent = [t for t in self._failures.get(client, []) if time.monotonic() - t < FAILURE_WINDOW_S]
        self._failures[client] = recent
        return len(recent) >= MAX_FAILURES

    def failed(self, client: str) -> None:
        self._failures.setdefault(client, []).append(time.monotonic())

    def succeeded(self, client: str) -> None:
        self._failures.pop(client, None)
