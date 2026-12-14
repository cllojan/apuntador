"""Casos reales que hicieron fallar el seguimiento (ver CLAUDE.md, "Decisiones tomadas")."""
import unittest

from app.core import SpeechFollower, Tracker, parse_script

SCRIPT = """Hola a todos. En este video les voy a presentar nuestra parte del proyecto.
Primero veremos las diapositivas y después pasaremos al código.
Como pueden ver aquí, el sistema tiene tres partes principales."""

# Frases que se repiten casi iguales (provocaban saltos hacia delante)
REPETITIVE = """En cada vuelta calcula la posición del medio
y compara ese elemento con el valor buscado.
Si son iguales, devuelve su posición.
Si el valor del medio es menor, mueve el inicio una posición después del medio.
Si es mayor, mueve el fin una posición antes del medio.
Además, cuenta cada comparación.
Si es menor, sabemos que el valor solo puede estar a la derecha,
así que descartamos toda la mitad izquierda.
Y si es mayor, descartamos la mitad derecha.
Por ejemplo, en esta lista queremos encontrar el cuarenta y uno."""


def read(script: str, sentences: list[str]) -> Tracker:
    """Simula al reconocedor: cada frase llega en parciales crecientes y luego como final."""
    tracker = Tracker(parse_script(script))
    follower = SpeechFollower(tracker)
    for sentence in sentences:
        words = sentence.split()
        for k in range(1, len(words) + 1):
            follower.feed(" ".join(words[:k]), final=False)
        follower.feed(sentence, final=True)
    return tracker


class TrackerTest(unittest.TestCase):
    def test_follows_perfect_reading(self):
        t = read(SCRIPT, [
            "hola a todos en este video les voy a presentar nuestra parte del proyecto",
            "primero veremos las diapositivas y después pasaremos al código",
            "como pueden ver aquí el sistema tiene tres partes principales",
        ])
        self.assertEqual(t.pos, len(t.words))

    def test_tolerates_missing_words(self):
        t = read(SCRIPT, [
            "hola [unk] todos en [unk] video les voy presentar nuestra parte del [unk]",
            "primero [unk] las diapositivas y [unk] pasaremos al código",
            "como pueden [unk] aquí el sistema [unk] tres partes",
        ])
        self.assertGreaterEqual(t.pos, len(t.words) - 1)

    def test_tolerates_wrong_words(self):
        t = read(SCRIPT, [
            "hola a todos en este video les voy a presentar nuestra parte de proyecto parte",
            "primero veremos la diapositiva y después pasar al código sistema",
            "como pueden ver aquí el sistema tiene tres partes principales",
        ])
        self.assertEqual(t.pos, len(t.words))

    def test_old_words_in_partial_do_not_jump_ahead(self):
        # "posición del medio" ya se leyó, pero se repite más adelante en el guion
        t = Tracker(parse_script(REPETITIVE))
        t.pos = t.words.index("con")  # acaba de leer "…compara ese elemento"
        start = t.pos
        heard = "posición del medio compara elementos aumenta".split()
        for k in range(1, len(heard) + 1):
            t.update(heard[:k])
        self.assertEqual(t.pos, start)
        for k in range(len(heard) + 1, len(heard) + 5):
            t.update((heard + "con el valor buscado".split())[:k])
        self.assertEqual(t.words[t.pos - 1], "buscado")

    def test_symmetric_phrases(self):
        # "la mitad izquierda" / "la mitad derecha": la segunda no es lo ya leído
        t = Tracker(parse_script(REPETITIVE))
        t.pos = t.words.index("y", t.words.index("izquierda"))
        t.update("izquierda y si es mayor descartamos la mitad derecha".split())
        self.assertEqual(t.words[t.pos - 1], "derecha")

    def test_recovers_after_falling_far_behind(self):
        t = Tracker(parse_script(REPETITIVE))
        t.update("queremos encontrar el cuarenta y uno".split())
        self.assertEqual(t.pos, len(t.words))

    def test_does_not_jump_far_on_a_single_word(self):
        t = Tracker(parse_script(REPETITIVE))
        t.update(["cuarenta"])
        self.assertEqual(t.pos, 0)


if __name__ == "__main__":
    unittest.main()
