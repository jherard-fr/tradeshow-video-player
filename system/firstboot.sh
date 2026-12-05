#!/usr/bin/env bash
# Premier démarrage d'un lecteur installé depuis l'image prête à l'emploi :
# Wi-Fi propre à cet appareil, avec un mot de passe tiré au hasard et affiché
# sur la TV. Aucun accès à Internet n'est nécessaire.
set -euo pipefail
SYS=/opt/c3vp/current/system
DONE=/var/lib/c3vp-firstboot.done

# Pays du Wi-Fi : FR, ou les deux lettres écrites dans wifi-country.txt
COUNTRY=$(tr -dc 'A-Za-z' < /boot/firmware/wifi-country.txt 2>/dev/null | head -c 2 | tr 'a-z' 'A-Z' || true)
raspi-config nonint do_wifi_country "${COUNTRY:-FR}" || true
rfkill unblock wifi || true

for _ in $(seq 60); do
  nmcli -t -f DEVICE device 2>/dev/null | grep -qx wlan0 && break
  sleep 2
done
nmcli radio wifi on || true

# Suffixe tiré de l'adresse matérielle : deux lecteurs voisins se distinguent
SUFFIX=$(tr -d ':\n' < /sys/class/net/wlan0/address | tail -c 4 | tr 'a-z' 'A-Z')
SSID="Crystal-Trois-Player-$SUFFIX"
PASS=$(tr -dc 'a-hjkmnp-z2-9' < /dev/urandom | head -c 10 || true)
[[ ${#PASS} -eq 10 ]]

nmcli connection delete c3vp-hotspot >/dev/null 2>&1 || true   # reprise après coupure
echo "$PASS" | bash "$SYS/hotspot.sh" "$SSID"
cd /opt/c3vp/current
echo "$PASS" | runuser -u c3vp -- env C3VP_DATA=/var/lib/c3vp python3 -m c3vp.wificard "$SSID"
nmcli connection up c3vp-hotspot || true
ssh-keygen -A            # clés propres à ce lecteur, si SSH est activé un jour
touch "$DONE"
echo "== Premier démarrage terminé"
