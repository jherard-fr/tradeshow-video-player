"""Écran en portrait : géométrie, écrans pivotés et conversion des vidéos.
Aucun test n'encode avec le matériel du Pi : l'autotest d'une mise à jour
tourne pendant que la lecture continue."""
import asyncio
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from c3vp import media, rotator, screens, system
from c3vp.config import LOGO_SCREEN, Store, validate_settings
from c3vp.engine import Engine
from c3vp.orientation import ORIENTATIONS, physical_rect, rotate
from c3vp.player import FakePlayer

RIGHT, LEFT = ORIENTATIONS["portrait_right"], ORIENTATIONS["portrait_left"]
RED = (255, 0, 0)


def bgra(path: Path, size: tuple) -> Image.Image:
    b, g, r, a = Image.frombytes("RGBA", size, path.read_bytes()).split()
    return Image.merge("RGB", (r, g, b))


class GeometryTest(unittest.TestCase):
    def test_screen_turned_clockwise_needs_content_turned_the_other_way(self):
        marked = Image.new("RGB", (9, 16))
        marked.putpixel((0, 0), RED)              # coin haut gauche vu par le public
        self.assertEqual(rotate(marked, RIGHT).getpixel((0, 8)), RED)    # bas gauche
        self.assertEqual(rotate(marked, LEFT).getpixel((15, 0)), RED)    # haut droit

    def test_physical_rect_matches_the_image_rotation(self):
        for turn in (RIGHT, LEFT):
            im = Image.new("L", (90, 160))
            im.paste(255, (10, 20, 10 + 30, 20 + 5))
            x, y, w, h = physical_rect(10, 20, 30, 5, 90, 160, turn)
            self.assertEqual(rotate(im, turn).getbbox(), (x, y, x + w, y + h))

    def test_setting(self):
        self.assertEqual(validate_settings({"orientation": "portrait_left"}),
                         {"orientation": "portrait_left"})
        with self.assertRaises(ValueError):
            validate_settings({"orientation": "upside_down"})


class ScreenTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_picture_fills_a_portrait_screen(self):
        Image.new("RGB", (108, 192), RED).save(self.dir / "p.png")
        out = media.render_overlay("p.png", 192, 108, self.dir / "ov", self.dir, RIGHT)
        self.assertEqual(bgra(out, (192, 108)).getextrema(), ((255, 255), (0, 0), (0, 0)))

    def test_address_goes_to_the_viewer_bottom_right(self):
        black = self.dir / "k.bgra"
        black.write_bytes(bytes((0, 0, 0, 255)) * (1920 * 1080))
        for turn in (RIGHT, LEFT):
            out = media.stamp_overlay(black, 1920, 1080, "192.168.1.20", self.dir / str(turn), turn)
            seen = rotate(bgra(out, (1920, 1080)), 360 - turn)
            left, top, right, bottom = seen.getbbox()
            self.assertGreater(left, 540)
            self.assertGreater(top, 1700)
            self.assertGreater(right - left, bottom - top)       # texte horizontal

    def test_patches_stay_on_screen(self):
        for turn in (0, RIGHT, LEFT):
            for out, x, y, w, h in (media.countdown_patch(15, 1920, 1080, self.dir, turn),
                                    media.banner_patch(("Pairing...", "Wait"), 1920, 1080, self.dir, turn)):
                self.assertTrue(0 <= x and x + w <= 1920 and 0 <= y and y + h <= 1080, (turn, x, y, w, h))
                self.assertEqual(out.stat().st_size, w * h * 4)

    def test_progress_panel_fits_the_screen(self):
        items = [{"path": f"dossier/une vidéo au nom vraiment très long numéro {n} du salon.mp4",
                  "state": "active" if n == 3 else "waiting", "percent": 40 if n == 3 else 0}
                 for n in range(12)]
        for turn in (RIGHT, LEFT):
            out, x, y, w, h = media.progress_patch({"items": items, "total": 21}, 1920, 1080, self.dir, turn)
            self.assertTrue(0 <= x and x + w <= 1920 and 0 <= y and y + h <= 1080, (x, y, w, h))
            self.assertEqual(out.stat().st_size, w * h * 4)
        self.assertEqual(len(list(self.dir.glob("progress-*.bgra"))), 1)

    def test_health(self):
        stat, thermal = self.dir / "stat", self.dir / "temp"
        thermal.write_text("59100\n")
        stat.write_text("cpu  100 0 100 800 0 0 0 0\n")
        model = self.dir / "model"
        model.write_text("Raspberry Pi 3 Model B Plus Rev 1.3")
        self.assertEqual(system.warm_threshold(self.dir / "absent"), 70)
        health = system.Health(stat, thermal, model)
        self.assertEqual(health.sample(), {"cpu": None, "temp": 59, "warm": 60})
        stat.write_text("cpu  400 0 200 900 0 0 0 0\n")
        self.assertEqual(health.sample(), {"cpu": 80, "temp": 59, "warm": 60})
        self.assertEqual(media.temperature_colour(61, 60), media.AMBER)
        self.assertEqual(media.temperature_colour(61), media.GREEN)

    def test_gauges_and_report_fit_the_screen(self):
        items = [{"path": f"v{n}.mp4", "state": "waiting", "percent": 0} for n in range(9)]
        entries = [{"path": f"v{n}.mp4", "reason": "stalled"} for n in range(6)]
        for patch in (media.progress_patch({"items": items, "total": 0}, 1920, 1080, self.dir, RIGHT,
                                           {"cpu": 97, "temp": 83}),
                      media.report_patch(entries, 1920, 1080, self.dir, LEFT),
                      media.report_patch(entries, 1920, 1080, self.dir / "plat", 0)):
            out, x, y, w, h = patch
            self.assertTrue(0 <= x and x + w <= 1920 and 0 <= y and y + h <= 1080, (x, y, w, h))
            self.assertEqual(out.stat().st_size, w * h * 4)

    def test_confirmation_screen(self):
        out = screens.render(*screens.test_layout("192.168.1.20"), self.dir, RIGHT)
        with Image.open(out) as im:
            seen = rotate(im.convert("RGB"), 360 - RIGHT)          # tel que vu par le public
        self.assertEqual(seen.size, (1080, 1920))
        self.assertEqual(seen.getpixel((540, 800)), screens.GREEN)     # pointe de la flèche en haut
        self.assertNotEqual(seen.getpixel((440, 790)), screens.GREEN)

    def test_idle_screens(self):
        card = {"ssid": "Lecteur-AB12", "password": "abcdefgh23"}
        for layout in (screens.layout(True, card, False, "10.42.0.1"),
                       screens.layout(False, None, False, None)):
            out = screens.render(*layout, self.dir, RIGHT)
            with Image.open(out) as im:
                self.assertEqual(im.size, (1920, 1080))
        self.assertEqual(screens.render(LOGO_SCREEN, [], self.dir), LOGO_SCREEN)


