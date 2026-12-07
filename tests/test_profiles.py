"""Configurations enregistrées sous un nom : stand alone, boutons, réglages de lecture."""
import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from c3vp.config import PROFILE_MAX, Store
from c3vp.engine import Engine
from c3vp.player import FakePlayer

try:
    import httpx  # noqa: F401
    HAVE_HTTPX = True
except ImportError:
    HAVE_HTTPX = False


def binding(code, target, action="video"):
    return {"key_code": code, "key_name": f"KEY_{code}", "action": action, "target": target,
            "label": "", "mute": False}


class StoreProfileTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.path = Path(self.td.name) / "state.json"
        self.store = Store(self.path)

    def tearDown(self):
        self.td.cleanup()

    def test_save_change_and_load_back(self):
        s = self.store
        s.set_standalone("salon/boucle.mp4", mute=True)
        s.add_binding(binding(2, "salon/a.mp4"))
        s.update_settings({"fade_s": 2.5, "volume": 70})
        saved = s.save_profile("  Salon   de Lyon ")
        self.assertEqual(saved["name"], "Salon de Lyon")

        s.set_standalone("autre.mp4")
        s.remove_binding(2)
        s.add_binding(binding(3, "autre.mp4"))
        s.update_settings({"fade_s": 0, "volume": 30, "orientation": "portrait_left"})

        _, turned = s.load_profile(saved["id"])
        self.assertTrue(turned)
        self.assertEqual(s.standalone, {"path": "salon/boucle.mp4", "mute": True})
        self.assertEqual([b["key_code"] for b in s.bindings], [2])
        self.assertEqual((s.settings["fade_s"], s.settings["volume"]), (2.5, 70))
        self.assertEqual(s.settings["orientation"], "landscape")
        self.assertTrue(s.settings["orientation_confirmed"])
        # et tout survit à un redémarrage
        again = Store(self.path)
        self.assertEqual(again.profiles[0]["name"], "Salon de Lyon")
        self.assertEqual(again.standalone["path"], "salon/boucle.mp4")

    def test_orientation_needs_the_test_screen_again(self):
        s = self.store
        s.update_settings({"orientation": "portrait_right", "orientation_confirmed": True})
        portrait = s.save_profile("Portrait")["id"]
        s.update_settings({"orientation": "landscape"})
        landscape = s.save_profile("Paysage")["id"]
        _, turned = s.load_profile(portrait)
        self.assertTrue(turned)
        self.assertEqual(s.settings["orientation"], "portrait_right")
        self.assertFalse(s.settings["orientation_confirmed"])     # mire à valider
        s.update_settings({"orientation_confirmed": True})
        _, turned = s.load_profile(portrait)                     # même sens : rien à revoir
        self.assertFalse(turned)
        self.assertTrue(s.settings["orientation_confirmed"])
        # une configuration de la v0.10.0, sans orientation, ne la change pas
        s.profile(landscape)["settings"].pop("orientation")
        _, turned = s.load_profile(landscape)
        self.assertFalse(turned)
        self.assertEqual(s.settings["orientation"], "portrait_right")

    def test_saved_profile_is_isolated_from_later_edits(self):
        s = self.store
        s.add_binding(binding(2, "a.mp4"))
        pid = s.save_profile("A")["id"]
        s.update_binding(2, {"mute": True, "label": "changé"})
        self.assertFalse(s.profile(pid)["bindings"][0]["mute"])
        s.load_profile(pid)
        s.update_binding(2, {"label": "encore"})
        self.assertEqual(s.profile(pid)["bindings"][0]["label"], "")

    def test_same_name_replaces(self):
        s = self.store
        first = s.save_profile("Salon")
        s.add_binding(binding(5, "x.mp4"))
        second = s.save_profile("SALON")
        self.assertEqual(len(s.profiles), 1)
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(len(s.profiles[0]["bindings"]), 1)

    def test_names_and_limits(self):
        s = self.store
        for bad in ("", "   ", "x" * 61, "a\x00b"):
            with self.assertRaises(ValueError):
                s.save_profile(bad)
        for i in range(PROFILE_MAX):
            s.save_profile(f"P{i}")
        with self.assertRaises(ValueError):
            s.save_profile("Un de trop")
        s.save_profile("P3")                 # remplacer reste possible
        self.assertTrue(s.delete_profile(s.profiles[0]["id"]))
        self.assertFalse(s.delete_profile("absent"))
        with self.assertRaises(LookupError):
            s.load_profile("absent")

    def test_old_state_without_profiles(self):
        self.path.write_text(json.dumps({"version": 2, "bindings": [binding(1, "a.mp4")]}), encoding="utf-8")
        s = Store(self.path)
        self.assertEqual(s.profiles, [])
        s.save_profile("Premier")
        self.assertEqual(len(Store(self.path).profiles), 1)


