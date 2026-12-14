"""Catálogo de acciones: lo que el usuario puede pedirle a la app.

Cada acción tiene un id (que también es la orden de ``--cmd``), un texto y sus atajos de
teclado dentro de la app (``keys``). Los botones, los atajos y las órdenes externas salen de
esta lista, y lo que hace cada una se define en ``App.handlers`` (application.py).
Los atajos globales (fuera de la app) los elige el usuario en "Atajos de teclado".

Para añadir una acción:
    1. Añádela aquí.
    2. Implementa su método en ``App`` y regístralo en ``App.handlers``.
    3. (Opcional) Ponle un botón en el panel o en la barra con ``trigger("<id>")``.

Sin Qt: ``main.py`` lo importa antes de cargar Qt para validar ``--cmd``.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Action:
    id: str
    label: str
    keys: tuple[str, ...] = ()  # QKeySequence: "Space", "Ctrl+O", "Up"…


ACTIONS: tuple[Action, ...] = (
    Action("toggle", "Empezar / pausar", ("Space",)),
    Action("restart", "Volver al principio", ("Home",)),
    Action("up", "Línea anterior", ("Up", "Left")),
    Action("down", "Línea siguiente", ("Down", "Right")),
    Action("lock", "Fijar / mover el texto", ("L",)),
    Action("faster", "Más velocidad (modo automático)", ("+", "=")),
    Action("slower", "Menos velocidad (modo automático)", ("-",)),
    Action("bigger", "Letra más grande", ("Ctrl++", "Ctrl+=")),
    Action("smaller", "Letra más pequeña", ("Ctrl+-",)),
    Action("record", "Grabar en OBS"),
    Action("record_pause", "Pausar / reanudar la grabación de OBS"),
    Action("record_stop", "Detener la grabación de OBS"),
    Action("open", "Abrir guion…", ("Ctrl+O",)),
    Action("edit", "Editar guion"),
    Action("shortcuts", "Atajos de teclado…"),
    Action("show", "Mostrar el panel"),
    Action("quit", "Salir"),
)

BY_ID = {a.id: a for a in ACTIONS}
COMMANDS = [a.id for a in ACTIONS]
