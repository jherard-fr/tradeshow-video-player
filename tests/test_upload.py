"""Fichiers envoyés sur la carte SD : seconde source à côté de la clé USB,
lecture sans clé, envoi par morceaux avec reprise."""
import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from c3vp import media
from c3vp.config import Store
from c3vp.engine import Engine
from c3vp.player import FakePlayer

try:
    import httpx  # noqa: F401
    HAVE_HTTPX = True
except ImportError:  # sur le Pi, l'autotest de mise à jour s'en passe
    HAVE_HTTPX = False


class SdSourceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.usb = Path(self.tmp.name) / "usb"
        self.sd = Path(self.tmp.name) / "media"
        for folder in (self.usb, self.sd):
            folder.mkdir()
        (self.usb / "cle.mp4").write_bytes(b"x")
        (self.sd / "carte.mp4").write_bytes(b"x")
        (self.sd / ".envois").mkdir()
        (self.sd / ".envois" / "abc.part").write_bytes(b"x")

    def tearDown(self):
        self.tmp.cleanup()

    def test_prefix_picks_the_card(self):
        self.assertEqual(media.resolve("sd:carte.mp4", self.usb, self.sd), (self.sd / "carte.mp4").resolve())
        self.assertEqual(media.resolve("cle.mp4", self.usb, self.sd), (self.usb / "cle.mp4").resolve())
        self.assertIsNone(media.resolve("sd:carte.mp4", self.usb))       # carte inconnue

    def test_no_escape_from_the_card(self):
        for rel in ("sd:../usb/cle.mp4", "sd:../../x", "sd:"):
            self.assertIsNone(media.resolve(rel, self.usb, self.sd), rel)

    def test_scan_lists_both_sources_without_partial_uploads(self):
        with mock.patch.object(media, "usb_mounted", return_value=True):   # pas un vrai montage
            found = media.scan(self.usb, self.sd)["videos"]
        self.assertEqual([(v["path"], v["source"]) for v in found],
                         [("sd:carte.mp4", "sd"), ("cle.mp4", "usb")])

    def test_scan_without_key_keeps_the_card(self):
        with mock.patch.object(media, "usb_mounted", return_value=False):
            found = media.scan(self.usb, self.sd)["videos"]
        self.assertEqual([v["path"] for v in found], ["sd:carte.mp4"])


class UploadNameTest(unittest.TestCase):
    def test_names(self):
        from c3vp.web import upload_name
        self.assertEqual(upload_name("../../etc/Vidéo:1?.MP4"), "Vidéo_1_.mp4")
        self.assertEqual(upload_name("C:\\Users\\x\\photo.JPG"), "photo.jpg")
        self.assertEqual(upload_name("...cache.mov"), "cache.mov")
        for bad in ("script.sh", ".mp4", "", None, "video"):
            self.assertIsNone(upload_name(bad), bad)
        self.assertLessEqual(len(upload_name("a" * 300 + ".mp4").encode()), 120)


class NoKeyEngineTest(unittest.IsolatedAsyncioTestCase):
    """Sans clé USB, une vidéo de la carte SD joue en boucle."""

    async def test_card_standalone_plays_without_key(self):
        with tempfile.TemporaryDirectory() as td:
            store = Store(Path(td) / "state.json")
            store.settings.update(fade_s=0.1)
            engine = Engine(store, FakePlayer(fake_duration=0.5), Path(td) / "absente")
            engine.usb = False
            (engine.sd_root / "boucle.mp4").write_bytes(b"x")
            self.assertEqual(engine.sd_root, Path(td) / "media")
            store.set_standalone("sd:boucle.mp4")
            store.add_binding({"key_code": 2, "key_name": "K2", "action": "video",
                               "target": "cle.mp4", "label": "", "mute": False})
            self.assertIsNone(engine._abs("cle.mp4"))
            await engine.start()
            loop = asyncio.get_running_loop()
            end = loop.time() + 5
            while engine.mode != "standalone" and loop.time() < end:
                await asyncio.sleep(0.02)
            self.assertEqual(engine.mode, "standalone")
            self.assertTrue(engine.player.current.endswith("boucle.mp4"))
            await engine.stop()
            await engine.player.stop()


