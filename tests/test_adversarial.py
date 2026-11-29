"""Challenge regressions and safeguards for contextual inference."""

from pathlib import Path
import unittest

from benchmarks.adversarial_cases import CASES, L
from lawlinks import LawLinkExtractor


class ChallengeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.extractor = LawLinkExtractor.from_path(Path(__file__).resolve().parents[1] / "law_aliases.json")


def make_case(text, expected):
    def test(self):
        self.assertEqual(self.extractor.extract(text), expected, text)
    return test


for name, _, text, expected in CASES:
    setattr(ChallengeTests, "test_" + name, make_case(text, expected))


class ContextSafeguards(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.extractor = LawLinkExtractor.from_path(Path(__file__).resolve().parents[1] / "law_aliases.json")

    def test_defined_alias_does_not_leak_to_next_request(self):
        self.assertEqual(self.extractor.extract(
            "ст. 14 Закона «О персональных данных» (далее — Закон). ст. 15 Закона"),
            [L(330, "14"), L(330, "15")])
        self.assertEqual(self.extractor.extract("ст. 15 Закона"), [L(None, "15")])

    def test_pronoun_does_not_leak_to_next_request(self):
        self.extractor.extract("ст. 10 НК РФ")
        self.assertEqual(self.extractor.extract("п. 2 той же статьи"), [L(None, None, "2")])

    def test_redefined_alias_uses_latest_definition(self):
        text = ("ст. 14 Закона «О персональных данных» (далее — Закон). "
                "ст. 20 Закона «О полиции» (далее — Закон). ст. 15 Закона.")
        self.assertEqual(self.extractor.extract(text), [L(330, "14"), L(249, "20"), L(249, "15")])

    def test_unknown_antecedent_blocks_old_known_law(self):
        text = "ст. 10 НК РФ. ст. 20 неизвестного кодекса. п. 2 того же кодекса."
        self.assertEqual(self.extractor.extract(text), [L(15, "10"), L(None, "20"), L(None, None, "2")])

    def test_distant_pronoun_does_not_inherit(self):
        text = "ст. 10 НК РФ. " + "Обстоятельства дела изучены. " * 40 + "п. 2 той же статьи."
        self.assertEqual(self.extractor.extract(text), [L(15, "10"), L(None, None, "2")])

    def test_paragraph_boundary_blocks_pronoun(self):
        for gap in ["\n\n", "\n \n", "\n\t\n"]:
            with self.subTest(gap=gap):
                self.assertEqual(self.extractor.extract(f"ст. 10 НК РФ.{gap}п. 2 той же статьи."),
                                 [L(15, "10"), L(None, None, "2")])

    def test_unknown_latin_number_not_resolved_from_date_alone(self):
        for prefix in ["No", "N°", "N", "№"]:
            with self.subTest(prefix=prefix):
                self.assertEqual(self.extractor.extract(f"ст. 10 ФЗ {prefix}999999-ФЗ от 26.10.2002"), [L(None, "10")])

    def test_bare_acronym_query_is_accepted(self):
        self.assertEqual(self.extractor.extract("НК"), [L(15)])

    def test_no_reference_from_declaration_itself(self):
        self.assertEqual(self.extractor.extract("Согласно НК РФ (далее — НК РФ)"), [L(15)])

    def test_coordinate_laws_do_not_cross_sentence(self):
        self.assertEqual(self.extractor.extract("ст. 10 НК РФ. И ГК РФ."), [L(15, "10"), L(5)])

    def test_separator_after_children_keeps_them_with_left_article(self):
        self.assertEqual(self.extractor.extract("ст. 10 п. 1 и п. 2, ст. 20 НК РФ"),
                         [L(15, "10", "1"), L(15, "10", "2"), L(15, "20")])

    def test_separator_before_children_keeps_them_with_right_article(self):
        self.assertEqual(self.extractor.extract("ст. 10, п. 1 и п. 2 ст. 20 НК РФ"),
                         [L(15, "10"), L(15, "20", "1"), L(15, "20", "2")])

    def test_multiple_postfix_points(self):
        self.assertEqual(self.extractor.extract("п. 1 ст. 10, п. 2 и п. 3 ст. 20 НК РФ"),
                         [L(15, "10", "1"), L(15, "20", "2"), L(15, "20", "3")])

    def test_multiple_prefix_subpoints(self):
        self.assertEqual(self.extractor.extract("п. 1 подп. а и подп. б, п. 2 ст. 10 НК РФ"),
                         [L(15, "10", "1", "а"), L(15, "10", "1", "б"), L(15, "10", "2")])

    def test_same_article_inside_one_explicit_reference(self):
        self.assertEqual(self.extractor.extract("п. 1 ст. 10 и п. 2 той же статьи НК РФ"),
                         [L(15, "10", "1"), L(15, "10", "2")])

    def test_zero_id_in_context_resolution(self):
        self.assertEqual(self.extractor.extract("ст. 10 АПК РФ. п. 2 этой статьи."),
                         [L(0, "10"), L(0, "10", "2")])
