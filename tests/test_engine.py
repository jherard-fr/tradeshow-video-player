"""Tests du moteur avec le lecteur factice : python -m unittest discover tests"""
import asyncio
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from c3vp.config import Store
from c3vp.engine import Engine
from c3vp.player import FakePlayer


class EngineTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name) / "usb"
        root.mkdir()
        for n in ("boucle.mp4", "film1.mp4", "film2.mp4"):
            (root / n).write_bytes(b"x")
        from PIL import Image
        Image.new("RGB", (64, 36), (200, 30, 30)).save(root / "photo.png")
        self.store = Store(Path(self.tmp.name) / "state.json")
        s = self.store.settings
        s.update(fade_s=0.1, end_pause_s=0.2)
        self.store.set_standalone("boucle.mp4")
        for code, action, target in ((2, "video", "film1.mp4"), (3, "video", "film2.mp4"),
                                     (10, "pause", None), (11, "home", None), (4, "image", "photo.png")):
            self.store.add_binding({"key_code": code, "key_name": f"K{code}", "action": action,
                                    "target": target, "label": "", "mute": False})
        self.player = FakePlayer(fake_duration=0.5)
        self.player.width, self.player.height = 64, 36
        self.engine = Engine(self.store, self.player, root)
        self.engine.usb = True
        import c3vp.engine as eng
        eng.OVERLAY_DIR = Path(self.tmp.name) / "ov"
        await self.engine.start()
        await self.until(lambda: self.engine.mode == "standalone" and self.player.brightness == 0)

    async def asyncTearDown(self):
        await self.player.stop()
        self.tmp.cleanup()

    async def settle(self, t=0.4):
        await asyncio.sleep(t)

    async def until(self, cond, timeout=5.0):
        """Attend qu'une condition soit vraie (robuste sur un Pi chargé)."""
        loop = asyncio.get_running_loop()
        end = loop.time() + timeout
        while loop.time() < end:
            if cond():
                return True
            await asyncio.sleep(0.02)
        self.fail("condition non atteinte")

    async def watch_quickly(self):
        """Relance la surveillance avec des délais très courts."""
        for name, value in (("PLAYBACK_CHECK_S", 0.05), ("STUCK_S", 0.4)):
            patch = mock.patch(f"c3vp.engine.{name}", value)
            patch.start()
            self.addCleanup(patch.stop)
        self.engine._playback_task.cancel()
        self.engine._playback_task = asyncio.create_task(self.engine._watch_playback())

    async def test_a_frozen_video_restarts_the_player(self):
        self.player.fake_duration = 30
        await self.engine.go_home()
        await self.until(lambda: self.engine.mode == "standalone")
        await self.watch_quickly()
        self.player.frozen = True
        await self.until(lambda: ("kill_stuck",) in self.player.log)
        await self.until(lambda: self.engine.mode == "standalone" and not self.player.frozen)

    async def test_a_playing_or_paused_video_is_left_alone(self):
        self.player.fake_duration = 30
        await self.engine.key_down(2)
        await self.until(lambda: self.engine.mode == "manual")
        await self.watch_quickly()
        await self.settle(1.0)                      # elle avance
        await self.engine.key_down(10)              # pause : elle n'avance plus, c'est voulu
        await self.settle(1.0)
        self.assertTrue(self.engine.paused)
        self.assertNotIn(("kill_stuck",), self.player.log)

    async def test_boot_plays_standalone_looping(self):
        self.assertEqual(self.engine.mode, "standalone")
        self.assertTrue(self.player.current.endswith("boucle.mp4"))
        self.assertEqual(self.player.brightness, 0)

    async def test_standalone_loops_with_fade(self):
        # Vidéo de 0,5 s, fondu 0,1 s : retour au début précédé d'un noir complet
        seen_black = []
        orig = self.player.set_brightness
        async def spy(v):
            seen_black.append(v)
            await orig(v)
        self.player.set_brightness = spy
        await self.until(lambda: ("rewind",) in self.player.log)
        self.assertIn(-100, seen_black)
        await self.until(lambda: self.player.brightness == 0)
        self.assertEqual(self.engine.mode, "standalone")

    async def test_manual_then_back_to_standalone(self):
        await self.engine.key_down(2, "K2")
        await self.until(lambda: self.engine.mode == "manual")
        self.assertFalse(self.player.loop)
        await self.until(lambda: self.engine.mode == "end_pause")
        await self.until(lambda: self.engine.mode == "standalone")
        self.assertTrue(self.player.current.endswith("boucle.mp4"))

    async def test_manual_to_manual_fades(self):
        await self.engine.key_down(2)
        await self.until(lambda: self.engine.mode == "manual" and self.player.brightness == 0)
        seen = []
        orig = self.player.set_brightness
        async def spy(v):
            seen.append(v)
            await orig(v)
        self.player.set_brightness = spy
        await self.engine.key_down(3)
        await self.until(lambda: self.player.current.endswith("film2.mp4") and self.player.brightness == 0)
        self.assertIn(-100, seen)

    async def test_home_interrupts(self):
        await self.engine.key_down(3)
        await self.until(lambda: self.engine.mode == "manual")
        await self.engine.key_down(11)
        await self.until(lambda: self.engine.mode == "standalone")

    async def test_pause_toggle(self):
        await self.engine.key_down(10)
        self.assertTrue(self.player.paused)
        await self.engine.key_down(10)
        self.assertFalse(self.player.paused)

    async def test_image_held(self):
        await self.engine.key_down(4)
        self.assertIsNotNone(self.player.overlay)
        self.assertTrue(self.player.paused)
        await self.engine.key_up(4)
        self.assertIsNone(self.player.overlay)
        self.assertFalse(self.player.paused)

    async def test_learn_captures_key(self):
        fut = self.engine.learn()
        await self.engine.key_down(99, "KEY_X")
        self.assertEqual((await fut)["code"], 99)
        self.assertEqual(self.engine.mode, "standalone")

    async def test_duplicate_binding_refused(self):
        with self.assertRaises(KeyError):
            self.store.add_binding({"key_code": 2, "action": "pause"})

    async def test_usb_removed_shows_idle(self):
        await self.engine.usb_changed(False)
        await self.until(lambda: self.engine.mode == "idle")

    async def test_mute_all(self):
        self.store.update_settings({"mute_all": True})
        await self.engine.key_down(2)
        await self.until(lambda: self.engine.mode == "manual" and self.player.brightness == 0)
        self.assertEqual(self.player.volume, 0)

    async def test_center_button_pauses_by_default(self):
        for code in (28, 353, 272):
            await self.engine.key_down(code)
            self.assertTrue(self.player.paused, code)
            await self.engine.key_down(code)
            self.assertFalse(self.player.paused, code)

    async def test_volume_keys(self):
        self.assertEqual(self.player.volume, 100)
        await self.engine.key_down(114, "KEY_VOLUMEDOWN")
        self.assertEqual((self.store.settings["volume"], self.player.volume), (95, 95))
        await self.engine.key_down(115, "KEY_VOLUMEUP")
        await self.engine.key_down(115, "KEY_VOLUMEUP")
        self.assertEqual(self.player.volume, 100)
        await self.engine.key_down(113, "KEY_MUTE")
        self.assertEqual(self.player.volume, 0)
        await self.engine.key_down(113, "KEY_MUTE")
        self.assertEqual(self.player.volume, 100)

    async def test_volume_key_held_repeats(self):
        await self.engine.key_down(114)
        await asyncio.sleep(0.2)
        await self.engine.key_repeat(114)
        await self.engine.key_repeat(114)  # trop rapproché : ignoré
        self.assertEqual(self.store.settings["volume"], 90)

    async def test_volume_key_can_be_reassigned(self):
        self.store.add_binding({"key_code": 115, "key_name": "KEY_VOLUMEUP", "action": "pause",
                                "target": None, "label": "", "mute": False})
        await self.engine.key_down(115)
        self.assertTrue(self.player.paused)
        self.assertEqual(self.store.settings["volume"], 100)

    async def test_volume_kept_through_fade(self):
        await self.engine.key_down(114)
        await self.engine.key_down(2)
        await self.until(lambda: self.engine.mode == "manual" and self.player.brightness == 0)
        self.assertEqual(self.player.volume, 95)