class NoKeyPortraitTest(unittest.IsolatedAsyncioTestCase):
    """Sans clé, écran en portrait : la vidéo de la carte est préparée sur
    la carte, puis c'est sa copie pivotée qui passe en boucle."""

    async def test_card_video_is_prepared_and_played_turned(self):
        from c3vp import rotator
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            base = Path(td)
            store = Store(base / "state.json")
            store.settings.update(fade_s=0.0, orientation="portrait_right", orientation_confirmed=True)
            player = FakePlayer(fake_duration=30)
            engine = Engine(store, player, base / "absente")
            engine.usb = False
            (engine.sd_root / "boucle.mp4").write_bytes(b"x")
            store.set_standalone("sd:boucle.mp4")
            produced = []

            async def produce(src, dst, turn, info):
                produced.append(dst)
                dst.write_bytes(b"copie")

            engine.rotator._produce = produce
            patches = (mock.patch("c3vp.engine.ROTATION_CHECK_S", 0.05),
                       mock.patch("c3vp.system.lan_address", mock.AsyncMock(return_value=None)),
                       mock.patch("c3vp.system.wifi_client", mock.AsyncMock(return_value=False)),
                       mock.patch("c3vp.rotator.RESERVE", 0),
                       mock.patch("c3vp.rotator.inspect",
                                  return_value={"width": 1080, "height": 1920, "duration": 10.0}),
                       mock.patch.object(rotator.KeyWriter, "_unit", mock.AsyncMock(return_value=True)),
                       mock.patch("c3vp.engine.STAMP_DIR", base / "stamped"),
                       mock.patch("c3vp.engine.OVERLAY_DIR", base / "ov"))
            for p in patches:
                p.start()
            try:
                await engine.start()
                loop = asyncio.get_running_loop()
                end = loop.time() + 10
                while not (engine.mode == "standalone" and player.current
                           and player.current.endswith(".mp4") and produced
                           and Path(player.current) == produced[0]) and loop.time() < end:
                    await asyncio.sleep(0.02)
                self.assertEqual(len(produced), 1)
                self.assertEqual(produced[0].parent, base / "rotated")        # sur la carte
                self.assertEqual(engine.mode, "standalone")
                self.assertEqual(Path(player.current), produced[0])           # la copie pivotée
                rotator.KeyWriter._unit.assert_not_called()                   # clé jamais ouverte
                await engine.stop()
                await player.stop()
            finally:
                for p in patches:
                    p.stop()


