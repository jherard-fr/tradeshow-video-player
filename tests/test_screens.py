"""Écran d'attente selon la connexion, et appairage Bluetooth."""
import asyncio
import sys
import tempfile
import unittest
from pathlib import Path

from c3vp import btpair, screens
from c3vp.config import LOGO_SCREEN

CARD = {"ssid": "Lecteur-AB12", "password": "abcdefgh23"}


def texts(items):
    return " ".join(i[1] for i in items if i[0] == "text")


def codes(items):
    return [i[1] for i in items if i[0] == "qr"]


class LayoutTest(unittest.TestCase):
    def test_new_player_waits_for_a_connection(self):
        _, items = screens.layout(True, CARD, False, "10.42.0.1")
        self.assertTrue(codes(items)[0].startswith("WIFI:"))
        self.assertIn("abcdefgh23", texts(items))

    def test_phone_on_wifi_gets_the_page_code(self):
        _, items = screens.layout(True, CARD, True, "192.168.1.20")
        self.assertEqual(codes(items), ["http://10.42.0.1"])
        self.assertIn("connected over Wi-Fi", texts(items))
        self.assertNotIn("abcdefgh23", texts(items))

    def test_cable_gets_the_lan_page_code(self):
        _, items = screens.layout(True, CARD, False, "192.168.1.20")
        self.assertEqual(codes(items), ["http://192.168.1.20"])
        self.assertIn("cable detected", texts(items))

    def test_configured_player_never_shows_the_password(self):
        base, items = screens.layout(False, None, False, "192.168.1.20")
        self.assertEqual(base, LOGO_SCREEN)
        self.assertEqual(codes(items), [])
        self.assertEqual(screens.layout(False, None, False, None), (LOGO_SCREEN, []))

    def test_render(self):
        with tempfile.TemporaryDirectory() as td:
            out = screens.render(*screens.layout(True, CARD, False, "10.42.0.1"), Path(td))
            self.assertTrue(out.is_file())
            self.assertEqual(screens.render(LOGO_SCREEN, [], Path(td)), LOGO_SCREEN)


FAKE = r'''
import sys
paired, tries = False, 0
def say(t): print(t, flush=True)
for line in sys.stdin:
    cmd = line.split()
    if not cmd: continue
    if cmd[0] == "info":
        say("Device X\n\tName: Remote\n\tPaired: %s\n\tTrusted: no\n\tConnected: %s" % (("yes",)*2 if paired else ("no", "no")))
    elif cmd[0] == "pair":
        tries += 1
        if tries == 1: say("Failed to pair: org.bluez.Error.ConnectionAttemptFailed")
        else: paired = True; say("Pairing successful")
    elif cmd[0] == "trust": say("Changing trust succeeded")
    elif cmd[0] == "connect": say("Connection successful")
    elif cmd[0] == "quit": break
'''


class PairingTest(unittest.IsolatedAsyncioTestCase):
    async def test_retries_after_a_passing_failure(self):
        with tempfile.TemporaryDirectory() as td:
            fake = Path(td) / "fake.py"
            fake.write_text(FAKE, encoding="utf-8")
            steps = []
            result = await asyncio.wait_for(btpair.pair(
                "AA:BB:CC:DD:EE:01", lambda s, n: steps.append(s), command=(sys.executable, str(fake))), 40)
        self.assertTrue(result["ok"], result)
        self.assertEqual(steps, ["searching", "pairing", "pairing", "connecting", "done"])


if __name__ == "__main__":
    unittest.main()
