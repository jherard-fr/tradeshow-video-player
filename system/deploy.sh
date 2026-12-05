#!/usr/bin/env bash
# Pose le code dans /opt/c3vp/releases/<version> et fait pointer « current »
# dessus. Commun à l'installation sur le Pi et à la fabrication de l'image.
set -euo pipefail
ROOT="$1"
VER=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/c3vp/__init__.py")
DEST=/opt/c3vp/releases/$VER
echo "== Déploiement de la version $VER"
rm -rf "$DEST"; mkdir -p "$DEST"
cp -r "$ROOT/c3vp" "$ROOT/system" "$DEST/"
[[ -d "$ROOT/tests" ]] && cp -r "$ROOT/tests" "$DEST/"
cp "$ROOT/README.md" "$ROOT/LICENSE" "$ROOT/NOTICE" "$DEST/" 2>/dev/null || true
find "$DEST" -name '__pycache__' -prune -exec rm -rf {} +
chown -R root:root "$DEST"; chmod -R a+rX,go-w "$DEST"
python3 -m compileall -q "$DEST/c3vp"
ln -sfn "$DEST" /opt/c3vp/current
