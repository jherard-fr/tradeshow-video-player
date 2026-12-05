#!/usr/bin/env bash
# Exécuté par le module de mise à jour, depuis la NOUVELLE version, avant la
# bascule. Un code de sortie non nul annule la mise à jour.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
bash ./setup-system.sh
