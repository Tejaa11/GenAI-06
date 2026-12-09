from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from assistant import Index, chunks, load, respond


class DocumentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = Index(load(Path(__file__).parent / "samples"), False)

    def test_pdf_answer_and_citation(self):
        reply = respond(self.index, "How long is each observation session?", None)
        self.assertIn("15 minutes", reply)
        self.assertIn("[1] field-guide.pdf, page 1", reply)

    def test_excel_values_and_row(self):
        reply = respond(self.index, "How many little egrets were observed at Heron Bend?", None)
        self.assertIn("[1] survey.xlsx, Observations, row 2", reply)
        self.assertIn("Count: 7", reply)

    def test_unknown(self):
        self.assertFalse(self.index.search("Mars orbital velocity"))

    def test_empty_directory(self):
        with TemporaryDirectory() as directory, self.assertRaisesRegex(ValueError, "No readable"):
            load(Path(directory))

    def test_chunk_boundaries(self):
        text = " ".join(map(str, range(300)))
        parts = list(chunks("page 3", text))
        self.assertEqual(len(parts), 2)
        self.assertEqual(parts[0].text.split()[-20:], parts[1].text.split()[:20])
        self.assertTrue(parts[-1].text.endswith("299"))

    @patch("assistant.ollama", side_effect=OSError("offline"))
    def test_offline_fallback(self, _):
        self.assertIn("Retrieved excerpts", respond(self.index, "Maple Hide", "offline"))


if __name__ == "__main__":
    unittest.main()
