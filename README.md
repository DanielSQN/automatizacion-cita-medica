# Automatización de cita médica — Saludcolsubsidio / Famisanar

Programa que **revisa automáticamente** la disponibilidad de cita para tu orden
médica de **radiología** en [saludcolsubsidio.com](https://www.saludcolsubsidio.com/)
y te **notifica por Telegram** apenas aparece un cupo, priorizando el **centro
médico más cercano** que indiques.

Recorre por ti el flujo:

> Iniciar sesión → **Afiliados a Famisanar** → **Órdenes pendientes** →
> **"orden médica - radiología" (Agendar)** → selecciona centro médico y jornada
> (am/pm) → busca en el calendario un día con disponibilidad → lee las horas exactas.

Por defecto **solo notifica** (no agenda nada por ti), para que tú confirmes la cita.

---

## ⚠️ Antes de empezar — lee esto

- Tus **credenciales viven solo en tu máquina**, en `config.yaml` (ignorado por git).
  Nunca se suben al repositorio.
- El portal está detrás de login, así que los selectores de los pasos finales
  (centro, jornada, calendario, horas) son **heurísticos**: buscan elementos por el
  **texto visible**. La **primera vez** corre el modo `--explorar` para verificar que
  todo coincide; si algo falla, ajusta los textos en `config.yaml` o los selectores
  marcados con `# >>> AJUSTAR` en `src/scraper.py` (las capturas de `debug/` te guían).
- Úsalo de forma razonable: un intervalo de **10–15 minutos** es suficiente y evita
  sobrecargar el portal.

---

## 1. Instalación

Necesitas **Python 3.10+**.

**Linux / macOS:**
```bash
bash setup.sh
```

**Windows:**
```bat
setup.bat
```

Esto crea un entorno virtual, instala dependencias e instala el navegador Chromium
para Playwright.

---

## 2. Configuración

```bash
cp config.example.yaml config.yaml   # en Windows: copy config.example.yaml config.yaml
```

Edita `config.yaml`:

- **`portal.usuario` / `portal.password`**: tus credenciales del portal.
- **`centros_preferidos`**: lista de centros **del más cercano al más lejano**.
  Pon una palabra clave del nombre (ej. `"Calle 26"`); la coincidencia ignora
  mayúsculas y acentos. El programa avisa del primer centro de la lista con cupo.
- **`jornadas`**: `am`, `pm` o ambas.
- **`fechas` / `horas`**: rango aceptable (déjalo vacío para "cualquiera").
  Como necesitas cita **esta semana**, ajusta `fechas.desde`/`fechas.hasta`.
- **`intervalo_minutos`**: cada cuánto revisar (recomendado 10–15).
- **`telegram`**: token y chat_id (ver abajo).

### Configurar Telegram (2 minutos)

1. En Telegram, habla con **@BotFather** → `/newbot` → sigue los pasos →
   copia el **token** (algo como `123456789:ABCdef...`). Va en `telegram.bot_token`.
2. Escríbele cualquier mensaje a **tu nuevo bot** (para que pueda responderte).
3. Obtén tu **chat_id**: abre en el navegador
   `https://api.telegram.org/bot<TU_TOKEN>/getUpdates` y busca
   `"chat":{"id":123456789,...}`. Ese número va en `telegram.chat_id`.
   (Alternativa: háblale a **@userinfobot**, te dice tu id.)
4. Prueba:
   ```bash
   python -m src.main --test-telegram
   ```
   Debe llegarte un mensaje de prueba.

---

## 3. Primera ejecución (verificación)

Corre el modo exploración: abre el navegador **visible** y guarda capturas + HTML
de cada paso en la carpeta `debug/`.

```bash
python -m src.main --explorar
```

Revisa las capturas `debug/*.png`. Si el login y la navegación funcionan pero no
detecta centros/días/horas, ajusta:

- Los **textos** de los botones en `config.yaml` (sección `textos`), o
- Los **selectores** marcados `# >>> AJUSTAR` en `src/scraper.py`
  (`_seleccionar_centro`, `_seleccionar_jornada`, `_dias_disponibles`,
  `_horas_disponibles`).

> Si quieres, puedes pegarme el contenido de un `debug/*.html` y te afino los
> selectores exactos.

---

## 4. Uso normal

```bash
python -m src.main            # bucle: revisa cada intervalo_minutos
python -m src.main --una-vez  # una sola revisión
```

Cuando aparece un cupo que cumple tus criterios, recibes el mensaje en Telegram
con **centro, fecha y hora**. El programa recuerda lo que ya avisó (`estado.json`)
para no repetir notificaciones del mismo cupo.

---

## 5. Dejarlo corriendo siempre

### Opción A — Tu PC encendido
Solo deja la terminal abierta con `python -m src.main`. Mientras el PC esté
encendido, revisará solo.

### Opción B — Servidor / Raspberry Pi (Linux, 24/7)
Crea un servicio systemd para que arranque solo y se reinicie si falla:

```ini
# /etc/systemd/system/cita-medica.service
[Unit]
Description=Automatizacion cita medica
After=network-online.target

[Service]
WorkingDirectory=/ruta/a/automatizacion-cita-medica
ExecStart=/ruta/a/automatizacion-cita-medica/.venv/bin/python -m src.main
Restart=on-failure
RestartSec=30
User=TU_USUARIO

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now cita-medica
journalctl -u cita-medica -f   # ver logs en vivo
```

> En un servidor sin pantalla, deja `mostrar_navegador: false` (headless).

---

## Estructura del proyecto

```
.
├── config.example.yaml   # plantilla de configuración (copiar a config.yaml)
├── requirements.txt
├── setup.sh / setup.bat  # instaladores
├── src/
│   ├── main.py           # CLI + bucle de revisión
│   ├── config.py         # carga/validación de config.yaml
│   ├── scraper.py        # automatización Playwright del portal
│   ├── notifier.py       # Telegram + anti-spam (estado.json)
│   └── util.py           # normalización de texto/fechas/horas
└── README.md
```

## Solución de problemas

| Síntoma | Qué revisar |
|---|---|
| "No encontré los campos de usuario/contraseña" | Corre `--explorar`, mira `debug/02_*`. Ajusta selectores en `_login()`. |
| No detecta la orden de radiología | Ajusta `textos.orden_radiologia` en `config.yaml`. |
| No encuentra centros/horas | Revisa `debug/`, ajusta métodos `# >>> AJUSTAR` en `scraper.py`. |
| No llega el Telegram | `python -m src.main --test-telegram`; verifica token, chat_id y que le escribiste al bot. |
| Pide login cada vez | Normal; el programa inicia sesión en cada ciclo. |
