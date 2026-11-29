"""UI metadata and local evaluation; the /detect response stays unchanged."""

from collections import Counter
from functools import lru_cache
from pathlib import Path
import re
from time import perf_counter
from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel


STATIC = Path(__file__).with_name("static")
router = APIRouter()
SUITES = [
    {"id": "courts", "name": "Реальные решения", "count": 200,
     "description": "Размеченные фрагменты из 200 судебных актов. В каждом примере есть ссылка на источник."},
    {"id": "hard", "name": "Запутанные ссылки", "count": 64,
     "description": "Даты редакций, вложенные перечисления, опечатки, ссылки на тот же пункт и переопределённые сокращения."},
    {"id": "adversarial", "name": "Сложные примеры", "count": 76,
     "description": "Вручную размеченные ссылки: пропуски, общий закон и связь с предыдущим текстом."},
    {"id": "synthetic", "name": "Основная проверка", "count": 2000,
     "description": "Четыре группы: простые ссылки, оформление, несколько ссылок и длинные тексты."},
    {"id": "grammar", "name": "Новые конструкции", "count": 2000,
     "description": "Новые сочетания названий, статей, пунктов и дат в восьми группах."},
]
GROUP_NAMES = {
    "ellipsis": "Пропущенные обозначения", "shared_law": "Общие ссылки",
    "direction": "Порядок элементов", "coreference": "Предыдущий контекст",
    "metadata": "Номера и даты", "punctuation": "Оформление", "definitions": "Сокращения",
    "negative": "Тексты без ссылок", "basic": "Простые ссылки", "surface": "Варианты оформления",
    "structure": "Несколько ссылок", "stress": "Длинные тексты", "omitted_marker": "Пропущенные обозначения",
    "coordinated_laws": "Общие ссылки", "mixed_direction": "Порядок элементов",
    "explicit_anaphora": "Предыдущий контекст", "named_aliases": "Сокращения",
    "document_dates": "Номера и даты", "precision": "Тексты без ссылок", "unicode": "Символы и пробелы",
    "nested_scopes": "Вложенные перечисления", "document_headers": "Реквизиты и даты редакций",
    "deep_context": "Связи между фразами", "identifiers": "Опечатки и номера",
    "scoped_aliases": "Переопределённые сокращения", "precision_guards": "Защита от ложных ссылок",
    "GK": "ГК РФ", "GPK": "ГПК РФ", "APK": "АПК РФ", "UK": "УК РФ", "UPK": "УПК РФ",
    "KOAP": "КоАП РФ", "NK": "НК РФ", "TK": "ТК РФ", "SK": "СК РФ", "ZHK": "ЖК РФ",
}


class EvaluationRequest(BaseModel):
    suite: Literal["courts", "hard", "adversarial", "synthetic", "grammar"] = "adversarial"


@router.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})


@router.get("/api/ui/meta", tags=["Web interface"])
def metadata(request: Request):
    aliases = request.app.state.extractor.aliases
    laws = {}
    for identifier, spellings in aliases.items():
        short = next((s for s in spellings if len(s) <= 16 and s.endswith("РФ")), None)
        title = re.search(r'«([^»]+)»|"([^"]+)"', spellings[0])
        number = re.search(r'№\s*([^\s«"]+)', spellings[0])
        display = next((value for value in title.groups() if value), None) if title else spellings[0]
        laws[identifier] = {"name": spellings[0], "short_name": short, "display_name": display,
                            "number": number[1] if number else None}
    return {"laws": laws, "law_count": len(laws),
            "alias_count": sum(len(v) for v in aliases.values()), "suites": SUITES}


@lru_cache(maxsize=5)
def suite_cases(suite):
    if suite == "courts":
        from benchmarks.court_cases import cases
        return cases()
    if suite == "hard":
        from benchmarks.hard_cases import cases
        return cases()
    if suite == "adversarial":
        from benchmarks.adversarial_cases import cases
        return cases()
    if suite == "synthetic":
        from benchmarks.generate import generate
        return generate(count=500, seed=8128)
    from benchmarks.challenge_generate import generate
    return generate(count=250, seed=90210)


def link_counts(links):
    return Counter((link["law_id"], link["article"], link["point_article"], link["subpoint_article"])
                   for link in links)


@router.post("/api/ui/evaluate", tags=["Web interface"])
def evaluate(data: EvaluationRequest, request: Request):
    cases = suite_cases(data.suite)
    groups, results = {}, []
    total_tp = total_fp = total_fn = exact = 0
    started = perf_counter()
    for case in cases:
        before = perf_counter()
        actual = request.app.state.extractor.extract(case["text"])
        duration = perf_counter() - before
        expected = case["expected"]
        matched = actual == expected
        a, e = link_counts(actual), link_counts(expected)
        tp, fp, fn = sum((a & e).values()), sum((a - e).values()), sum((e - a).values())
        total_tp += tp
        total_fp += fp
        total_fn += fn
        exact += matched
        group = groups.setdefault(case["group"], {"id": case["group"], "name": GROUP_NAMES.get(case["group"], case["group"]),
                                                 "total": 0, "passed": 0})
        group["total"] += 1
        group["passed"] += matched
        results.append({"id": case["id"], "group": case["group"], "group_name": group["name"],
                        "text": case["text"], "expected": expected, "actual": actual,
                        "passed": matched, "duration_ms": round(duration * 1000, 3),
                        **({"source_url": case["source_url"], "scope": case["scope"]} if "source_url" in case else {})})
    elapsed = perf_counter() - started
    denominator = 2 * total_tp + total_fp + total_fn
    return {"suite": data.suite, "total": len(cases), "passed": exact, "failed": len(cases) - exact,
            "duration_ms": round(elapsed * 1000, 3),
            "precision": total_tp / (total_tp + total_fp) if total_tp + total_fp else None,
            "recall": total_tp / (total_tp + total_fn) if total_tp + total_fn else None,
            "f1": 2 * total_tp / denominator if denominator else None,
            "groups": list(groups.values()), "cases": results}
