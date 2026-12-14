"""Lógica pura del teleprompter (sin Qt, sin micrófono): se puede probar por separado."""
from .document import ScriptDocument
from .follower import SpeechFollower
from .script import Token, normalize, parse_script, script_vocabulary
from .tracker import Tracker

__all__ = ["ScriptDocument", "SpeechFollower", "Token", "Tracker", "normalize", "parse_script",
           "script_vocabulary"]
