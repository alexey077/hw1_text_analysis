"""Download a reproducible, quota-balanced sample of public judicial acts.

Selection uses source links and document hashes, never extractor predictions.
Only the decision body is retained; search snippets, navigation and ads are excluded.
"""
from __future__ import annotations
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import gzip
import hashlib
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import time
from urllib.parse import urljoin
from urllib.request import Request, urlopen

BASE = 'https://sudact.ru'
GROUPS = [
    ('GK', 'ГК РФ', 5, 'gk-rf-chast1', '395'),
    ('GPK', 'ГПК РФ', 6, 'gpk-rf', '167'),
    ('APK', 'АПК РФ', 0, 'apk-rf', '65'),
    ('UK', 'УК РФ', 13, 'uk-rf', '158'),
    ('UPK', 'УПК РФ', 12, 'upk-rf', '314'),
    ('KOAP', 'КоАП РФ', 17, 'koap', '12.8'),
    ('NK', 'НК РФ', 15, 'nk-rf-chast1', '54.1'),
    ('TK', 'ТК РФ', 10, 'tk-rf', '392'),
    ('SK', 'СК РФ', 8, 'sk-rf', '80'),
    ('ZHK', 'ЖК РФ', 7, 'zhk-rf', '153'),
]

def digest(value):
    return hashlib.sha256(value.encode('utf-8') if isinstance(value, str) else value).hexdigest()

class DecisionText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.anchors, self.pending = [], [], []
        self.length = 0
    def add(self, data):
        self.parts.append(data); self.length += len(data)
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {'br', 'p', 'div', 'center', 'h2', 'h3'}:
            self.add('\n')
        if tag == 'a':
            self.pending.append((self.length, attrs.get('href', '')))
        if re.search('[а-я]', tag):
            self.add('<' + tag + '>')
    def handle_endtag(self, tag):
        if tag == 'a' and self.pending:
            start, href = self.pending.pop()
            if href.startswith('/law/'):
                self.anchors.append({'start': start, 'end': self.length, 'href': urljoin(BASE, href)})
        if tag in {'p', 'div', 'center'}:
            self.add('\n')
    def handle_data(self, data):
        self.add(data)

def parse_decision(raw, url):
    title = re.search(r'<h1[^>]*>(.*?)</h1>', raw, re.S)
    if not title:
        raise ValueError('Missing decision title: ' + url)
    hr = re.search(r'<hr\b[^>]*class="hr-h1"[^>]*>', raw[title.end():])
    if not hr:
        raise ValueError('Missing body boundary: ' + url)
    start = title.end() + hr.end()
    end = re.search(r'<h3>\s*Суд:\s*</h3>', raw[start:])
    if not end:
        raise ValueError('Missing court metadata boundary: ' + url)
    fragment = raw[start:start + end.start()]
    fragment = re.sub(r'<!--.*?-->|<script\b[^>]*>.*?</script>|<style\b[^>]*>.*?</style>', '', fragment, flags=re.S | re.I)
    parser = DecisionText(); parser.feed(fragment)
    text = ''.join(parser.parts)
    # Retain exact text offsets for the independently supplied source anchors.
    if len(text.strip()) < 500:
        raise ValueError('Decision body too short: ' + url)
    anchors = [{**a, 'text': text[a['start']:a['end']]} for a in parser.anchors]
    court = re.search(r'<meta property="og:author" content="([^"]+)"', raw)
    return {'url': url, 'title': unescape(re.sub('<[^>]+>', '', title[1])),
            'court': unescape(court[1]) if court else None,
            'html_sha256': digest(raw), 'text_sha256': digest(text), 'text': text, 'source_anchors': anchors}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache', type=Path, default=Path('/tmp/court-source-cache'))
    p.add_argument('--output', type=Path, default=Path('data/courts'))
    p.add_argument('--per-code', type=int, default=20)
    args = p.parse_args(); args.cache.mkdir(parents=True, exist_ok=True); args.output.mkdir(parents=True, exist_ok=True)
    def fetch(url):
        target = args.cache / (digest(url) + '.html')
        if target.exists():
            return target.read_text(encoding='utf-8')
        time.sleep(.3)
        request = Request(url, headers={'User-Agent': 'Mozilla/5.0 (educational citation evaluation; cached low-rate requests)'})
        with urlopen(request, timeout=45) as response:
            raw = response.read().decode('utf-8')
        target.write_text(raw, encoding='utf-8')
        return raw
    def safe_document(url):
        try:
            return parse_decision(fetch(url), url)
        except Exception as exc:
            print('SKIP', url, str(exc), flush=True)
            return None
    records, seen_urls, seen_texts, listing_sources = [], set(), set(), []
    with ThreadPoolExecutor(max_workers=3) as executor:
        indexes = list(executor.map(fetch, [f'{BASE}/law/{g[3]}/' for g in GROUPS]))
        for group, index in zip(GROUPS, indexes):
            key, name, law_id, slug, article = group
            matches = re.findall(r'href="([^"]*/statia-' + re.escape(article) + r'(?:_\d+)?/)"', index)
            if not matches:
                raise ValueError('Article index not found: ' + name + ' ' + article)
            practice_url = urljoin(BASE, matches[0])
            group_records = []
            for page in range(1, 13):
                listing = practice_url + '?page=' + str(page)
                raw = fetch(listing); listing_sources.append(listing)
                urls = list(dict.fromkeys(urljoin(BASE, u) for u in re.findall(r'href="(/(?:regular|arbitral|vsrf|mirms)/doc/[^"?]+/)[^\"]*"', raw)))
                urls = [u for u in urls if u not in seen_urls]
                print('LIST', name, page, 'candidates', len(urls), flush=True)
                for doc in executor.map(safe_document, urls):
                    if doc is None or doc['url'] in seen_urls or doc['text_sha256'] in seen_texts:
                        continue
                    seen_urls.add(doc['url'])
                    if not any('/law/' + slug + '/' in a['href'] for a in doc['source_anchors']):
                        continue
                    seen_texts.add(doc['text_sha256'])
                    doc.update({'id': f'{key}-{len(group_records)+1:02d}', 'group': key, 'group_name': name,
                                'target_law_id': law_id, 'listing_url': listing, 'collected_at': datetime.now(timezone.utc).isoformat()})
                    group_records.append(doc)
                    if len(group_records) == args.per_code:
                        break
                print('COLLECTED', name, len(group_records), flush=True)
                if len(group_records) == args.per_code:
                    break
            if len(group_records) != args.per_code:
                raise ValueError(f'Insufficient documents for {name}: {len(group_records)}')
            records.extend(group_records)
            checkpoint = args.output / 'collection_checkpoint.jsonl'
            checkpoint.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in records), encoding='utf-8')
    payload = ''.join(json.dumps(r, ensure_ascii=False, sort_keys=True) + '\n' for r in records).encode('utf-8')
    (args.output / 'corpus.jsonl.gz').write_bytes(gzip.compress(payload, mtime=0))
    manifest = {'source': BASE, 'selection': 'First 20 distinct full judicial acts per code from article practice pages; source anchors required; no model predictions used.',
                'documents': len(records), 'corpus_sha256': digest(payload), 'listings': listing_sources,
                'groups': [{'id': g[0], 'name': g[1], 'target_law_id': g[2], 'count': args.per_code} for g in GROUPS],
                'documents_index': [{k: r[k] for k in ['id', 'url', 'title', 'court', 'group', 'text_sha256', 'listing_url']} for r in records]}
    (args.output / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    checkpoint.unlink()
    print('SAVED', len(records), 'documents,', len(payload), 'bytes', flush=True)

if __name__ == '__main__':
    main()
