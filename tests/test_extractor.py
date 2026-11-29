import json
from pathlib import Path
import unittest

from lawlinks import LawLinkExtractor
from lawlinks.extractor import WORD, normalize_text, normalize_word
from tests.cases import CASES, link


ROOT = Path(__file__).resolve().parents[1]


class ManualTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.extractor = LawLinkExtractor.from_path(ROOT / "law_aliases.json")


def make_case(text, expected):
    def test(self):
        self.assertEqual(self.extractor.extract(text), expected, text)
    return test


for name, text, expected in CASES:
    setattr(ManualTests, "test_" + name, make_case(text, expected))


class DictionaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.extractor = LawLinkExtractor.from_path(ROOT / "law_aliases.json")

    def test_all_unambiguous_canonical_names(self):
        index = {}
        for key, aliases in self.extractor.aliases.items():
            normalized = tuple(normalize_word(m[0]) for m in WORD.finditer(normalize_text(aliases[0])))
            index.setdefault(normalized, set()).add(int(key))
        checked = 0
        for key, aliases in self.extractor.aliases.items():
            normalized = tuple(normalize_word(m[0]) for m in WORD.finditer(normalize_text(aliases[0])))
            if len(index[normalized]) != 1:
                continue
            with self.subTest(law_id=key):
                self.assertEqual(self.extractor.extract("ст. 99 " + aliases[0]), [link(int(key), "99")])
                checked += 1
        self.assertGreater(checked, 1000)

    def test_metadata_resolves_same_title(self):
        extractor = LawLinkExtractor({
            "101": ["Федеральный закон №1-ФЗ от 01.01.2020 «О примере»", "«О примере»"],
            "102": ["Федеральный закон №2-ФЗ от 02.01.2020 «О примере»", "«О примере»"],
        })
        self.assertEqual(extractor.extract("ст. 5 Федерального закона от 02.01.2020 №2-ФЗ «О примере»"), [link(102, "5")])
        self.assertEqual(extractor.extract("ст. 5 «О примере»"), [link(None, "5")])

    def test_all_unambiguous_aliases(self):
        index = {}
        for key, aliases in self.extractor.aliases.items():
            for alias in aliases:
                tokens = tuple(normalize_word(m[0]) for m in WORD.finditer(normalize_text(alias)))
                index.setdefault(tokens, set()).add(int(key))
        checked = 0
        for key, aliases in self.extractor.aliases.items():
            for alias in aliases:
                tokens = tuple(normalize_word(m[0]) for m in WORD.finditer(normalize_text(alias)))
                if len(index[tokens]) != 1:
                    continue
                with self.subTest(law_id=key, alias=alias):
                    self.assertEqual(self.extractor.extract("ст. 99 " + alias), [link(int(key), "99")])
                    checked += 1
        self.assertGreater(checked, 17000)

    def test_conflicting_metadata_is_not_guessed(self):
        self.assertEqual(self.extractor.extract("ст. 5 ФЗ №152-ФЗ от 26.10.2002"), [link(None, "5")])

    def test_no_references_from_inside_document_title(self):
        aliases = self.extractor.aliases["121"]
        self.assertEqual(self.extractor.extract("ст. 1 " + aliases[0]), [link(121, "1")])

    def test_input_does_not_modify_dictionary(self):
        before = json.dumps(self.extractor.aliases, ensure_ascii=False)
        self.extractor.extract("ст. 1 ФЗ №999999-ФЗ, пп. 2 п. 1 ст. 2 НК РФ")
        self.assertEqual(before, json.dumps(self.extractor.aliases, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
