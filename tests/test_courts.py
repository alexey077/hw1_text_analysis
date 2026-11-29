"""Frozen real-source regressions and corpus provenance checks."""
import gzip
import hashlib
import json
from pathlib import Path
import unittest

from benchmarks.court_cases import DATA, cases, corpus
from lawlinks import LawLinkExtractor


class CourtSourceIntegrity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.documents = corpus()
        cls.cases = cases()

    def test_two_hundred_distinct_decisions(self):
        self.assertEqual(len(self.documents), 200)
        self.assertEqual(len({doc['url'] for doc in self.documents}), 200)
        self.assertEqual(len({doc['text_sha256'] for doc in self.documents}), 200)
        self.assertEqual({group: sum(doc['group'] == group for doc in self.documents)
                          for group in {doc['group'] for doc in self.documents}},
                         {group: 20 for group in ['GK','GPK','APK','UK','UPK','KOAP','NK','TK','SK','ZHK']})

    def test_every_reviewed_excerpt_is_an_unchanged_source_slice(self):
        documents = {doc['id']: doc for doc in self.documents}
        self.assertEqual(len(self.cases), 200)
        self.assertEqual({c['id'] for c in self.cases}, set(documents))
        for case in self.cases:
            with self.subTest(id=case['id']):
                doc = documents[case['id']]
                self.assertEqual(case['text'], doc['text'][case['source_start']:case['source_end']])
                self.assertEqual(case['source_url'], doc['url'])
                self.assertGreater(len(doc['text'].strip()), 500)
                self.assertEqual(hashlib.sha256(doc['text'].encode()).hexdigest(), doc['text_sha256'])

    def test_frozen_hashes(self):
        manifest = json.loads((DATA/'manifest.json').read_text())
        protocol = json.loads((DATA/'annotation_protocol.json').read_text())
        self.assertEqual(hashlib.sha256(gzip.decompress((DATA/'corpus.jsonl.gz').read_bytes())).hexdigest(), manifest['corpus_sha256'])
        self.assertEqual(hashlib.sha256((DATA/'audit.jsonl').read_bytes()).hexdigest(), protocol['audit_sha256'])


class RealCourtRegressions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.extractor = LawLinkExtractor.from_path(DATA.parents[1]/'law_aliases.json')


def make_case(case):
    def test(self):
        self.assertEqual(self.extractor.extract(case['text']), case['expected'], case['source_url'])
    if case['id'] == 'SK-03':
        # The excerpt ends with a bare "пункт 18" referring to a Plenum
        # quotation. Its external document context is not retained by /detect.
        test = unittest.expectedFailure(test)
    return test


for case in cases():
    setattr(RealCourtRegressions, 'test_'+case['id'].replace('-', '_'), make_case(case))