class ConverterTest(unittest.TestCase):
    def test_sizes_suit_the_encoder(self):
        for size in ((1080, 1920), (1920, 1080), (498, 1080), (1080, 2338), (384, 848), (1080, 1080)):
            vf = rotator.video_filter(RIGHT, *size)
            w, h = map(int, vf.split("pad=")[1].split(":")[:2])
            self.assertEqual((w % 32, h <= 1080, h % 16 if h < 1080 else 0), (0, True, 0), (size, w, h))
            self.assertLessEqual(w, 1920)

    def test_copies_go_to_the_key_and_follow_it(self):
        with tempfile.TemporaryDirectory() as td:
            key = Path(td) / "usb"
            key.mkdir()
            (key / "a.mp4").write_bytes(b"contenu")
            job = rotator.Rotator(Path(td) / "sd", root=key)
            written = []

            async def produce(src, dst, turn, info):
                written.append(dst)
                dst.write_bytes(b"copie")

            job._produce = produce
            info = {"width": 1080, "height": 1920, "duration": 5.0}
            with mock.patch("c3vp.rotator.inspect", return_value=info), \
                    mock.patch.object(rotator.KeyWriter, "_unit", mock.AsyncMock(return_value=True)) as unit:
                async def run():
                    job.sync([("a.mp4", key / "a.mp4")], RIGHT)
                    await job._task
                asyncio.run(run())
            self.assertEqual(written[0].parent, key / ".c3vp-portrait")
            self.assertEqual([c.args[0] for c in unit.call_args_list], ["rw", "ro"])   # refermée
            # même clé, autre date, autre lecteur : la copie est reconnue
            os.utime(key / "a.mp4", (1000, 1000))
            other = rotator.Rotator(Path(td) / "sd2", root=key)
            self.assertEqual(other.ready("a.mp4", key / "a.mp4", RIGHT), written[0])
            (key / "a.mp4").write_bytes(b"autre contenu")
            self.assertIsNone(other.ready("a.mp4", key / "a.mp4", RIGHT))

    def test_copies_of_card_videos_stay_on_the_card(self):
        """Clé branchée : la copie d'une vidéo de la clé va sur la clé, celle
        d'une vidéo envoyée sur la carte reste sur la carte."""
        with tempfile.TemporaryDirectory() as td:
            key, card = Path(td) / "usb", Path(td) / "media"
            key.mkdir()
            card.mkdir()
            (key / "a.mp4").write_bytes(b"cle")
            (card / "b.mp4").write_bytes(b"carte")
            job = rotator.Rotator(Path(td) / "rotated", root=key)
            written = []

            async def produce(src, dst, turn, info):
                written.append((src.name, dst))
                dst.write_bytes(b"copie")

            job._produce = produce
            info = {"width": 1080, "height": 1920, "duration": 5.0}
            wanted = [("sd:b.mp4", card / "b.mp4"), ("a.mp4", key / "a.mp4")]
            with mock.patch("c3vp.rotator.inspect", return_value=info),                     mock.patch("c3vp.rotator.RESERVE", 0),                     mock.patch.object(rotator.KeyWriter, "_unit", mock.AsyncMock(return_value=True)):
                async def run():
                    job.sync(wanted, RIGHT)
                    await job._task
                asyncio.run(run())
            where = {name: dst.parent for name, dst in written}
            self.assertEqual(where, {"b.mp4": job.out_dir, "a.mp4": key / ".c3vp-portrait"})
            self.assertEqual(job.pending(), [])
            for rel, full in wanted:
                self.assertIsNotNone(job.ready(rel, full, RIGHT), rel)
            # Clé retirée : la copie de la vidéo de la carte reste disponible
            alone = rotator.Rotator(Path(td) / "rotated", root=Path(td) / "absente")
            self.assertEqual(alone.ready("sd:b.mp4", card / "b.mp4", RIGHT).parent, job.out_dir)

    @unittest.skipUnless(os.name == "posix", "liens symboliques")
    def test_links_planted_on_the_key_are_not_followed(self):
        with tempfile.TemporaryDirectory() as td:
            key, target = Path(td) / "usb", Path(td) / "secret"
            (key / ".c3vp-portrait").mkdir(parents=True)
            target.write_text("intact")
            os.symlink(target, key / ".c3vp-portrait" / ".essai")
            writer = rotator.KeyWriter(key)
            with mock.patch.object(rotator.KeyWriter, "_unit", mock.AsyncMock(return_value=True)):
                self.assertTrue(asyncio.run(writer.open()))
                self.assertEqual(target.read_text(), "intact")
                (key / ".c3vp-portrait").rmdir()
                os.symlink(Path(td), key / ".c3vp-portrait")
                self.assertFalse(asyncio.run(rotator.KeyWriter(key).open()))

    def test_card_is_the_fallback_when_the_key_cannot_be_written(self):
        with tempfile.TemporaryDirectory() as td:
            job = rotator.Rotator(Path(td) / "sd", root=Path(td) / "absente" / "usb")
            written = []

            async def produce(src, dst, turn, info):
                written.append(dst)

            job._produce = produce
            info = {"width": 1080, "height": 1920, "duration": 5.0}
            with mock.patch("c3vp.rotator.inspect", return_value=info), \
                    mock.patch("c3vp.rotator.RESERVE", 0), \
                    mock.patch.object(rotator.KeyWriter, "_unit", mock.AsyncMock(return_value=False)):
                asyncio.run(job._convert(Path(td) / "a.mp4", job.out_dir / "x.mp4", RIGHT))
            self.assertEqual(written, [job.out_dir / "x.mp4"])

    def test_never_asks_for_the_hardware_decoder(self):
        for hardware in (True, False):
            args = rotator.command(Path("a.mp4"), Path("b.part"), RIGHT, {"width": 1080, "height": 1920}, hardware)
            self.assertNotIn("h264_v4l2m2m", args[:args.index("-i")])
            self.assertNotIn("-hwaccel", args)

    def test_bitrate_follows_the_size_shown(self):
        self.assertEqual(rotator.video_bitrate(1080, 1920), 8_000_000)
        self.assertLess(rotator.video_bitrate(1920, 1080), 3_000_000)   # paysage : petite image

    @unittest.skipUnless(os.name == "nt" and shutil.which("ffmpeg"), "essai ffmpeg sur le poste de dev")
    def test_real_conversion_matches_the_pictures(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "src.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=black:s=1080x1920:d=1",
                            "-f", "lavfi", "-i", "sine=d=1", "-vf", "drawbox=0:0:200:200:red:fill",
                            "-pix_fmt", "yuv420p", "-shortest", str(src)], check=True)
            for turn, corner in ((RIGHT, (50, 1030)), (LEFT, (1870, 50))):
                job = rotator.Rotator(Path(td) / "out")
                dst = Path(td) / f"{turn}.mp4"
                asyncio.run(job._convert(src, dst, turn))
                frame = Path(td) / f"{turn}.png"
                subprocess.run(["ffmpeg", "-v", "error", "-i", str(dst), "-frames:v", "1", str(frame)], check=True)
                with Image.open(frame) as im:
                    self.assertEqual(im.size, (1920, 1080))
                    r, g, b = im.convert("RGB").getpixel(corner)
                    self.assertTrue(r > 180 and g < 80, (turn, r, g, b))


