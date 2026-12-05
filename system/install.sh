#!/usr/bin/env bash
# Première installation du Tradeshow Video Player sur Raspberry Pi OS Lite.
# Usage (depuis le dossier du projet, sur le Pi) :
#   sudo bash system/install.sh [--ssid NOM] [--password MOTDEPASSE] [--band bg|a]
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SSID="Crystal-Trois-Player"
PASS=""
BAND="bg"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --ssid) SSID="$2"; shift 2 ;;
    --password) PASS="$2"; shift 2 ;;
    --band) BAND="$2"; shift 2 ;;
    *) echo "Option inconnue : $1"; exit 1 ;;
  esac
done
[[ $EUID -eq 0 ]] || { echo "À lancer avec sudo"; exit 1; }
[[ -f "$ROOT/c3vp/__init__.py" ]] || { echo "Dossier du projet introuvable"; exit 1; }

MODEL=$(tr -d '\0' < /proc/device-tree/model 2>/dev/null || echo "inconnu")
echo "== Tradeshow Video Player - installation sur : $MODEL"

# 1. Système
bash "$ROOT/system/setup-system.sh"

# 2. Code : /opt/c3vp/releases/<version> + lien current
VER=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/c3vp/__init__.py")
DEST=/opt/c3vp/releases/$VER
echo "== Déploiement de la version $VER"
rm -rf "$DEST"; mkdir -p "$DEST"
cp -r "$ROOT/c3vp" "$ROOT/system" "$DEST/"
[[ -d "$ROOT/tests" ]] && cp -r "$ROOT/tests" "$DEST/"
cp "$ROOT/README.md" "$DEST/" 2>/dev/null || true
find "$DEST" -name '__pycache__' -prune -exec rm -rf {} +
chown -R root:root "$DEST"; chmod -R a+rX,go-w "$DEST"
python3 -m compileall -q "$DEST/c3vp"
ln -sfn "$DEST" /opt/c3vp/current

# 3. Wi-Fi : pays (sinon le Wi-Fi reste bloqué) puis hotspot NetworkManager
command -v raspi-config >/dev/null && raspi-config nonint do_wifi_country FR || true
rfkill unblock wifi || true
if ! nmcli -t -f NAME connection show | grep -qx c3vp-hotspot; then
  if [[ -z "$PASS" ]]; then
    PASS=$(tr -dc 'a-hjkmnp-z2-9' < /dev/urandom | head -c 10)
  fi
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
  NEWPASS=1
else
  echo "== Hotspot déjà configuré (inchangé)"
fi

# 4. Démarrage
systemctl restart c3vp-bt-agent.service || true
systemctl restart c3vp.service

echo
echo "================================================================"
echo " Installation terminée (version $VER)."
echo " Au prochain redémarrage le Wi-Fi bascule en hotspot :"
echo "   réseau       : $SSID"
[[ -n "${NEWPASS:-}" ]] && echo "   mot de passe : $PASS   (à noter, modifiable dans l'interface)"
echo "   interface    : http://10.42.0.1"
echo " Si vous êtes connecté en SSH par le Wi-Fi, la connexion sera coupée."
echo " Redémarrez maintenant avec : sudo reboot"
echo "================================================================"
