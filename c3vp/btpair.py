"""Appairage d'une télécommande Bluetooth, dans une session bluetoothctl tenue
ouverte : la recherche reste active (sinon l'appareil trouvé est oublié) et
chaque étape se termine dès que sa réponse arrive.

Essai direct sur le Pi, la télécommande en mode appairage :
    sudo -u c3vp python3 -m c3vp.btpair NOM_OU_ADRESSE"""
from __future__ import annotations

import asyncio
import re
import sys
from typing import Callable

ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]|[\x00-\x08\x0b-\x1f]")
MAC = r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}"

SEARCH_S, PAIR_S, STEP_S = 30, 35, 15
PAIR_TRIES, RETRY_SEARCH_S = 4, 20


class Session:
    def __init__(self, command: tuple[str, ...] = ("bluetoothctl",)):
        self.command = command
        self.text = ""
        self.proc: asyncio.subprocess.Process | None = None
        self._reader: asyncio.Task | None = None
        self._more = asyncio.Event()

    async def __aenter__(self):
        self.proc = await asyncio.create_subprocess_exec(
            *self.command, stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        self._reader = asyncio.create_task(self._read())
        await asyncio.sleep(1)
        return self

    async def __aexit__(self, *exc):
        try:
            self.send("scan off")
            self.send("quit")
            await asyncio.wait_for(self.proc.wait(), 4)
        except (asyncio.TimeoutError, OSError):
            self.proc.kill()
        self._reader.cancel()

    async def _read(self):
        while True:
            chunk = await self.proc.stdout.read(4096)
            if not chunk:
                return
            self.text += ANSI.sub("", chunk.decode(errors="replace"))
            self._more.set()

    def send(self, line: str) -> int:
        """Envoie une commande ; renvoie le repère à partir duquel lire."""
        mark = len(self.text)
        self.proc.stdin.write((line + "\n").encode())
        return mark

    async def expect(self, pattern: str, mark: int, timeout: float) -> re.Match | None:
        loop = asyncio.get_running_loop()
        end = loop.time() + timeout
        answered: set[int] = set()
        while True:
            m = re.search(pattern, self.text[mark:], re.I)
            if m:
                return m
            for q in re.finditer(r"\(yes/no\)", self.text[mark:]):   # confirmation demandée
                if q.start() not in answered:
                    answered.add(q.start())
                    self.proc.stdin.write(b"yes\n")
            left = end - loop.time()
            if left <= 0:
                return None
            self._more.clear()
            try:
                await asyncio.wait_for(self._more.wait(), min(left, 0.5))
            except asyncio.TimeoutError:
                pass

    async def info(self, mac: str) -> dict:
        mark = self.send(f"info {mac}")
        found = await self.expect(r"Connected: (yes|no)|not available", mark, 6)
        if not found or "not available" in found.group(0).lower():
            return {}
        await asyncio.sleep(0.2)
        block = self.text[mark:]
        out = {k: bool(re.search(rf"{k}: yes", block)) for k in ("Paired", "Trusted", "Connected")}
        name = re.search(r"Name: (.+)", block)
        out["name"] = name.group(1).strip() if name else mac
        return out


async def pair(mac: str, report: Callable[[str, str], None],
               command: tuple[str, ...] = ("bluetoothctl",)) -> dict:
    """Appaire, autorise puis connecte. report(étape, détail) à chaque étape :
    searching, pairing, connecting, done, failed."""
    async with Session(command) as s:
        for line in ("power on", "agent off", "agent NoInputNoOutput", "default-agent"):
            s.send(line)
            await asyncio.sleep(0.4)
        info = await s.info(mac)
        if info.get("Paired") and not info.get("Connected"):
            s.send(f"remove {mac}")       # ancien appairage devenu inutile
            await asyncio.sleep(1.5)
            info = {}
        report("searching", info.get("name", ""))
        s.send("scan on")
        loop = asyncio.get_running_loop()
        end = loop.time() + SEARCH_S
        while not info and loop.time() < end:
            await asyncio.sleep(1.5)
            info = await s.info(mac)
        if not info:
            report("failed", "not found")
            return {"ok": False, "reason": "not found", "log": s.text[-3000:]}
        name = info["name"]
        reason = ""
        for attempt in range(1, PAIR_TRIES + 1):
            if info.get("Paired"):
                break
            report("pairing", name)
            mark = s.send(f"pair {mac}")
            m = await s.expect(r"Pairing successful|AlreadyExists|Failed to pair: ([\w.]+)|not available",
                               mark, PAIR_S)
            if m and m.group(0).lower().startswith(("pairing", "already")):
                break
            reason = (m.group(1) or m.group(0)) if m else "timeout"
            info = await s.info(mac)
            if info.get("Paired") or attempt == PAIR_TRIES:
                break
            # Échec passager (fréquent en Bluetooth basse consommation) :
            # on repart d'un appareil fraîchement trouvé
            s.send(f"disconnect {mac}")
            await asyncio.sleep(1)
            s.send(f"remove {mac}")
            await asyncio.sleep(1.5)
            info = {}
            end = loop.time() + RETRY_SEARCH_S
            while not info and loop.time() < end:
                await asyncio.sleep(1.5)
                info = await s.info(mac)
            if not info:
                break
        if not (await s.info(mac)).get("Paired"):
            report("failed", name)
            return {"ok": False, "reason": reason or "not paired", "log": s.text[-3000:]}
        report("connecting", name)
        mark = s.send(f"trust {mac}")
        await s.expect(r"trust succeeded|Failed to set", mark, STEP_S)
        if not (await s.info(mac)).get("Connected"):
            mark = s.send(f"connect {mac}")
            await s.expect(r"Connection successful|Failed to connect", mark, STEP_S)
        final = await s.info(mac)
        ok = bool(final.get("Paired"))
        report("done" if ok else "failed", name)
        return {"ok": ok, "reason": "" if ok else "not paired", "log": s.text[-3000:]}


async def find(name: str, wait_s: float) -> str | None:
    """Adresse du premier appareil dont le nom contient `name` (essai manuel)."""
    async with Session() as s:
        s.send("scan on")
        m = await s.expect(rf"Device ({MAC}) [^\n]*{re.escape(name)}", 0, wait_s)
        if not m:
            mark = s.send("devices")
            m = await s.expect(rf"Device ({MAC}) [^\n]*{re.escape(name)}", mark, 3)
        return m.group(1) if m else None


async def _main(target: str):
    if not re.fullmatch(MAC, target, re.I):
        print("recherche de", target, flush=True)
        target = await find(target, 600)
        if not target:
            print("aucun appareil de ce nom")
            return
    print("appareil", target, flush=True)
    result = await pair(target, lambda step, detail: print("étape", step, detail, flush=True))
    print(result["ok"], result["reason"])
    print(result["log"])


if __name__ == "__main__":
    asyncio.run(_main(sys.argv[1]))
