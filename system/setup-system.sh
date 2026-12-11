#!/usr/bin/env bash
# Configuration système idempotente (relancée à chaque mise à jour par
# post-update.sh). Ne touche ni au hotspot existant ni aux données.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_USER=c3vp
MOUNT=/media/c3vp-usb

[[ $EUID -eq 0 ]] || { echo "À lancer en root (sudo)"; exit 1; }
# Faux pendant la fabrication d'une image (chroot) : rien à recharger ni relancer
live() { [[ -d /run/systemd/system ]]; }

# --- paquets (n'installe que ce qui manque : fonctionne hors ligne si tout est là)
PKGS=(mpv ffmpeg python3 python3-fastapi python3-uvicorn python3-evdev python3-pil
      bluez network-manager dnsmasq-base exfatprogs rfkill alsa-utils)
OPTIONAL=(bluez-tools ntfs-3g v4l-utils evtest python3-qrcode)   # utiles mais non bloquants
MISSING=(); MISSING_OPT=()
for p in "${PKGS[@]}"; do dpkg -s "$p" >/dev/null 2>&1 || MISSING+=("$p"); done
for p in "${OPTIONAL[@]}"; do dpkg -s "$p" >/dev/null 2>&1 || MISSING_OPT+=("$p"); done
if ((${#MISSING[@]} + ${#MISSING_OPT[@]})); then
  apt-get update -qq || true
fi
if ((${#MISSING[@]})); then
  echo "Installation des paquets : ${MISSING[*]}"
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "${MISSING[@]}"
fi
for p in "${MISSING_OPT[@]}"; do
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "$p" || echo "Paquet facultatif non installé : $p"
done

# --- utilisateur dédié
if ! id "$APP_USER" >/dev/null 2>&1; then
  useradd --system --home-dir /var/lib/c3vp --shell /usr/sbin/nologin "$APP_USER"
fi
for g in video render input audio bluetooth netdev; do
  getent group "$g" >/dev/null && usermod -aG "$g" "$APP_USER"
done
install -d -o "$APP_USER" -g "$APP_USER" -m 750 /var/lib/c3vp
install -d -m 755 "$MOUNT" /usr/local/lib/c3vp /opt/c3vp/releases

# --- montage automatique de la clé USB en lecture seule
install -m 755 "$SRC/usb-mount.sh" /usr/local/lib/c3vp/usb-mount.sh
install -m 644 "$SRC/99-c3vp-usb.rules" /etc/udev/rules.d/99-c3vp-usb.rules
udevadm control --reload || true
install -m 755 "$SRC/usb-write.sh" /usr/local/lib/c3vp/usb-write.sh
install -m 644 "$SRC/c3vp-usb-rw.service" "$SRC/c3vp-usb-ro.service" /etc/systemd/system/

# --- remise à zéro de l'accès (fichier posé sur la partition de démarrage)
install -m 755 "$SRC/reset-access.sh" /usr/local/lib/c3vp/reset-access.sh

# --- services
install -m 644 "$SRC/c3vp.service" /etc/systemd/system/c3vp.service
install -m 644 "$SRC/c3vp-update.service" /etc/systemd/system/c3vp-update.service
install -m 644 "$SRC/c3vp-bt-agent.service" /etc/systemd/system/c3vp-bt-agent.service
if live; then systemctl daemon-reload; fi
systemctl enable bluetooth.service c3vp.service >/dev/null 2>&1 || true
if command -v bt-agent >/dev/null; then
  systemctl enable c3vp-bt-agent.service >/dev/null 2>&1 || true
else
  echo "bt-agent absent : appairage Bluetooth sans code indisponible (dongle 2,4 GHz conseillé)"
fi

# --- clés SSH : l'image 0.4.0 n'en créait jamais, SSH activé ne démarrait pas
if live && ! compgen -G "/etc/ssh/ssh_host_*_key" >/dev/null; then
  ssh-keygen -A || true
  if systemctl is-enabled ssh.service >/dev/null 2>&1; then systemctl restart --no-block ssh.service || true; fi
fi

# --- autorisations limitées pour l'utilisateur c3vp (polkit)
install -d -m 755 /etc/polkit-1/rules.d
install -m 644 "$SRC/50-c3vp.rules" /etc/polkit-1/rules.d/50-c3vp.rules

# --- portail captif : toutes les adresses demandées par les téléphones -> le lecteur
install -d -m 755 /etc/NetworkManager/dnsmasq-shared.d
install -m 644 "$SRC/c3vp-portal.conf" /etc/NetworkManager/dnsmasq-shared.d/c3vp-portal.conf

# --- Bluetooth : reconnexion automatique de la télécommande
if [[ -f /etc/bluetooth/main.conf ]]; then
  sed -i 's/^#\?\s*AutoEnable=.*/AutoEnable=true/' /etc/bluetooth/main.conf
  grep -q '^AutoEnable=' /etc/bluetooth/main.conf || sed -i '/^\[Policy\]/a AutoEnable=true' /etc/bluetooth/main.conf
fi

# --- Bluetooth bloqué par défaut sur Raspberry Pi OS : on le libère
rfkill unblock bluetooth || true

# --- démarrage silencieux : pas de console sur la TV
BOOT=/boot/firmware; [[ -d $BOOT ]] || BOOT=/boot
if [[ -f $BOOT/config.txt ]] && ! grep -q '^disable_splash=1' "$BOOT/config.txt"; then
  printf '\n# Tradeshow Video Player\ndisable_splash=1\n' >> "$BOOT/config.txt"
fi
if [[ -f $BOOT/cmdline.txt ]]; then
  CMD=$(cat "$BOOT/cmdline.txt")
  for opt in quiet loglevel=3 logo.nologo vt.global_cursor_default=0 consoleblank=0; do
    [[ " $CMD " == *" ${opt%%=*}"* ]] || CMD="$CMD $opt"
  done
  # Sortie HDMI forcée même si la TV est éteinte au démarrage
  [[ "$CMD" == *"video=HDMI-A-1"* ]] || CMD="$CMD video=HDMI-A-1:1920x1080@60D"
  CMD=$(echo "$CMD" | tr -s ' ')
  # Sans ce fichier le Pi ne démarre plus : écrit seulement s'il change, à côté
  # puis renommé, pour qu'une coupure de courant n'en laisse pas la moitié
  if [[ "$CMD" != "$(cat "$BOOT/cmdline.txt")" ]]; then
    echo "$CMD" > "$BOOT/cmdline.txt.new"
    sync
    mv -f "$BOOT/cmdline.txt.new" "$BOOT/cmdline.txt"
    sync
  fi
fi
systemctl disable getty@tty1.service >/dev/null 2>&1 || true

# Reprise de l'agent Bluetooth avec sa configuration à jour
if live && systemctl is-enabled c3vp-bt-agent.service >/dev/null 2>&1; then
  systemctl reset-failed c3vp-bt-agent.service 2>/dev/null || true
  systemctl restart --no-block c3vp-bt-agent.service || true
fi

echo "Configuration système terminée."
