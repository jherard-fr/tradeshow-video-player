"""Point d'entrée : python3 -m c3vp"""
from __future__ import annotations

import asyncio
import logging
import signal
import sys

import uvicorn

from . import media
from .config import BOOT_SPLASH_S, HTTP_HOST, HTTP_PORT, PLAYER_BACKEND, Store
from .engine import Engine
from .player import make_player
from .remote import RemoteManager
from .web import create_app

log = logging.getLogger("c3vp")


async def usb_watcher(engine: Engine, app):
    while True:
        mounted = await asyncio.to_thread(media.usb_mounted, engine.root)
        if mounted != engine.usb:
            await engine.usb_changed(mounted)
            try:        # clé retirée : ses fichiers quittent la liste, ceux de la carte restent
                await app.state.do_scan()
            except Exception:
                log.exception("relecture des fichiers")
        await asyncio.sleep(2)


async def initial_scan(engine: Engine, app):
    """Lecture de la clé et de la carte au démarrage, en arrière-plan (sinon
    la première page ouverte attendrait l'analyse de toutes les vidéos)."""
    await asyncio.sleep(3)
    try:
        await app.state.do_scan()
    except Exception:
        log.exception("lecture initiale des fichiers")


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    store = Store()
    player = make_player(PLAYER_BACKEND)
    engine = Engine(store, player, splash_s=BOOT_SPLASH_S)
    remotes = RemoteManager(engine.key_down, engine.key_up, engine.key_repeat)
    app = create_app(store, engine, remotes)

    # Le moteur démarre en arrière-plan : même si mpv ne démarre pas,
    # l'interface web répond (diagnostic, réglages, mises à jour).
    tasks = [asyncio.create_task(engine.start()), asyncio.create_task(remotes.run()),
             asyncio.create_task(usb_watcher(engine, app)),
             asyncio.create_task(initial_scan(engine, app)),
             asyncio.create_task(app.state.watch_updates())]

    # Une page ouverte garde un flux temps réel qui ne se termine jamais :
    # sans délai limite, le redémarrage (mise à jour) resterait bloqué.
    config = uvicorn.Config(app, host=HTTP_HOST, port=HTTP_PORT, log_level="warning",
                            access_log=False, loop="asyncio", timeout_graceful_shutdown=3)
    server = uvicorn.Server(config)
    if sys.platform != "win32":
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, lambda: setattr(server, "should_exit", True))
    log.info("Tradeshow Video Player prêt sur le port %s (lecteur : %s)", HTTP_PORT, PLAYER_BACKEND)
    try:
        await server.serve()
    finally:
        for t in tasks:
            t.cancel()
        await engine.stop()
        await player.stop()


if __name__ == "__main__":
    asyncio.run(main())