@unittest.skipUnless(HAVE_HTTPX, "httpx absent")
class ProfileApiTest(unittest.IsolatedAsyncioTestCase):
    async def test_save_load_delete_over_http(self):
        import httpx
        from c3vp import media
        from c3vp.web import create_app
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            root = Path(td)
            (root / "a.mp4").write_bytes(b"x")
            engine = Engine(Store(root / "state.json"), FakePlayer(), root)
            engine.usb = True
            app = create_app(engine.store, engine)
            listing = {"videos": [{"path": "a.mp4", "name": "a.mp4"}], "images": []}
            with mock.patch.object(media, "scan", return_value=listing), \
                    mock.patch.object(media, "thumbnail", return_value=None), \
                    mock.patch.object(media.Prober, "probe", return_value={"ok": True}):
                await app.state.do_scan()
            # une configuration qui cite un fichier absent de la clé
            engine.store.set_standalone("a.mp4")
            engine.store.add_binding(binding(2, "parti.mp4"))
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as c:
                r = await c.post("/api/profiles", json={"name": "Salon"})
                self.assertEqual(r.status_code, 200)
                prof = r.json()["profiles"][0]
                self.assertTrue(prof["current"])
                self.assertEqual(prof["buttons"], 1)

                engine.store.remove_binding(2)
                r = await c.get("/api/state")
                self.assertFalse(r.json()["profiles"][0]["current"])

                r = await c.post(f"/api/profiles/{prof['id']}/load")
                self.assertEqual(r.status_code, 200)
                self.assertEqual(r.json()["profile_missing"], 1)
                self.assertTrue(r.json()["profiles"][0]["current"])
                self.assertEqual([b["key_code"] for b in r.json()["bindings"]], [2])

                # rappel d'une configuration portrait : la TV montre la mire
                engine.store.update_settings({"orientation": "portrait_left"})
                r = await c.post("/api/profiles", json={"name": "Debout"})
                debout = next(x for x in r.json()["profiles"] if x["name"] == "Debout")
                self.assertEqual(debout["orientation"], "portrait_left")
                await c.post(f"/api/profiles/{prof['id']}/load")
                self.assertEqual(engine.store.settings["orientation"], "landscape")
                r = await c.post(f"/api/profiles/{debout['id']}/load")
                self.assertEqual(r.status_code, 200)
                self.assertTrue(engine.awaiting_confirmation)
                await c.post("/api/orientation/confirm")
                engine.rotator.sync([], 0)          # rien à convertir dans ce test
                await engine.rotator.stop()         # ffmpeg rendu avant d'effacer le dossier
                engine.store.update_settings({"orientation": "landscape"})
                await c.delete(f"/api/profiles/{debout['id']}")

                r = await c.post("/api/profiles", json={"name": ""})
                self.assertEqual(r.status_code, 400)
                r = await c.post("/api/profiles/absent/load")
                self.assertEqual(r.status_code, 404)
                r = await c.delete(f"/api/profiles/{prof['id']}")
                self.assertEqual(r.json()["profiles"], [])
            await asyncio.sleep(0)


if __name__ == "__main__":
    unittest.main()
