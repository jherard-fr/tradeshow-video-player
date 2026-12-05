#!/bin/bash
# Remise à zéro de l'accès, pour qui a la carte SD en main : un fichier nommé
# c3vp-reset (ou c3vp-reset.txt) sur la partition de démarrage supprime le mot
# de passe d'administration et affiche une fois le Wi-Fi sur la TV.
# Lancé en root avant le lecteur ; ne fait rien sans ce fichier.
BOOT=/boot/firmware
ls "$BOOT"/c3vp-reset "$BOOT"/c3vp-reset.txt >/dev/null 2>&1 || exit 0
echo "== Remise à zéro de l'accès demandée"
rm -f /var/lib/c3vp/auth.json
SSID=$(nmcli -g 802-11-wireless.ssid connection show c3vp-hotspot 2>/dev/null)
PASS=$(nmcli -s -g 802-11-wireless-security.psk connection show c3vp-hotspot 2>/dev/null)
if [[ -n "$SSID" && -n "$PASS" ]]; then
  cd /opt/c3vp/current && echo "$PASS" | runuser -u c3vp -- env C3VP_DATA=/var/lib/c3vp python3 -m c3vp.wificard "$SSID" once
fi
rm -f "$BOOT"/c3vp-reset "$BOOT"/c3vp-reset.txt
