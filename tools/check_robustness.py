"""Check long inputs and expansion limits without calling external services."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lawlinks import LawLinkExtractor


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    started = perf_counter()
    extractor = LawLinkExtractor.from_path(ROOT / 'law_aliases.json')
    startup = perf_counter() - started
    examples = [
        ('1000 separate citations', ' '.join(f'п. 2 ст. {a} НК РФ.' for a in range(1, 1001)),
         [{'law_id': 15, 'article': str(a), 'point_article': '2', 'subpoint_article': None} for a in range(1, 1001)]),
        ('long prose without citations', 'Обстоятельства дела обсуждались на заседании. ' * 2500, []),
        ('nested billion-object range', 'пп. 1-1000 п. 1-1000 ст. 1-1000 НК РФ',
         [{'law_id': 15, 'article': str(a), 'point_article': '1-1000', 'subpoint_article': '1-1000'} for a in range(1, 1001)]),
        ('8000 normal expanded references', 'пп. 1-20 п. 1-20 ст. 1-20 НК РФ',
         [{'law_id': 15, 'article': str(a), 'point_article': str(p), 'subpoint_article': str(s)}
          for a in range(1, 21) for p in range(1, 21) for s in range(1, 21)]),
        ('huge single range', 'ст. 1-5000000 НК РФ',
         [{'law_id': 15, 'article': '1-5000000', 'point_article': None, 'subpoint_article': None}]),
    ]
    results = []
    for name, text, expected in examples:
        before = perf_counter()
        actual = extractor.extract(text)
        seconds = perf_counter() - before
        assert actual == expected, name
        results.append({'name': name, 'characters': len(text), 'links': len(actual),
                        'exact_match': True, 'processing_seconds': seconds})
    report = {'note': 'Local stress checks; machine-dependent timings, not official benchmarks.',
              'created_at': datetime.now(timezone.utc).isoformat(),
              'extractor_sha256': hashlib.sha256((ROOT / 'lawlinks/extractor.py').read_bytes()).hexdigest(),
              'startup_seconds': startup, 'checks': results}
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
