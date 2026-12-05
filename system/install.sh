#!/usr/bin/env bash
# Première installation du Tradeshow Video Player sur Raspberry Pi OS Lite.
# Usage (depuis le dossier du projet, sur le Pi) :
#   sudo bash system/install.sh [--ssid NOM] [--password MOTDEPASSE] [--band bg|a]
#                                [--country FR]
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SSID="Crystal-Trois-Player"
PASS=""
BAND="bg"
COUNTRY=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --ssid) SSID="$2"; shift 2 ;;
    --password) PASS="$2"; shift 2 ;;
    --band) BAND="$2"; shift 2 ;;
    --country) COUNTRY="${2^^}"; shift 2 ;;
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
bash "$ROOT/system/deploy.sh" "$ROOT"
VER=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/c3vp/__init__.py")

# 3. Wi-Fi : pays (sinon le Wi-Fi reste bloqué) puis hotspot NetworkManager
# Sans --country, le pays déjà réglé (Raspberry Pi Imager...) est conservé
if [[ -z "$COUNTRY" ]] && command -v raspi-config >/dev/null; then
  COUNTRY=$(raspi-config nonint get_wifi_country 2>/dev/null | tail -n 1 || true)
  [[ "$COUNTRY" =~ ^[A-Z]{2}$ ]] || COUNTRY=FR
fi
COUNTRY=${COUNTRY:-FR}
[[ "$COUNTRY" =~ ^[A-Z]{2}$ ]] || { echo "Pays invalide : deux lettres (exemple : BE)"; exit 1; }
command -v raspi-config >/dev/null && raspi-config nonint do_wifi_country "$COUNTRY" || true
rfkill unblock wifi || true
if ! nmcli -t -f NAME connection show | grep -qx c3vp-hotspot; then
  if [[ -z "$PASS" ]]; then
    PASS=$(tr -dc 'a-hjkmnp-z2-9' < /dev/urandom | head -c 10)
  fi
  echo "$PASS" | bash "$ROOT/system/hotspot.sh" "$SSID" "$BAND"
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
