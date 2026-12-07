"""Mises à jour depuis le dépôt GitHub (ou une archive posée sur la clé USB),
avec rotation de versions et retour arrière automatique.

Organisation sur le Raspberry Pi :
    /opt/c3vp/releases/<version>/   une version complète du code
    /opt/c3vp/current  -> lien vers la version en service
    /opt/c3vp/previous -> lien vers la version précédente (retour arrière)

Déroulé d'une installation (`python3 -m c3vp.updater run`, lancé en root par
le service c3vp-update.service, à la demande de l'interface) :
    1. téléchargement de l'archive de la release GitHub (ou lecture sur la clé)
    2. extraction dans releases/<version> (extraction sécurisée)
    3. autotest de la nouvelle version (compilation, import, tests unitaires)
    4. script system/post-update.sh de la nouvelle version s'il existe
    5. bascule des liens current/previous, redémarrage du service c3vp
    6. contrôle de santé (l'API répond avec la nouvelle version) pendant 90 s
    7. en cas d'échec à n'importe quelle étape : retour à la version précédente
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import __version__
from .config import DATA_DIR

REPO = os.environ.get("C3VP_REPO", "jherard-fr/tradeshow-video-player")
BASE = Path(os.environ.get("C3VP_BASE", "/opt/c3vp"))
RELEASES = BASE / "releases"
CURRENT = BASE / "current"
PREVIOUS = BASE / "previous"
TOKEN_FILE = DATA_DIR / "github-token"
STATUS_FILE = DATA_DIR / "update-status.json"
REQUEST_FILE = DATA_DIR / "update-request.json"
SERVICE = "c3vp.service"
SERVICE_USER = "c3vp"
HEALTH_URL = os.environ.get("C3VP_HEALTH_URL", "http://127.0.0.1/api/health")
KEEP_RELEASES = 3
UA = "c3vp-updater"
VERSION_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")


# ---------------- utilitaires ----------------

def parse_version(v: str | None) -> tuple[int, int, int] | None:
    m = VERSION_RE.match((v or "").strip())
    return tuple(int(x) for x in m.groups()) if m else None  # type: ignore[return-value]


def read_status() -> dict:
    try:
        return json.loads(STATUS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"state": "idle"}


def write_status(**values) -> dict:
    st = read_status()
    st.update(values, updated_at=time.time())
    STATUS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATUS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    os.chmod(tmp, 0o644)
    os.replace(tmp, STATUS_FILE)
    return st


def log_step(msg: str):
    st = read_status()
    steps = (st.get("log") or [])[-40:]
    steps.append(f"{time.strftime('%H:%M:%S')} {msg}")
    write_status(log=steps)
    print(msg, flush=True)


def get_token() -> str | None:
    env = os.environ.get("C3VP_GITHUB_TOKEN")
    if env:
        return env.strip()
    try:
        t = TOKEN_FILE.read_text(encoding="utf-8").strip()
        return t or None
    except OSError:
        return None


def save_token(token: str) -> None:
    token = token.strip()
    if token and not re.fullmatch(r"[A-Za-z0-9_\-]{20,255}", token):
        raise ValueError("Jeton GitHub invalide")
    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    if not token:
        TOKEN_FILE.unlink(missing_ok=True)
        return
    fd = os.open(TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(token)


def _request(url: str, accept: str = "application/vnd.github+json") -> urllib.request.Request:
    req = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": UA,
                                               "X-GitHub-Api-Version": "2022-11-28"})
    tok = get_token()
    if tok:
        req.add_header("Authorization", f"Bearer {tok}")
    return req


# ---------------- vérification ----------------

def release_notes(releases: list[dict], current: tuple[int, int, int]) -> str:
    """Notes de toutes les versions publiées après celle en service, la plus
    récente en premier : on voit tout ce qu'apporte la mise à jour."""
    newer = []
    for r in releases:
        v = parse_version(r.get("tag_name"))
        if v and v > current and not (r.get("draft") or r.get("prerelease")):
            newer.append((v, (r.get("body") or "").strip()))
    return "\n\n".join(f"Version {'.'.join(map(str, v))}\n{body}".strip()
                       for v, body in sorted(newer, reverse=True))


def _changes(current: tuple[int, int, int], timeout: float) -> str:
    url = f"https://api.github.com/repos/{REPO}/releases?per_page=30"
    try:
        with urllib.request.urlopen(_request(url), timeout=timeout) as r:
            return release_notes(json.load(r), current)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, TypeError, AttributeError):
        return ""   # les notes de la dernière version suffiront

