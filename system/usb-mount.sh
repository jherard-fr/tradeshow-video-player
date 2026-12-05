#!/bin/sh
# Appelé par udev (99-c3vp-usb.rules) : monte la clé en lecture seule sur
# /media/c3vp-usb avec les options adaptées au système de fichiers.
MOUNT=/media/c3vp-usb
DEV="$1"
FS="${ID_FS_TYPE:-auto}"
# Fichiers au nom du lecteur : il peut y écrire quand la clé est rouverte
OWNER="uid=$(id -u c3vp 2>/dev/null || echo 0),gid=$(id -g c3vp 2>/dev/null || echo 0)"
# nosymfollow : un lien piégé sur la clé ne mène nulle part
BASE="ro,noatime,nosuid,nodev,noexec,nosymfollow"
case "$FS" in
  vfat)  OPTS="$BASE,$OWNER,umask=0022,iocharset=utf8,shortname=mixed" ;;
  exfat) OPTS="$BASE,$OWNER,umask=0022,iocharset=utf8" ;;
  ntfs)  FS=ntfs3; OPTS="$BASE,$OWNER,umask=0022" ;;
  *)     exit 0 ;;      # seuls FAT32, exFAT et NTFS sont montés
esac
# Une seule clé à la fois : si le point de montage est occupé, on ignore.
mountpoint -q "$MOUNT" && exit 0
exec /usr/bin/systemd-mount --no-block --automount=no --collect -t "$FS" -o "$OPTS" "$DEV" "$MOUNT"
