# CLAUDE.md

Contexto del proyecto para Claude Code. El usuario habla español: responde en español.

## Qué es

Teleprompter de escritorio. Muestra un guion encima de todas las ventanas, con fondo semitransparente, y el ratón lo atraviesa. Avanza solo siguiendo la voz del usuario (reconocimiento sin internet, en español).

Primer uso real: grabar un video explicando diapositivas (Canva en el navegador) y código (VS Code). El usuario lee el guion y cambia de ventana a mano.

Nombre: **Voxline** (antes "apuntador"; repositorio `cllojan/voxline` en GitHub). El código está en el paquete `app/` (antes se llamaba `teleapp`; ese nombre solo sigue en `QSettings("teleapp", …)` para no perder los ajustes guardados).

## Entorno

- **Equipo principal:** Arch Linux con **Wayland**. Ahí están la cámara y el micrófono y ahí se graba.
- **También funciona en Windows**, donde se escribió y probó la primera versión.
- **Python 3 + PySide6 (Qt 6) + Vosk + sounddevice + numpy.** `requirements.txt` (la app) y `requirements-dev.txt` (Piper para el simulador, pyflakes).
- **Arranque:** `bash run.sh [guion.txt]` en Linux y `run.bat` en Windows.
  - La primera vez, `run.sh` instala con pacman las librerías del sistema (portaudio, xcb-util-*, libxkbcommon-x11) y crea `.venv`.
  - El modelo `vosk-model-small-es-0.42` (~40 MB) se descarga solo en `~/.cache/vosk`.

## Arquitectura

`teleprompter.py` es solo el lanzador (lo usan `run.sh`, `run.bat` y los atajos `--cmd` del usuario). El código está en el paquete `app/`, de lo más puro a lo más concreto:

- **`core/`** (sin Qt, se prueba con `tests/`):
  - `script.py`: `parse_script` convierte el texto en tokens `word` / `note` / `break`. Lo `[entre corchetes]` es una nota que no se lee.
  - `tracker.py`: `Tracker` alinea las últimas palabras oídas con el guion (coincidencia aproximada; exige más coincidencias cuanto más lejos salta).
  - `follower.py`: `SpeechFollower` junta parciales/finales del reconocedor con contexto y alimenta al `Tracker`.
  - `document.py`: `ScriptDocument` (texto + archivo + tokens).
- **`voice/`**: `audio.py` (dispositivo, flujo a 16 kHz, `AutoGain`) y `engine.py` (`VoiceEngine`: hilo con Vosk, emite `heard(texto, es_final)`).
- **`ui/`**: `prompter.py` (cuadro del texto: pinta, scroll y animación; no decide a dónde ir), `text_layout.py` (posición de cada palabra), `control_bar.py` (botones bajo el cuadro; otra ventana porque el cuadro es click-through), `panel.py`, `editor.py`, `shortcuts_dialog.py` (ventana "Atajos de teclado"), `labels.py`.
- **`desktop/`**: `capture.py` (ocultar de grabaciones en Windows), `kwin.py` + `kwin_hover_focus.js` (foco al pasar el ratón, solo KDE), `ipc.py` (órdenes `--cmd` por `QLocalServer`; también evita dos instancias: la segunda manda `show` y sale), `obs.py` (`ObsClient`: grabar/pausar/detener por obs-websocket v5 con `QWebSocket`), `global_shortcuts.py` (`GlobalShortcuts`: atajos globales vía KGlobalAccel), `launcher.py` (entrada del menú: `--install-menu` / `--uninstall-menu`).
- **`resources/voxline.svg`**: icono (menú, barra de tareas, ventanas).
- **`actions.py`**: catálogo único de acciones (id = orden `--cmd`, texto, atajos). Sin Qt.
- **`config.py`**: atajos globales en el grupo `atajos_globales` (`global_shortcuts()` / `set_global_shortcuts()`). `Prefs` (dataclass con los ajustes y sus valores por defecto) + `Settings` (persistencia en `QSettings("teleapp", "teleprompter")`, nombre antiguo que se mantiene para no perder ajustes, y señal `changed(clave)`).
- **`status.py`**: estado de la sesión (`playing`, `locked` y el de OBS: `obs_connected`, `recording`, `rec_paused`, `rec_time`, `obs_message`) con señal `changed`.
- **`application.py`**: `App` crea y conecta todo; `App.handlers` dice qué hace cada acción.
- **`main.py`**: argumentos y XWayland (antes de importar Qt).

