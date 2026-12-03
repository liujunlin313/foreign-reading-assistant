import tempfile
import unittest
from pathlib import Path

from reader.gutenberg import Gutenberg, parse_book


class DiscoveryTest(unittest.TestCase):
    def test_edition_language_is_preserved(self):
        record = {"id": 798, "media_type": "Text", "copyright": False, "languages": ["fr"], "title": "Le rouge et le noir"}
        self.assertIsNone(parse_book(record))
        self.assertEqual(parse_book(record, "").language, "fr")

    def test_source_catalogue_orders_actual_english_and_french_editions(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "books.csv"
            path.write_text("gutenberg_id,title,author,language,has_text,rights\n"
                            "798,Le rouge et le noir: chronique du XIXe siècle,Stendhal,fr,TRUE,Public domain in the USA.\n"
                            "44747,The Red and the Black: A Chronicle of 1830,Stendhal,en,TRUE,Public domain in the USA.\n",
                            encoding="utf-8")
            source = Gutenberg(path)
            for query in ("红与黑", "redandblack", "blackandred"):
                self.assertEqual([b.id for b in source.catalog(query=query, language="")], [798, 44747])
                self.assertEqual([b.language for b in source.catalog(query=query, language="fr")], ["fr"])
