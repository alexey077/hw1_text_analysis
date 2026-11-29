"""Evaluate full public decisions plus separately reviewed source paragraphs.

Full-document accuracy has no exhaustive gold annotation. Source hyperlink
coverage is a diagnostic only. Precision/recall/F1 apply to reviewed paragraphs.
"""
from __future__ import annotations
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import http.client
import importlib.util
import json
from pathlib import Path
import re
import sys
from time import perf_counter
from urllib.parse import urlsplit

from benchmarks.court_cases import DATA, corpus, cases
from benchmarks.run import multiset
from lawlinks import LawLinkExtractor

ROOT = DATA.parents[1]
SLUGS = {'gk-rf-chast1': 5, 'gk-rf-chast2': 5, 'gk-rf-chast3': 5, 'gk-rf-chast4': 5,
         'gpk-rf': 6, 'apk-rf': 0, 'uk-rf': 13, 'upk-rf': 12, 'koap': 17,
         'nk-rf-chast1': 15, 'nk-rf-chast2': 15, 'tk-rf': 10, 'sk-rf': 8, 'zhk-rf': 7}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--url')
    p.add_argument('--source', type=Path, help='Optional saved extractor source for a reproducible before/after comparison')
    p.add_argument('--label')
    p.add_argument('--allow-mismatches', action='store_true', help='Produce a diagnostic report without failing on reviewed-excerpt mismatches; time limit and data checks still apply')
    args = p.parse_args()
    docs, audit = corpus(), cases()
    assert len(docs) == len(audit) == 200
    assert len({d['url'] for d in docs}) == len({d['text_sha256'] for d in docs}) == 200
    documents = {d['id']: d for d in docs}
    for case in audit:
        doc = documents[case['id']]
        assert doc['text'][case['source_start']:case['source_end']] == case['text']
    startup = perf_counter()
    connection = None
    source = args.source or ROOT / 'lawlinks/extractor.py'
    extractor_type = LawLinkExtractor
    if args.source:
        spec = importlib.util.spec_from_file_location('saved_court_extractor', args.source)
        module = importlib.util.module_from_spec(spec); sys.modules[spec.name] = module; spec.loader.exec_module(module)
        extractor_type = module.LawLinkExtractor
    if args.url:
        url = urlsplit(args.url); cls = http.client.HTTPSConnection if url.scheme == 'https' else http.client.HTTPConnection
        connection = cls(url.hostname, url.port, timeout=30)
        def extract(text):
            connection.request('POST', url.path or '/detect', json.dumps({'text': text}, ensure_ascii=False).encode(), {'Content-Type': 'application/json'})
            response = connection.getresponse(); body = response.read()
            if response.status != 200:raise RuntimeError(f'HTTP {response.status}: {body[:200]!r}')
            return json.loads(body)['links']
    else:
        extract = extractor_type.from_path(ROOT / 'law_aliases.json').extract
    startup_seconds = perf_counter() - startup
    full_results, audit_results = [], []
    started = perf_counter()
    try:
        for doc in docs:
            before = perf_counter(); actual = extract(doc['text']); seconds = perf_counter() - before
            pairs = {(x['law_id'], x['article']) for x in actual}
            anchors = set()
            for anchor in doc['source_anchors']:
                match = re.search(r'/law/([^/]+)/.*?/statia-(\d+(?:\.\d+)*)(?:_\d+)?/', anchor['href'])
                if match and match[1] in SLUGS:anchors.add((SLUGS[match[1]], match[2]))
            missing = sorted(anchors - pairs)
            full_results.append({'id': doc['id'], 'source_url': doc['url'], 'group': doc['group'],
                                 'characters': len(doc['text']), 'links': len(actual), 'seconds': seconds,
                                 'source_anchor_pairs': len(anchors), 'anchor_pairs_present': len(anchors & pairs),
                                 'missing_anchor_pairs': missing})
        full_seconds = perf_counter() - started
        for case in audit:
            actual = extract(case['text']); a, e = multiset(actual), multiset(case['expected'])
            audit_results.append({**case, 'actual': actual, 'passed': actual == case['expected'],
                                  'tp': sum((a & e).values()), 'fp': sum((a - e).values()), 'fn': sum((e - a).values())})
    finally:
        if connection:connection.close()
    groups = {}
    for result in audit_results:
        group = groups.setdefault(result['group'], {'texts': 0, 'exact_matches': 0, 'tp': 0, 'fp': 0, 'fn': 0})
        group['texts'] += 1; group['exact_matches'] += result['passed']
        for key in ['tp', 'fp', 'fn']:group[key] += result[key]
    tp, fp, fn = [sum(r[key] for r in audit_results) for key in ['tp', 'fp', 'fn']]
    anchor_total = sum(r['source_anchor_pairs'] for r in full_results)
    present = sum(r['anchor_pairs_present'] for r in full_results)
    report = {'note': 'Full texts are real judicial acts. No exhaustive full-document gold exists here. Accuracy metrics below concern only independently reviewed source paragraphs, not all citations in all 200 acts. Hyperlink coverage is a weak diagnostic, not recall or precision.',
              'created_at': datetime.now(timezone.utc).isoformat(), 'label': args.label,
              'transport': args.url or 'direct', 'extractor_sha256': hashlib.sha256(source.read_bytes()).hexdigest() if not args.url else None,
              'corpus_sha256': json.loads((DATA / 'manifest.json').read_text())['corpus_sha256'],
              'audit_sha256': hashlib.sha256((DATA / 'audit.jsonl').read_bytes()).hexdigest(),
              'full_documents': len(docs), 'full_characters': sum(len(d['text']) for d in docs),
              'full_links': sum(r['links'] for r in full_results), 'startup_seconds': startup_seconds,
              'full_processing_seconds': full_seconds, 'within_300_seconds': full_seconds < 300,
              'full_document_accuracy': None,
              'source_hyperlink_diagnostic': {'distinct_pairs_per_document': anchor_total, 'present': present,
                                               'coverage': present / anchor_total if anchor_total else None},
              'reviewed_paragraphs': {'texts': len(audit), 'exact_matches': sum(r['passed'] for r in audit_results),
                                      'tp': tp, 'fp': fp, 'fn': fn,
                                      'precision': tp/(tp+fp) if tp+fp else None,
                                      'recall': tp/(tp+fn) if tp+fn else None,
                                      'f1': 2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None,
                                      'groups': groups},
              'full_results': full_results, 'audit_failures': [r for r in audit_results if not r['passed']]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in {'full_results','audit_failures'}}, ensure_ascii=False, indent=2))
    return 0 if (args.allow_mismatches or not report['audit_failures']) and report['within_300_seconds'] else 1

if __name__ == '__main__':
    raise SystemExit(main())
