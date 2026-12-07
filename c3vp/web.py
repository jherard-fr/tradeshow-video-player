"""API HTTP et interface d'administration (servie sur le hotspot)."""
from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import json
import logging
import os
import re
import time
import unicodedata
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import (FileResponse, HTMLResponse, JSONResponse, PlainTextResponse,
                               RedirectResponse, Response, StreamingResponse)
from fastapi.staticfiles import StaticFiles

from . import __version__, media, system, updater
from .auth import Auth
from .config import ACTIONS, IMAGE_EXT, IS_LINUX, STATIC_DIR, VIDEO_EXT, Store
from .engine import Engine
from .remote import RemoteManager
from .rotator import RESERVE

log = logging.getLogger("c3vp.web")

PORTAL_IP = os.environ.get("C3VP_PORTAL_IP", "10.42.0.1")
ALLOWED_HOSTS = {PORTAL_IP, "player.lan", "crystal.lan", "localhost", "127.0.0.1"}
COOKIE = "c3vp_session"
HOST_HEADER = re.compile(r"[A-Za-z0-9._\-\[\]:%]*")    # nom ou adresse, port facultatif
BODY_LIMIT = 64 * 1024                                  # aucune demande n'a besoin de plus
OPEN_API = {"/api/health", "/api/auth", "/api/auth/login"}   # sans mot de passe
PREPARING = "Préparation des vidéos pour le portrait en cours : patientez ou revenez en paysage"
# Ce qui reste possible pendant la préparation : orientation, accès, redémarrage
OPEN_WHILE_PREPARING = ("/api/settings", "/api/auth", "/api/system/", "/api/report/", "/api/orientation/")
CONFIRMING = "Confirmez d'abord le sens de l'écran, ou revenez en paysage"
# Envoi de fichiers vers la carte SD, par morceaux (reprise après coupure)
UPLOAD_CHUNK_MAX = 16 * 1024 * 1024
UPLOAD_DIR = ".envois"                  # caché : ignoré par la lecture des fichiers
UPLOAD_EXPIRE_S = 24 * 3600             # envoi abandonné : morceaux effacés
UPLOAD_NAME_MAX = 120
HW_KEYS = {"hwdec", "vo", "gpu_context", "audio_device", "drm_mode", "fade_method"}


def foreign_page(method: str, host: str, headers) -> bool:
    """Vrai si une demande qui agit vient de la page d'un autre site : sans
    mot de passe, n'importe quelle page ouverte sur un appareil du réseau
    pourrait sinon piloter le lecteur. Les navigateurs annoncent l'origine."""
    if method in ("GET", "HEAD", "OPTIONS"):
        return False
    if headers.get("sec-fetch-site") == "cross-site":
        return True
    origin = headers.get("origin")
    return origin is not None and urlsplit(origin).netloc.lower() != host.lower()


def upload_name(name: str) -> str | None:
    """Nom sûr pour un fichier envoyé (sans dossier), ou None s'il n'est ni
    une vidéo ni une image."""
    name = unicodedata.normalize("NFC", str(name or "")).replace("\\", "/").split("/")[-1]
    name = re.sub(r'[\x00-\x1f\x7f<>:"|?*]', "_", name).strip().lstrip(".").strip()
    stem, ext = os.path.splitext(name)
    ext = ext.lower()
    if not stem or ext not in VIDEO_EXT | IMAGE_EXT:
        return None
    while len((stem + ext).encode("utf-8")) > UPLOAD_NAME_MAX:
        stem = stem[:-1]
    return stem.rstrip() + ext


def gigabytes(n: int) -> str:
    return f"{n / 1e9:.1f}".replace(".", ",") + " Go"


def is_portal_probe(host_header: str) -> bool:
    """Vrai si la requête vise un nom étranger au lecteur (test de connexion
    d'un téléphone) et doit être renvoyée vers l'interface. Une adresse IP,
    quelle qu'elle soit, désigne déjà le lecteur (accès par câble Ethernet)."""
    host = (host_header or "").strip().lower()
    if host.startswith("["):                 # IPv6 : [adresse]:port
        host = host[1:].split("]")[0]
    elif host.count(":") == 1:
        host = host.split(":")[0]
    if not host or host in ALLOWED_HOSTS or host.endswith(".local"):
        return False
    try:
        ipaddress.ip_address(host.split("%")[0])
        return False
    except ValueError:
        return True


APPLE_OK = "<HTML><HEAD><TITLE>Success</TITLE></HEAD><BODY>Success</BODY></HTML>"


