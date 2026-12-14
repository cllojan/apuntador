"""Constantes compartidas (sin Qt)."""
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent  # donde se busca guion.txt
ICON_PATH = Path(__file__).resolve().parent / "resources" / "apuntador.svg"
DESKTOP_ID = "apuntador"  # nombre del .desktop y del icono en el menú (ver desktop/launcher.py)

MODEL_NAME = "vosk-model-small-es-0.42"  # se descarga solo en ~/.cache/vosk
SERVER_NAME = "apuntador-teleprompter"  # canal local para las órdenes --cmd

# Títulos de ventana. La regla de KWin que oculta el teleprompter de las grabaciones busca
# "Teleprompter" en el título, y desktop/kwin_hover_focus.js usa OVERLAY_TITLE y BAR_TITLE:
# si los cambias, cámbialos también allí.
OVERLAY_TITLE = "Teleprompter"
BAR_TITLE = "Teleprompter · botones"
PANEL_TITLE = "Teleprompter · control"

SAMPLE_SCRIPT = """[Este es un guion de ejemplo. Lo que va entre corchetes es una nota: se ve, pero no hace falta leerlo.]
Hola a todos. En este video les voy a presentar nuestra parte del proyecto.
Primero veremos las diapositivas y después pasaremos al código.

[Cambia a la siguiente diapositiva]
Como pueden ver aquí, el sistema tiene tres partes principales.
La primera se encarga de recibir los datos, la segunda los procesa y la tercera muestra los resultados.

[Abre Visual Studio Code]
Ahora vamos al código. Esta función es la que valida los datos de entrada.
Si los datos son correctos, continúa con el proceso. Si no, muestra un mensaje de error.

Y eso es todo de mi parte. Muchas gracias.
"""
