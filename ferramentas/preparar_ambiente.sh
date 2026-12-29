#!/usr/bin/env bash
# Prepara uma máquina nova (ou a sessão da Central) para rodar o motor.
set -e
cd "$(dirname "$0")/.."
pip install -q -r requirements.txt 2>/dev/null || pip install -q --break-system-packages -r requirements.txt
mkdir -p ~/.fonts
cp mapa_fonte/fontes/*.ttf ~/.fonts/
fc-cache -f >/dev/null 2>&1 || true
if ! command -v rsvg-convert >/dev/null; then
  (sudo apt-get install -y -qq librsvg2-bin || apt-get install -y -qq librsvg2-bin) >/dev/null 2>&1 \
    || echo "rsvg-convert indisponível: o desenho usará o cairosvg"
fi
python -m pytest -q testes
