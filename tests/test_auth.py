"""Mot de passe facultatif de l'administration."""
import asyncio
import tempfile
import unittest
from pathlib import Path

from c3vp.auth import Auth
from c3vp.config import Store
from c3vp.engine import Engine
from c3vp.player import FakePlayer

try:
    import httpx
except ImportError:  # sur le Pi, l'autotest de mise à jour s'en passe
    httpx = None


class AuthTest(unittest.TestCase):
    def test_password_and_sessions(self):
        with tempfile.TemporaryDirectory() as td:
            auth = Auth(Path(td) / "auth.json")
            self.assertFalse(auth.is_set())
            with self.assertRaises(ValueError):
                auth.set_password("abc")
            auth.set_password("secret-1")
            self.assertNotIn("secret-1", auth.path.read_text(encoding="utf-8"))
            self.assertTrue(auth.check("secret-1"))
            self.assertFalse(auth.check("secret-2"))
            token = auth.make_token()
            self.assertTrue(auth.valid_token(token))
            self.assertFalse(auth.valid_token(token + "0"))
            self.assertFalse(auth.valid_token("9999999999.abc"))
            auth.set_password("secret-2")
            self.assertFalse(auth.valid_token(token))
            auth.path.write_text("abîmé", encoding="utf-8")
            self.assertTrue(auth.is_set())
            self.assertFalse(auth.check("secret-2"))
            self.assertFalse(auth.valid_token(token))


@unittest.skipIf(httpx is None, "httpx absent")
class AuthWebTest(unittest.IsolatedAsyncioTestCase):
    async def test_other_sites_and_huge_requests_are_refused(self):
        from c3vp.web import create_app
        with tempfile.TemporaryDirectory() as td:
            engine = Engine(Store(Path(td) / "state.json"), FakePlayer(), Path(td))
            app = create_app(engine.store, engine)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1") as c:
                for headers in ({"Origin": "http://evil.example"}, {"Origin": "null"},
                                {"Sec-Fetch-Site": "cross-site"}):
                    r = await c.post("/api/control/pause", headers=headers)
                    self.assertEqual(r.status_code, 403, headers)
                r = await c.post("/api/control/pause", headers={"Origin": "http://127.0.0.1"})
                self.assertEqual(r.status_code, 200)
                self.assertEqual((await c.get("/api/state", headers={"Origin": "http://evil.example"})).status_code, 200)
                m = (await c.get("/api/monitor")).json()
                self.assertEqual(set(m), {"cpu", "temp", "warm", "card", "key"})
                # Pas « total > libre » : l'autotest du Pi tourne dans /tmp, un
                # disque en mémoire qui peut être entièrement vide
                self.assertGreater(m["card"]["total"], 0)
                self.assertGreaterEqual(m["card"]["total"], m["card"]["free"])
                r = await c.post("/api/auth/login", content=b'{"password": "' + b"x" * 70000 + b'"}')
                self.assertEqual(r.status_code, 413)

    async def test_protection(self):
        from c3vp.web import create_app
        with tempfile.TemporaryDirectory() as td:
            engine = Engine(Store(Path(td) / "state.json"), FakePlayer(), Path(td))
            app = create_app(engine.store, engine)

            def client():
                return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1")

            async with client() as owner, client() as other:
                self.assertEqual((await other.get("/api/state")).status_code, 200)   # aucun par défaut
                r = await owner.put("/api/auth/password", json={"password": "secret-1"})
                self.assertEqual(r.status_code, 200)
                self.assertEqual((await owner.get("/api/state")).status_code, 200)
                for method, url in (("GET", "/api/state"), ("GET", "/api/events"), ("GET", "/api/monitor"),
                                    ("PUT", "/api/auth/password"), ("POST", "/api/update/apply"),
                                    ("POST", "/api/system/poweroff")):
                    self.assertEqual((await other.request(method, url, json={})).status_code, 401, url)
                self.assertEqual((await other.get("/api/health")).status_code, 200)   # mises à jour
                r = await owner.put("/api/auth/password", json={"current": "faux", "password": ""})
                self.assertEqual(r.status_code, 403)
                r = await other.post("/api/auth/login", json={"password": "secret-1"})
                self.assertEqual(r.status_code, 200)
                self.assertEqual((await other.get("/api/state")).status_code, 200)
                # Host falsifié : le chemin protégé reste protégé
                async with client() as stranger:
                    for host in ("x?.local", "x#.local", "x/..?.local"):
                        r = await stranger.get("/api/state", headers={"Host": host})
                        self.assertEqual(r.status_code, 400, host)
                # Essais simultanés : la limite compte aussi
                answers = await asyncio.gather(*[other.post("/api/auth/login", json={"password": "faux"})
                                                 for _ in range(20)])
                self.assertLessEqual(sum(a.status_code == 403 for a in answers), 5)
                r = await other.post("/api/auth/login", json={"password": "secret-1"})
                self.assertEqual(r.status_code, 429)


if __name__ == "__main__":
    unittest.main()
