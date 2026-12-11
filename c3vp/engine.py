"""Moteur de lecture : vidéo stand alone en boucle, vidéos lancées à la
télécommande, fondus au noir, pause, retour, images tenues."""
from __future__ import annotations

import asyncio
import json
import logging
import time
from pathlib import Path
from typing import Callable

from . import media, orientation, screens, system, wificard
from .config import DATA_DIR, LOGO_SCREEN, MEDIA_ROOT, RUN_DIR, SD_MEDIA, Store
from .player import BasePlayer
from .rotator import Rotator

log = logging.getLogger("c3vp.engine")

FADE_FPS = 25
# Touches de volume des télécommandes (codes du noyau Linux). Elles agissent
# d'office, sauf si un bouton a été affecté à autre chose.
KEY_MUTE, KEY_VOLUMEDOWN, KEY_VOLUMEUP = 113, 114, 115
VOLUME_KEYS = {KEY_MUTE: 0, KEY_VOLUMEDOWN: -1, KEY_VOLUMEUP: 1}
VOLUME_STEP = 5
# Bouton central, entre les flèches : pause d'office (sauf affectation). Selon
# la télécommande et son mode, il s'annonce comme Entrée, OK, Sélection,
# lecture/pause ou clic de souris (mode « air mouse »).
PAUSE_KEYS = {28, 96, 164, 207, 272, 352, 353}
# Touche effacement : relance la boucle stand alone (sauf affectation).
HOME_KEYS = {14, 111}       # retour arrière, suppression
VOLUME_REPEAT_S = 0.15      # cadence quand la touche reste enfoncée
VOLUME_SAVE_S = 2.0         # écriture différée : épargne la carte SD
ADDRESS_CHECK_S = 3.0       # écran logo : suivi des connexions
ROTATION_CHECK_S = 2.0      # portrait : suivi des vidéos à préparer
PLAYBACK_CHECK_S = 2.0      # surveillance de l'avancement de la vidéo
STUCK_S = 20.0              # vidéo qui n'avance plus : mpv est relancé
REPORT_TV_S = 10.0          # un rapport d'erreur reste ce temps sur la TV
REPORT_KEPT = 20
WIFI_HOLD_S = 30.0          # un téléphone en veille disparaît par moments
CREDENTIALS_S = 15.0        # relecture du nom et du mot de passe du Wi-Fi
BANNER_END_S = 7.0          # durée du dernier message d'appairage
SPLASH_ADDRESS_S = 3        # au démarrage, le réseau n'est pas toujours prêt
OVERLAY_DIR = DATA_DIR / "overlays"
STAMP_DIR = RUN_DIR / "stamped"     # en mémoire vive


