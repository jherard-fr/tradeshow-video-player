"""Tests du module de mise à jour (rotation et retour arrière simulés)."""
import io
import os
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from c3vp import updater


def make_archive(path: Path, version: str, top: str = "owner-repo-abc123"):
    with tarfile.open(path, "w:gz") as tar:
        def add(name, data):
            info = tarfile.TarInfo(f"{top}/{name}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        add("c3vp/__init__.py", f'__version__ = "{version}"\n'.encode())
        add("README.md", b"x")


def symlinks_ok() -> bool:
    with tempfile.TemporaryDirectory() as td:
        try:
            os.symlink(td, Path(td) / "l")
            return True
        except (OSError, NotImplementedError):
            return False


class NotesTest(unittest.TestCase):
    def test_notes_cover_every_newer_release(self):
        releases = [{"tag_name": "v0.3.0", "body": "C"}, {"tag_name": "v0.2.5", "body": "B"},
                    {"tag_name": "v0.2.1", "body": "déjà là"}, {"tag_name": "v0.4.0", "draft": True},
                    {"tag_name": "essai", "body": "x"}]
        self.assertEqual(updater.release_notes(releases, (0, 2, 1)),
                         "Version 0.3.0\nC\n\nVersion 0.2.5\nB")


class FailureDetailTest(unittest.TestCase):
    def test_failing_test_shown_rather_than_trailing_warnings(self):
        out = ("..F.\n" + "=" * 70 + "\nFAIL: test_x (tests.test_a.T.test_x)\n" + "-" * 70 +
               "\nTraceback (most recent call last):\nAssertionError: 1 != 2\n\n" + "=" * 70 +
               "\nERROR: test_y (tests.test_a.T.test_y)\n" + "-" * 70 + "\nBoom\n\n" + "-" * 70 +
               "\nRan 4 tests in 1.0s\n\nFAILED (failures=1, errors=1)\n" +
               "RuntimeWarning: coroutine never awaited\n" * 40)
        detail = updater.failure_detail(out)
        self.assertIn("FAIL: test_x", detail)
        self.assertIn("AssertionError: 1 != 2", detail)
        self.assertNotIn("test_y", detail)
        self.assertNotIn("RuntimeWarning", detail)
        self.assertTrue(detail.endswith("FAILED (failures=1, errors=1)"))

    def test_other_commands_keep_the_end(self):
        self.assertEqual(updater.failure_detail("a" * 900 + "fin"), ("a" * 900 + "fin")[-800:])


class VersionTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(updater.parse_version("v1.2.10"), (1, 2, 10))
        self.assertIsNone(updater.parse_version("main"))
        self.assertGreater(updater.parse_version("0.10.0"), updater.parse_version("0.9.9"))

    def test_extract_strips_top_dir(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            with mock.patch.object(updater, "RELEASES", td):
                make_archive(td / "a.tar.gz", "9.9.9")
                updater._extract(td / "a.tar.gz", td / "out")
                self.assertEqual(updater._version_of(td / "out"), "9.9.9")

    def test_version_number_cannot_name_another_folder(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            with mock.patch.object(updater, "RELEASES", td):
                for n, bad in enumerate(("../../etc", "1.2.3/../..", "..", "1.2", " 1.2.3")):
                    make_archive(td / f"{n}.tar.gz", bad)
                    updater._extract(td / f"{n}.tar.gz", td / f"out{n}")
                    with self.assertRaises(RuntimeError, msg=bad):
                        updater._version_of(td / f"out{n}")

    def test_extract_rejects_traversal(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            with tarfile.open(td / "bad.tar.gz", "w:gz") as tar:
                info = tarfile.TarInfo("../evil.txt")
                info.size = 1
                tar.addfile(info, io.BytesIO(b"x"))
            with mock.patch.object(updater, "RELEASES", td):
                with self.assertRaises(Exception):
                    updater._extract(td / "bad.tar.gz", td / "out")
            self.assertFalse((td.parent / "evil.txt").exists())


@unittest.skipUnless(os.name == "posix" and symlinks_ok(), "rotation testée sous Linux uniquement")
class RotationTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        base = Path(self.td.name)
        rel = base / "releases"
        (rel / "0.1.0" / "c3vp").mkdir(parents=True)
        (rel / "0.1.0" / "c3vp" / "__init__.py").write_text('__version__ = "0.1.0"\n')
        os.symlink(rel / "0.1.0", base / "current")
        self.patches = [
            mock.patch.object(updater, "BASE", base), mock.patch.object(updater, "RELEASES", rel),
            mock.patch.object(updater, "CURRENT", base / "current"),
            mock.patch.object(updater, "PREVIOUS", base / "previous"),
            mock.patch.object(updater, "STATUS_FILE", base / "status.json"),
            mock.patch.object(updater, "selftest", lambda d: None),
            mock.patch.object(updater, "_restart", lambda: None),
            mock.patch.object(updater, "_run", lambda *a, **k: ""),
        ]
        for p in self.patches:
            p.start()
        self.base, self.rel = base, rel
        make_archive(base / "new.tar.gz", "0.2.0")

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.td.cleanup()

    def test_install_ok(self):
        with mock.patch.object(updater, "_health", lambda v, w=90: True):
            self.assertTrue(updater.install(str(self.base / "new.tar.gz")))
        self.assertTrue(os.path.realpath(self.base / "current").endswith("0.2.0"))
        self.assertTrue(os.path.realpath(self.base / "previous").endswith("0.1.0"))
        self.assertEqual(updater.read_status()["state"], "done")

    def test_failed_health_rolls_back(self):
        calls = []
        def health(v, w=90):
            calls.append(v)
            return v == "0.1.0"
        with mock.patch.object(updater, "_health", health):
            self.assertFalse(updater.install(str(self.base / "new.tar.gz")))
        self.assertTrue(os.path.realpath(self.base / "current").endswith("0.1.0"))
        self.assertEqual(updater.read_status()["state"], "rolled_back")
        self.assertEqual(calls, ["0.2.0", "0.1.0"])

    def test_failed_selftest_keeps_current(self):
        def bad(d):
            raise RuntimeError("tests en échec")
        with mock.patch.object(updater, "selftest", bad):
            self.assertFalse(updater.install(str(self.base / "new.tar.gz")))
        self.assertTrue(os.path.realpath(self.base / "current").endswith("0.1.0"))
        self.assertEqual(updater.read_status()["state"], "error")


if __name__ == "__main__":
    unittest.main()