class FakeRotator(rotator.Rotator):
    gate: asyncio.Event
    broken = False
    started: list

    async def _convert(self, src, dst, turn, on_key=True):
        self.started.append(src.name)
        self.sources.add(str(src))
        await self.gate.wait()
        if self.broken:
            raise rotator.ConversionError("illisible")
        self.key.folder.mkdir(exist_ok=True)
        (self.key.folder / dst.name).write_bytes(b"copie")


class PortraitEngineTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        base = Path(self.tmp.name)
        root = base / "usb"
        root.mkdir()
        for n in ("boucle.mp4", "film.mp4", "libre.mp4"):
            (root / n).write_bytes(b"x")
        store = Store(base / "state.json")
        store.settings.update(fade_s=0.0, orientation="portrait_right")
        store.set_standalone("boucle.mp4")
        store.add_binding({"key_code": 2, "key_name": "K2", "action": "video",
                           "target": "film.mp4", "label": "", "mute": False})
        self.player = FakePlayer(fake_duration=30)
        self.engine = Engine(store, self.player, root)
        self.engine.usb = True
        self.rot = self.engine.rotator
        self.rot.__class__ = FakeRotator
        self.rot.gate, self.rot.started, self.rot.sources = asyncio.Event(), [], set()
        patches = (mock.patch("c3vp.engine.ROTATION_CHECK_S", 0.05),
                   mock.patch("c3vp.system.lan_address", mock.AsyncMock(return_value=None)),
                   mock.patch("c3vp.system.wifi_client", mock.AsyncMock(return_value=False)),
                   mock.patch("c3vp.rotator.inspect",     # ffprobe est lent sur le Pi
                              return_value={"width": 1080, "height": 1920, "duration": 10.0}),
                   mock.patch("c3vp.engine.STAMP_DIR", base / "stamped"),
                   mock.patch("c3vp.engine.OVERLAY_DIR", base / "ov"))
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        await self.engine.start()

    async def asyncTearDown(self):
        await self.engine.stop()
        await self.player.stop()
        self.tmp.cleanup()

    async def until(self, cond, timeout=20.0):
        loop = asyncio.get_running_loop()
        end = loop.time() + timeout
        while loop.time() < end:
            if cond():
                return
            await asyncio.sleep(0.02)
        self.fail("condition non atteinte")

    async def test_player_is_unavailable_until_every_copy_is_ready(self):
        await self.until(lambda: self.engine.mode == "preparing" and self.rot.started)
        status = self.engine.status()
        self.assertTrue(status["preparing"])
        self.assertEqual([(i["path"], i["state"]) for i in status["conversion"]["items"]],
                         [("boucle.mp4", "active"), ("film.mp4", "waiting")])     # pas libre.mp4
        await self.until(lambda: any(e[0] == "banner" for e in self.player.log))
        await self.engine.key_down(2)                      # télécommande ignorée
        self.assertEqual(self.engine.mode, "preparing")
        self.rot.gate.set()
        await self.until(lambda: self.engine.mode == "standalone")
        self.assertIn(".c3vp-portrait", self.player.current)
        self.assertFalse(self.engine.status()["preparing"])
        self.assertIsNone(self.engine.status()["conversion"])
        await self.engine.key_down(2)
        await self.until(lambda: self.engine.mode == "manual")
        self.assertIn(".c3vp-portrait", self.player.current)

    async def test_round_trips_use_the_originals_and_the_matching_copies(self):
        original = lambda: str(self.engine.root.resolve() / "boucle.mp4")

        async def switch(value):
            self.engine.store.settings["orientation"] = value
            await self.engine.apply_orientation()

        self.rot.gate.set()
        await self.until(lambda: self.engine.mode == "standalone" and ".c3vp-portrait" in self.player.current)
        right = self.player.current
        await switch("landscape")
        await self.until(lambda: self.player.current == original())
        await switch("portrait_right")                      # copies gardées : immédiat
        await self.until(lambda: self.player.current == right)
        self.assertEqual(len(self.rot.started), 2)
        await switch("portrait_left")                       # autre sens : depuis l'original
        await self.until(lambda: self.engine.mode == "standalone" and len(self.rot.started) == 4
                         and ".c3vp-portrait" in self.player.current and self.player.current != right)
        self.assertEqual(self.rot.sources, {original(), str(self.engine.root.resolve() / "film.mp4")})
        await switch("portrait_right")
        (self.engine.root / "boucle.mp4").write_bytes(b"nouvelle version")   # remplacé sur la clé
        await self.until(lambda: len(self.rot.started) == 5)

    async def test_nothing_is_converted_before_the_direction_is_confirmed(self):
        try:
            import httpx
        except ImportError:
            self.skipTest("httpx absent")
        from c3vp.web import create_app
        await self.until(lambda: self.rot.started)
        self.engine.store.settings["orientation"] = "landscape"
        await self.engine.apply_orientation()
        await self.until(lambda: self.engine.mode == "standalone" and self.rot.active is None)
        done = len(self.rot.started)
        transport = httpx.ASGITransport(app=create_app(self.engine.store, self.engine))
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            answer = await client.put("/api/settings", json={"orientation": "portrait_left"})
            self.assertTrue(answer.json()["status"]["confirm"])
            await self.until(lambda: self.engine.mode == "confirm")
            await asyncio.sleep(0.3)
            self.assertEqual(len(self.rot.started), done)          # rien n'est converti
            self.assertFalse(self.engine.preparing)
            await self.engine.key_down(2)                          # télécommande ignorée
            self.assertEqual(self.engine.mode, "confirm")
            self.assertEqual((await client.post("/api/press", json={"key_code": 2})).status_code, 409)
            r = await client.put("/api/settings", json={"orientation_confirmed": True})
            self.assertEqual(r.status_code, 409)
            r = await client.post("/api/orientation/confirm")
            self.assertFalse(r.json()["status"]["confirm"])
        await self.until(lambda: self.engine.mode == "preparing" and len(self.rot.started) > done)

    async def test_web_refuses_changes_while_preparing(self):
        from fastapi.testclient import TestClient
        from c3vp.web import create_app
        await self.until(lambda: self.engine.preparing)
        client = TestClient(create_app(self.engine.store, self.engine),
                            base_url="http://127.0.0.1")       # sinon pris pour le portail captif
        self.assertEqual(client.get("/api/state").status_code, 200)
        for method, url, data in (("post", "/api/press", {"key_code": 2}),
                                  ("put", "/api/standalone", {"path": None}),
                                  ("put", "/api/settings", {"volume": 10})):
            self.assertEqual(getattr(client, method)(url, json=data).status_code, 409, url)

    async def test_back_to_landscape_cancels_and_plays_the_original(self):
        await self.until(lambda: self.rot.started)
        self.engine.store.settings["orientation"] = "landscape"
        await self.engine.apply_orientation()
        await self.until(lambda: self.rot.active is None and self.engine.mode == "standalone")
        self.assertTrue(self.player.current.endswith("boucle.mp4"))
        self.assertIsNone(self.engine.status()["conversion"])

    async def test_report_shows_on_tv_then_waits_for_acknowledgement(self):
        with mock.patch("c3vp.engine.REPORT_TV_S", 0.3):
            self.rot.broken = True
            self.rot.gate.set()
            await self.until(lambda: len(self.engine.status()["report"]) == 2
                             and self.engine.mode == "standalone")
            await self.until(lambda: not self.engine._report_showing)
        self.assertTrue(any(e[0] == "banner" and e[1].startswith("report-") for e in self.player.log))
        self.assertEqual(self.player.log[-1][0] if self.player.log[-1][0] == "banner_off" else
                         [e for e in self.player.log if e[0].startswith("banner")][-1][0], "banner_off")
        self.assertEqual(len(self.engine.status()["report"]), 2)        # pas encore acquitté
        self.assertEqual(len(Engine(self.engine.store, self.player, self.engine.root).report), 2)
        await self.engine.acknowledge_report()
        self.assertEqual(self.engine.status()["report"], [])

    async def test_a_conversion_that_stops_advancing_is_abandoned(self):
        # ffmpeg qui continue de rendre compte sans avancer
        script = "import time\nwhile True:\n print('out_time_us=5', flush=True)\n time.sleep(0.05)\n"
        job = rotator.Rotator(Path(self.tmp.name) / "x")
        with mock.patch("c3vp.rotator.STALL_S", 1):
            with self.assertRaises(rotator.ConversionError) as caught:
                await asyncio.wait_for(job._ffmpeg([sys.executable, "-c", script], 10), 20)
        self.assertEqual(caught.exception.code, "stalled")

    async def test_failure_is_reported_once_and_unlocks(self):
        self.rot.broken = True
        self.rot.gate.set()
        await self.until(lambda: len((self.engine.status()["conversion"] or {}).get("failed", [])) == 2)
        await self.until(lambda: self.engine.mode == "standalone")
        self.assertFalse(self.engine.preparing)
        # chacune a eu un second essai, pas davantage
        self.assertEqual(sorted(self.rot.started), ["boucle.mp4"] * 2 + ["film.mp4"] * 2)
        self.assertEqual(len(self.engine.report), 2)

    async def test_a_passing_failure_is_retried(self):
        convert, calls = FakeRotator._convert, []

        async def once_broken(job, src, dst, turn, on_key=True):
            calls.append(src.name)
            if calls.count(src.name) == 1:
                raise rotator.ConversionError("encodeur occupé")
            await convert(job, src, dst, turn, on_key)

        with mock.patch.object(FakeRotator, "_convert", once_broken):
            self.rot._cancel()                       # repartir avec la version capricieuse
            self.rot.gate.set()
            self.engine.sync_rotation()
            await self.until(lambda: not self.rot.pending())
        self.assertEqual(self.rot.failed, {})
        self.assertEqual(self.engine.report, [])

    async def test_a_copy_that_lacked_room_is_retried_after_a_deletion(self):
        convert, full = FakeRotator._convert, [True]

        async def no_room(job, src, dst, turn, on_key=True):
            if full[0]:
                raise OSError(28, "place insuffisante")
            await convert(job, src, dst, turn, on_key)

        with mock.patch.object(FakeRotator, "_convert", no_room):
            self.rot._cancel()
            self.rot.gate.set()
            self.engine.sync_rotation()
            await self.until(lambda: len(self.rot.failed) == 2)
            self.assertEqual(set(self.rot.failed.values()), {"space"})
            full[0] = False
            await self.engine.file_removed("libre.mp4")      # un fichier que rien n'utilise
            await self.until(lambda: not self.rot.pending() and not self.rot.failed)


if __name__ == "__main__":
    unittest.main()
