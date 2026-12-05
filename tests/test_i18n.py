"""Aucun texte de l'interface ni message du lecteur sans traduction anglaise."""
import ast
import json
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "c3vp"
STATIC = ROOT / "static"
# Identiques dans les deux langues
SAME = {"Tradeshow Video Player", "Crystal Trois", "Stand alone", "5 GHz",
        "FR", "EN", "drm", "auto-safe", "github_pat_...",
        "crystal-trois.com", "BOXPUT", "Minitel GPT", "M-TrackR", "Listen AI Pro", "Ideat-IA"}
PLACEHOLDER = re.compile(r"\{(\w+)\}")


def dictionary():
    source = (STATIC / "i18n.js").read_text(encoding="utf-8")
    return json.loads(source.split("/*JSON*/")[1].split("/*FIN*/")[0])


class PageTexts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.texts, self._skip = set(), 0

    def handle_starttag(self, tag, attrs):
        self._skip += tag in ("script", "style")
        for name, value in attrs:
            if name in ("title", "placeholder", "aria-label"):
                self.texts.add(value)

    def handle_endtag(self, tag):
        self._skip -= tag in ("script", "style")

    def handle_data(self, data):
        text = " ".join(data.split())
        if text and not self._skip:
            self.texts.add(text)


def samples(node):
    """Messages possibles d'une expression Python (parties variables : 42)."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.JoinedStr):
        return ["".join(v.value if isinstance(v, ast.Constant) else "42" for v in node.values)]
    if isinstance(node, ast.IfExp):
        return samples(node.body) + samples(node.orelse)
    if isinstance(node, ast.BoolOp):
        return [s for v in node.values for s in samples(v)]
    if isinstance(node, ast.BinOp):
        left, right = samples(node.left) or ["42"], samples(node.right) or ["42"]
        return [a + b for a in left for b in right]
    return []


def server_messages():
    found = set()
    for name in ("web", "config", "system", "media", "updater", "auth"):
        tree = ast.parse((ROOT / f"{name}.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            called = getattr(node.func, "id", getattr(node.func, "attr", ""))
            args = []
            if called == "HTTPException":
                args = node.args[1:2]
            elif called in ("ValueError", "RuntimeError", "KeyError", "LookupError", "log_step"):
                args = node.args[:1]
            elif called == "append" and getattr(node.func.value, "id", "") == "reasons":
                args = node.args[:1]
            elif called == "write_status":
                args = [k.value for k in node.keywords if k.arg == "error"]
            for arg in args:
                found.update(s for s in samples(arg) if re.search("[a-z]{3}", s))
    return found


def pattern(key):
    parts = PLACEHOLDER.split(key)
    return re.compile("".join("[\\s\\S]*?" if i % 2 else re.escape(p) for i, p in enumerate(parts)) + r"\Z")


class TranslationTest(unittest.TestCase):
    def test_page(self):
        page = PageTexts()
        for name in ("index.html", "fiche.html"):
            page.feed((STATIC / name).read_text(encoding="utf-8"))
        missing = {s for s in page.texts - SAME - set(dictionary()["ui"]) if re.search("[A-Za-z]{2}", s)}
        self.assertEqual(missing, set())

    def test_script(self):
        source = "".join((STATIC / n).read_text(encoding="utf-8") for n in ("app.js", "fiche.js"))
        keys = set(re.findall(r'\bt\("((?:[^"\\]|\\.)*)"', source))
        keys |= {k.replace("\\'", "'") for k in re.findall(r"\bt\('((?:[^'\\]|\\.)*)'", source)}
        self.assertGreater(len(keys), 60)
        self.assertEqual(keys - set(dictionary()["ui"]), set())

    def test_server_messages(self):
        patterns = [pattern(key) for key in dictionary()["server"]]
        messages = server_messages()
        self.assertGreater(len(messages), 30)
        self.assertEqual({m for m in messages if not any(p.match(m) for p in patterns)}, set())

    def test_placeholders_match(self):
        for section in dictionary().values():
            for fr, en in section.items():
                self.assertEqual(set(PLACEHOLDER.findall(fr)), set(PLACEHOLDER.findall(en)), fr)


if __name__ == "__main__":
    unittest.main()