Reglas para mantenerla:
- Las vistas no se llaman entre sí: piden cosas con `trigger("<acción>")` y reaccionan a `Settings.changed` / `Status.changed`.
- `core/` no importa Qt.
- Los títulos de ventana (`constants.py`) los usan la regla de KWin y `kwin_hover_focus.js`: si cambian, cambiar también allí.

### Cómo añadir…
- **Una acción** (botón/tecla/`--cmd`): en `actions.py` + su método en `App.handlers` (`application.py`). `App` comprueba al arrancar que ninguna quede sin implementar.
- **Un ajuste**: un campo en `Prefs` (y su rango en `RANGES`); en el panel, una línea con `_slider` o `_checkbox`; si algo debe reaccionar, en `App._on_setting`.
- **Un elemento nuevo en el guion** (p. ej. `[[slide: siguiente]]`): un `kind` nuevo en `parse_script`; dibujarlo en `PrompterWindow._paint_text`; ejecutarlo en `App` cuando el `Tracker` lo pase.
- **Otro motor de voz** (Whisper…): una clase con las mismas señales que `VoiceEngine`.

### Pruebas
- `.venv/bin/python -m unittest`: parser, casos difíciles del `Tracker` y `ObsClient` contra un OBS falso (`tests/test_obs.py`; no toca el OBS real).
- `tools/simular_voz.py`: el guion leído con voz sintética (Piper, con `tools/generar_audio.py`), ensuciado con ruido, pasado por Vosk + `Tracker`. Mide retraso y adelanto. Usarlo antes y después de tocar el `Tracker`.

## Decisiones tomadas (y por qué)

