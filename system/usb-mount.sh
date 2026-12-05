#!/bin/sh
# Appelé par udev (99-c3vp-usb.rules) : monte la clé en lecture seule sur
# /media/c3vp-usb avec les options adaptées au système de fichiers.
MOUNT=/media/c3vp-usb
DEV="$1"
FS="${ID_FS_TYPE:-auto}"
BASE="ro,noatime,nosuid,nodev,noexec"
case "$FS" in
  vfat)  OPTS="$BASE,umask=0022,iocharset=utf8,shortname=mixed" ;;
  exfat) OPTS="$BASE,umask=0022,iocharset=utf8" ;;
  ntfs)  FS=ntfs3; OPTS="$BASE,umask=0022" ;;
  *)     OPTS="$BASE" ;;
esac
# Une seule clé à la fois : si le point de montage est occupé, on ignore.
mountpoint -q "$MOUNT" && exit 0
exec /usr/bin/systemd-mount --no-block --automount=no --collect -t "$FS" -o "$OPTS" "$DEV" "$MOUNT"
