"""Deterministic synthetic cases generated from semantic reference objects.

These are local tests, not the instructor's four hidden benchmarks.
"""

from __future__ import annotations

from collections import defaultdict
import json
from pathlib import Path
import random
import re


ROOT = Path(__file__).resolve().parents[1]
GROUPS = ("basic", "surface", "structure", "stress")


def link(law_id, article, point=None, subpoint=None):
    return {"law_id": law_id, "article": article, "point_article": point,
            "subpoint_article": subpoint}


def unique_aliases():
    data = json.loads((ROOT / "law_aliases.json").read_text(encoding="utf-8"))
    index = defaultdict(set)
    for key, aliases in data.items():
        for alias in aliases:
            index[tuple(re.findall(r"[а-яa-z]+|\d+", alias.lower().replace("ё", "е")))].add(int(key))
    result = []
    for key, aliases in data.items():
        for alias in aliases:
            tokens = tuple(re.findall(r"[а-яa-z]+|\d+", alias.lower().replace("ё", "е")))
            if len(index[tokens]) == 1:
                result.append((int(key), alias))
    return result


def render(rng, law_id, alias, complex_form=False):
    article = str(rng.randint(1, 450))
    if rng.random() < 0.2:
        article += "." + str(rng.randint(1, 9))
    point = str(rng.randint(1, 15))
    letter = rng.choice("абвгдеж")
    form = rng.randrange(6 if complex_form else 3)
    if form == 0:
        return f"ст. {article} {alias}", [link(law_id, article)]
    if form == 1:
        return f"п. {point} ст. {article} {alias}", [link(law_id, article, point)]
    if form == 2:
        return f"пп. {letter} п. {point} ст. {article} {alias}", [link(law_id, article, point, letter)]
    if form == 3:
        return f"подпункту «{letter}» пункта {point} статьи {article} {alias}", [link(law_id, article, point, letter)]
    if form == 4:
        return (f"пп. 1, 2 и 4 п. {point} ст. {article} {alias}",
                [link(law_id, article, point, x) for x in ["1", "2", "4"]])
    return f"{alias}: статья {article}, часть {point}", [link(law_id, article, point)]


def typography(rng, text):
    separator = rng.choice(["  ", "\u00a0", "\n", " \t "])
    text = text.replace(" ", separator)
    if rng.random() < 0.5:
        text = text.upper()
    return text


def generate(count=500, seed=1729):
    rng = random.Random(seed)
    aliases = unique_aliases()
    cases = []
    for group in GROUPS:
        for i in range(count):
            # Negative cases are interleaved, not counted as successful extractions.
            if i % 10 == 0:
                text = f"В {2020 + i % 7} году поступило {i + 1} заявок. Решение принято после обсуждения."
                if group == "stress":
                    text *= 50
                expected = []
            else:
                references, expected = [], []
                amount = 1 if group in {"basic", "surface"} else rng.randint(2, 5)
                for _ in range(amount):
                    law_id, alias = rng.choice(aliases)
                    rendered, links = render(rng, law_id, alias, complex_form=group != "basic")
                    references.append(rendered)
                    expected.extend(links)
                text = "; ".join(references)
                if group in {"surface", "stress"}:
                    text = typography(rng, text)
                if group == "stress":
                    text = ("Обстоятельства дела изучены. " * 20 + text
                            + ". Документы рассмотрены в установленном порядке. " * 20)
            cases.append({"id": f"{group}-{i}", "group": group, "text": text, "expected": expected})
    return cases