def check_latest(timeout: float = 15) -> dict:
    """Interroge GitHub : dernière release publiée du dépôt."""
    url = f"https://api.github.com/repos/{REPO}/releases/latest"
    try:
        with urllib.request.urlopen(_request(url), timeout=timeout) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise RuntimeError("Jeton GitHub refusé : corrigez-le ou effacez-le")
        if e.code in (403, 429):
            raise RuntimeError("GitHub limite temporairement les demandes : réessayez plus tard")
        if e.code == 404:
            raise RuntimeError("Aucune version publiée, ou dépôt inaccessible")
        raise RuntimeError(f"GitHub a répondu {e.code}")
    except (urllib.error.URLError, TimeoutError, OSError):
        raise RuntimeError("Pas d'accès à Internet (branchez un câble Ethernet sur le lecteur)")
    tag = data.get("tag_name", "")
    latest = parse_version(tag)
    current = parse_version(__version__)
    available = bool(latest and current and latest > current)
    notes = (_changes(current, timeout) if available else "") or data.get("body") or ""
    return {
        "current": __version__, "latest": tag.lstrip("v"), "tag": tag,
        "available": available,
        "notes": notes[:6000], "published_at": data.get("published_at"),
        "tarball": f"https://api.github.com/repos/{REPO}/tarball/{tag}",
        "checked_at": time.time(),
    }


# ---------------- installation ----------------

def _download(url: str, dest: Path):
    with urllib.request.urlopen(_request(url, accept="application/vnd.github+json"), timeout=120) as r, \
            open(dest, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 16)


def _extract(archive: Path, target: Path):
    """Extraction sécurisée ; l'archive GitHub contient un dossier racine
    unique (owner-repo-sha/) que l'on retire."""
    tmp = Path(tempfile.mkdtemp(prefix=".extract-", dir=RELEASES))
    try:
        with tarfile.open(archive, "r:*") as tar:
            if sys.version_info >= (3, 12) or hasattr(tarfile, "data_filter"):
                tar.extractall(tmp, filter="data")
            else:  # pragma: no cover - vieux Python
                for m in tar.getmembers():
                    p = (tmp / m.name).resolve()
                    if tmp.resolve() not in p.parents and p != tmp.resolve():
                        raise RuntimeError("archive dangereuse")
                    if m.issym() or m.islnk():
                        raise RuntimeError("liens interdits dans l'archive")
                tar.extractall(tmp)
        entries = [p for p in tmp.iterdir()]
        root = entries[0] if len(entries) == 1 and entries[0].is_dir() else tmp
        if not (root / "c3vp" / "__init__.py").is_file():
            raise RuntimeError("archive invalide : dossier c3vp absent")
        if target.exists():
            shutil.rmtree(target)
        shutil.move(str(root), str(target))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _version_of(release_dir: Path) -> str:
    txt = (release_dir / "c3vp" / "__init__.py").read_text(encoding="utf-8")
    m = re.search(r'__version__\s*=\s*"([^"]+)"', txt)
    if not m:
        raise RuntimeError("version introuvable dans l'archive")
    # Le numéro nomme un dossier créé en root : rien d'autre que X.Y.Z
    if not re.fullmatch(r"\d{1,5}\.\d{1,5}\.\d{1,5}", m.group(1)):
        raise RuntimeError("numéro de version invalide dans l'archive")
    return m.group(1)