def connectivity_answer(path: str) -> Response | None:
    """Réponse attendue par les tests « ce Wi-Fi a-t-il Internet ? » des
    téléphones et des PC. Leur dire oui garde l'appareil connecté : avec un
    portail captif, l'iPhone quittait le réseau du lecteur."""
    path = path.lower()
    if path in ("/hotspot-detect.html", "/library/test/success.html"):     # Apple
        return HTMLResponse(APPLE_OK)
    if path in ("/generate_204", "/gen_204"):                              # Android
        return Response(status_code=204)
    if path == "/connecttest.txt":                                         # Windows
        return PlainTextResponse("Microsoft Connect Test")
    if path == "/ncsi.txt":
        return PlainTextResponse("Microsoft NCSI")
    if path == "/success.txt":                                             # Firefox
        return PlainTextResponse("success\n")
    return None


def create_app(store: Store, engine: Engine, remotes: RemoteManager | None = None) -> FastAPI:
    app = FastAPI(title="Tradeshow Video Player", version=__version__, docs_url=None, redoc_url=None)
    prober = media.Prober()
    scan_state: dict = {"videos": [], "images": [], "at": None, "busy": False, "progress": None}
    update_cache: dict = {}
    thumb_lock = asyncio.Semaphore(1)
    auth = Auth(store.path.parent / "auth.json")
    password_lock = asyncio.Lock()

    def signed_in(request: Request) -> bool:
        return not auth.is_set() or auth.valid_token(request.cookies.get(COOKIE))

    # ---------- noms étrangers (le DNS du hotspot renvoie tout vers le lecteur) ----------
    @app.middleware("http")
    async def captive_portal(request: Request, call_next):
        # Le chemin réellement demandé : request.url est reconstruit à partir
        # de l'en-tête Host, qu'un visiteur choisit librement
        path = request.scope["path"]
        host = request.headers.get("host", "")
        if not HOST_HEADER.fullmatch(host):
            return JSONResponse({"error": "Requête refusée"}, status_code=400)
        if IS_LINUX and is_portal_probe(request.headers.get("host", "")):
            # Tests de connexion : réponse « tout va bien ». Toute autre adresse
            # tapée dans un navigateur mène à l'interface.
            return connectivity_answer(path) or \
                RedirectResponse(f"http://{PORTAL_IP}/", status_code=302)
        if path.startswith("/api/") and foreign_page(request.method, host, request.headers):
            resp = JSONResponse({"error": "Requête refusée : elle vient d'une autre page"}, status_code=403)
        elif path.startswith("/api/") and path not in OPEN_API and not signed_in(request):
            resp = JSONResponse({"error": "Mot de passe requis"}, status_code=401)
        elif (engine.unavailable and request.method not in ("GET", "HEAD") and path.startswith("/api/")
                and not path.startswith(OPEN_WHILE_PREPARING)):
            resp = JSONResponse({"error": CONFIRMING if engine.awaiting_confirmation else PREPARING},
                                status_code=409)
        else:
            resp = await call_next(request)
        if path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        else:       # après une mise à jour, jamais une ancienne interface en cache
            resp.headers.setdefault("Cache-Control", "no-cache")
        return resp

    # ---------- helpers ----------
    def binding_index() -> dict[str, list[dict]]:
        idx: dict[str, list[dict]] = {}
        for b in store.bindings:
            if b.get("target"):
                idx.setdefault(b["target"], []).append(b)
        return idx

    scan_lock = asyncio.Lock()

    async def do_scan() -> dict:
        """Lit la clé et prépare analyses et vignettes : fait une fois par
        fichier, puis relu depuis le cache. L'avancement est publié pour que
        l'interface fasse patienter."""
        scan_state["busy"] = True
        engine.notify()
        async with scan_lock:
            scan_state["busy"] = True
            try:
                known_before = set(store.data["known_files"])
                listing = await asyncio.to_thread(media.scan, engine.root, engine.sd_root)
                items = listing["videos"] + listing["images"]
                for done, item in enumerate(items):
                    scan_state["progress"] = {"done": done, "total": len(items)}
                    engine.notify()
                    if done < len(listing["videos"]):
                        item["probe"] = await asyncio.to_thread(prober.probe, item["path"],
                                                                engine.root, engine.sd_root)
                    async with thumb_lock:
                        await asyncio.to_thread(media.thumbnail, item["path"], engine.root,
                                                engine.sd_root)
                for item in items:
                    item["new"] = item["path"] not in known_before
                store.remember_files([i["path"] for i in items])
                scan_state.update(listing, at=time.time())
                asyncio.create_task(engine.prepare_overlays())
                return listing
            finally:
                scan_state["busy"] = False
                scan_state["progress"] = None
                engine.notify()

    def full_state() -> dict:
        present = {i["path"] for i in scan_state["videos"] + scan_state["images"]}
        bindings = []
        for b in store.bindings:
            item = dict(b)
            item["missing"] = bool(b.get("target")) and (
                (not engine.usb and not media.is_sd(b["target"])) or (
                    scan_state["at"] is not None and b["target"] not in present))
            bindings.append(item)
        idx = binding_index()
        sa = store.standalone
        used_by = profile_usage()
        def decorate(items):
            out = []
            for i in items:
                i = dict(i)
                i["keys"] = [{"code": b["key_code"], "name": b.get("key_name")} for b in idx.get(i["path"], [])]
                i["standalone"] = bool(sa and sa.get("path") == i["path"])
                i["profiles"] = used_by.get(i["path"], [])
                out.append(i)
            return out
        return {
            "version": __version__,
            "update": update_notice(),
            "status": engine.status(),
            "settings": store.settings,
            "standalone": sa,
            "bindings": bindings,
            "media": {"videos": decorate(scan_state["videos"]), "images": decorate(scan_state["images"]),
                      "scanned_at": scan_state["at"], "busy": scan_state["busy"],
                      "progress": scan_state["progress"],
                      "label": media.usb_label(engine.root) if engine.usb else None,
                      "card": system.storage(engine.sd_root), "reserve": RESERVE,
                      "key": system.storage(engine.root) if engine.usb else None,
                      "copies": engine.rotator.copies_size()},
            "remotes": remotes.describe() if remotes else [],
            "remote_support": bool(remotes and remotes.available),
            "profiles": profile_list(),
        }

    def files_of(entry: dict) -> set[str]:
        """Fichiers d'un réglage : vidéo stand alone et cibles des boutons."""
        files = {b["target"] for b in entry.get("bindings") or [] if b.get("target")}
        if (entry.get("standalone") or {}).get("path"):
            files.add(entry["standalone"]["path"])
        return files

    def profile_usage() -> dict[str, list[str]]:
        """Fichier -> noms des configurations enregistrées qui l'utilisent."""
        usage: dict[str, list[str]] = {}
        for p in store.profiles:
            for f in files_of(p):
                usage.setdefault(f, []).append(p["name"])
        return usage

    def profile_list() -> list[dict]:
        current = store.snapshot()
        return [{"id": p["id"], "name": p["name"], "saved_at": p.get("saved_at"),
                 "videos": sum(1 for b in p.get("bindings") or [] if b.get("action") == "video"),
                 "images": sum(1 for b in p.get("bindings") or [] if b.get("action") == "image"),
                 "buttons": len(p.get("bindings") or []),
                 "standalone": (p.get("standalone") or {}).get("path"),
                 "orientation": (p.get("settings") or {}).get("orientation"),
                 "current": all(p.get(k) == current[k] for k in current)}
                for p in store.profiles]

    async def body(request: Request) -> dict:
        received = bytearray()
        async for chunk in request.stream():
            received += chunk
            if len(received) > BODY_LIMIT:
                raise HTTPException(413, "Demande trop volumineuse")
        try:
            data = json.loads(received)
        except (json.JSONDecodeError, ValueError):
            raise HTTPException(400, "JSON invalide")
        if not isinstance(data, dict):
            raise HTTPException(400, "Objet JSON attendu")
        return data

    # ---------- mot de passe de l'administration ----------
    def open_session(resp: JSONResponse) -> JSONResponse:
        resp.set_cookie(COOKIE, auth.make_token(), max_age=30 * 86400, httponly=True, samesite="strict")
        return resp

    async def verify(request: Request, password: str):
        client = request.client.host if request.client else "?"
        if auth.blocked(client):
            raise HTTPException(429, "Trop d'essais : patientez une minute")
        auth.failed(client)       # compté avant le calcul : les essais simultanés aussi
        async with password_lock:                     # un seul calcul à la fois
            ok = await asyncio.to_thread(auth.check, password)
        if not ok:
            raise HTTPException(403, "Mot de passe incorrect")
        auth.succeeded(client)

    @app.get("/api/auth")
    async def auth_state(request: Request):
        return {"required": auth.is_set(), "authenticated": signed_in(request)}

    @app.post("/api/auth/login")
    async def auth_login(request: Request):
        d = await body(request)
        if not auth.is_set():
            return {"ok": True}
        await verify(request, str(d.get("password") or ""))
        return open_session(JSONResponse({"ok": True}))

    @app.post("/api/auth/logout")
    async def auth_logout():
        resp = JSONResponse({"ok": True})
        resp.delete_cookie(COOKIE)
        return resp

    @app.put("/api/auth/password")
    async def auth_password(request: Request):
        """Crée, change ou supprime (password vide) le mot de passe."""
        d = await body(request)
        password = str(d.get("password") or "")
        if auth.is_set():
            await verify(request, str(d.get("current") or ""))
        if not password:
            auth.clear()
            resp = JSONResponse({"ok": True, "required": False})
            resp.delete_cookie(COOKIE)
            return resp
        try:
            await asyncio.to_thread(auth.set_password, password)
        except (ValueError, OSError) as e:
            raise HTTPException(400, str(e))
        return open_session(JSONResponse({"ok": True, "required": True}))

    # ---------- mise à jour disponible ----------
    def update_notice() -> dict:
        c = update_cache.get("check") or {}
        return {"available": bool(c.get("available")), "latest": c.get("latest")}

    async def check_updates() -> dict:
        info = await asyncio.to_thread(updater.check_latest)
        changed = update_cache.get("check", {}).get("latest") != info["latest"]
        update_cache["check"] = info
        if changed:
            engine.notify()     # les pages ouvertes affichent l'annonce
        return info

    async def watch_updates(first: float = 20, ok: float = 6 * 3600, retry: float = 300):
        """Recherche en tâche de fond. Sans Internet (cas courant : seul le
        Wi-Fi du lecteur est actif), nouvel essai quelques minutes plus tard."""
        await asyncio.sleep(first)
        while True:
            delay = ok
            try:
                await check_updates()
            except RuntimeError as e:
                log.debug("recherche de mise à jour : %s", e)
                delay = retry
            except Exception:
                log.exception("recherche de mise à jour")
                delay = retry
            await asyncio.sleep(delay)

    app.state.watch_updates = watch_updates
    app.state.progress = lambda: dict(scan_state["progress"]) if scan_state["progress"] else None

    # ---------- lecture de l'état ----------
    @app.get("/api/state")
    async def get_state():
        if scan_state["at"] is None and not scan_state["busy"]:
            scan_state["busy"] = True  # la page reçoit "lecture en cours" tout de suite
            asyncio.create_task(do_scan())
        return full_state()

    @app.get("/api/events")
    async def events(request: Request):
        queue: asyncio.Queue = asyncio.Queue(maxsize=5)

        def push():
            try:
                queue.put_nowait(1)
            except asyncio.QueueFull:
                pass

        engine.listeners.append(push)

        async def gen():
            try:
                yield "retry: 2000\n\n"
                push()
                while True:
                    # mot de passe créé ou changé ailleurs : le flux s'arrête
                    if await request.is_disconnected() or not signed_in(request):
                        break
                    try:
                        await asyncio.wait_for(queue.get(), 15)
                        payload = {"status": engine.status(), "busy": scan_state["busy"],
                                   "progress": scan_state["progress"],
                                   "update": update_notice(),
                                   "remotes": remotes.describe() if remotes else []}
                        yield f"data: {json.dumps(payload)}\n\n"
                    except asyncio.TimeoutError:
                        yield ": ping\n\n"
            finally:
                if push in engine.listeners:
                    engine.listeners.remove(push)

        return StreamingResponse(gen(), media_type="text/event-stream",
                                 headers={"X-Accel-Buffering": "no"})

    @app.post("/api/scan")
    async def scan():
        await do_scan()
        return full_state()

    @app.get("/api/thumb")
    async def thumb(path: str):
        # Une vignette à la fois : le Pi 3B+ doit garder du processeur pour la vidéo
        async with thumb_lock:
            p = await asyncio.to_thread(media.thumbnail, path, engine.root, engine.sd_root)
        if not p:
            raise HTTPException(404, "Pas de vignette")
        return FileResponse(p, media_type="image/jpeg", headers={"Cache-Control": "max-age=86400"})

    @app.get("/api/probe")
    async def probe(path: str):
        return await asyncio.to_thread(prober.probe, path, engine.root, engine.sd_root)

    # ---------- envoi de fichiers vers la carte SD ----------
    uploads: dict[str, dict] = {}       # id -> {"name", "size", "lock"}
    upload_dir = engine.sd_root / UPLOAD_DIR

    def upload_cleanup():
        """Morceaux d'envois abandonnés depuis longtemps : effacés. Ceux d'un
        envoi récent restent, pour reprendre après une coupure."""
        try:
            for part in upload_dir.glob("*.part"):
                if time.time() - part.stat().st_mtime > UPLOAD_EXPIRE_S:
                    part.unlink(missing_ok=True)
        except OSError:
            pass

    upload_cleanup()

    def card_free() -> int:
        s = system.storage(engine.sd_root)
        return s["free"] if s else 0

    @app.post("/api/upload")
    async def upload_start(request: Request):
        """Annonce d'un envoi : nom, taille, remplacement accepté ou non.
        Répond où reprendre si une partie est déjà arrivée."""
        d = await body(request)
        name = upload_name(d.get("name"))
        if not name:
            raise HTTPException(400, "Seules les vidéos et les images sont acceptées")
        try:
            size = int(d.get("size") or 0)
        except (TypeError, ValueError):
            size = 0
        if size <= 0:
            raise HTTPException(400, "Fichier vide")
        final = engine.sd_root / name
        if final.exists() and not d.get("replace"):
            return JSONResponse({"error": "Un fichier porte déjà ce nom sur la carte SD",
                                 "exists": True, "name": media.SD_PREFIX + name}, status_code=409)
        uid = hashlib.sha1(f"{name}|{size}".encode("utf-8")).hexdigest()[:16]
        part = upload_dir / f"{uid}.part"
        try:
            upload_dir.mkdir(parents=True, exist_ok=True)
            offset = part.stat().st_size if part.is_file() else 0
        except OSError:
            offset = 0
        if offset > size:
            part.unlink(missing_ok=True)
            offset = 0
        free = card_free()
        if size - offset + RESERVE > free:
            raise HTTPException(507, f"Place insuffisante sur la carte SD : "
                                     f"{gigabytes(size - offset + RESERVE)} nécessaires, "
                                     f"{gigabytes(free)} libres")
        entry = uploads.get(uid) or {"lock": asyncio.Lock()}
        entry.update(name=name, size=size, replace=bool(d.get("replace")))
        uploads[uid] = entry
        return {"id": uid, "name": media.SD_PREFIX + name, "offset": offset, "size": size}

    @app.put("/api/upload/{uid}")
    async def upload_chunk(uid: str, request: Request, offset: int = 0):
        """Un morceau du fichier, à la suite de ce qui est déjà arrivé."""
        entry = uploads.get(uid)
        if not entry:
            raise HTTPException(404, "Envoi inconnu : recommencez")
        async with entry["lock"]:
            part = upload_dir / f"{uid}.part"
            have = part.stat().st_size if part.is_file() else 0
            if offset != have:
                return JSONResponse({"error": "Reprise de l'envoi", "offset": have}, status_code=409)
            data = bytearray()
            async for chunk in request.stream():
                data += chunk
                if len(data) > UPLOAD_CHUNK_MAX or have + len(data) > entry["size"]:
                    raise HTTPException(413, "Morceau trop volumineux")
            if len(data) + RESERVE // 2 > card_free():
                raise HTTPException(507, "Place insuffisante sur la carte SD")

            def write() -> int:
                with open(part, "ab") as f:
                    f.write(data)
                    f.flush()
                    os.fsync(f.fileno())
                return part.stat().st_size

            have = await asyncio.to_thread(write)
            if have < entry["size"]:
                return {"offset": have, "done": False}
            final = engine.sd_root / entry["name"]
            if final.exists() and not entry["replace"]:
                raise HTTPException(409, "Un fichier porte déjà ce nom sur la carte SD")
            await asyncio.to_thread(os.replace, part, final)
            uploads.pop(uid, None)
            log.info("fichier reçu sur la carte : %s (%d octets)", entry["name"], have)
        asyncio.create_task(do_scan())
        return {"offset": have, "done": True, "name": media.SD_PREFIX + entry["name"]}

    @app.delete("/api/upload/{uid}")
    async def upload_cancel(uid: str):
        uploads.pop(uid, None)
        if re.fullmatch(r"[0-9a-f]{16}", uid):
            (upload_dir / f"{uid}.part").unlink(missing_ok=True)
        return {"ok": True}

    # ---------- suppression d'un fichier (carte SD ou clé) ----------
    @app.post("/api/files/delete")
    async def delete_file(request: Request):
        """Rien n'est effacé sans demande : un fichier de la configuration
        actuelle exige en plus une confirmation explicite (force)."""
        d = await body(request)
        path = str(d.get("path") or "")
        if path not in {i["path"] for i in scan_state["videos"] + scan_state["images"]}:
            raise HTTPException(404, "Fichier introuvable")
        full = media.resolve(path, engine.root, engine.sd_root)
        if not full or not full.is_file():
            raise HTTPException(404, "Fichier introuvable")
        if path in files_of(store.data) and not d.get("force"):
            return JSONResponse({"error": "Fichier utilisé par la configuration actuelle", "in_use": True},
                                status_code=409)
        copies = await asyncio.to_thread(engine.rotator.copies_of, path, full)
        try:
            if media.is_sd(path):
                for p in [full] + copies:
                    await asyncio.to_thread(p.unlink, True)
            else:
                if not engine.usb or not engine.rotator.key:
                    raise HTTPException(409, "Aucune clé USB détectée")
                on_card = [p for p in copies if engine.rotator.out_dir in p.parents]
                await engine.rotator.key.remove([full] + [p for p in copies if p not in on_card])
                for p in on_card:
                    await asyncio.to_thread(p.unlink, True)
        except OSError as e:
            log.error("suppression impossible de %s : %s", path, e)
            raise HTTPException(500, "Suppression impossible")
        log.info("fichier supprimé : %s (%d copie(s) pivotée(s))", path, len(copies))
        await engine.file_removed(path)
        await do_scan()
        return full_state()

    # ---------- affectations ----------
    @app.post("/api/learn")
    async def learn():
        fut = engine.learn()
        try:
            key = await asyncio.wait_for(fut, 20)
        except (asyncio.TimeoutError, asyncio.CancelledError):
            engine.cancel_learn()
            raise HTTPException(408, "Aucun bouton reçu")
        b = store.binding_for(key["code"])
        return {"code": key["code"], "name": key["name"], "assigned": b}

    @app.delete("/api/learn")
    async def cancel_learn():
        engine.cancel_learn()
        return {"ok": True}

    @app.post("/api/bindings")
    async def add_binding(request: Request):
        d = await body(request)
        try:
            code = int(d.get("key_code"))
        except (TypeError, ValueError):
            raise HTTPException(400, "Bouton invalide")
        action = d.get("action")
        if action not in ACTIONS:
            raise HTTPException(400, "Action invalide")
        target = d.get("target") or None
        if action in ("video", "image"):
            pool = scan_state["videos" if action == "video" else "images"]
            if not target or target not in {i["path"] for i in pool}:
                raise HTTPException(400, "Fichier introuvable sur la clé")
        else:
            target = None
        existing = store.binding_for(code)
        if existing:
            what = existing.get("label") or existing.get("target") or existing["action"]
            raise HTTPException(409, f"Ce bouton est déjà affecté ({what})")
        b = {"key_code": code, "key_name": str(d.get("key_name") or "")[:40], "action": action,
             "target": target, "label": str(d.get("label") or "")[:80], "mute": bool(d.get("mute"))}
        store.add_binding(b)
        if action == "image":
            asyncio.create_task(engine.prepare_overlays())
        engine.notify()
        return full_state()

    @app.patch("/api/bindings/{key_code}")
    async def patch_binding(key_code: int, request: Request):
        d = await body(request)
        vals = {k: d[k] for k in ("label", "mute") if k in d}
        if "label" in vals:
            vals["label"] = str(vals["label"])[:80]
        try:
            store.update_binding(key_code, vals)
        except LookupError as e:
            raise HTTPException(404, str(e))
        return full_state()

    @app.delete("/api/bindings/{key_code}")
    async def del_binding(key_code: int):
        if not store.remove_binding(key_code):
            raise HTTPException(404, "Bouton inconnu")
        engine.notify()
        return full_state()

    @app.put("/api/standalone")
    async def set_standalone(request: Request):
        d = await body(request)
        path = d.get("path") or None
        if path and path not in {v["path"] for v in scan_state["videos"]}:
            raise HTTPException(400, "Vidéo introuvable sur la clé")
        store.set_standalone(path, bool(d.get("mute")))
        await engine.reload_standalone_if_current()
        return full_state()

    @app.put("/api/settings")
    async def put_settings(request: Request):
        d = await body(request)
        if engine.unavailable and set(d) - {"orientation"}:
            raise HTTPException(409, CONFIRMING if engine.awaiting_confirmation else PREPARING)
        d.pop("orientation_confirmed", None)          # seule la confirmation le change
        before = {k: store.settings.get(k) for k in HW_KEYS}
        before_orientation = store.settings.get("orientation")
        try:
            store.update_settings(d)
        except ValueError as e:
            raise HTTPException(400, str(e))
        if before_orientation != store.settings.get("orientation"):
            # Tout passage en portrait attend la validation de la mire
            store.update_settings({"orientation_confirmed": store.settings.get("orientation") == "landscape"})
        after = {k: store.settings.get(k) for k in HW_KEYS}
        if before != after and hasattr(engine.player, "restart_with"):
            await engine.player.restart_with(store.settings)
        elif before_orientation != store.settings.get("orientation"):
            await engine.apply_orientation()
        elif "mute_all" in d or "volume" in d:
            if "volume" in d:
                engine.muted = False
            await engine.apply_volume()
        engine.notify()
        return full_state()

    # ---------- configurations enregistrées ----------
    @app.post("/api/profiles")
    async def save_profile(request: Request):
        d = await body(request)
        try:
            store.save_profile(d.get("name"))
        except ValueError as e:
            raise HTTPException(400, str(e))
        return full_state()

    @app.post("/api/profiles/{profile_id}/load")
    async def load_profile(profile_id: str):
        try:
            p, turned = store.load_profile(profile_id)
        except LookupError as e:
            raise HTTPException(404, str(e))
        await engine.profile_loaded(turned)
        state = full_state()
        # Fichiers de la configuration absents de la clé lue : signalés, pas bloquants
        files = {b["target"] for b in store.bindings if b.get("target")}
        if (p.get("standalone") or {}).get("path"):
            files.add(p["standalone"]["path"])
        if not engine.usb and scan_state["at"] is None:
            state["profile_missing"] = sum(not media.is_sd(f) for f in files)
        elif scan_state["at"] is not None:
            present = {i["path"] for i in scan_state["videos"] + scan_state["images"]}
            state["profile_missing"] = len(files - present)
        return state

    @app.delete("/api/profiles/{profile_id}")
    async def delete_profile(profile_id: str):
        if not store.delete_profile(profile_id):
            raise HTTPException(404, "Configuration inconnue")
        return full_state()

    @app.post("/api/orientation/confirm")
    async def confirm_orientation():
        await engine.confirm_orientation()
        return full_state()

    @app.post("/api/report/ack")
    async def acknowledge_report():
        await engine.acknowledge_report()
        return full_state()

    # ---------- télécommande virtuelle ----------
    @app.post("/api/press")
    async def press(request: Request):
        d = await body(request)
        try:
            code = int(d.get("key_code"))
        except (TypeError, ValueError):
            raise HTTPException(400, "Bouton invalide")
        if d.get("type") == "up":
            await engine.key_up(code)
        else:
            b = store.binding_for(code)
            await engine.key_down(code, (b or {}).get("key_name", ""), source="web")
        return {"ok": True, "status": engine.status()}

    @app.post("/api/control/{action}")
    async def control(action: str):
        if action == "pause":
            await engine.toggle_pause()
        elif action == "home":
            await engine.go_home()
        else:
            raise HTTPException(404, "Action inconnue")
        return {"ok": True, "status": engine.status()}

    # ---------- Bluetooth ----------
    @app.get("/api/bt")
    async def bt_list():
        return {"devices": await system.bt_devices()}

    @app.post("/api/bt/scan")
    async def bt_scan():
        await engine.show_pairing("scan")
        try:
            return {"devices": await system.bt_scan()}
        finally:
            await engine.show_pairing("idle")

    pairing_task: list = [None]

    async def run_pairing(mac: str):
        steps: asyncio.Queue = asyncio.Queue()
        job = asyncio.create_task(system.bt_pair(mac, lambda step, name: steps.put_nowait((step, name))))
        try:
            while not (job.done() and steps.empty()):
                try:
                    await engine.show_pairing(*await asyncio.wait_for(steps.get(), 0.3))
                except asyncio.TimeoutError:
                    pass
            result = job.result()
            if not result.get("ok"):
                log.warning("appairage échoué (%s) : %s", result.get("reason"), result.get("log", "")[-600:])
        except Exception:
            log.exception("appairage")
            await engine.show_pairing("failed")

    @app.post("/api/bt/pair")
    async def bt_pair(request: Request):
        """Lance l'appairage et répond aussitôt : il peut durer plus d'une
        minute, au-delà de la patience d'un navigateur de téléphone."""
        d = await body(request)
        if pairing_task[0] and not pairing_task[0].done():
            raise HTTPException(409, "Un appairage est déjà en cours")
        try:
            mac = system._check_mac(d.get("mac", ""))
        except ValueError as e:
            raise HTTPException(400, str(e))
        await engine.show_pairing("searching")
        pairing_task[0] = asyncio.create_task(run_pairing(mac))
        return {"ok": True, "started": True}

    @app.post("/api/bt/remove")
    async def bt_remove(request: Request):
        d = await body(request)
        try:
            return await system.bt_remove(d.get("mac", ""))
        except ValueError as e:
            raise HTTPException(400, str(e))

    # ---------- réseau, système ----------
    @app.get("/api/network")
    async def net_get():
        return await system.hotspot_info()

    @app.put("/api/network")
    async def net_put(request: Request):
        d = await body(request)
        try:
            await system.hotspot_update(d.get("ssid"), d.get("password"), d.get("band"))
        except ValueError as e:
            raise HTTPException(400, str(e))
        except RuntimeError as e:
            raise HTTPException(500, str(e))
        engine.card.dismiss()           # la fiche gardée ne serait plus exacte
        engine.forget_credentials()     # l'écran de réglage suit tout seul
        asyncio.create_task(system.hotspot_reapply())
        return {"ok": True, "message": "Le hotspot redémarre : reconnectez-vous au nouveau réseau."}

    @app.get("/api/diagnostics")
    async def diagnostics():
        return {"player": await engine.player.stats(), "audio_devices": await system.audio_devices(),
                "remotes": remotes.describe() if remotes else []}

    # ---------- état de la machine ----------
    machine = system.Health()
    machine.sample()                 # la charge se mesure d'une lecture à l'autre
    measured: dict = {"at": 0.0, "value": None}

    @app.get("/api/monitor")
    async def monitor():
        # Une mesure toutes les deux secondes au plus, quel que soit le nombre de pages
        if measured["value"] is None or time.monotonic() - measured["at"] >= 2:
            value = machine.sample()
            value["card"] = system.storage(store.path.parent)
            value["key"] = system.storage(engine.root) if engine.usb else None
            measured.update(at=time.monotonic(), value=value)
        return measured["value"]

    # ---------- mises à jour ----------
    @app.get("/api/health")
    async def health():
        return {"ok": True, "version": __version__, "mode": engine.mode}

    def usb_archives() -> list[dict]:
        if not engine.usb:
            return []
        out = []
        for p in sorted(engine.root.glob("*.tar.gz")):
            if p.name.startswith("."):
                continue
            out.append({"path": p.name, "size": p.stat().st_size})
        return out

    async def updater_active() -> bool:
        """État réel du service de mise à jour (le fichier d'état peut rester
        sur "running" si le courant a été coupé pendant une mise à jour)."""
        if not IS_LINUX:
            return updater.read_status().get("state") == "running"
        code, out = await system.run("systemctl", "is-active", "c3vp-update.service", timeout=5)
        # Seul un arrêt avéré compte : pendant qu'une mise à jour recharge
        # systemd, la question reste quelques secondes sans réponse
        return out.strip() not in ("inactive", "failed")

    async def fresh_update_status() -> dict:
        st = updater.read_status()
        if st.get("state") == "running" and not await updater_active():
            st = updater.write_status(state="error", error="Mise à jour interrompue (coupure ou arrêt). Vérifiez la version en service "
                                      "ci-dessus ; vous pouvez relancer ou revenir à la version précédente.")
        return st

    @app.get("/api/update")
    async def update_status():
        st = await fresh_update_status()
        return {"current": __version__, "status": st, "last_check": update_cache.get("check"),
                "has_token": updater.get_token() is not None, "repo": updater.REPO,
                "usb_archives": usb_archives()}

    @app.post("/api/update/check")
    async def update_check():
        try:
            return await check_updates()
        except RuntimeError as e:
            raise HTTPException(502, str(e))

    @app.put("/api/update/token")
    async def update_token(request: Request):
        d = await body(request)
        try:
            updater.save_token(str(d.get("token") or ""))
        except (ValueError, OSError) as e:
            raise HTTPException(400, str(e))
        return {"ok": True, "has_token": updater.get_token() is not None}

    async def launch_updater(req: dict):
        if await updater_active():
            raise HTTPException(409, "Une mise à jour est déjà en cours")
        await fresh_update_status()
        updater.REQUEST_FILE.parent.mkdir(parents=True, exist_ok=True)
        updater.REQUEST_FILE.write_text(json.dumps(req), encoding="utf-8")
        code, out = await system.run("systemctl", "start", "--no-block", "c3vp-update.service", timeout=15)
        if code != 0:
            raise HTTPException(500, "Lancement impossible : " + out.strip()[-200:])
        return {"ok": True}

    @app.post("/api/update/apply")
    async def update_apply(request: Request):
        d = await body(request)
        source = d.get("source") or "github"
        if source != "github":
            names = {a["path"] for a in usb_archives()}
            if source not in names:
                raise HTTPException(400, "Archive introuvable sur la clé")
            source = str(engine.root / source)
        return await launch_updater({"action": "install", "source": source})

    @app.post("/api/update/rollback")
    async def update_rollback():
        return await launch_updater({"action": "rollback"})

    @app.post("/api/system/{action}")
    async def power(action: str):
        if action not in ("reboot", "poweroff"):
            raise HTTPException(404, "Action inconnue")
        asyncio.create_task(system.power(action))
        return {"ok": True}

    @app.exception_handler(HTTPException)
    async def http_error(_request: Request, exc: HTTPException):
        return JSONResponse({"error": exc.detail}, status_code=exc.status_code)

    # ---------- interface ----------
    @app.get("/")
    async def index():
        return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})

    app.mount("/", StaticFiles(directory=STATIC_DIR), name="static")
    app.state.do_scan = do_scan
    return app
