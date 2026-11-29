"""Evaluate extraction quality and runtime locally or through the real HTTP API."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import http.client
import hashlib
import json
from pathlib import Path
import platform
import statistics
import sys
import time
from urllib.parse import urlsplit

from benchmarks.generate import generate, ROOT
from lawlinks import LawLinkExtractor


def multiset(links):
    return Counter((x.get("law_id"), x.get("article"), x.get("point_article"),
                    x.get("subpoint_article")) for x in links)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=500, help="Texts per group")
    parser.add_argument("--seed", type=int, default=1729)
    parser.add_argument("--suite", choices=["synthetic", "adversarial", "grammar", "hard", "courts"], default="synthetic")
    parser.add_argument("--label", help="Description of the evaluated implementation")
    parser.add_argument("--url", help="An already running /detect endpoint; omit for direct Python calls")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--time-limit", type=float, default=300)
    args = parser.parse_args()
    if args.count < 1:
        parser.error("--count must be positive")
    if args.suite == "courts":
        from benchmarks.court_cases import cases as court_cases
        cases = court_cases()
    elif args.suite == "hard":
        from benchmarks.hard_cases import cases as hard_cases
        cases = hard_cases()
    elif args.suite == "adversarial":
        from benchmarks.adversarial_cases import cases as challenge_cases
        cases = challenge_cases()
    elif args.suite == "grammar":
        from benchmarks.challenge_generate import generate as challenge_generate
        cases = challenge_generate(args.count, args.seed)
    else:
        cases = generate(args.count, args.seed)
    startup_started = time.perf_counter()
    connection = None
    if args.url:
        url = urlsplit(args.url)
        if url.scheme not in {"http", "https"}:
            parser.error("--url must use http or https")
        cls = http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection
        connection = cls(url.hostname, url.port, timeout=30)
        def extract(text):
            connection.request("POST", url.path or "/detect",
                               body=json.dumps({"text": text}, ensure_ascii=False).encode(),
                               headers={"Content-Type": "application/json"})
            response = connection.getresponse()
            body = response.read()
            if response.status != 200:
                raise RuntimeError(f"HTTP {response.status}: {body[:500]!r}")
            return json.loads(body)["links"]
    else:
        extractor = LawLinkExtractor.from_path(ROOT / "law_aliases.json")
        extract = extractor.extract
    startup_seconds = time.perf_counter() - startup_started
    groups = dict.fromkeys(case["group"] for case in cases)
    stats = {g: {"texts": 0, "exact_matches": 0, "tp": 0, "fp": 0, "fn": 0, "latencies": []} for g in groups}
    failures = []
    started = time.perf_counter()
    try:
        for case in cases:
            before = time.perf_counter()
            actual = extract(case["text"])
            latency = time.perf_counter() - before
            expected = case["expected"]
            a, e = multiset(actual), multiset(expected)
            stat = stats[case["group"]]
            stat["texts"] += 1
            stat["exact_matches"] += actual == expected
            stat["tp"] += sum((a & e).values())
            stat["fp"] += sum((a - e).values())
            stat["fn"] += sum((e - a).values())
            stat["latencies"].append(latency)
            if actual != expected and len(failures) < (200 if args.suite in {"adversarial", "hard", "courts"} else 25):
                failures.append({**case, "actual": actual})
            if time.perf_counter() - started > args.time_limit:
                raise RuntimeError(f"Exceeded {args.time_limit:g} seconds")
    finally:
        if connection:
            connection.close()
    duration = time.perf_counter() - started
    for stat in stats.values():
        tp, fp, fn = stat["tp"], stat["fp"], stat["fn"]
        stat["precision"] = tp / (tp + fp) if tp + fp else None
        stat["recall"] = tp / (tp + fn) if tp + fn else None
        stat["f1"] = 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None
        stat["exact_match"] = stat["exact_matches"] / stat["texts"]
        latencies = sorted(stat.pop("latencies"))
        stat["median_ms"] = 1000 * statistics.median(latencies)
        stat["p95_ms"] = 1000 * latencies[min(len(latencies) - 1, int(0.95 * len(latencies))) ]
    report = {
        "note": ("Reviewed source excerpts from 200 public judicial acts; not exhaustive annotation of full decisions and not the official hidden benchmarks."
                 if args.suite == "courts" else "Local authored tests, not the official hidden benchmarks. No official baseline comparison."),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "python": sys.version.split()[0], "platform": platform.platform(),
        "transport": args.url or "direct", "seed": args.seed,
        "suite": args.suite, "label": args.label,
        "extractor_sha256": (hashlib.sha256((ROOT / "lawlinks" / "extractor.py").read_bytes()).hexdigest()
                             if not args.url else None),
        "cases_sha256": hashlib.sha256(json.dumps(cases, ensure_ascii=False, sort_keys=True).encode()).hexdigest(),
        "texts": len(cases), "startup_seconds": startup_seconds,
        "processing_seconds": duration,
        "within_300_seconds": duration < 300,
        "groups": stats, "failure_examples": failures,
    }
    summary = {key: value for key, value in report.items() if key != "failure_examples"}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
