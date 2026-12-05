#!/usr/bin/env bash
# Fabrique une image de carte SD prête à l'emploi à partir de Raspberry Pi OS
# Lite 64 bits : à écrire avec Raspberry Pi Imager, sans réglage ni réseau.
# À lancer en root sur une machine Linux arm64 (voir .github/workflows/image.yml).
#   sudo bash tools/image/build.sh DOSSIER_DE_SORTIE
set -euo pipefail

BASE_URL=https://downloads.raspberrypi.com/raspios_lite_arm64/images/raspios_lite_arm64-2026-12-05/2026-12-05-raspios-trixie-arm64-lite.img.xz
BASE_SHA=995fcc1c74bc91003f861cc381847328ac2f9718bf9b3bcf972dbb11862f1a2b
GROW=1600M      # place pour mpv, ffmpeg et leurs dépendances

[[ $EUID -eq 0 ]] || { echo "À lancer avec sudo"; exit 1; }
[[ $(uname -m) == aarch64 ]] || { echo "Machine arm64 requise"; exit 1; }
# Montages isolés : aucun service de la machine ne garde l'image occupée
if [[ -z "${C3VP_PRIVATE:-}" ]]; then
  exec env C3VP_PRIVATE=1 unshare --mount --propagation private bash "${BASH_SOURCE[0]}" "$@"
fi
SRC=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
OUT=$(mkdir -p "$1" && cd "$1" && pwd)
VER=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$SRC/c3vp/__init__.py")
NAME=tradeshow-video-player-$VER.img
IMG=$OUT/$NAME
MNT=$(mktemp -d)
LOOP=""

cleanup() {
  set +e
  mountpoint -q "$MNT" && umount -R "$MNT"
  [[ -n "$LOOP" ]] && losetup -d "$LOOP"
}
trap cleanup EXIT

echo "== Image officielle"
curl -sfL -A c3vp-image -o "$OUT/base.img.xz" "$BASE_URL"
echo "$BASE_SHA  $OUT/base.img.xz" | sha256sum -c -
xz -dc "$OUT/base.img.xz" > "$IMG"; rm "$OUT/base.img.xz"

echo "== Agrandissement et montage"
truncate -s "+$GROW" "$IMG"
parted -s "$IMG" resizepart 2 100%
LOOP=$(losetup -Pf --show "$IMG")
e2fsck -pf "${LOOP}p2" || [[ $? -le 1 ]]
resize2fs "${LOOP}p2"
mount "${LOOP}p2" "$MNT"
mount "${LOOP}p1" "$MNT/boot/firmware"
mount -t proc proc "$MNT/proc"
mount -t sysfs sys "$MNT/sys"
mount --rbind /dev "$MNT/dev"; mount --make-rslave "$MNT/dev"
mount -t tmpfs tmpfs "$MNT/run"
mount -t tmpfs tmpfs "$MNT/tmp"

echo "== État d'origine"
cat "$MNT/boot/firmware/cmdline.txt"; echo
ls "$MNT/boot/firmware" | tr '\n' ' '; echo
grep -v '^\s*#' "$MNT/boot/firmware/user-data" | grep -v '^\s*$' || echo "(user-data sans contenu)"
chroot "$MNT" systemctl list-unit-files 2>/dev/null | grep -E 'resize|userconf|cloud-init|ssh' || true
ORIG_ROOT=$(grep -o 'root=[^ ]*' "$MNT/boot/firmware/cmdline.txt")
ORIG_FIRST=$(grep -o -w -E 'resize|init=[^ ]*' "$MNT/boot/firmware/cmdline.txt" | tr '\n' ' ' || true)

echo "== Installation"
mv "$MNT/etc/resolv.conf" "$MNT/etc/resolv.conf.c3vp" 2>/dev/null || true
cp /etc/resolv.conf "$MNT/etc/resolv.conf"
printf '#!/bin/sh\nexit 101\n' > "$MNT/usr/sbin/policy-rc.d"; chmod +x "$MNT/usr/sbin/policy-rc.d"
mkdir "$MNT/tmp/src"
git -C "$SRC" -c safe.directory="$SRC" archive HEAD | tar -x -C "$MNT/tmp/src"
chroot "$MNT" env LANG=C.UTF-8 bash /tmp/src/system/setup-system.sh
chroot "$MNT" env LANG=C.UTF-8 bash /tmp/src/system/deploy.sh /tmp/src
install -m 644 "$SRC/system/c3vp-firstboot.service" "$MNT/etc/systemd/system/"
chroot "$MNT" systemctl enable c3vp-firstboot.service
chroot "$MNT" systemctl mask userconfig.service      # aucune question sur la TV

