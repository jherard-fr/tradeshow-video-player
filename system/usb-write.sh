#!/bin/sh
# Ouvre (rw) puis referme (ro) l'écriture sur la clé USB, le temps de préparer
# les vidéos pour un écran en portrait. Lancé en root par les unités
# c3vp-usb-rw.service et c3vp-usb-ro.service.
MOUNT=/media/c3vp-usb
KEEP=nosuid,nodev,noexec,noatime,nosymfollow
mountpoint -q "$MOUNT" || exit 0
PID=$(systemctl show -p MainPID --value c3vp.service 2>/dev/null)
# Le lecteur a sa propre vue des montages : l'option doit y être changée aussi
player() {
  [ -n "$PID" ] && [ "$PID" != 0 ] || return 0
  nsenter -t "$PID" -m mount -o "remount,bind,$1,$KEEP" "$MOUNT"
}
# Au démarrage du lecteur (rien n'est ouvert sur la clé) : une clé montée par
# une version antérieure, sans les droits du lecteur, est remontée
remount_for_player() {
  grep " $MOUNT " /proc/mounts | grep -qE " (vfat|exfat|ntfs3) " || return 0
  OPTIONS=$(grep " $MOUNT " /proc/mounts)
  echo "$OPTIONS" | grep -q "uid=$(id -u c3vp)" && echo "$OPTIONS" | grep -q nosymfollow && return 0
  DEV=$(findmnt -no SOURCE "$MOUNT")
  UNIT=$(systemd-escape -p --suffix=mount "$MOUNT")
  systemctl stop "$UNIT" || return 0
  systemctl reset-failed "$UNIT" 2>/dev/null
  for _ in 1 2 3 4 5 6 7 8 9 10; do       # systemd doit avoir oublié l'ancien montage
    [ "$(systemctl show -p LoadState --value "$UNIT")" = not-found ] && break
    sleep 1
  done
  ID_FS_TYPE=$(blkid -o value -s TYPE "$DEV") /usr/local/lib/c3vp/usb-mount.sh "$DEV"
}
case "$1" in
  start) sync; mount -o remount,ro "$MOUNT"; remount_for_player ;;
  rw) mount -o remount,rw "$MOUNT" && player rw ;;
  ro) sync; player ro; mount -o remount,ro "$MOUNT" ;;
  *)  exit 2 ;;
esac