class Engine:
    def __init__(self, store: Store, player: BasePlayer, media_root: Path = MEDIA_ROOT,
                 splash_s: int = 0, sd_root: Path | None = None):
        self.splash_s = splash_s
        self.card = wificard.WifiCard(store.path.parent / "wifi-card.json")
        self.countdown: int | None = None     # secondes restantes de l'écran d'accueil
        self.store = store
        self.player = player
        self.root = media_root
        # Fichiers envoyés depuis l'interface, sur la carte SD
        self.sd_root = sd_root or (Path(SD_MEDIA) if SD_MEDIA else store.path.parent / "media")
        try:
            self.sd_root.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            log.error("dossier des fichiers envoyés impossible à créer : %s", e)
        self.mode = "boot"          # boot | idle | confirm | preparing | standalone | manual | end_pause
        self.current: str | None = None   # chemin relatif en cours
        self.current_key: int | None = None
        self.paused = False
        self.level = 0.0            # 0 = noir, 1 = visible
        self.cur_volume = 0         # volume cible de la lecture en cours
        self.muted = False          # coupure temporaire demandée à la télécommande
        self._last_volume_step = 0.0
        self._save_task: asyncio.Task | None = None
        self._idle_address: str | None = None   # adresse écrite sur l'écran logo
        self._idle_key: tuple | None = None      # situation montrée par cet écran
        self._wifi_seen = float("-inf")
        self._credentials: tuple[float, dict | None] = (float("-inf"), None)
        self.pairing: dict | None = None         # appairage Bluetooth en cours
        self._banner_task: asyncio.Task | None = None
        self._address_task: asyncio.Task | None = None
        self._rotation_task: asyncio.Task | None = None
        self._playback_task: asyncio.Task | None = None
        self.rotator = Rotator(store.path.parent / "rotated", on_change=self.notify,
                               on_failure=self.add_report, root=media_root)
        self.health = system.Health()
        self.load: dict | None = None            # charge et température pendant la préparation
        self._report_path = store.path.parent / "report.json"
        self.report: list[dict] = self._read_report()     # à acquitter
        self._report_task: asyncio.Task | None = None
        self._source: str | None = None          # fichier réellement chargé
        self.image_key: int | None = None
        self._image_paused_video = False
        self._task: asyncio.Task | None = None
        self._learn: asyncio.Future | None = None
        self._eof = asyncio.Event()
        self.last_key: dict | None = None
        self.usb = media.usb_mounted(self.root)
        self.listeners: list[Callable[[], None]] = []
        player.on_eof = self._on_eof
        player.on_restart = self._on_player_restart

    # ---------- notifications vers l'interface ----------
    def notify(self):
        for cb in list(self.listeners):
            try:
                cb()
            except Exception:
                log.exception("listener")

    def status(self) -> dict:
        label = None
        if self.current_key is not None:
            b = self.store.binding_for(self.current_key)
            label = b and (b.get("label") or b.get("target"))
        return {
            "mode": self.mode, "current": self.current, "current_label": label,
            "current_key": self.current_key, "paused": self.paused,
            "image_key": self.image_key, "usb": self.usb, "last_key": self.last_key,
            "countdown": self.countdown, "pairing": self.pairing,
            "conversion": self.rotator.state(), "preparing": self.preparing,
            "confirm": self.awaiting_confirmation,
            "health": self.load if self.preparing else None, "report": self.report,
            "volume": int(self.store.settings.get("volume", 100)), "muted": self.muted,
            "learning": self._learn is not None and not self._learn.done(),
        }

    # ---------- démarrage ----------
    async def start(self):
        await self.player.start(self.store.settings)
        await self._run(self._boot())
        asyncio.create_task(self.prepare_overlays())
        self._address_task = asyncio.create_task(self._watch_address())
        self._rotation_task = asyncio.create_task(self._watch_rotation())
        self._playback_task = asyncio.create_task(self._watch_playback())

    async def stop(self):
        watchers = [t for t in (self._address_task, self._rotation_task, self._playback_task,
                                self._report_task) if t]
        for task in watchers:                  # eux d'abord : ils lancent des transitions
            task.cancel()
        if watchers:
            await asyncio.wait(watchers)
        if self._task and not self._task.done():
            self._task.cancel()
            await asyncio.wait([self._task])
        await self.rotator.stop()

    # ---------- vidéo figée ----------
    @property
    def _should_advance(self) -> bool:
        """Une vidéo est censée défiler : ni pause, ni image tenue, ni écran fixe."""
        return (self.mode in ("standalone", "manual") and not self.paused
                and not self.player.paused and self.image_key is None)

    async def _watch_playback(self):
        """mpv peut se figer sans s'arrêter : le chien de garde du lecteur ne
        voit rien. Si la position ne change plus, mpv est relancé."""
        clock = asyncio.get_running_loop().time
        last, since = None, clock()
        while True:
            await asyncio.sleep(PLAYBACK_CHECK_S)
            try:
                if not self._should_advance:
                    last, since = None, clock()
                    continue
                position = await self.player.position()      # None : mpv ne répond pas
                if position is not None and position != last:
                    last, since = position, clock()
                elif clock() - since >= STUCK_S:
                    log.error("la vidéo n'avance plus depuis %.0f s : relance de mpv", clock() - since)
                    last, since = None, clock()
                    await self.player.kill_stuck()
            except Exception:
                log.exception("surveillance de la lecture")

    # ---------- portrait ----------
    @property
    def turn(self) -> int:
        return orientation.turn_of(self.store.settings)

    def _used_videos(self) -> list[tuple[str, Path]]:
        """Vidéos affectées, la boucle stand alone d'abord."""
        rels = [(self.store.standalone or {}).get("path")]
        rels += [b.get("target") for b in self.store.bindings if b["action"] == "video"]
        found = [(rel, self._abs(rel)) for rel in dict.fromkeys(rels) if rel]
        return [(rel, full) for rel, full in found if full]

    def _playable(self, rel: str) -> str:
        """Copie pivotée si elle est prête ; sinon l'original (couché)."""
        full = self._abs(rel)
        if full and self.turn:
            return str(self.rotator.ready(rel, full, self.turn) or full)
        return str(full)

    def sync_rotation(self):
        # Rien n'est converti tant que le sens n'est pas confirmé
        self.rotator.sync(self._used_videos(), 0 if self.awaiting_confirmation else self.turn)

    @property
    def awaiting_confirmation(self) -> bool:
        """Écran en portrait choisi, mire à valider dans l'administration."""
        return bool(self.turn) and not self.store.settings.get("orientation_confirmed", True)

    @property
    def unavailable(self) -> bool:
        return self.awaiting_confirmation or self.preparing

    async def confirm_orientation(self):
        if not self.awaiting_confirmation:
            return
        self.store.update_settings({"orientation_confirmed": True})
        self.sync_rotation()
        await self._run(self._go_standalone())
        self.notify()

    @property
    def preparing(self) -> bool:
        """Des copies pivotées restent à fabriquer : le lecteur est indisponible
        (la TV et l'interface montrent l'avancement)."""
        turn = self.turn
        return bool(turn and self.rotator.turn == turn and self.rotator.pending())

    async def _watch_rotation(self):
        while True:
            try:
                self.sync_rotation()
                await self.refresh_preparation()
            except Exception:
                log.exception("préparation des vidéos pour le portrait")
            await asyncio.sleep(ROTATION_CHECK_S)

    async def refresh_preparation(self):
        """Entre dans l'écran de préparation, en montre l'avancement sur la TV,
        puis reprend la lecture quand toutes les copies sont prêtes."""
        if self.countdown is not None:
            return
        busy = self._task is not None and not self._task.done()
        if self.awaiting_confirmation:
            if self.mode != "confirm" and not busy:
                await self._run(self._go_standalone())
        elif self.preparing:
            self.load = self.health.sample()
            self.notify()
            if self.mode != "preparing":
                if self.image_key is not None:
                    await self._image_off()
                await self._run(self._go_standalone())
            await self._preparation_progress()
        elif self.mode in ("preparing", "confirm") and not busy:
            if not self._report_showing:
                await self.player.hide_banner()
            await self._run(self._go_standalone())

    async def _preparation_progress(self):
        """Avancement sur la TV, mis à jour sans recharger l'écran."""
        state = self.rotator.state()
        if not state or self.mode != "preparing" or self._report_showing:
            return
        try:
            patch = await asyncio.to_thread(media.progress_patch, state, self.player.width,
                                            self.player.height, STAMP_DIR / "progress", self.turn,
                                            self.load)
            await self.player.show_banner(*patch)
        except Exception as e:      # confort : la préparation continue sans le panneau
            log.warning("avancement non affiché : %s", e)

    async def _show_preparing(self):
        try:
            address = await system.lan_address()
            base, items = screens.preparing_layout(address)
            screen = await asyncio.to_thread(screens.render, base, items, STAMP_DIR, self.turn)
        except Exception as e:
            log.warning("écran de préparation non composé : %s", e)
            screen = LOGO_SCREEN
        await self._play(str(screen), loop=True, mute=True, mode="preparing", key=None,
                         fade=self.level > 0, is_abs=True)
        await self._preparation_progress()

    # ---------- rapport d'erreurs ----------
    def _read_report(self) -> list[dict]:
        try:
            data = json.loads(self._report_path.read_text(encoding="utf-8"))
            return [e for e in data if isinstance(e, dict) and e.get("path") and e.get("reason")]
        except (OSError, ValueError, TypeError):
            return []

    def _write_report(self):
        try:
            self._report_path.parent.mkdir(parents=True, exist_ok=True)
            self._report_path.write_text(json.dumps(self.report), encoding="utf-8")
        except OSError as e:
            log.warning("rapport non enregistré : %s", e)

    def add_report(self, path: str, reason: str, detail: str):
        """Erreur ou blocage : gardé jusqu'à l'acquittement dans
        l'administration, montré quelques secondes sur la TV."""
        entry = {"path": path, "reason": reason, "detail": detail, "t": int(time.time())}
        others = [e for e in self.report if (e["path"], e["reason"]) != (path, reason)]
        self.report = [*others, entry][-REPORT_KEPT:]
        self._write_report()
        if self._report_task and not self._report_task.done():
            self._report_task.cancel()
        self._report_task = asyncio.get_running_loop().create_task(self._show_report())
        self.notify()

    @property
    def _report_showing(self) -> bool:
        return self._report_task is not None and not self._report_task.done()

    async def _show_report(self):
        try:
            patch = await asyncio.to_thread(media.report_patch, self.report, self.player.width,
                                            self.player.height, STAMP_DIR / "report", self.turn)
            await self.player.show_banner(*patch)
        except Exception as e:      # confort : le rapport reste dans l'administration
            log.warning("rapport non affiché sur la TV : %s", e)
        await asyncio.sleep(REPORT_TV_S)
        await self.player.hide_banner()
        self._report_task = None
        await self._preparation_progress()      # sans effet hors préparation

    async def acknowledge_report(self):
        self.report = []
        self._write_report()
        if self._report_showing:
            self._report_task.cancel()
            self._report_task = None
            await self.player.hide_banner()
            await self._preparation_progress()
        self.notify()

    async def apply_orientation(self):
        """Changement d'orientation : en portrait, la TV montre une mire à
        confirmer ; en paysage, l'écran au logo puis la lecture."""
        if self.image_key is not None:
            await self._image_off()
        await self.player.hide_banner()
        self.sync_rotation()
        await self._run(self._boot())
        asyncio.create_task(self.prepare_overlays())

    async def _boot(self):
        """Au démarrage : écran au logo (QR code et adresse IP) avec compte à
        rebours, puis la vidéo stand alone. Toute action l'écourte (voir
        _run). Sans vidéo stand alone réglée, l'écran au logo reste."""
        self.sync_rotation()
        if self.splash_s > 0 and self.store.standalone and not self.unavailable:
            try:
                await self._splash()
            finally:
                self.countdown = None
                await self.player.hide_countdown()
                if (self.card.load() or {}).get("once"):
                    self.card.dismiss()     # montrée une fois après remise à zéro
        await self._go_standalone(fade=self.level > 0)

    async def _splash(self):
        self.countdown = self.splash_s
        await self._show_idle()
        loop = asyncio.get_running_loop()
        end = loop.time() + self.splash_s
        for left in range(self.splash_s, 0, -1):
            self.countdown = left
            await self._draw_countdown(left)
            self.notify()
            if self._idle_address is None and left % SPLASH_ADDRESS_S == 0:
                screen = await self._idle_screen()
                if self._idle_address:       # le réseau vient d'arriver
                    await self.player.load(str(screen), loop=True, volume=0)
            await asyncio.sleep(max(0.0, end - (left - 1) - loop.time()))

    async def _draw_countdown(self, left: int):
        try:
            patch = await asyncio.to_thread(media.countdown_patch, left, self.player.width,
                                            self.player.height, STAMP_DIR / "countdown", self.turn)
            await self.player.show_countdown(*patch)
        except Exception as e:      # confort : l'attente continue sans le chiffre
            log.warning("compte à rebours non affiché : %s", e)

    def _on_player_restart(self):
        self.level = 0.0
        self.image_key = None
        asyncio.get_running_loop().create_task(self._run(self._go_standalone(fade=False)))

    # ---------- utilitaires ----------
    def _abs(self, rel: str | None) -> Path | None:
        if not rel:
            return None
        if media.is_sd(rel):
            p = media.resolve(rel, self.root, self.sd_root)
        elif not self.usb:
            return None
        else:
            p = media.resolve(rel, self.root)
        return p if p and p.is_file() else None

    def _target_volume(self, mute: bool) -> int:
        s = self.store.settings
        if self.muted or s.get("mute_all") or mute:
            return 0
        return int(s.get("volume", 100))

    async def _run(self, coro):
        """Une seule transition à la fois : la nouvelle annule la précédente."""
        while self._task and not self._task.done():
            self._task.cancel()
            # wait() et non « await tâche » : si l'appelant est lui-même annulé
            # (arrêt du moteur), son annulation ne doit pas être avalée
            await asyncio.wait([self._task])
        self._task = asyncio.create_task(coro)
        self._task.add_done_callback(self._task_done)
        return self._task

    def _task_done(self, t: asyncio.Task):
        if not t.cancelled() and t.exception():
            log.error("transition en erreur", exc_info=t.exception())

    async def _fade_to(self, target: float):
        """Fondu image et son. self.cur_volume est relu à chaque palier pour
        que les touches de volume agissent aussi pendant un fondu."""
        s = self.store.settings
        dur = float(s.get("fade_s", 1.0)) * abs(target - self.level)
        if s.get("fade_method") == "none" or dur <= 0.02:
            self.level = target
            await self.player.set_brightness(round(-100 * (1 - target)))
            await self.player.set_volume(round(self.cur_volume * target))
            return
        steps = max(1, int(dur * FADE_FPS))
        start = self.level
        t0 = time.monotonic()
        for i in range(1, steps + 1):
            lvl = start + (target - start) * i / steps
            self.level = lvl
            await self.player.set_brightness(round(-100 * (1 - lvl)))
            await self.player.set_volume(round(self.cur_volume * lvl))
            delay = t0 + dur * i / steps - time.monotonic()
            if delay > 0:
                await asyncio.sleep(delay)
        self.level = target

    async def _play(self, rel_or_abs: str, *, loop: bool, mute: bool, mode: str,
                    key: int | None, fade: bool = True, is_abs: bool = False):
        if fade:
            await self._fade_to(0.0)
        else:
            self.level = 0.0
            await self.player.set_brightness(-100)
        path = rel_or_abs if is_abs else self._playable(rel_or_abs)
        self._source = path
        ok = await self.player.load(path, loop=loop, volume=0)
        if not ok:
            log.warning("lecture impossible : %s", path)
            if mode not in ("idle", "confirm", "preparing"):
                await self._show_idle()
            return
        self.mode, self.current, self.current_key, self.paused = mode, (None if is_abs else rel_or_abs), key, False
        self.cur_volume = self._target_volume(mute)
        self.notify()
        await self._fade_to(1.0)

    async def _show_idle(self):
        """Écran d'attente au logo (pas de clé, pas de vidéo stand alone),
        avec l'adresse IP du lecteur dans un coin."""
        await self._play(str(await self._idle_screen()), loop=True, mute=True, mode="idle", key=None,
                         fade=self.level > 0, is_abs=True)

    def wifi_card(self) -> dict | None:
        """Fiche Wi-Fi à montrer sur l'écran d'attente, s'il y en a une."""
        card = self.card.load()
        if card and self.store.standalone and not card.get("once"):
            self.card.dismiss()     # lecteur réglé : le mot de passe disparaît
            return None
        return card

    async def _connection(self) -> tuple:
        """(lecteur à régler, fiche Wi-Fi, téléphone connecté, adresse)."""
        card = self.wifi_card()
        setup = not self.store.standalone or bool(card and card.get("once"))
        address, wifi = None, False
        try:
            address = await system.lan_address()
            if setup:
                now = time.monotonic()
                card = card or await self._hotspot_credentials()
                if await system.wifi_client():
                    self._wifi_seen = now
                wifi = now - self._wifi_seen < WIFI_HOLD_S
        except Exception as e:      # confort : le logo s'affiche quoi qu'il arrive
            log.warning("état des connexions inconnu : %s", e)
        return setup, card, wifi, address

    async def _hotspot_credentials(self) -> dict | None:
        read_at, value = self._credentials
        if time.monotonic() - read_at >= CREDENTIALS_S or value is None:
            value = await system.hotspot_credentials()
            self._credentials = (time.monotonic(), value)
        return value

    def forget_credentials(self):
        """Le Wi-Fi vient d'être modifié depuis l'interface."""
        self._credentials = (float("-inf"), None)

    async def _idle_screen(self) -> Path:
        situation = await self._connection()
        self._idle_key, self._idle_address = situation, situation[3]
        try:
            base, items = screens.layout(*situation)
            return await asyncio.to_thread(screens.render, base, items, STAMP_DIR, self.turn)
        except Exception as e:
            log.warning("écran d'attente non composé : %s", e)
            return LOGO_SCREEN

    async def _watch_address(self):
        """Suit le branchement d'un câble ou d'un téléphone (au démarrage, le
        réseau arrive souvent après l'écran logo)."""
        while True:
            await asyncio.sleep(ADDRESS_CHECK_S)
            try:
                await self.refresh_idle_address()
            except Exception:
                log.exception("suivi des connexions")

    async def refresh_idle_address(self):
        if self.mode != "idle":
            return
        situation = await self._connection()
        # Vérifié après l'attente : ne jamais interrompre une action en cours
        busy = self._task is not None and not self._task.done()
        if situation != self._idle_key and self.mode == "idle" and not busy:
            await self._run(self._show_idle())

    # ---------- appairage Bluetooth, raconté sur la TV ----------
    async def show_pairing(self, step: str, name: str = ""):
        who = name or "your remote"
        lines = {
            "scan": ("Searching for Bluetooth remotes...", "Put your remote in pairing mode."),
            "searching": (f"Looking for {who}...", "Keep the remote in pairing mode, close to the player."),
            "pairing": (f"Pairing with {who}...", "This can take up to a minute."),
            "connecting": (f"Connecting {who}...",),
            "done": (f"Remote connected: {who}",),
            "failed": ("Pairing failed.", "Put the remote in pairing mode and try again."),
        }.get(step)
        if self._banner_task and not self._banner_task.done():
            self._banner_task.cancel()
        final = step in ("done", "failed", None)
        self.pairing = None if step in ("scan", "idle") else {"step": step, "name": name}
        self.notify()
        if not lines:
            await self.player.hide_banner()
            return
        try:
            patch = await asyncio.to_thread(media.banner_patch, lines, self.player.width,
                                            self.player.height, STAMP_DIR / "banner", self.turn)
            await self.player.show_banner(*patch)
        except Exception as e:      # confort : l'appairage continue sans le bandeau
            log.warning("bandeau d'appairage non affiché : %s", e)
        if final:
            async def later():
                await asyncio.sleep(BANNER_END_S)
                await self.player.hide_banner()
            self._banner_task = asyncio.create_task(later())

    async def _show_confirmation(self):
        try:
            address = await system.lan_address()
            base, items = screens.test_layout(address)
            screen = await asyncio.to_thread(screens.render, base, items, STAMP_DIR, self.turn)
        except Exception as e:
            log.warning("mire non composée : %s", e)
            screen = LOGO_SCREEN
        await self.player.hide_banner()
        await self._play(str(screen), loop=True, mute=True, mode="confirm", key=None,
                         fade=self.level > 0, is_abs=True)

    async def _go_standalone(self, fade: bool = True):
        self.sync_rotation()
        if self.awaiting_confirmation:
            await self._show_confirmation()
            return
        if self.preparing:
            await self._show_preparing()
            return
        sa = self.store.standalone
        if sa and self._abs(sa.get("path")):
            await self._play(sa["path"], loop=False, mute=bool(sa.get("mute")), mode="standalone",
                             key=None, fade=fade)
            if self.mode == "standalone":
                await self._standalone_loop()
        else:
            await self._show_idle()

    async def _standalone_loop(self):
        """Boucle infinie de la vidéo stand alone, avec fondu au noir entre
        deux répétitions : le fondu de sortie commence pendant la fin de la
        vidéo, puis retour au début et fondu d'entrée. Toute action de la
        télécommande annule cette tâche (voir _run)."""
        while self.mode == "standalone":
            self._eof.clear()
            while not self._eof.is_set():
                if not self.paused:
                    fade = float(self.store.settings.get("fade_s", 1.0))
                    if self.store.settings.get("fade_method") == "none":
                        fade = 0.0
                    remaining = await self.player.time_remaining()
                    if remaining is not None and fade > 0 and remaining <= fade + 0.1:
                        break
                try:
                    await asyncio.wait_for(self._eof.wait(), 0.2)
                except asyncio.TimeoutError:
                    pass
            await self._fade_to(0.0)
            if not await self.player.rewind():
                await self._go_standalone(fade=False)  # rechargement complet en secours
                return
            await self._fade_to(1.0)

    async def _end_of_manual(self):
        self.mode = "end_pause"
        self.notify()
        await asyncio.sleep(float(self.store.settings.get("end_pause_s", 0)))
        await self._go_standalone()

    def _on_eof(self):
        if self.mode == "manual":
            asyncio.get_running_loop().create_task(self._run(self._end_of_manual()))
        elif self.mode == "standalone":
            self._eof.set()  # traité par _standalone_loop

    # ---------- télécommande ----------
    def learn(self) -> asyncio.Future:
        """Le prochain appui sur un bouton est capturé au lieu d'être exécuté."""
        if self._learn and not self._learn.done():
            self._learn.cancel()
        self._learn = asyncio.get_running_loop().create_future()
        self.notify()
        return self._learn

    def cancel_learn(self):
        if self._learn and not self._learn.done():
            self._learn.cancel()
        self.notify()

    async def key_down(self, code: int, name: str = "", source: str = "remote"):
        self.last_key = {"code": code, "name": name, "t": time.time(), "source": source}
        if self.unavailable:        # lecteur indisponible : mire ou préparation
            self.notify()
            return
        if self._learn and not self._learn.done():
            self._learn.set_result({"code": code, "name": name})
            self.notify()
            return
        b = self.store.binding_for(code)
        self.notify()
        if not b:
            if code in VOLUME_KEYS:
                await self.volume_key(code)
            elif code in PAUSE_KEYS:
                await self.toggle_pause()
            elif code in HOME_KEYS:
                await self.go_home()
            return
        action = b["action"]
        if action == "pause":
            await self.toggle_pause()
        elif action == "home":
            await self.go_home()
        elif action == "video":
            await self.play_binding(b)
        elif action == "image":
            if self.store.settings.get("image_mode") == "toggle" and self.image_key == code:
                await self._image_off()
            else:
                await self._image_on(b)

    async def key_repeat(self, code: int):
        """Touche maintenue : seul le volume progresse en continu."""
        learning = self._learn is not None and not self._learn.done()
        if self.unavailable or learning or code not in (KEY_VOLUMEUP, KEY_VOLUMEDOWN) or self.store.binding_for(code):
            return
        if time.monotonic() - self._last_volume_step >= VOLUME_REPEAT_S:
            await self.volume_key(code)

    # ---------- volume ----------
    async def volume_key(self, code: int):
        self._last_volume_step = time.monotonic()
        step = VOLUME_KEYS[code]
        if step == 0:
            self.muted = not self.muted
        else:
            self.muted = False
            current = int(self.store.settings.get("volume", 100))
            ceiling = max(100, current)   # au-delà de 100 : réglage web uniquement
            self.store.settings["volume"] = min(ceiling, max(0, current + step * VOLUME_STEP))
            self._schedule_save()
        await self.apply_volume()
        self.notify()

    def _schedule_save(self):
        if self._save_task and not self._save_task.done():
            self._save_task.cancel()

        async def later():
            await asyncio.sleep(VOLUME_SAVE_S)
            await asyncio.to_thread(self.store.save)

        self._save_task = asyncio.create_task(later())

    async def apply_volume(self):
        """Applique le volume à la lecture en cours (en respectant le son
        coupé vidéo par vidéo)."""
        if self.mode == "standalone":
            mute = bool((self.store.standalone or {}).get("mute"))
        elif self.mode in ("manual", "end_pause"):
            b = self.store.binding_for(self.current_key) if self.current_key is not None else None
            mute = bool(b and b.get("mute"))
        else:
            return
        self.cur_volume = self._target_volume(mute)
        await self.player.set_volume(round(self.cur_volume * self.level))

    async def key_up(self, code: int):
        if self.image_key == code and self.store.settings.get("image_mode", "hold") == "hold":
            await self._image_off()

    # ---------- actions ----------
    async def toggle_pause(self):
        if self.mode not in ("standalone", "manual"):
            return
        self.paused = not self.paused
        await self.player.set_pause(self.paused)
        self.notify()

    async def go_home(self):
        """Relance la boucle stand alone depuis son début, quel que soit
        l'état : vidéo manuelle, pause ou boucle déjà en cours."""
        if self.mode == "idle" and not self.store.standalone:
            return
        if self.image_key is not None:
            await self._image_off()
        await self._run(self._go_standalone())

    async def play_binding(self, b: dict):
        if not self._abs(b.get("target")):
            log.warning("fichier absent : %s", b.get("target"))
            return
        if (self.mode in ("manual", "end_pause") and self.current_key == b["key_code"]
                and not self.store.settings.get("same_button_restarts", True)):
            return
        await self._run(self._play(b["target"], loop=False, mute=bool(b.get("mute")),
                                   mode="manual", key=b["key_code"]))

    async def _image_on(self, b: dict):
        bgra = await self._overlay_for(b.get("target"))
        if not bgra:
            return
        if self.image_key is None and self.store.settings.get("image_pauses_video", True) \
                and not self.paused and self.mode in ("standalone", "manual"):
            await self.player.set_pause(True)
            self._image_paused_video = True
        bgra = await self._with_address(bgra)
        self.image_key = b["key_code"]
        await self.player.show_overlay(bgra)
        self.notify()

    async def _image_off(self):
        self.image_key = None
        await self.player.hide_overlay()
        if self._image_paused_video:
            self._image_paused_video = False
            await self.player.set_pause(False)
        self.notify()

    async def _overlay_for(self, rel: str | None) -> Path | None:
        if not self._abs(rel):
            return None
        try:
            return await asyncio.to_thread(media.render_overlay, rel, self.player.width,
                                           self.player.height, OVERLAY_DIR, self.root, self.turn,
                                           self.sd_root)
        except Exception as e:
            log.error("image %s illisible : %s", rel, e)
            return None

    async def _with_address(self, bgra: Path) -> Path:
        """Ajoute l'adresse IP du lecteur dans un coin de l'image affichée."""
        try:
            address = await system.lan_address()
            if not address:
                return bgra
            return await asyncio.to_thread(media.stamp_overlay, bgra, self.player.width,
                                           self.player.height, address, STAMP_DIR, self.turn)
        except Exception as e:      # confort : l'image s'affiche quoi qu'il arrive
            log.warning("adresse IP non ajoutée : %s", e)
            return bgra

    async def prepare_overlays(self):
        """Pré-calcule les images affectées pour un affichage instantané."""
        for b in list(self.store.bindings):
            if b["action"] == "image":
                await self._overlay_for(b.get("target"))

    # ---------- clé USB ----------
    async def usb_changed(self, mounted: bool):
        if mounted == self.usb:
            return
        self.usb = mounted
        log.info("clé USB %s", "insérée" if mounted else "retirée")
        if self.image_key is not None:
            await self._image_off()
        if self.countdown is not None:   # montage de la clé pendant l'accueil
            if mounted:
                asyncio.create_task(self.prepare_overlays())
            self.notify()
            return
        await self._run(self._go_standalone(fade=mounted))
        if mounted:
            asyncio.create_task(self.prepare_overlays())
        self.notify()

    async def file_removed(self, rel: str):
        """Fichier supprimé depuis l'interface : s'il passait à l'écran, on
        revient à la boucle (ou à l'écran d'attente s'il en était la vidéo)."""
        sa = (self.store.standalone or {}).get("path")
        shown = self.current == rel or rel == sa
        if self.image_key is not None:
            b = self.store.binding_for(self.image_key)
            shown = shown or bool(b and b.get("target") == rel)
            if shown:
                await self._image_off()
        if shown:
            await self._run(self._go_standalone())
        self.rotator.retry_space()
        self.sync_rotation()
        self.notify()

    async def reload_standalone_if_current(self):
        """Après changement de la vidéo stand alone : l'appliquer si elle tourne."""
        self.wifi_card()
        if self.mode in ("standalone", "idle", "confirm", "preparing"):
            await self._run(self._go_standalone())

    async def profile_loaded(self, turned: bool = False):
        """Après le rappel d'une configuration : ce qui passait peut ne plus
        exister, on repart de la boucle stand alone (ou de l'écran d'attente).
        Changement de sens : même chemin que depuis les réglages (mire en
        portrait ; les copies pivotées déjà faites sont reprises telles quelles)."""
        self.wifi_card()
        self.muted = False
        if turned:
            await self.apply_orientation()
            self.notify()
            return
        if self.image_key is not None:
            await self._image_off()
        await self._run(self._go_standalone())
        asyncio.create_task(self.prepare_overlays())
        self.notify()
