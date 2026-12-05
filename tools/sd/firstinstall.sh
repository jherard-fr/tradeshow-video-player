#!/usr/bin/env bash
# Installation automatique au premier démarrage (carte préparée par
# tools/prepare_sd.py). Relancée par systemd tant qu'elle n'a pas réussi.
# La TV ne dit rien de la suite : tout est journalisé sur la partition de
# démarrage, lisible depuis un PC (c3vp/install.log).
set -uo pipefail

SRC=/boot/firmware/c3vp
WORK=/root/c3vp-src
exec >>"$SRC/install.log" 2>&1

echo
echo "== $(date) - nouvelle tentative d'installation"

# Réseau puis horloge : sans date correcte, apt refuse les dépôts
for _ in $(seq 60); do getent hosts deb.debian.org >/dev/null && break; sleep 5; done
getent hosts deb.debian.org >/dev/null || { echo "Pas d'accès à internet : vérifier le câble Ethernet"; exit 1; }
for _ in $(seq 60); do
  [[ "$(timedatectl show -p NTPSynchronized --value)" == yes ]] && break
  sleep 5
done

rm -rf "$WORK"; mkdir -p "$WORK"
tar -xzf "$SRC/app.tar.gz" -C "$WORK" || { echo "Archive de l'application illisible"; exit 1; }

dpkg --configure -a || true   # reprise après une coupure de courant
if ! dpkg -s dnsmasq-base >/dev/null 2>&1; then
  apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq dnsmasq-base || exit 1
fi

PASS=$(tr -d '\r\n' < "$SRC/hotspot.txt")
[[ ${#PASS} -ge 8 ]] || { echo "Mot de passe du hotspot absent"; exit 1; }
# Pays du Wi-Fi : les deux lettres écrites dans wifi-country.txt, sinon celui
# déjà réglé, sinon la France
COUNTRY=$(tr -dc 'A-Za-z' < /boot/firmware/wifi-country.txt 2>/dev/null | head -c 2 || true)
# Le mot de passe n'est pas recopié dans le journal
bash "$WORK/system/install.sh" --password "$PASS" ${COUNTRY:+--country "$COUNTRY"} 2>&1 | sed -u "s/$PASS/********/g" \
  || { echo "== Échec, nouvel essai dans une minute"; exit 1; }

systemctl disable c3vp-firstinstall.service
rm -f "$SRC/hotspot.txt" "$SRC/app.tar.gz"
echo "== $(date) - INSTALLATION REUSSIE, redémarrage"
sync
systemctl reboot
