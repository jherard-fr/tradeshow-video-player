"""Place et suppression de fichiers : usage par les configurations, copies
pivotées supprimées avec le fichier, clé rouverte en écriture le temps de la
suppression, confirmation exigée pour un fichier de la configuration actuelle."""
import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from c3vp import media, rotator
from c3vp.config import Store
from c3vp.engine import Engine
from c3vp.player import FakePlayer

try:
    import httpx  # noqa: F401
    HAVE_HTTPX = True
except ImportError:  # sur le Pi, l'autotest de mise à jour s'en passe
    HAVE_HTTPX = False

ROOMY = {"total": 64_000_000_000, "used": 4_000_000_000, "free": 60_000_000_000}


@unittest.skipUnless(HAVE_HTTPX, "httpx absent")
class DeleteFilesTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import httpx
        from c3vp.web import create_app
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        td = Path(self.tmp.name)
        self.key = td / "usb"
        self.key.mkdir()
        (self.key / "cle.mp4").write_bytes(b"video de la cle")
        patches = [mock.patch.object(media, "THUMB_DIR", td / "thumbs"),
                   mock.patch.object(media, "PROBE_CACHE", td / "probe-cache.json"),
                   mock.patch("c3vp.web.system.storage", return_value=ROOMY),
                   mock.patch.object(media, "usb_mounted", return_value=True),     # pas un vrai montage
                   mock.patch.object(rotator.KeyWriter, "_unit", mock.AsyncMock(return_value=True))]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.store = Store(td / "state.json")
        self.engine = Engine(self.store, FakePlayer(), self.key)
        self.engine.usb = True
        for name in ("libre.mp4", "boucle.mp4", "salon.mp4"):
            (self.engine.sd_root / name).write_bytes(name.encode())
        self.app = create_app(self.store, self.engine)
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),
                                        base_url="http://127.0.0.1")
        await self.client.post("/api/scan")

    async def asyncTearDown(self):
        await self.client.aclose()
        await asyncio.sleep(0.1)
        self.tmp.cleanup()

    def item(self, state, path):
        return next((i for i in state["media"]["videos"] if i["path"] == path), None)

    def copies(self, rel, full):
        """Copies pivotées factices dans les deux sens, sur la carte et la clé."""
        made = []
        for folder in (self.engine.rotator.out_dir, self.key / rotator.KEY_FOLDER):
            folder.mkdir(parents=True, exist_ok=True)
            for turn in (90, 270):
                p = folder / rotator.output_name(rel, full, turn)
                p.write_bytes(b"copie")
                made.append(p)
        return made

    async def delete(self, path, **extra):
        return await self.client.post("/api/files/delete", json={"path": path, **extra})

    async def test_usage_by_saved_setups_is_listed(self):
        self.store.set_standalone("sd:salon.mp4")
        self.store.save_profile("Salon de Lyon")
        self.store.set_standalone(None)
        state = (await self.client.get("/api/state")).json()
        self.assertEqual(self.item(state, "sd:salon.mp4")["profiles"], ["Salon de Lyon"])
        self.assertEqual(self.item(state, "sd:libre.mp4")["profiles"], [])
        self.assertEqual(state["media"]["key"], ROOMY)
        self.assertEqual(set(state["media"]["copies"]), {"card", "key"})

    async def test_unused_card_file_and_its_copies_are_deleted(self):
        full = self.engine.sd_root / "libre.mp4"
        made = self.copies("sd:libre.mp4", full)
        r = await self.delete("sd:libre.mp4")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertFalse(full.exists())
        self.assertEqual([p for p in made if p.exists()], [])
        self.assertIsNone(self.item(r.json(), "sd:libre.mp4"))
        rotator.KeyWriter._unit.assert_not_called()       # carte seule : clé jamais rouverte

    async def test_current_setup_needs_confirmation(self):
        self.store.set_standalone("sd:boucle.mp4")
        self.store.add_binding({"key_code": 2, "key_name": "K2", "action": "video",
                                "target": "sd:salon.mp4", "label": "", "mute": False})
        for path in ("sd:boucle.mp4", "sd:salon.mp4"):
            r = await self.delete(path)
            self.assertEqual(r.status_code, 409)
            self.assertTrue(r.json()["in_use"])
            self.assertTrue((self.engine.sd_root / path[3:]).exists())
        r = await self.delete("sd:salon.mp4", force=True)
        self.assertEqual(r.status_code, 200)
        self.assertFalse((self.engine.sd_root / "salon.mp4").exists())
        binding = next(b for b in r.json()["bindings"] if b["key_code"] == 2)
        self.assertTrue(binding["missing"])                 # signalé en rouge, pas retiré

    async def test_key_file_opens_the_key_only_while_deleting(self):
        made = self.copies("cle.mp4", self.key / "cle.mp4")
        r = await self.delete("cle.mp4")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertFalse((self.key / "cle.mp4").exists())
        self.assertEqual([p for p in made if p.exists()], [])
        self.assertEqual([c.args[0] for c in rotator.KeyWriter._unit.call_args_list], ["rw", "ro"])

    async def test_unknown_or_outside_paths_are_refused(self):
        for path in ("sd:absent.mp4", "sd:../state.json", "../state.json", ""):
            r = await self.delete(path)
            self.assertEqual(r.status_code, 404, path)
        self.assertTrue((Path(self.tmp.name) / "state.json").exists())


class FileRemovedTest(unittest.IsolatedAsyncioTestCase):
    async def until(self, cond, timeout=5.0):
        loop = asyncio.get_running_loop()
        end = loop.time() + timeout
        while not cond() and loop.time() < end:
            await asyncio.sleep(0.02)
        self.assertTrue(cond())

    async def test_deleted_loop_gives_way_to_the_idle_screen(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            store = Store(Path(td) / "state.json")
            store.settings.update(fade_s=0.0)
            player = FakePlayer(fake_duration=30)
            engine = Engine(store, player, Path(td) / "absente")
            engine.usb = False
            (engine.sd_root / "boucle.mp4").write_bytes(b"x")
            store.set_standalone("sd:boucle.mp4")
            with mock.patch("c3vp.system.lan_address", mock.AsyncMock(return_value=None)), \
                    mock.patch("c3vp.system.wifi_client", mock.AsyncMock(return_value=False)), \
                    mock.patch("c3vp.engine.STAMP_DIR", Path(td) / "stamped"), \
                    mock.patch("c3vp.engine.OVERLAY_DIR", Path(td) / "ov"):
                await engine.start()
                await self.until(lambda: engine.mode == "standalone")
                (engine.sd_root / "boucle.mp4").unlink()
                await engine.file_removed("sd:boucle.mp4")
                await self.until(lambda: engine.mode == "idle")
                await engine.stop()
                await player.stop()


if __name__ == "__main__":
    unittest.main()