class MigrationTest(unittest.TestCase):
    def test_old_video_settings_are_upgraded_once(self):
        from c3vp.config import _merge_defaults
        old = {"version": 1, "settings": {"hwdec": "v4l2m2m-copy", "fade_method": "brightness"}}
        s = _merge_defaults(old)["settings"]
        self.assertEqual((s["hwdec"], s["fade_method"]), ("v4l2m2m", "overlay"))
        chosen = {"version": 2, "settings": {"hwdec": "v4l2m2m-copy", "fade_method": "none"}}
        s = _merge_defaults(chosen)["settings"]
        self.assertEqual((s["hwdec"], s["fade_method"]), ("v4l2m2m-copy", "none"))

    def test_fade_veil(self):
        from c3vp.player import fade_veil
        self.assertEqual(fade_veil(0)[2], "none")
        self.assertIn("&H00&", fade_veil(1)[3])
        self.assertIn("&H7F&", fade_veil(0.5)[3])
        self.assertIn(chr(92) + "p1}", fade_veil(1)[3])
        shape = fade_veil(1)[3]
        for tag in ("an7", "bord0", "1c&H000000&", "1a&H00&", "p1", "p0"):
            self.assertIn(chr(92) + tag, shape)
        self.assertTrue(all(c >= " " for c in shape))


