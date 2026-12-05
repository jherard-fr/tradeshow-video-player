"""L'interface web doit répondre même si le lecteur vidéo ne démarre pas."""
import asyncio
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from unittest import mock
from pathlib import Path

from c3vp.config import Store
from c3vp.engine import Engine
from c3vp.player import FakePlayer

try:
    import httpx  # noqa: F401
    HAVE_HTTPX = True
except ImportError:  # sur le Pi, l'autotest de mise à jour s'en passe
    HAVE_HTTPX = False


class BrokenPlayer(FakePlayer):
    async def start(self, settings):
        await asyncio.sleep(0.05)
        raise RuntimeError("mpv refuse une option")

    async def load(self, *a, **k):
        return False


@unittest.skipUnless(HAVE_HTTPX, "httpx absent")
class WebTest(unittest.IsolatedAsyncioTestCase):
    async def test_health_answers_when_player_broken(self):
        import httpx
        from c3vp.web import create_app
        with tempfile.TemporaryDirectory() as td:
            store = Store(Path(td) / "state.json")
            engine = Engine(store, BrokenPlayer(), Path(td))
            app = create_app(store, engine)
            start = asyncio.create_task(engine.start())  # comme __main__ : en arrière-plan
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as c:
                r = await c.get("/api/health")
                self.assertEqual(r.status_code, 200)
                self.assertTrue(r.json()["ok"])
                r = await c.get("/api/state")
                self.assertEqual(r.status_code, 200)
            with self.assertRaises(RuntimeError):
                await start

class PortalTest(unittest.TestCase):
    def test_only_foreign_names_are_redirected(self):
        from c3vp.web import is_portal_probe
        for host in ("10.42.0.1", "192.168.1.50", "192.168.1.50:80", "[fe80::1]:80",
                     "crystal-player.local", "player.lan", "localhost:8080", ""):
            self.assertFalse(is_portal_probe(host), host)
        for host in ("captive.apple.com", "connectivitycheck.gstatic.com", "www.msftconnecttest.com:80"):
            self.assertTrue(is_portal_probe(host), host)


    def test_connectivity_checks_are_told_the_network_works(self):
        from c3vp.web import connectivity_answer
        self.assertIn(b"Success", connectivity_answer("/hotspot-detect.html").body)
        self.assertEqual(connectivity_answer("/generate_204").status_code, 204)
        self.assertEqual(connectivity_answer("/connecttest.txt").body, b"Microsoft Connect Test")
        self.assertIsNone(connectivity_answer("/"))


@unittest.skipUnless(HAVE_HTTPX, "httpx absent")
class ScanProgressTest(unittest.IsolatedAsyncioTestCase):
    async def test_scan_reports_progress_then_clears_it(self):
        from c3vp import media
        from c3vp.web import create_app
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for name in ("a.mp4", "b.mp4", "c.png"):
                (root / name).write_bytes(b"x")
            engine = Engine(Store(root / "state.json"), FakePlayer(), root)
            engine.usb = True
            app = create_app(engine.store, engine)
            seen = []
            listing = {"videos": [{"path": "a.mp4", "name": "a.mp4"}, {"path": "b.mp4", "name": "b.mp4"}],
                       "images": [{"path": "c.png", "name": "c.png"}]}
            with mock.patch.object(media, "scan", return_value=listing), \
                    mock.patch.object(media, "thumbnail", return_value=None), \
                    mock.patch.object(media.Prober, "probe", return_value={"ok": True}):
                original = engine.notify

                def spy():
                    seen.append(app.state.progress())
                    original()

                engine.notify = spy
                await app.state.do_scan()
            self.assertIn({"done": 2, "total": 3}, seen)
            self.assertIsNone(seen[-1])


@unittest.skipIf(sys.platform == "win32", "signaux POSIX")
class ShutdownTest(unittest.TestCase):
    def test_stops_quickly_with_a_page_still_connected(self):
        """Redémarrage lors d'une mise à jour, interface ouverte sur un téléphone."""
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        with tempfile.TemporaryDirectory() as td:
            env = dict(os.environ, C3VP_PLAYER="fake", C3VP_PORT=str(port), C3VP_DATA=td + "/data",
                       C3VP_MEDIA=td + "/usb", C3VP_RUN=td + "/run")
            root = Path(__file__).resolve().parent.parent
            proc = subprocess.Popen([sys.executable, "-m", "c3vp"], cwd=root, env=env,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                url = f"http://127.0.0.1:{port}/api/"
                for _ in range(150):
                    try:
                        urllib.request.urlopen(url + "health", timeout=1).close()
                        break
                    except OSError:
                        time.sleep(0.1)
                page = urllib.request.urlopen(url + "events", timeout=5)
                page.readline()
                proc.send_signal(signal.SIGTERM)
                proc.wait(timeout=12)
                page.close()
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()


if __name__ == "__main__":
    unittest.main()