def failure_detail(output: str, size: int = 800) -> str:
    """Ce qui explique un échec : pour des tests unitaires, le premier test en
    échec (bloc FAIL/ERROR) et le bilan, et non la fin de la sortie, souvent
    occupée par des avertissements sans rapport."""
    out = output.strip()
    start = re.search(r"^={20,}\n(?:FAIL|ERROR): ", out, re.M)
    if not start:
        return out[-size:]
    block = out[start.start():]
    skip = block.index("\n") + 1          # au-delà de la ligne de « = » du bloc
    nxt = re.search(r"^(?:={20,}$|-{20,}\nRan )", block[skip:], re.M)
    first = block[:skip + nxt.start()].strip() if nxt else block
    summary = re.search(r"^(?:FAILED \(.*\))$", out, re.M)
    if len(first) > size:
        first = first[:size // 3] + "\n[...]\n" + first[-(size - size // 3):]
    return first + (f"\n{summary.group(0)}" if summary else "")


def _run(cmd: list[str], cwd: Path | None = None, timeout: int = 600, as_user: bool = False):
    if as_user and os.geteuid() == 0 and shutil.which("runuser"):
        cmd = ["runuser", "-u", SERVICE_USER, "--"] + cmd
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        tail = failure_detail(p.stdout + p.stderr)
        raise RuntimeError(f"{' '.join(cmd[:4])} a échoué : {tail}")
    return p.stdout


def selftest(release_dir: Path):
    """Autotest de la nouvelle version, sans toucher à la version en service."""
    env_py = sys.executable or "/usr/bin/python3"
    _run([env_py, "-m", "compileall", "-q", "c3vp"], cwd=release_dir, as_user=False)
    _run([env_py, "-c", "import c3vp.web, c3vp.engine, c3vp.player, c3vp.updater; print('ok')"],
         cwd=release_dir, as_user=True)
    if (release_dir / "tests").is_dir():
        with tempfile.TemporaryDirectory() as td:
            os.chmod(td, 0o777)
            _run(["env", f"C3VP_DATA={td}", "C3VP_PLAYER=fake", env_py, "-m", "unittest",
                  "discover", "-s", "tests"], cwd=release_dir, timeout=300, as_user=True)


def _point(link: Path, target: Path):
    """Bascule atomique d'un lien symbolique."""
    tmp = link.with_name(link.name + ".new")
    tmp.unlink(missing_ok=True)
    os.symlink(target, tmp)
    os.replace(tmp, link)


def _health(expected_version: str, wait_s: int = 90) -> bool:
    deadline = time.time() + wait_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(HEALTH_URL, timeout=3) as r:
                data = json.load(r)
                if data.get("ok") and data.get("version") == expected_version:
                    return True
        except (urllib.error.URLError, OSError, ValueError):
            pass
        time.sleep(3)
    return False


def _restart():
    _run(["systemctl", "restart", SERVICE], timeout=150)


def _prune():
    keep = {os.path.realpath(CURRENT), os.path.realpath(PREVIOUS)}
    dirs = sorted((p for p in RELEASES.iterdir() if p.is_dir() and not p.name.startswith(".")),
                  key=lambda p: p.stat().st_mtime, reverse=True)
    for i, p in enumerate(dirs):
        if i >= KEEP_RELEASES and os.path.realpath(p) not in keep:
            shutil.rmtree(p, ignore_errors=True)


def rollback(reason: str = "retour arrière demandé") -> bool:
    if not PREVIOUS.exists():
        write_status(state="error", error="Aucune version précédente disponible")
        return False
    cur, prev = os.path.realpath(CURRENT), os.path.realpath(PREVIOUS)
    log_step(f"Retour à la version précédente ({Path(prev).name}) : {reason}")
    _point(CURRENT, Path(prev))
    _point(PREVIOUS, Path(cur))
    _restart()
    ok = _health(_version_of(Path(prev)), 60)
    write_status(state="rolled_back" if ok else "error", version=_version_of(Path(prev)),
                 error=reason if ok else reason + " ; la version précédente ne répond pas non plus")
    return ok


def install(source: str) -> bool:
    """source = "github" ou chemin absolu d'une archive .tar.gz."""
    RELEASES.mkdir(parents=True, exist_ok=True)
    write_status(state="running", error=None, log=[], started_at=time.time())
    switched = False
    try:
        with tempfile.TemporaryDirectory(dir=RELEASES, prefix=".dl-") as td:
            archive = Path(td) / "release.tar.gz"
            if source == "github":
                info = check_latest()
                log_step(f"Version disponible : {info['latest']} (en service : {info['current']})")
                if not info["available"]:
                    write_status(state="idle", error=None)
                    log_step("Déjà à jour")
                    return True
                log_step("Téléchargement depuis GitHub")
                _download(info["tarball"], archive)
            else:
                src = Path(source)
                if not src.is_file():
                    raise RuntimeError("archive introuvable")
                log_step(f"Lecture de l'archive {src.name}")
                shutil.copyfile(src, archive)
            staging = RELEASES / ".staging"
            _extract(archive, staging)
        version = _version_of(staging)
        target = RELEASES / version
        if os.path.realpath(CURRENT) == str(target.resolve()):
            shutil.rmtree(staging, ignore_errors=True)
            raise RuntimeError(f"la version {version} est déjà en service")
        if target.exists():
            shutil.rmtree(target)
        os.replace(staging, target)
        _run(["chown", "-R", "root:root", str(target)])
        _run(["chmod", "-R", "a+rX,go-w", str(target)])
        log_step(f"Autotest de la version {version}")
        selftest(target)
        hook = target / "system" / "post-update.sh"
        if hook.is_file():
            log_step("Mise à jour des composants système")
            _run(["bash", str(hook)], cwd=target, timeout=1200)
        log_step("Bascule vers la nouvelle version")
        old = os.path.realpath(CURRENT) if CURRENT.exists() else None
        if old:
            _point(PREVIOUS, Path(old))
        _point(CURRENT, target)
        switched = True
        _restart()
        log_step("Contrôle de santé")
        if not _health(version):
            raise RuntimeError("la nouvelle version ne répond pas après redémarrage")
        _prune()
        write_status(state="done", version=version, error=None)
        log_step(f"Version {version} installée")
        return True
    except Exception as e:  # toute erreur : on garde ou on remet l'ancienne version
        msg = str(e)
        log_step(f"Échec : {msg}")
        shutil.rmtree(RELEASES / ".staging", ignore_errors=True)
        if switched:
            rollback(msg)
        else:
            write_status(state="error", error=msg)
        return False


def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "run"
    if cmd == "check":
        print(json.dumps(check_latest(), ensure_ascii=False, indent=2))
        return 0
    if cmd == "rollback":
        return 0 if rollback() else 1
    if cmd == "run":
        try:
            req = json.loads(REQUEST_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            req = {"action": "install", "source": "github"}
        REQUEST_FILE.unlink(missing_ok=True)
        if req.get("action") == "rollback":
            return 0 if rollback() else 1
        return 0 if install(req.get("source") or "github") else 1
    print("usage : python3 -m c3vp.updater [run|check|rollback]")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
