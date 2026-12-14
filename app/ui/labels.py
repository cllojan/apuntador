"""Textos de los botones que cambian según el estado (compartidos por panel y barra)."""
from __future__ import annotations


def play_label(mode: str, playing: bool, short: bool = False) -> str:
    if playing:
        return "⏸ Pausar" if short or mode != "voz" else "⏸ Dejar de escuchar"
    if mode == "voz":
        return "🎤 Escuchar" if short else "🎤 Empezar a escuchar"
    return "▶ Iniciar"


def short_time(timecode: str) -> str:
    """'00:01:23' → '01:23'; con horas se deja entero."""
    return timecode[3:] if timecode.startswith("00:") else timecode


KEY_NAMES = {"Space": "Espacio", "Home": "Inicio", "Up": "↑", "Down": "↓", "Left": "←", "Right": "→",
             "Ctrl++": "Ctrl +", "Ctrl+-": "Ctrl -"}
HIDDEN_KEYS = {"=", "Ctrl+="}  # alternativas para teclados sin "+" directo


def keys_text(keys) -> str:
    """("Up", "Left") → "↑/←"."""
    return "/".join(KEY_NAMES.get(k, k) for k in keys if k not in HIDDEN_KEYS)


def lock_label(locked: bool) -> str:
    return "🔓 Mover / redimensionar el texto" if locked else "🔒 Fijar (el ratón lo atraviesa)"