- **Python en vez de Rust/Dioxus (decidido por el usuario, 2026-12-13).** Al principio porque había que grabar el mismo día; después se confirmó: la compatibilidad con otras apps depende del escritorio, no del lenguaje, y Dioxus usa WebKitGTK, que en Linux da más problemas con ventanas transparentes/click-through. Si algún día se migra, mejor Tauri o egui, empezando por `core/`.
- **XWayland a la fuerza.** Si hay `WAYLAND_DISPLAY`, se fija `QT_QPA_PLATFORM=xcb`, porque en Wayland nativo una app no puede quedar "siempre encima" ni hacer click-through de forma fiable. `--wayland` lo desactiva.
- **Click-through** con `WindowTransparentForInput`. Se alterna con la tecla L: desbloqueada, la ventana se mueve y redimensiona con `startSystemMove` y `startSystemResize`.
- **Sin atajos globales.** Wayland no lo permite. En su lugar, `teleprompter.py --cmd toggle|restart|up|down|lock|faster|slower|bigger|smaller|quit`, para asignarlos como atajos del escritorio.
- **Gramática restringida en Vosk.** Se reconocen solo palabras del guion más `[unk]`. Es configurable en el panel.
- **Micrófono por PipeWire y a 16 kHz.** En Linux se usa el dispositivo ALSA `pipewire` (no `hw:X,Y`, que salta PipeWire y puede quitarle la tarjeta a OBS).
- **Ganancia automática** (numpy) antes de Vosk: el micrófono del portátil del usuario llega bajo y solo reconocía hablando fuerte. Desactivable en el panel.
- **El `Tracker` se ancla también en la penúltima/antepenúltima palabra oída**, porque la última de un resultado parcial suele venir mal.
- **El `Tracker` busca en todo el resto del guion** (exige más coincidencias cuanto más lejos) para recuperarse si se queda atrás; antes, con más de 40 palabras de retraso se perdía para siempre.
- **Lo oído que ya encaja con lo recién leído no sirve de ancla** (`_consumed`): los parciales repiten la frase entera y el guion repite frases ("del medio", "la mitad izquierda/derecha"), lo que provocaba saltos hacia delante.
- **En empate (lo oído encaja igual atrás que delante), una palabra solo es nueva si lo de delante es la continuación inmediata** (≤ 2 palabras): si no, "posición" repetida dos líneas más abajo hacía saltar el texto.
- **Con ruido fuerte, Vosk entiende muy poco** y ahí ya no hay arreglo en el `Tracker` (medido con el simulador).
- **Flechas con el cursor encima del cuadro vía script de KWin:** el cuadro es click-through y Canva/VS Code son ventanas Wayland nativas, así que la app no ve el cursor; KWin sí. Sin KDE, la barra no toma el foco (`WindowDoesNotAcceptFocus`) y las flechas solo van con la barra/panel activos.
- **OBS por obs-websocket v5 con `QWebSocket`** (sin librerías extra). Puerto y contraseña se leen de la config de OBS (`~/.config/obs-studio/plugin_config/obs-websocket/config.json`); reintenta cada 3 s; los botones de grabar solo se ven con OBS conectado. El servidor WebSocket de OBS viene desactivado: hay que activarlo en OBS (Herramientas → Ajustes del servidor WebSocket). Ojo: el código de cierre 4009 (contraseña mala) llega como enum de Qt, hay que comparar `.value`.
- **Atajos globales con KGlobalAccel por D-Bus** (lo mismo que usan las apps de KDE). Se registran con `busctl` porque PySide6 no puede enviar `ai` (su `QDBusArgument` no tiene `add`); las pulsaciones se reciben con QtDBus (`globalShortcutPressed` en `/component/voxline`). La app manda (flags `SetPresent|NoAutoloading`): lo guardado en sus ajustes se impone a lo de KDE. KGlobalAccel **no** rechaza combinaciones de otras apps (se las daría a las dos), así que se comprueba antes con `getGlobalShortcutsByKey`. Al salir, `unRegister` las desactiva y la tecla queda libre. Se rechazan teclas sin Ctrl/Alt/Meta (salvo F1–F35 y multimedia) para no romper la escritura. Para probar sin teclado: `qdbus6 org.kde.kglobalaccel /component/voxline org.kde.kglobalaccel.Component.invokeShortcut <acción>`.
- **Entrada de menú** (`--install-menu`): `~/.local/share/applications/voxline.desktop` ejecuta `run.sh`; icono en `~/.local/share/icons/hicolor/scalable/apps/`. `setDesktopFileName("voxline")` hace que KDE asocie las ventanas a esa entrada (icono en la barra de tareas).
- **Traducción de Qt al español** cargada siempre (`qtbase_es`), aunque el sistema del usuario está en inglés: la app es en español.
- **La regla de KWin también oculta las ventanas hijas** del panel (p. ej. el diálogo de atajos) en las capturas: para ver la app en una captura de prueba, desactivar la regla un momento.
- **Whisper descartado por ahora:** el equipo es un Ryzen 3 3200U (2 núcleos) y además tiene que grabar con OBS.
- **Ocultar el overlay de las grabaciones:** en Windows lo hace la app (`SetWindowDisplayAffinity`). En KDE Plasma ≥ 6.x (el usuario tiene KWin 6.8) se hace con una regla de ventana de KWin: "Ocultar de las capturas y grabaciones de la pantalla" (`excludefromcapture` en `kwinrulesrc`), con título que contenga "Teleprompter". Así OBS puede grabar la pantalla completa.

## Estado

- **Funciona en Arch + KDE Plasma (Wayland, KWin 6.8):** siempre encima, click-through, transparencia, micrófono por PipeWire, seguimiento de la voz, barra de botones, flechas con el cursor encima, oculto de las grabaciones de OBS (pantalla completa).
- **Atajos globales y entrada de menú:** probados de punta a punta en KDE (atajo simulado con `invokeShortcut`, conflicto detectado con `Meta+E` de Dolphin, liberación al salir, instancia única al abrir desde el menú). Falta que el usuario asigne y pulse los suyos.
- **Botones de OBS:** conexión y autenticación verificadas con el OBS real del usuario (33.0, servidor WebSocket activado, puerto 4455); grabar/pausar/detener probados contra un OBS falso, falta que el usuario los pruebe con el real.
- **Probado en Windows** solo la primera versión (antes de la reorganización en `app/`).
- Otros escritorios (GNOME, Hyprland…): sin probar; sin KDE no hay regla de captura ni foco al pasar el ratón.

## Ideas para después (no hacer sin que lo pida)

- **Acciones dentro del guion**, ejecutadas al llegar a ellas: `[[slide: siguiente]]`, `[[abrir: archivo.py:12]]`, `[[ejecutar: python archivo.py]]`.
- **Una IA** que genere el guion con esas acciones a partir del código y las diapositivas.
- **Posible reescritura** en Rust (Tauri o egui) si se quiere distribuir como un solo ejecutable.
