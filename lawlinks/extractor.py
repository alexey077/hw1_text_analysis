"""Dictionary matching and a small grammar for legal citations.

No legal validity checks are performed: the task is to extract the written
reference, including deliberately invented article and paragraph numbers.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from itertools import product
import json
from pathlib import Path
import re
import unicodedata


FIELDS = ("article", "point_article", "subpoint_article")
WORD = re.compile(r"[а-яёa-z]+|\d+(?:\.\d+)*", re.I)
ADJECTIVE_END = re.compile(r"(?:ого|его|ому|ему|ыми|ими|ая|яя|ое|ее|ые|ие|ый|ий|ой|ую|юю|ей|ых|их|ым|им)$")
DOC_NOUNS = {
    "кодекса": "кодекс", "кодексу": "кодекс", "кодексом": "кодекс",
    "кодексе": "кодекс", "закона": "закон", "закону": "закон",
    "законом": "закон", "законе": "закон", "указа": "указ",
    "указу": "указ", "указом": "указ", "указе": "указ",
    "распоряжения": "распоряжение", "распоряжению": "распоряжение",
    "распоряжением": "распоряжение", "распоряжении": "распоряжение",
    "постановления": "постановление", "постановлению": "постановление",
    "постановлением": "постановление", "постановлении": "постановление",
    "приказа": "приказ", "приказу": "приказ", "приказом": "приказ",
    "приказе": "приказ", "федерации": "федерация", "федерацией": "федерация",
    "президента": "президент", "президентом": "президент",
    "россии": "россия", "россией": "россия",
}
HOMOGLYPHS = str.maketrans("aceopxykmtbh", "асеорхукмтвн")
TRANSLATE = str.maketrans({"ё": "е", "–": "-", "—": "-", "−": "-", "‑": "-", "‐": "-", "\u200b": "", "\ufeff": ""})
SUPER = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")


def normalize_text(text: str) -> str:
    # Preserve the boundary before superscript article suffixes before NFKC.
    text = re.sub(r"(?<=\d)([⁰¹²³⁴⁵⁶⁷⁸⁹]+)", lambda m: "." + m[1].translate(SUPER), text)
    # NFKC otherwise turns the number sign into Latin 'No'.
    text = "№".join(unicodedata.normalize("NFKC", part) for part in text.split("№"))
    text = text.lower().translate(TRANSLATE)
    # Dotted abbreviations: Н.К. РФ -> нк рф; avoid changing ст./п.
    text = re.sub(r"(?<!\w)(?:[а-яa-z]\.){2,}", lambda m: m[0].replace(".", ""), text)
    return text


@lru_cache(maxsize=32768)
def normalize_word(word: str) -> str:
    if len(word) <= 7 and re.search("[а-я]", word):
        word = word.translate(HOMOGLYPHS)
    if word in DOC_NOUNS or word in DOC_NOUNS.values():
        return DOC_NOUNS.get(word, word)
    if len(word) > 5:
        return ADJECTIVE_END.sub("", word)
    return word


@dataclass(frozen=True)
class LawMention:
    start: int
    end: int
    candidates: frozenset[int]


@dataclass(frozen=True)
class Norm:
    start: int
    end: int
    level: int
    values: tuple[str, ...]


LABEL = re.compile(
    r"(?<![а-яa-z_])(?P<label>"
    r"подпункт(?:ами|ов|ах|ам|ом|а|у|е|ы)?|"
    r"подп\.?|п\s*\.\s*п\.?|пп\.?|"
    r"пункт(?:ами|ов|ах|ам|ом|а|у|е|ы)?|пунт(?:ами|ов|ах|ам|ом|а|у|е|ы)?|п\.?|"
    r"част(?:ями|ью|ей|ям|ях|ь|и)|ч\.?\s*ч\.?|ч\.?|"
    r"стать(?:ями|ей|ям|ях|я|и|ю|е)|ст\.?\s*ст\.?|ст\.?"
    r")(?![а-яa-z_])", re.I,
)
ATOM = re.compile(r"[\"'«„“(]*\s*(?P<value>\d+(?:\s*\.\s*\d+)*|[а-яa-z](?!\w))\s*[\"'»“”)]*")
LIST_SEPARATOR = re.compile(r"\s*(?:,\s*(?:(?:и|или|а\s+также)\s+)?|(?:и|или|а\s+также)\s+)")
RANGE_SEPARATOR = re.compile(r"\s*-\s*")
CONNECTOR_WORDS = {
    "и", "или", "а", "также", "в", "во", "на", "по", "с", "со", "к", "ко", "из",
    "закон", "федеральн", "российск", "федерация", "россия", "рф",
}
MAX_RANGE_EXPANSION = 1000
DOCUMENT = re.compile(
    r"(?<!\w)(?:федеральн[а-я]*\s+(?:конституционн[а-я]*\s+)?закон[а-я]*|"
    r"закон[а-я]*|фкз|фз|указ(?:а|у|ом|е)?|распоряжени[а-я]*|"
    r"постановлени[а-я]*|приказ(?:а|у|ом|е)?)(?!\w)"
)
DOC_NUMBER = re.compile(r"(?:№|\bn\b|\bномер)\s*(\d+(?:\s*-\s*[а-яa-z0-9]+)*)")
DOC_DATE = re.compile(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b")


def document_kind(label: str) -> str:
    if "конституцион" in label or label == "фкз":
        return "фкз"
    if "федеральн" in label or label == "фз":
        return "фз"
    return normalize_word(label)


def date_key(match: re.Match) -> tuple[int, int, int]:
    return tuple(int(x) for x in match.groups())


def number_key(number: str) -> str:
    return re.sub(r"\s+", "", number).upper()


def one_typo(left: str, right: str) -> bool:
    """One insertion, deletion, replacement or adjacent transposition."""
    if abs(len(left) - len(right)) > 1:
        return False
    if len(left) == len(right):
        differences = [i for i, (a, b) in enumerate(zip(left, right)) if a != b]
        return len(differences) <= 1 or (
            len(differences) == 2 and differences[1] == differences[0] + 1
            and left[differences[0]] == right[differences[1]]
            and left[differences[1]] == right[differences[0]])
    if len(left) > len(right):
        left, right = right, left
    for i, (a, b) in enumerate(zip(left, right)):
        if a != b:
            return left[i:] == right[i + 1:]
    return True


def expand_range(left: str, right: str) -> list[str]:
    """Expand unambiguous ascending integers or same-prefix decimal ranges."""
    a, b = left.split("."), right.split(".")
    if (all(x.isdigit() for x in a + b) and len(a) == len(b)
            and a[:-1] == b[:-1]):
        first, last = int(a[-1]), int(b[-1])
        if 0 <= last - first < MAX_RANGE_EXPANSION:
            prefix = ".".join(a[:-1])
            return [(prefix + "." if prefix else "") + str(n) for n in range(first, last + 1)]
    # The statement does not specify how to expand e.g. 43.2-6.
    return [f"{left}-{right}"]


def read_values(text: str, position: int) -> tuple[tuple[str, ...], int] | None:
    position = re.match(r"\s*[:№]?\s*", text[position:]).end() + position
    if LABEL.match(text, position):
        return None
    first = ATOM.match(text, position)
    if first is None:
        return None
    values: list[str] = []
    current = first
    end = position
    while current is not None:
        value = re.sub(r"\s+", "", current["value"])
        end = current.end()
        range_sep = RANGE_SEPARATOR.match(text, end)
        right = ATOM.match(text, range_sep.end()) if range_sep else None
        if right:
            values.extend(expand_range(value, re.sub(r"\s+", "", right["value"])))
            end = right.end()
        else:
            values.append(value)
        separator = LIST_SEPARATOR.match(text, end)
        current = (ATOM.match(text, separator.end())
                   if separator and not LABEL.match(text, separator.end()) else None)
    return tuple(dict.fromkeys(values)), end


def is_connector(text: str) -> bool:
    if len(text) > 160:
        text = " ".join(text.split())
    if len(text) > 160 or re.search(r"[.!?]", text):
        return False
    # The only letters allowed between neighbouring citation components.
    return all(normalize_word(m[0]) in CONNECTOR_WORDS for m in WORD.finditer(text))


def parse_norms(norms: list[Norm]) -> list[dict[str, str | None]]:
    """Parse both 'п. 1 ст. 2' and 'ст. 2 п. 1', with nested lists.

    Repeated parents delimit separate scopes. This avoids taking a cross
    product between unrelated references such as п. 1 ст. 2 и п. 3 ст. 4.
    """
    if not norms:
        return [{field: None for field in FIELDS}]
    level = min(n.level for n in norms)
    roots = [i for i, n in enumerate(norms) if n.level == level]
    postfix = roots[0] > 0
    result = []
    for j, index in enumerate(roots):
        if postfix:
            start = roots[j - 1] + 1 if j else 0
            children = norms[start:index]
            if j == len(roots) - 1:
                children += norms[index + 1:]
        else:
            stop = roots[j + 1] if j + 1 < len(roots) else len(norms)
            children = norms[index + 1:stop]
        for value, child in product(norms[index].values, parse_norms(children)):
            result.append({**child, FIELDS[level]: value})
    return result


class LawLinkExtractor:
    """An immutable dictionary index, constructed once per service process."""

    def __init__(self, aliases: dict[str, list[str]]):
        self.aliases = aliases
        self.trie: dict = {}
        self.kinds: dict[str, set[int]] = {}
        self.numbers: dict[str, set[int]] = {}
        self.dates: dict[tuple[int, int, int], set[int]] = {}
        for law_id, spellings in aliases.items():
            for spelling in spellings:
                normalized = normalize_text(spelling)
                metadata_text = normalized.lstrip(' «"„“')
                document = DOCUMENT.match(metadata_text)
                if document:
                    self.kinds.setdefault(document_kind(document[0]), set()).add(int(law_id))
                    # Ignore metadata of other documents quoted inside a title.
                    header = re.split('[«"„“]', metadata_text, maxsplit=1)[0]
                    number, date = DOC_NUMBER.search(header), DOC_DATE.search(header)
                    if number:
                        self.numbers.setdefault(number_key(number[1]), set()).add(int(law_id))
                    if date:
                        self.dates.setdefault(date_key(date), set()).add(int(law_id))
                tokens = [normalize_word(m[0]) for m in WORD.finditer(normalized)]
                if not tokens:
                    continue
                node = self.trie
                for token in tokens:
                    node = node.setdefault(token, {})
                node.setdefault(None, set()).add(int(law_id))
        # Typo recovery is restricted to full words in codex names. Never edit
        # short abbreviations such as ГК/НК, numbers, dates, or output values.
        self.code_words: dict[str, str] = {}
        code_tokens = set()
        endings = "ый ий ой ого его ому ему ыми ими ая яя ое ее ые ие ую юю ей ых их ым им".split()
        for key, spellings in aliases.items():
            if int(key) > 20:
                continue
            for spelling in spellings:
                for match in WORD.finditer(normalize_text(spelling)):
                    raw = match[0]
                    normalized = normalize_word(raw)
                    code_tokens.add(normalized)
                    if len(raw) >= 5:
                        self.code_words[raw] = normalized
                    if len(normalized) >= 5 and ADJECTIVE_END.search(raw):
                        for ending in endings:
                            self.code_words[normalized + ending] = normalized
        for raw, normalized in DOC_NOUNS.items():
            if normalized in code_tokens:
                self.code_words[raw] = normalized
                self.code_words[normalized] = normalized
        self.code_deletions: dict[str, set[str]] = {}
        for raw in self.code_words:
            for i in range(len(raw)):
                self.code_deletions.setdefault(raw[:i] + raw[i + 1:], set()).add(raw)

    @lru_cache(maxsize=8192)
    def _correct_code_word(self, raw: str) -> str | None:
        if not 5 <= len(raw) <= 32:
            return None
        candidates = set(self.code_deletions.get(raw, ()))
        for i in range(len(raw)):
            deleted = raw[:i] + raw[i + 1:]
            if deleted in self.code_words:
                candidates.add(deleted)
            candidates.update(self.code_deletions.get(deleted, ()))
            swapped = raw[:i] + raw[i:i + 2][::-1] + raw[i + 2:]
            if swapped in self.code_words:
                candidates.add(swapped)
        normalized = {self.code_words[word] for word in candidates if one_typo(raw, word)}
        return next(iter(normalized)) if len(normalized) == 1 else None

    @classmethod
    def from_path(cls, path: str | Path) -> LawLinkExtractor:
        with Path(path).open(encoding="utf-8") as source:
            return cls(json.load(source))

    def _alias_mentions(self, text: str) -> list[LawMention]:
        tokens = [(normalize_word(m[0]), m.start(), m.end(), m[0]) for m in WORD.finditer(text)]
        result = []
        i = 0
        while i < len(tokens):
            node = self.trie
            best = None
            j = i
            while j < len(tokens):
                token = tokens[j][0]
                if token not in node:
                    token = self._correct_code_word(tokens[j][3])
                if token is None or token not in node:
                    break
                # Do not match an alias across a sentence boundary.
                if j > i and re.search(r"[!?;]", text[tokens[j - 1][2]:tokens[j][1]]):
                    break
                node = node[token]
                if None in node:
                    best = (j, frozenset(node[None]))
                j += 1
            if best:
                j, candidates = best
                end = tokens[j][2]
                closing = re.match(r'(?:\.[»"”]|[»"”])+', text[end:])
                if closing:
                    end += closing.end()
                result.append(LawMention(tokens[i][1], end, candidates))
                i = j + 1
            else:
                i += 1
        return result

    def _laws(self, text: str) -> list[LawMention]:
        aliases = self._alias_mentions(text)
        mentions = list(aliases)
        for document in DOCUMENT.finditer(text):
            start = document.start()
            if any(law.start < start < law.end for law in aliases):
                continue
            # A document header precedes a quoted title or a following citation.
            window = text[document.end():document.end() + 180]
            boundary = re.search('[«"„“;!?\n]', window)
            marker = LABEL.search(window)
            limit = min([len(window)] + ([boundary.start()] if boundary else [])
                        + ([marker.start()] if marker else []))
            header_end = document.end() + limit
            header = text[document.end():header_end]
            number, date = DOC_NUMBER.search(header), DOC_DATE.search(header)
            relevant = [law for law in aliases if law.start == start or
                        (document.end() <= law.start <= header_end + 2
                         and not text[header_end:law.start].strip(' \t«"„“'))]
            if not number and not date and not relevant:
                continue
            end = max([document.end()] + [law.end for law in relevant])
            if number:
                end = max(end, document.end() + number.end())
            if date:
                end = max(end, document.end() + date.end())
            constraints = []
            kind = document_kind(document[0])
            if kind != "закон":
                constraints.append(self.kinds.get(kind, set()))
            else:
                constraints.append(set().union(*(ids for key, ids in self.kinds.items()
                                                 if key in {"закон", "фз", "фкз"})))
            if number:
                constraints.append(self.numbers.get(number_key(number[1]), set()))
            if date:
                constraints.append(self.dates.get(date_key(date), set()))
            constraints.extend(set(law.candidates) for law in relevant)
            candidates = set.intersection(*constraints)
            mentions.append(LawMention(start, end, frozenset(candidates)))
        # Prefer the longest containing mention. Equal spans prefer metadata.
        mentions.sort(key=lambda law: (law.start, -law.end, len(law.candidates)))
        result = []
        for law in mentions:
            if not result or law.start >= result[-1].end:
                result.append(law)
        return result

    def extract(self, source: str) -> list[dict[str, int | str | None]]:
        text = normalize_text(source)
        laws = self._laws(text)
        norms = []
        law_position = 0
        for match in LABEL.finditer(text):
            while law_position < len(laws) and laws[law_position].end <= match.start():
                law_position += 1
            if law_position < len(laws) and laws[law_position].start <= match.start() < laws[law_position].end:
                continue
            parsed = read_values(text, match.end())
            if parsed is None:
                continue
            values, end = parsed
            label = re.sub(r"[.\s]", "", match["label"])
            level = 0 if label.startswith("ст") else (2 if label.startswith(("под", "пп")) else 1)
            norms.append(Norm(match.start(), end, level, values))

        clusters: list[list[Norm]] = []
        for norm in norms:
            gap = text[clusters[-1][-1].end:norm.start] if clusters else ""
            if clusters and ";" not in gap and is_connector(gap):
                clusters[-1].append(norm)
            else:
                clusters.append([norm])

        items: list[tuple[int, dict]] = []
        used_laws = set()
        previous_law = None
        previous_cluster_end = None

        def gap_without_norms(start: int, end: int) -> str:
            pieces = []
            position = start
            for norm in norms:
                if start <= norm.start and norm.end <= end:
                    pieces.append(text[position:norm.start])
                    position = norm.end
            pieces.append(text[position:end])
            return "".join(pieces)

        for cluster in clusters:
            start, end = cluster[0].start, cluster[-1].end
            following = next((i for i, law in enumerate(laws) if law.start >= end and is_connector(text[end:law.start])), None)
            preceding = next((i for i in range(len(laws) - 1, -1, -1)
                              if laws[i].end <= start and is_connector(text[laws[i].end:start])), None)
            if preceding is not None and ":" in text[laws[preceding].end:start]:
                law_index = preceding
            else:
                law_index = following if following is not None else preceding
            # Shared trailing laws can apply to several citation groups:
            # 'ст. 1; ст. 2 НК РФ'. Prefer a direct connection first.
            if law_index is None:
                law_index = next((i for i, law in enumerate(laws)
                                  if law.start >= end and is_connector(gap_without_norms(end, law.start))), None)
            if law_index is None:
                law_index = next((i for i in range(len(laws) - 1, -1, -1)
                                  if laws[i].end <= start and is_connector(gap_without_norms(laws[i].end, start))), None)
            if (law_index is None and previous_law is not None and previous_cluster_end is not None
                    and is_connector(text[previous_cluster_end:start])):
                law_index = previous_law
            law_id = None
            if law_index is not None:
                used_laws.add(law_index)
                candidates = laws[law_index].candidates
                if len(candidates) == 1:
                    law_id = next(iter(candidates))
            for parsed in parse_norms(cluster):
                items.append((start, {"law_id": law_id, **parsed}))
            previous_law, previous_cluster_end = law_index, end

        for i, law in enumerate(laws):
            if i not in used_laws and len(law.candidates) == 1:
                items.append((law.start, {"law_id": next(iter(law.candidates)), **{f: None for f in FIELDS}}))
        items.sort(key=lambda item: item[0])
        return [item for _, item in items]
