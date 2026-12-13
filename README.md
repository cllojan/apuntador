# Teleprompter

Texto transparente encima de todo: el ratón lo atraviesa y avanza siguiendo tu voz (sin internet, en español).

## Arrancar

- **Linux (Arch):** `bash run.sh guion.txt`. La primera vez instala las dependencias.
- **Windows:** `run.bat guion.txt`

La primera vez descarga el modelo de voz (~40 MB).

## Guion

Es un archivo `.txt` normal. Lo que va `[entre corchetes]` es una nota: se ve en azul pero no hace falta leerlo (por ejemplo `[cambia a VS Code]`).

## Uso

1. Pulsa **🔓 Mover / redimensionar**. Arrastra el texto adonde quieras y ajusta el tamaño desde la esquina.
2. Pulsa **L** o **🔒 Fijar**. A partir de ahí el ratón atraviesa el texto.
3. Pulsa **🎤 Empezar a escuchar** (o Espacio) y lee. La palabra amarilla es la siguiente que tienes que decir.

Atajos en la ventana de control:

| Tecla | Acción |
|---|---|
| Espacio | Iniciar / pausar |
| Inicio | Volver al principio |
| ↑ / ↓ | Subir o bajar una línea |
| L | Fijar / mover el texto |
| + / - | Más o menos velocidad (modo automático) |
| Ctrl + / Ctrl - | Letra más grande o más pequeña |

**Atajos globales:** en Wayland las apps no pueden capturar teclas globales. Puedes crear atajos en tu escritorio (por ejemplo en KDE: Configuración → Atajos → Atajo personalizado) que ejecuten:

```
/ruta/a/teleapp/.venv/bin/python /ruta/a/teleapp/teleprompter.py --cmd toggle
```

Órdenes disponibles: `toggle restart up down lock faster slower bigger smaller quit`.

## Grabar

- **Windows:** el teleprompter no sale en grabaciones ni al compartir pantalla.
- **Linux:** no se puede ocultar una ventana de la captura de pantalla completa. En OBS usa la fuente **Captura de ventana** y elige VS Code o el navegador con Canva: así el texto no sale en el video.
