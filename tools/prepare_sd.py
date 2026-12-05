"""Prépare les fichiers d'une carte SD qui installe le lecteur toute seule.

    python tools/prepare_sd.py files DOSSIER --pubkey CLE.pub [--ref v0.1.1]
        génère user-data et network-config (à passer à Raspberry Pi Imager)
        et le dossier c3vp/ (à copier sur la partition « bootfs » après écriture)

Le mot de passe du hotspot est tiré au hasard et noté dans
acces-carte.local.txt à la racine du projet (exclu de Git).
"""
import argparse
import base64
import secrets
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SSID = "Crystal-Trois-Player"
HOST = "crystal-player"
USER = "crystal"

SERVICE = """[Unit]
Description=Installation initiale du Tradeshow Video Player
Wants=network-online.target
After=network-online.target
StartLimitIntervalSec=0

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/c3vp-firstinstall
TimeoutStartSec=infinity
Restart=on-failure
RestartSec=60

[Install]
WantedBy=multi-user.target
"""

NETWORK = """network:
  version: 2
  ethernets:
    eth0:
      dhcp4: true
      optional: true
"""


def user_data(pubkey: str, script: bytes) -> str:
    b64 = lambda data: base64.b64encode(data).decode()
    return f"""#cloud-config
hostname: {HOST}
manage_etc_hosts: true
timezone: Europe/Paris
keyboard:
  model: pc105
  layout: fr
users:
  - name: {USER}
    gecos: Maintenance
    groups: users,adm,sudo
    shell: /bin/bash
    lock_passwd: true
    sudo: ALL=(ALL) NOPASSWD:ALL
    ssh_authorized_keys:
      - {pubkey}
enable_ssh: true
ssh_pwauth: false
write_files:
  - path: /usr/local/sbin/c3vp-firstinstall
    permissions: '0755'
    encoding: b64
    content: {b64(script)}
  - path: /etc/systemd/system/c3vp-firstinstall.service
    permissions: '0644'
    encoding: b64
    content: {b64(SERVICE.encode())}
runcmd:
  - [systemctl, daemon-reload]
  - [systemctl, enable, c3vp-firstinstall.service]
  - [systemctl, start, --no-block, c3vp-firstinstall.service]
"""


def write(path: Path, text: str):
    path.write_bytes(text.replace("\r\n", "\n").encode("utf-8"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["files"])
    ap.add_argument("out", type=Path)
    ap.add_argument("--pubkey", type=Path, required=True)
    ap.add_argument("--ref", default="HEAD", help="version Git à installer")
    args = ap.parse_args()

    payload = args.out / "c3vp"
    payload.mkdir(parents=True, exist_ok=True)
    script = (ROOT / "tools/sd/firstinstall.sh").read_bytes().replace(b"\r\n", b"\n")
    write(args.out / "user-data", user_data(args.pubkey.read_text().strip(), script))
    write(args.out / "network-config", NETWORK)
    subprocess.run(["git", "-C", str(ROOT), "-c", "core.autocrlf=false", "archive",
                    "--format=tar.gz", "-o", str((payload / "app.tar.gz").resolve()), args.ref],
                   check=True)

    password = "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(10))
    write(payload / "hotspot.txt", password + "\n")
    (ROOT / "acces-carte.local.txt").write_text(
        "Tradeshow Video Player - accès (fichier local, jamais publié)\n\n"
        f"Wi-Fi du lecteur   : {SSID}\n"
        f"Mot de passe Wi-Fi : {password}\n"
        "Interface web      : http://10.42.0.1\n\n"
        f"Maintenance SSH    : ssh -i $HOME\\.ssh\\c3vp_pi {USER}@{HOST}.local\n"
        "                     (par câble Ethernet ; via le Wi-Fi du lecteur : "
        f"{USER}@10.42.0.1)\n", encoding="utf-8")
    print(f"Fichiers prêts dans {args.out}")


if __name__ == "__main__":
    main()