@unittest.skipUnless(HAVE_HTTPX, "httpx absent")
class UploadApiTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import httpx
        from c3vp.web import create_app
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        td = Path(self.tmp.name)
        # Vignettes et analyses dans le dossier d'essai, jamais dans /var/lib/c3vp
        for name, value in (("THUMB_DIR", td / "thumbs"), ("PROBE_CACHE", td / "probe-cache.json")):
            patcher = mock.patch.object(media, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        # Place sur la carte simulée : l'autotest du Pi tourne dans /tmp, un
        # disque en mémoire plus petit que la réserve exigée avant un envoi
        roomy = {"total": 32 << 30, "used": 2 << 30, "free": 30 << 30}
        patcher = mock.patch("c3vp.web.system.storage", return_value=roomy)
        patcher.start()
        self.addCleanup(patcher.stop)
        # Place libre simulée : l'autotest du Pi tourne dans /tmp, un disque en
        # mémoire plus petit que la réserve laissée sur la carte
        roomy = {"total": 64_000_000_000, "used": 4_000_000_000, "free": 60_000_000_000}
        patcher = mock.patch("c3vp.web.system.storage", return_value=roomy)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.store = Store(td / "state.json")
        self.engine = Engine(self.store, FakePlayer(), td / "absente")
        self.engine.usb = False
        self.app = create_app(self.store, self.engine)
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),
                                        base_url="http://127.0.0.1")

    async def asyncTearDown(self):
        await self.client.aclose()
        await asyncio.sleep(0.2)          # relecture lancée après l'envoi
        self.tmp.cleanup()

    async def start(self, name, size, **extra):
        return await self.client.post("/api/upload", json={"name": name, "size": size, **extra})

    async def test_upload_in_chunks_with_resume(self):
        data = bytes(range(256)) * 40          # 10 240 octets
        r = await self.start("salon.mp4", len(data))
        self.assertEqual(r.status_code, 200, r.text)
        uid = r.json()["id"]
        self.assertEqual(r.json()["offset"], 0)
        r = await self.client.put(f"/api/upload/{uid}?offset=0", content=data[:4000])
        self.assertEqual(r.json(), {"offset": 4000, "done": False})
        # Morceau rejoué après une coupure : refusé, avec l'endroit où reprendre
        r = await self.client.put(f"/api/upload/{uid}?offset=0", content=data[:4000])
        self.assertEqual((r.status_code, r.json()["offset"]), (409, 4000))
        # Page rechargée : la nouvelle annonce reprend au même endroit
        r = await self.start("salon.mp4", len(data))
        self.assertEqual((r.json()["id"], r.json()["offset"]), (uid, 4000))
        r = await self.client.put(f"/api/upload/{uid}?offset=4000", content=data[4000:])
        self.assertTrue(r.json()["done"])
        self.assertEqual(r.json()["name"], "sd:salon.mp4")
        self.assertEqual((self.engine.sd_root / "salon.mp4").read_bytes(), data)
        self.assertEqual(list((self.engine.sd_root / ".envois").glob("*.part")), [])
        r = await self.client.post("/api/scan")
        videos = r.json()["media"]["videos"]
        self.assertEqual([(v["path"], v["source"]) for v in videos], [("sd:salon.mp4", "sd")])
        # Choisie comme boucle, sans aucune clé
        r = await self.client.put("/api/standalone", json={"path": "sd:salon.mp4"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.store.standalone["path"], "sd:salon.mp4")

    async def test_existing_name_needs_replace(self):
        (self.engine.sd_root / "boucle.mp4").write_bytes(b"ancien")
        r = await self.start("boucle.mp4", 3)
        self.assertEqual(r.status_code, 409)
        self.assertTrue(r.json()["exists"])
        r = await self.start("boucle.mp4", 3, replace=True)
        uid = r.json()["id"]
        r = await self.client.put(f"/api/upload/{uid}?offset=0", content=b"neu")
        self.assertTrue(r.json()["done"])
        self.assertEqual((self.engine.sd_root / "boucle.mp4").read_bytes(), b"neu")

    async def test_refusals(self):
        r = await self.start("outil.sh", 10)
        self.assertEqual(r.status_code, 400)
        r = await self.start("vide.mp4", 0)
        self.assertEqual(r.status_code, 400)
        r = await self.client.put("/api/upload/0123456789abcdef?offset=0", content=b"x")
        self.assertEqual(r.status_code, 404)
        # Plus que la taille annoncée : refusé
        r = await self.start("court.mp4", 2)
        r = await self.client.put(f"/api/upload/{r.json()['id']}?offset=0", content=b"trop")
        self.assertEqual(r.status_code, 413)
        self.assertFalse((self.engine.sd_root / "court.mp4").exists())

    async def test_not_enough_space(self):
        full = {"total": 16_000_000_000, "used": 15_500_000_000, "free": 500_000_000}
        with mock.patch("c3vp.web.system.storage", return_value=full):
            r = await self.start("long.mp4", 100_000_000)
        self.assertEqual(r.status_code, 507)
        self.assertIn("Place insuffisante sur la carte SD", r.json()["error"])

    async def test_cancel_removes_the_part(self):
        r = await self.start("annule.mp4", 100)
        uid = r.json()["id"]
        await self.client.put(f"/api/upload/{uid}?offset=0", content=b"x" * 50)
        self.assertTrue((self.engine.sd_root / ".envois" / f"{uid}.part").exists())
        await self.client.delete(f"/api/upload/{uid}")
        self.assertFalse((self.engine.sd_root / ".envois" / f"{uid}.part").exists())


if __name__ == "__main__":
    unittest.main()
