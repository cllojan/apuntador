#!/usr/bin/env bash
# Teleprompter: prepara el entorno la primera vez y arranca.
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  if command -v pacman >/dev/null; then
    echo "Instalando librerías del sistema (pide tu contraseña)…"
    sudo pacman -S --needed --noconfirm python portaudio xcb-util-cursor xcb-util-wm xcb-util-image \
      xcb-util-keysyms xcb-util-renderutil libxkbcommon-x11
  fi
  python -m venv .venv
fi
# (re)instala dependencias si requirements.txt cambió desde la última vez
if [ ! -f .venv/.installed ] || [ requirements.txt -nt .venv/.installed ]; then
  .venv/bin/pip install -r requirements.txt
  touch .venv/.installed
fi
exec .venv/bin/python teleprompter.py "$@"
