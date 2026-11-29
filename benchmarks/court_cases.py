"""Reviewed source paragraphs from 200 distinct public judicial decisions."""
import gzip
import json
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / 'data' / 'courts'


def corpus():
    return [json.loads(line) for line in gzip.decompress((DATA / 'corpus.jsonl.gz').read_bytes()).decode('utf-8').splitlines()]


def cases():
    return [json.loads(line) for line in (DATA / 'audit.jsonl').read_text(encoding='utf-8').splitlines()]
