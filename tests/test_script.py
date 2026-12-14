import unittest

from app.core import ScriptDocument, normalize, parse_script, script_vocabulary


class ParseScriptTest(unittest.TestCase):
    def test_words_notes_and_breaks(self):
        tokens = parse_script("Hola [nota aquí] mundo.\n\nAdiós")
        kinds = [(t.kind, t.text) for t in tokens]
        self.assertEqual(kinds, [
            ("word", "Hola"), ("note", "[nota"), ("note", "aquí]"), ("word", "mundo."),
            ("break", ""), ("break", ""), ("word", "Adiós"),
        ])

    def test_trailing_breaks_removed(self):
        self.assertEqual(parse_script("hola\n\n\n")[-1].kind, "word")

    def test_normalize(self):
        self.assertEqual(normalize("Configuración,"), "configuracion")
        self.assertEqual(normalize("¿Año?"), "ano")  # la ñ pierde la tilde (igual en guion y voz)

    def test_vocabulary_keeps_accents_and_skips_notes(self):
        vocab = script_vocabulary(parse_script("La búsqueda [no se lee] binaria. La"))
        self.assertEqual(vocab, ["binaria", "búsqueda", "la"])

    def test_document_label(self):
        self.assertEqual(ScriptDocument("hola").label, "(guion sin guardar)")


if __name__ == "__main__":
    unittest.main()
