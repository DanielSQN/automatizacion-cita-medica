@echo off
REM Instalacion en Windows
echo ==^> Creando entorno virtual...
python -m venv .venv
call .venv\Scripts\activate.bat
echo ==^> Instalando dependencias...
python -m pip install --upgrade pip
pip install -r requirements.txt
echo ==^> Instalando navegador de Playwright (Chromium)...
python -m playwright install chromium
echo.
echo Listo. Ahora:
echo   1) copy config.example.yaml config.yaml   y rellena tus datos
echo   2) .venv\Scripts\activate.bat
echo   3) python -m src.main --test-telegram    (probar Telegram)
echo   4) python -m src.main --explorar         (primera prueba con navegador visible)
echo   5) python -m src.main                    (bucle automatico)