echo "== Autotest dans l'image"
chroot "$MNT" runuser -u c3vp -- env C3VP_DATA=/tmp/t C3VP_PLAYER=fake \
  sh -c 'cd /opt/c3vp/current && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests'
chroot "$MNT" dpkg -s mpv dnsmasq-base python3-qrcode network-manager bluez-tools >/dev/null
chroot "$MNT" python3 -c 'import qrcode, evdev, fastapi, uvicorn, PIL'

echo "== Premier démarrage"
cat > "$MNT/boot/firmware/user-data" <<'CLOUD'
#cloud-config
# Tradeshow Video Player. Accès SSH désactivé. Pour la maintenance : ajouter
# ci-dessous « ssh_authorized_keys » à l'utilisateur et « enable_ssh: true »
# AVANT le tout premier démarrage.
hostname: crystal-player
manage_etc_hosts: true
timezone: Europe/Paris
users:
  - name: crystal
    gecos: Maintenance
    groups: users,adm,sudo
    shell: /bin/bash
    lock_passwd: true
    sudo: ALL=(ALL) NOPASSWD:ALL
ssh_pwauth: false
CLOUD
printf 'network:\n  version: 2\n  ethernets:\n    eth0:\n      dhcp4: true\n      optional: true\n' \
  > "$MNT/boot/firmware/network-config"

echo "== Nettoyage"
rm "$MNT/usr/sbin/policy-rc.d" "$MNT/etc/resolv.conf"
mv "$MNT/etc/resolv.conf.c3vp" "$MNT/etc/resolv.conf" 2>/dev/null || true
chroot "$MNT" apt-get clean
rm -rf "$MNT"/var/lib/apt/lists/* "$MNT"/var/lib/c3vp/* "$MNT"/etc/ssh/ssh_host_*
# « uninitialized », comme l'image d'origine : vide, le Pi ne reconnaîtrait pas
# son premier démarrage (aucune clé SSH ne serait créée)
echo uninitialized > "$MNT/etc/machine-id"

echo "== Contrôles"
cat "$MNT/boot/firmware/cmdline.txt"; echo
grep -q -F "$ORIG_ROOT" "$MNT/boot/firmware/cmdline.txt"
for word in $ORIG_FIRST; do grep -q -w -F -- "$word" "$MNT/boot/firmware/cmdline.txt"; done
grep -q '^disable_splash=1' "$MNT/boot/firmware/config.txt"
[[ $(cat "$MNT/etc/machine-id") == uninitialized ]]
! ls "$MNT"/etc/ssh/ssh_host_* >/dev/null 2>&1
[[ -z "$(ls -A "$MNT/var/lib/c3vp")" ]]
[[ ! -e "$MNT/var/lib/c3vp-firstboot.done" ]]
[[ $(readlink "$MNT/opt/c3vp/current") == "/opt/c3vp/releases/$VER" ]]
for unit in c3vp.service c3vp-firstboot.service c3vp-bt-agent.service bluetooth.service NetworkManager.service; do
  chroot "$MNT" systemctl is-enabled "$unit"
done
[[ -x "$MNT/usr/local/lib/c3vp/reset-access.sh" ]]
df -h "$MNT"

echo "== Compression"
fstrim "$MNT" || true
fuser -k -M -m "$MNT" 2>/dev/null || true      # processus laissés par les paquets
sync
umount -R "$MNT"
e2fsck -pf "${LOOP}p2" || [[ $? -le 1 ]]
e2fsck -fn "${LOOP}p2"
losetup -d "$LOOP"; LOOP=""
xz -T0 -6 "$IMG"
(cd "$OUT" && sha256sum "$NAME.xz" > "$NAME.xz.sha256")
SIZE=$(stat -c %s "$IMG.xz")
[[ $SIZE -lt 2000000000 ]] || { echo "Image trop lourde pour une release GitHub"; exit 1; }
chmod -R a+rX "$OUT"
ls -l "$OUT"
