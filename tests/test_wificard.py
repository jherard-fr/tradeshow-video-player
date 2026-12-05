"""Fiche Wi-Fi des lecteurs installés depuis l'image prête à l'emploi."""
import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from c3vp import engine as engine_module
from c3vp import wificard
from c3vp.config import LOGO_SCREEN, Store
from c3vp.engine import Engine
from c3vp.player import FakePlayer


class WifiCardTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        (base / "usb").mkdir()
        (base / "usb" / "boucle.mp4").write_bytes(b"x")

        async def no_address():
            return None

        async def no_phone():
            return False

        for p in (mock.patch.object(engine_module.system, "lan_address", no_address),
                  mock.patch.object(engine_module.system, "wifi_client", no_phone),
                  mock.patch.object(engine_module.system, "hotspot_credentials",
                                    mock.AsyncMock(return_value=None)),
                  mock.patch.object(engine_module, "STAMP_DIR", base / "stamped")):
            p.start()
            self.addCleanup(p.stop)
        self.store = Store(base / "state.json")
        self.engine = Engine(self.store, FakePlayer(), base / "usb")

    async def asyncTearDown(self):
        self.tmp.cleanup()

    def test_join_payload_escapes(self):
        self.assertEqual(wificard.join_payload("a;b", 'p:w"'), 'WIFI:T:WPA;S:a\\;b;P:p\\:w\\";;')

    async def test_without_card_the_logo_screen_is_unchanged(self):
        self.assertEqual(await self.engine._idle_screen(), LOGO_SCREEN)

    async def test_card_shown_until_a_standalone_is_chosen_then_never_again(self):
        self.engine.card.save("Lecteur-AB12", "abcdefgh23")
        screen = await self.engine._idle_screen()
        self.assertNotEqual(screen, LOGO_SCREEN)
        self.assertTrue(screen.is_file())
        self.store.set_standalone("boucle.mp4")
        self.assertEqual(await self.engine._idle_screen(), LOGO_SCREEN)
        self.store.set_standalone(None)
        self.assertEqual(await self.engine._idle_screen(), LOGO_SCREEN)
        self.assertFalse(self.engine.card.path.exists())

    async def test_password_on_screen_during_setup_only(self):
        engine_module.system.hotspot_credentials.return_value = {"ssid": "Lecteur", "password": "abcdefgh23"}
        self.assertNotEqual(await self.engine._idle_screen(), LOGO_SCREEN)
        self.assertEqual(self.engine._idle_key[1]["ssid"], "Lecteur")
        self.store.set_standalone("boucle.mp4")      # lecteur réglé : plus de mot de passe
        self.assertEqual(await self.engine._idle_screen(), LOGO_SCREEN)
        self.assertIsNone(self.engine._idle_key[1])

    async def test_after_a_reset_the_card_shows_once_despite_a_standalone(self):
        self.store.set_standalone("boucle.mp4")
        self.engine.card.save("Lecteur-AB12", "abcdefgh23", once=True)
        self.assertNotEqual(await self.engine._idle_screen(), LOGO_SCREEN)
        self.store.settings["fade_s"] = 0
        self.engine.splash_s, self.engine.usb = 1, True
        task = await self.engine._run(self.engine._boot())
        await asyncio.sleep(1.5)
        self.assertFalse(self.engine.card.path.exists())
        task.cancel()
        await self.engine.player.stop()


if __name__ == "__main__":
    unittest.main()
