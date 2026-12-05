#!/usr/bin/env bash
# Diagnostic matériel du lecteur (à lancer sur le Pi : sudo bash system/diag.sh)
# Mesure notamment les images perdues en 1080p H.264 avec chaque mode de
# décodage matériel, pendant un fondu au noir.
set -uo pipefail
[[ $EUID -eq 0 ]] || { echo "À lancer avec sudo"; exit 1; }
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"; systemctl start c3vp.service' EXIT

section() { echo; echo "=== $1"; }
section "Modèle et système"
tr -d '\0' < /proc/device-tree/model; echo
grep PRETTY_NAME /etc/os-release; uname -r
vcgencmd measure_temp 2>/dev/null; vcgencmd get_throttled 2>/dev/null
section "mpv / ffmpeg"
mpv --version | head -1; ffmpeg -hide_banner -version | head -1
section "Décodeurs matériels V4L2"
for d in /dev/video1*; do [[ -e $d ]] && v4l2-ctl -d "$d" --info 2>/dev/null | grep -E "Card type|Driver name"; done
section "Sorties audio (pour le réglage avancé)"
mpv --audio-device=help 2>/dev/null | grep -E "^\s+'" | head -20
section "Périphériques d'entrée (télécommandes)"
grep -E "^N: Name=" /proc/bus/input/devices
section "Bluetooth"
bluetoothctl show | grep -E "Powered|Discoverable|Pairable"
bluetoothctl devices
section "Réseau"
nmcli -t -f NAME,TYPE,DEVICE,STATE connection show --active
section "Clé USB"
findmnt /media/c3vp-usb || echo "aucune clé montée"
section "Service"
systemctl --no-pager -n 0 status c3vp.service | head -5
journalctl -u c3vp.service -n 30 --no-pager

section "Test de lecture 1080p H.264 (10 s par mode, la TV affiche une mire)"
systemctl stop c3vp.service
echo "Génération de la vidéo de test..."
ffmpeg -v error -f lavfi -i testsrc2=size=1920x1080:rate=30 -t 12 -c:v libx264 -preset ultrafast \
  -pix_fmt yuv420p "$TMP/test.mp4" || { echo "ffmpeg a échoué"; exit 1; }
cat > "$TMP/stats.lua" <<'EOF'
mp.add_periodic_timer(0.04, function()
  local t = mp.get_property_number("time-pos", 0)
  if t > 3 and t < 5 then mp.set_property_number("brightness", -100 * (t - 3) / 2) end
  if t >= 5 and t < 7 then mp.set_property_number("brightness", -100 + 100 * (t - 5) / 2) end
end)
mp.add_timeout(9.5, function()
  print(string.format("RESULTAT hwdec=%s perdues=%s retardees=%s",
    mp.get_property("hwdec-current", "?"), mp.get_property("frame-drop-count", "?"),
    mp.get_property("vo-delayed-frame-count", "?")))
  mp.command("quit")
end)
EOF
for hw in v4l2m2m-copy v4l2m2m drm no; do
  sudo -u c3vp mpv --no-config --vo=gpu --gpu-context=drm --hwdec=$hw --scale=bilinear --dscale=bilinear --dither=no --fs \
    --script="$TMP/stats.lua" --length=10 --really-quiet --msg-level=all=error,lua=info \
    "$TMP/test.mp4" 2>&1 | grep RESULTAT | sed "s/^/  [$hw] /" || echo "  [$hw] échec"
done
echo
echo "Choisissez dans l'interface (Réglages avancés) le mode avec 0 image perdue,"
echo "en préférant v4l2m2m, sans copie (hwdec=... non vide)."
