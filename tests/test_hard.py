"""Regressions from the third challenge round and expansion safeguards."""

from pathlib import Path
import unittest

from benchmarks.hard_cases import CASES, L
from lawlinks import LawLinkExtractor


class HardCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.extractor = LawLinkExtractor.from_path(Path(__file__).resolve().parents[1] / 'law_aliases.json')


def make_case(text, expected):
    def test(self):
        self.assertEqual(self.extractor.extract(text), expected, text)
    return test


for name, _, text, expected in CASES:
    setattr(HardCases, 'test_' + name, make_case(text, expected))


class HardSafeguards(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.extractor = LawLinkExtractor.from_path(Path(__file__).resolve().parents[1] / 'law_aliases.json')

    def test_custom_acronym_does_not_leak_between_requests(self):
        self.extractor.extract('ст. 14 Закона «О персональных данных» (далее — НК). ст. 15 НК.')
        self.assertEqual(self.extractor.extract('ст. 15 НК'), [L(15, '15')])

    def test_custom_short_alias_preserves_long_canonical_title(self):
        text = 'ст. 14 Закона «О персональных данных» (далее — НК). ст. 15 НК РФ.'
        self.assertEqual(self.extractor.extract(text), [L(330, '14'), L(15, '15')])

    def test_possessive_does_not_cross_paragraph(self):
        self.assertEqual(self.extractor.extract('ст. 10 НК РФ.\n\nЕё пункт 2.'),
                         [L(15, '10'), L(None, None, '2')])

    def test_possessive_does_not_choose_one_of_several_articles(self):
        self.assertEqual(self.extractor.extract('ст. 10, 20 НК РФ. Её пункт 2.'),
                         [L(15, '10'), L(15, '20'), L(None, None, '2')])

    def test_nested_ranges_cannot_expand_to_one_billion_objects(self):
        self.assertEqual(self.extractor.extract('пп. 1-1000 п. 1-1000 ст. 1-1000 НК РФ'),
                         [L(15, str(a), '1-1000', '1-1000') for a in range(1, 1001)])

    def test_reasonable_cartesian_product_is_fully_expanded(self):
        expected = [L(15, str(a), str(p), str(s))
                    for a in range(1, 21) for p in range(1, 21) for s in range(1, 21)]
        self.assertEqual(self.extractor.extract('пп. 1-20 п. 1-20 ст. 1-20 НК РФ'), expected)

    def test_many_distinct_references_keep_order(self):
        text = ' '.join(f'п. 2 ст. {a} НК РФ.' for a in range(1, 1001))
        self.assertEqual(self.extractor.extract(text), [L(15, str(a), '2') for a in range(1, 1001)])

    def test_context_rules_generalize_across_codices(self):
        for law, name in [(0, 'АПК РФ'), (5, 'ГК РФ'), (13, 'УК РФ'), (15, 'НК РФ'), (17, 'КоАП РФ')]:
            for article, point in [('37', '4'), ('100.2', '1.01'), ('999', '8')]:
                with self.subTest(law=law, article=article, point=point):
                    text = f'п. {point} ст. {article} {name}. подп. в указанного пункта.'
                    self.assertEqual(self.extractor.extract(text),
                                     [L(law, article, point), L(law, article, point, 'в')])

    def test_edition_date_never_resolves_ambiguous_number(self):
        for date in ['27.07.2006', '11.11.2003', '01.01.2020']:
            with self.subTest(date=date):
                self.assertEqual(self.extractor.extract(f'ст. 14 ФЗ №152-ФЗ (ред. от {date})'), [L(None, '14')])

    def test_same_article_with_repeated_explicit_codex(self):
        self.assertEqual(self.extractor.extract('ст. 10 НК РФ. п. 2 той же статьи НК РФ.'),
                         [L(15, '10'), L(15, '10', '2')])

    def test_same_point_with_repeated_explicit_codex(self):
        self.assertEqual(self.extractor.extract('п. 2 ст. 10 НК РФ. подп. б того же пункта НК РФ.'),
                         [L(15, '10', '2'), L(15, '10', '2', 'б')])

    def test_explicit_different_codex_blocks_article_inheritance(self):
        self.assertEqual(self.extractor.extract('ст. 10 НК РФ. п. 2 той же статьи ГК РФ.'),
                         [L(15, '10'), L(5, None, '2')])
