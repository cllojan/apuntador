# Voxline

Teleprompter de escritorio. Texto transparente encima de todo: el ratón lo atraviesa y avanza siguiendo tu voz (sin internet, en español).

## Arrancar

**Desde el menú:** `bash run.sh --install-menu` añade **Voxline** (con su icono) al menú de aplicaciones. Para quitarlo: `--uninstall-menu`. Si ya está abierta, abrirla otra vez solo muestra el panel.

**Desde la terminal:**

- **Linux (Arch):** `bash run.sh guion.txt`. La primera vez instala las dependencias.
- **Windows:** `run.bat guion.txt`

La primera vez descarga el modelo de voz (~40 MB).

## Guion

Es un archivo `.txt` normal. Lo que va `[entre corchetes]` es una nota: se ve en azul pero no hace falta leerlo (por ejemplo `[cambia a VS Code]`).

## Uso

1. Pulsa **🔓 Mover / redimensionar**. Arrastra el texto adonde quieras y ajusta el tamaño desde la esquina.
2. Pulsa **L** o **🔒 Fijar**. A partir de ahí el ratón atraviesa el texto.
3. Pulsa **🎤 Empezar a escuchar** (o Espacio) y lee. La palabra amarilla es la siguiente que tienes que decir.

Debajo del texto hay una barra con **▲ Atrás**, **▼ Adelante**, **🎤 Escuchar** y **⟲** (se puede ocultar en el panel). En KDE, con el cursor encima del texto o de la barra, las flechas mueven el texto; al sacar el cursor vuelven a la ventana que estabas usando.

Atajos (con el panel, el texto o la barra activos):

| Tecla | Acción |
|---|---|
| Espacio | Empezar / pausar |
| Inicio | Volver al principio |
| ↑ / ← | Línea anterior |
| ↓ / → | Línea siguiente |
| L | Fijar / mover el texto |
| + / - | Más o menos velocidad (modo automático) |
| Ctrl + / Ctrl - | Letra más grande o más pequeña |
| Ctrl O | Abrir guion |

**Atajos globales (funcionan desde cualquier ventana):** en KDE Plasma, pulsa **⌨ Atajos de teclado…** en el panel y elige una combinación para cada acción (por ejemplo `Ctrl+Alt+Espacio` para empezar/pausar o `F8` para grabar en OBS). Si la combinación ya la usa otra app, te dice cuál. Se desactivan al cerrar la app.

En otros escritorios, crea atajos del sistema que ejecuten:

```
/ruta/a/voxline/.venv/bin/python /ruta/a/voxline/teleprompter.py --cmd toggle
```

Órdenes disponibles: `toggle restart up down lock faster slower bigger smaller record record_pause record_stop open edit shortcuts show quit`.

## Grabar

### Botones de OBS

Con OBS abierto, la barra bajo el texto muestra **⏺ Grabar**; mientras grabas, el tiempo (**● 01:23**), **⏸ Pausar** y **⏹ Detener**. La primera vez, activa el servidor en OBS: **Herramientas → Ajustes del servidor WebSocket → Activar servidor WebSocket**. La app lee el puerto y la contraseña de OBS sola. Se puede desactivar en el panel ("Controlar OBS").

### Que no salga el texto en el video

- **Windows:** el teleprompter no sale en grabaciones ni al compartir pantalla.
- **KDE Plasma:** crea una regla de ventana (Preferencias del sistema → Gestión de ventanas → Reglas de ventanas) para las ventanas cuyo título contenga `Teleprompter`, con la propiedad **"Ocultar de las capturas y grabaciones de la pantalla"** forzada a Sí. Así OBS puede grabar la pantalla completa sin que salga el texto.
- **Otros escritorios Linux:** en OBS captura solo la ventana que quieras mostrar (navegador, VS Code).

## Código

El código está en `app/` (`teleprompter.py` es solo el lanzador):

```
app/
  core/      guion y seguimiento de la voz (sin Qt)
  voice/     micrófono y Vosk
  ui/        ventanas: texto, barra, panel, editor
  desktop/   grabaciones, KWin, OBS, órdenes --cmd
  actions.py todas las acciones (botones, teclas, --cmd)
  config.py  ajustes y sus valores por defecto
  application.py  une todo
```

Herramientas de desarrollo: `.venv/bin/pip install -r requirements-dev.txt`. Pruebas: `.venv/bin/python -m unittest`. Para medir el seguimiento de la voz con un guion leído por voz sintética, ver `tools/simular_voz.py`.
