#!/usr/bin/env bash
# Crée le Wi-Fi du lecteur (NetworkManager). Le mot de passe est lu sur
# l'entrée standard. Usage : echo MOTDEPASSE | hotspot.sh SSID [bg|a]
set -euo pipefail
SSID="$1"; BAND="${2:-bg}"
read -r PASS
CHAN=6; [[ "$BAND" == "a" ]] && CHAN=36
echo "== Création du hotspot $SSID"
nmcli connection add type wifi ifname wlan0 con-name c3vp-hotspot autoconnect yes ssid "$SSID" \
  802-11-wireless.mode ap 802-11-wireless.band "$BAND" 802-11-wireless.channel "$CHAN" \
  ipv4.method shared ipv4.addresses 10.42.0.1/24 ipv6.method disabled \
  wifi-sec.key-mgmt wpa-psk wifi-sec.psk "$PASS" connection.autoconnect-priority 100 >/dev/null
# Le Wi-Fi sert au hotspot : on évite qu'une autre connexion Wi-Fi le reprenne
for c in $(nmcli -t -f NAME,TYPE connection show | awk -F: '$2=="802-11-wireless" && $1!="c3vp-hotspot"{print $1}'); do
  nmcli connection modify "$c" connection.autoconnect no || true
done