class RemoteDetectionTest(unittest.IsolatedAsyncioTestCase):
    async def test_new_device_is_scanned_at_once(self):
        from c3vp import remote
        nodes, scans = [frozenset()], []
        manager = remote.RemoteManager(None, None)
        manager.available = True
        loop = asyncio.get_running_loop()
        manager._rescan = lambda: scans.append(loop.time())
        with mock.patch.object(remote, "input_nodes", lambda: nodes[0]),                 mock.patch.object(remote, "SCAN_BURST", 0.2):
            task = asyncio.create_task(manager.run())
            await asyncio.sleep(0.5)
            before, t0 = len(scans), loop.time()
            nodes[0] = frozenset({"event2"})   # la télécommande se réveille
            await asyncio.sleep(0.35)
            task.cancel()
        self.assertGreater(len(scans), before)
        self.assertLess(scans[before] - t0, 0.3)


class KeepOpenTest(unittest.IsolatedAsyncioTestCase):
    async def test_video_loaded_after_end_of_file_is_not_left_paused(self):
        """Comportement de mpv relevé sur le Pi : à la fin d'un fichier,
        keep-open remet la pause, même si on vient de la lever."""
        from c3vp.player import MpvPlayer
        mpv = {"eof": True, "pause": True}

        class Fake(MpvPlayer):
            async def command(self, *args, timeout=5):
                if args[:2] == ("set_property", "pause"):
                    mpv["pause"] = args[2] or mpv["eof"]
                elif args[0] == "loadfile":
                    mpv["eof"] = False
                    self._restart_evt.set()

        self.assertTrue(await Fake().load("/x.mp4", loop=False, volume=0))
        self.assertFalse(mpv["pause"])


class EraseKeyTest(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = EngineTest.asyncSetUp
    asyncTearDown = EngineTest.asyncTearDown
    until = EngineTest.until

    async def test_erase_key_restarts_the_loop(self):
        await self.engine.key_down(2)
        await self.until(lambda: self.engine.mode == "manual")
        await self.engine.key_down(14, "KEY_BACKSPACE")
        await self.until(lambda: self.engine.mode == "standalone")
        loads = len([x for x in self.player.log if x[0] == "load"])
        await self.engine.toggle_pause()
        await self.engine.key_down(111, "KEY_DELETE")
        await self.until(lambda: len([x for x in self.player.log if x[0] == "load"]) > loads)
        await self.until(lambda: not self.engine.paused and self.player.brightness == 0)


class AudioOutputTest(unittest.TestCase):
    def pick(self, cards: str, connected: dict | None = None):
        from c3vp.player import default_audio_device
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "cards").write_text(cards)
            for port, state in (connected or {}).items():
                (root / f"card1-HDMI-A-{port}").mkdir()
                (root / f"card1-HDMI-A-{port}" / "status").write_text(state + "\n")
            return default_audio_device(root / "cards", root)

    @staticmethod
    def cards(*ids):
        return "".join(f" {n} [{i:<15}]: x - {i}\n                      {i}\n" for n, i in enumerate(ids))

    def test_pi3_unchanged(self):
        self.assertEqual(self.pick(self.cards("Headphones", "vc4hdmi"), {1: "connected"}),
                         "alsa/default:CARD=vc4hdmi")

    def test_two_ports_follow_the_tv(self):
        cards = self.cards("vc4hdmi0", "vc4hdmi1", "Headphones")
        self.assertEqual(self.pick(cards, {1: "disconnected", 2: "connected"}),
                         "alsa/default:CARD=vc4hdmi1")
        self.assertEqual(self.pick(cards, {1: "connected", 2: "connected"}),
                         "alsa/default:CARD=vc4hdmi0")

    def test_two_ports_without_information(self):
        self.assertEqual(self.pick(self.cards("vc4hdmi0", "vc4hdmi1")), "alsa/default:CARD=vc4hdmi0")

    def test_no_hdmi_card(self):
        from c3vp.player import default_audio_device
        self.assertIsNone(self.pick(self.cards("Headphones")))
        self.assertIsNone(default_audio_device(Path("/inexistant/cards")))


class BootSplashTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import c3vp.engine as eng
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        (base / "usb").mkdir()
        (base / "usb" / "boucle.mp4").write_bytes(b"x")
        (base / "usb" / "film.mp4").write_bytes(b"x")

        async def address():
            return None

        for p in (mock.patch.object(eng.system, "lan_address", address),
                  mock.patch.object(eng.system, "wifi_client", mock.AsyncMock(return_value=False)),
                  mock.patch.object(eng.system, "hotspot_credentials", mock.AsyncMock(return_value=None)),
                  mock.patch.object(eng, "STAMP_DIR", base / "stamped")):
            p.start()
            self.addCleanup(p.stop)
        self.store = Store(base / "state.json")
        self.store.settings["fade_s"] = 0
        self.store.set_standalone("boucle.mp4")
        self.player = FakePlayer(fake_duration=30)
        self.engine = Engine(self.store, self.player, base / "usb", splash_s=2)
        self.engine.usb = True

    async def asyncTearDown(self):
        self.engine._address_task.cancel()
        self.engine._task.cancel()
        await self.player.stop()
        self.tmp.cleanup()

    async def test_logo_and_countdown_then_standalone(self):
        await self.engine.start()
        await asyncio.sleep(0.3)
        self.assertEqual((self.engine.mode, self.engine.countdown), ("idle", 2))
        await asyncio.sleep(2.2)
        self.assertEqual((self.engine.mode, self.engine.countdown), ("standalone", None))
        shown = [e for e in self.player.log if e[0] == "countdown"]
        self.assertEqual(len(shown), 2)

    async def test_key_mounting_does_not_cut_the_countdown(self):
        self.engine.usb = False
        await self.engine.start()
        await asyncio.sleep(0.2)
        await self.engine.usb_changed(True)
        await asyncio.sleep(0.2)
        self.assertIsNotNone(self.engine.countdown)

    async def test_remote_button_cuts_the_countdown(self):
        self.store.add_binding({"key_code": 2, "key_name": "K2", "action": "video",
                                "target": "film.mp4", "label": "", "mute": False})
        await self.engine.start()
        await asyncio.sleep(0.2)
        await self.engine.key_down(2)
        await asyncio.sleep(0.2)
        self.assertEqual((self.engine.mode, self.engine.countdown), ("manual", None))
        self.assertIn(("countdown_off",), self.player.log)


class AddressStampTest(unittest.TestCase):
    def test_pick_address(self):
        from c3vp.system import pick_address
        lo = "1: lo    inet 127.0.0.1/8 scope host lo\n"
        wifi = "3: wlan0    inet 10.42.0.1/24 brd 10.42.0.255 scope global wlan0\n"
        eth = "2: eth0    inet 192.168.1.20/24 brd 192.168.1.255 scope global eth0\n"
        self.assertEqual(pick_address(lo + wifi + eth), "192.168.1.20")
        self.assertEqual(pick_address(lo + eth + wifi), "192.168.1.20")
        self.assertEqual(pick_address(lo + wifi), "10.42.0.1")
        self.assertIsNone(pick_address(lo))

    def test_stamp_only_touches_bottom_right_corner(self):
        from c3vp.media import stamp_overlay
        w, h = 640, 360
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "image.bgra"
            src.write_bytes(bytes((0, 0, 0, 255)) * (w * h))
            out = stamp_overlay(src, w, h, "192.168.1.20", Path(tmp) / "run")
            data, before = out.read_bytes(), src.read_bytes()
            self.assertEqual(len(data), len(before))
            changed = [i // 4 for i in range(0, len(data), 4) if data[i:i + 4] != before[i:i + 4]]
            self.assertTrue(changed)
            self.assertTrue(all(p % w > w // 2 and p // w > h * 3 // 4 for p in changed))
            self.assertEqual(stamp_overlay(src, w, h, "192.168.1.20", Path(tmp) / "run"), out)


class IdleAddressTest(unittest.IsolatedAsyncioTestCase):
    async def test_logo_screen_shows_address_and_follows_it(self):
        from c3vp import engine as engine_module
        address = [None]

        async def fake_address():
            return address[0]

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(engine_module.system, "lan_address", fake_address), \
                mock.patch.object(engine_module.system, "wifi_client", mock.AsyncMock(return_value=False)), \
                mock.patch.object(engine_module.system, "hotspot_credentials", mock.AsyncMock(return_value=None)), \
                mock.patch.object(engine_module, "STAMP_DIR", Path(tmp) / "stamped"):
            root = Path(tmp) / "usb"
            root.mkdir()
            player = FakePlayer(fake_duration=30)
            store = Store(Path(tmp) / "state.json")
            store.settings["fade_s"] = 0
            engine = Engine(store, player, root)
            await engine.start()
            await asyncio.sleep(0.1)
            self.assertEqual(engine.mode, "idle")
            self.assertEqual(Path(player.current), engine_module.LOGO_SCREEN)

            address[0] = "192.168.1.20"
            await engine.refresh_idle_address()
            await engine._task
            first = player.current
            self.assertNotEqual(Path(first), engine_module.LOGO_SCREEN)
            self.assertTrue(Path(first).is_file())

            loads = len(player.log)
            await engine.refresh_idle_address()       # adresse inchangée
            self.assertEqual(len(player.log), loads)

            address[0] = "192.168.1.21"
            await engine.refresh_idle_address()
            await engine._task
            self.assertNotEqual(player.current, first)
            engine._address_task.cancel()
            await player.stop()


if __name__ == "__main__":
    unittest.main()
