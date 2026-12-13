# CLAUDE.md

Contexto del proyecto para Claude Code. El usuario habla español: responde en español.

## Qué es

Teleprompter de escritorio. Muestra un guion encima de todas las ventanas, con fondo semitransparente, y el ratón lo atraviesa. Avanza solo siguiendo la voz del usuario (reconocimiento sin internet, en español).

Primer uso real: grabar un video explicando diapositivas (Canva en el navegador) y código (VS Code). El usuario lee el guion y cambia de ventana a mano.

Nombre provisional: `teleapp`.

## Entorno

- **Equipo principal:** Arch Linux con **Wayland**. Ahí están la cámara y el micrófono y ahí se graba.
- **También funciona en Windows**, donde se escribió y probó la primera versión.
- **Python 3 + PySide6 (Qt 6) + Vosk + sounddevice.** Ver `requirements.txt`.
- **Arranque:** `bash run.sh [guion.txt]` en Linux y `run.bat` en Windows.
  - La primera vez, `run.sh` instala con pacman las librerías del sistema (portaudio, xcb-util-*, libxkbcommon-x11) y crea `.venv`.
  - El modelo `vosk-model-small-es-0.42` (~40 MB) se descarga solo en `~/.cache/vosk`.

## Archivos

- **`teleprompter.py`:** la app entera.
  - `VoiceEngine`: hilo con micrófono y Vosk. Emite `heard(texto, es_final)`.
  - `Prompter`: ventana overlay, con layout de palabras y pintura propios en `paintEvent`.
  - `Panel`: ventana normal de control.
  - `Controller`: estado, ajustes (`QSettings`), animación del scroll y servidor `QLocalServer` para las órdenes `--cmd`.
- **`tracker.py`:** sin dependencias de Qt.
  - `parse_script`: convierte el texto en tokens `word` / `note` / `break`. Lo que va `[entre corchetes]` es una nota que no se lee.
  - `Tracker`: alinea las últimas palabras oídas con el guion. Hace coincidencia aproximada y exige más coincidencias cuanto más lejos salta.

## Decisiones tomadas (y por qué)

- **Python en vez de Rust/Dioxus.** El usuario propuso Rust/Dioxus, pero había que grabar el mismo día. Python evita compilar e instalar webkit2gtk. Una reescritura en Rust es posible más adelante.
- **XWayland a la fuerza.** Si hay `WAYLAND_DISPLAY`, se fija `QT_QPA_PLATFORM=xcb`, porque en Wayland nativo una app no puede quedar "siempre encima" ni hacer click-through de forma fiable. `--wayland` lo desactiva.
- **Click-through** con `WindowTransparentForInput`. Se alterna con la tecla L: desbloqueada, la ventana se mueve y redimensiona con `startSystemMove` y `startSystemResize`.
- **Sin atajos globales.** Wayland no lo permite. En su lugar, `teleprompter.py --cmd toggle|restart|up|down|lock|faster|slower|bigger|smaller|quit`, para asignarlos como atajos del escritorio.
- **Gramática restringida en Vosk.** Se reconocen solo palabras del guion más `[unk]`. Es configurable en el panel.
- **Ocultar el overlay de las grabaciones** solo es posible en Windows (`SetWindowDisplayAffinity`). En Linux hay que usar en OBS la fuente "Captura de ventana".

## Estado

- **Probado en Windows:**
  - La app abre, descarga el modelo y responde a `--cmd quit`.
  - Con audio TTS en español, Vosk + `Tracker` siguen el guion palabra por palabra.
- **No probado en Arch/Wayland.** Revisar primero:
  - que quede siempre encima;
  - que el ratón atraviese el texto;
  - la transparencia;
  - que el micrófono funcione con PipeWire.
- Depende del entorno de escritorio (KDE, GNOME, Hyprland…): preguntar al usuario cuál usa si algo falla.

## Ideas para después (no hacer sin que lo pida)

- **Acciones dentro del guion**, ejecutadas al llegar a ellas: `[[slide: siguiente]]`, `[[abrir: archivo.py:12]]`, `[[ejecutar: python archivo.py]]`.
- **Una IA** que genere el guion con esas acciones a partir del código y las diapositivas.
- **Posible reescritura** en Rust + Dioxus/Tauri.
