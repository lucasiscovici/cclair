#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "Installez Python 3.12 ou plus récent depuis python.org, puis relancez ce fichier."
  read -r -p "Appuyez sur Entrée pour fermer. "
  exit 1
fi
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else "Python 3.12 ou plus récent est nécessaire.")'
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
fi
if ! .venv/bin/python -c 'import openpyxl, pypdf' >/dev/null 2>&1; then
  echo "Première ouverture : installation des dépendances de Clair…"
fi
.venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt
exec .venv/bin/python scripts/editor_server.py
