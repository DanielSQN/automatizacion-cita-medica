#!/usr/bin/env bash
# Instalación en Linux / macOS
set -e
echo "==> Creando entorno virtual..."
python3 -m venv .venv
source .venv/bin/activate
echo "==> Instalando dependencias..."
pip install --upgrade pip
pip install -r requirements.txt
echo "==> Instalando navegador de Playwright (Chromium)..."
python -m playwright install chromium
echo
echo "Listo. Ahora:"
echo "  1) cp config.example.yaml config.yaml   y rellena tus datos"
echo "  2) source .venv/bin/activate"
echo "  3) python -m src.main --test-telegram    (probar Telegram)"
echo "  4) python -m src.main --explorar         (primera prueba con navegador visible)"
echo "  5) python -m src.main                    (bucle automático)"
