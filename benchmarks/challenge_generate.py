"""New randomized instances of the challenge grammar, separate from generate.py.

Randomization checks more names and values; it is not an independent estimate
of performance on the instructor's unknown distribution.
"""

from collections import defaultdict
import json
from pathlib import Path
import random
import re


LAWS = [
    (15, ["НК РФ", "Налогового кодекса Российской Федерации"]),
    (5, ["ГК РФ", "Гражданского кодекса РФ"]),
    (0, ["АПК РФ", "Арбитражного процессуального кодекса РФ"]),
    (13, ["УК РФ", "Уголовного кодекса Российской Федерации"]),
    (17, ["КоАП РФ", "Кодекса Российской Федерации об административных правонарушениях"]),
    (8, ["СК РФ", "Семейного кодекса РФ"]),
]
MONTHS = "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split()


def L(law=None, article=None, point=None, subpoint=None):
    return {"law_id": law, "article": article, "point_article": point,
            "subpoint_article": subpoint}


def document_headers():
    aliases = json.loads((Path(__file__).resolve().parents[1] / "law_aliases.json").read_text(encoding="utf-8"))
    index = defaultdict(set)
    candidates = []
    for key, spellings in aliases.items():
        for spelling in spellings:
            if not re.match('[«"]?Федеральный закон ', spelling, re.I):
                continue
            header = re.split('[«"]', spelling.strip('«"'), maxsplit=1)[0]
            number = re.search(r"№\s*(\d+-ФЗ)", header, re.I)
            date = re.search(r"\b(\d{2})\.(\d{2})\.(\d{4})\b", header)
            if number and date:
                meta = (number[1], tuple(map(int, date.groups())))
                index[meta].add(int(key))
                candidates.append((int(key), *meta))
    return list(dict.fromkeys(x for x in candidates if len(index[(x[1], x[2])]) == 1))


def generate(count=250, seed=90210):
    rng = random.Random(seed)
    headers = document_headers()
    groups = ["omitted_marker", "coordinated_laws", "mixed_direction", "explicit_anaphora",
              "named_aliases", "document_dates", "precision", "unicode"]
    result = []
    for group in groups:
        for i in range(count):
            chosen = rng.sample(LAWS, 3)
            (x, names_x), (y, names_y), (z, names_z) = chosen
            lx, ly, lz = rng.choice(names_x), rng.choice(names_y), rng.choice(names_z)
            a, b, c = map(str, rng.sample(range(1, 450), 3))
            p, q = map(str, rng.sample(range(1, 16), 2))
            if group == "omitted_marker":
                text = f"ст. {a} {lx}, {b} {ly} и {c} {lz}"
                expected = [L(x, a), L(y, b), L(z, c)]
            elif group == "coordinated_laws":
                if i % 2:
                    text = f"{lx} и {ly}: ст. {a} п. {p}"
                    expected = [L(x, a, p), L(y, a, p)]
                else:
                    text = f"ст. {a} и {b} {lx}, {ly}"
                    expected = [L(x, a), L(x, b), L(y, a), L(y, b)]
            elif group == "mixed_direction":
                text = f"ст. {a} п. {p}, п. {q} ст. {b} {lx}"
                expected = [L(x, a, p), L(x, b, q)]
            elif group == "explicit_anaphora":
                if i % 2:
                    text = f"ст. {a} {lx}. п. {p} той же статьи."
                    expected = [L(x, a), L(x, a, p)]
                else:
                    text = f"ст. {a} {lx}. п. {p} ст. {b} указанного кодекса."
                    expected = [L(x, a), L(x, b, p)]
            elif group == "named_aliases":
                identifier, title = rng.choice([(330, "О персональных данных"), (249, "О полиции"),
                                                (224, "О бухгалтерском учете")])
                text = f"ст. {a} Федерального закона «{title}» (далее — Закон). п. {p} ст. {b} Закона."
                expected = [L(identifier, a), L(identifier, b, p)]
            elif group == "document_dates":
                identifier, number, (day, month, year) = rng.choice(headers)
                date = rng.choice([f"{day:02d}.{month:02d}.{year}", f"{day}/{month}/{year}",
                                   f"{year}-{month:02d}-{day:02d}", f"{day} {MONTHS[month - 1]} {year} г."])
                sign = rng.choice(["№", "N", "No", "N°"])
                header = rng.choice([f"ФЗ {sign}{number} от {date}", f"ФЗ от {date} {sign}{number}"])
                text = f"п. {p} ст. {a} {header}"
                expected = [L(identifier, a, p)]
            elif group == "precision":
                text = rng.choice([f"Встреча в {rng.randrange(24)} ч. {rng.randrange(10, 60)} мин.",
                                   "Квартира находится в ЖК «Новый дом».", "УК «Дом» обслуживает здание.",
                                   "Рейтинг БК опубликован на сайте.", "Магазин расположен в ТК «Новый».",
                                   f"Статья о налогах вышла {rng.randrange(1, 29)} октября."])
                expected = []
            else:
                text = f"подп. б п. {p} ст. {a} {lx}"
                text = text.replace(" ", rng.choice(["\u00a0", "\u202f", "\t"]))
                text = text.replace("кодекса", "ко\u00adдекса").replace("РФ", "Р\u200dФ")
                expected = [L(x, a, p, "б")]
            result.append({"id": f"grammar-{group}-{i}", "group": group, "text": text, "expected": expected})
    return result
