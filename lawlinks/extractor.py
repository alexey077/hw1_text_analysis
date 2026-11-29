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
TRANSLATE = str.maketrans({"ё": "е", "–": "-", "—": "-", "−": "-", "‑": "-", "‐": "-", "\u200b": "", "\u200c": "", "\u200d": "", "\u00ad": "", "\ufeff": ""})
SUPER = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")


def normalize_text(text: str) -> str:
    # Preserve the boundary before superscript article suffixes before NFKC.
    text = re.sub(r"(?<=\d)([⁰¹²³⁴⁵⁶⁷⁸⁹]+)", lambda m: "." + m[1].translate(SUPER), text)
    # NFKC otherwise turns the number sign into Latin 'No'.
    text = "№".join(unicodedata.normalize("NFKC", part) for part in text.split("№"))
    text = text.lower().translate(TRANSLATE)
    # Dotted abbreviations: Н.К. РФ -> нк рф; avoid changing ст./п.
    text = re.sub(r"(?<!\w)(?:[а-яa-z]\.){2,}", lambda m: m[0].replace(".", ""), text)
    text = re.sub(r"(?<!\w)(?:no|n[°º]?|номер)\s*(?=\d)", "№", text)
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
SLASH_DATE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
ISO_DATE = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
MONTHS = {name: i for i, name in enumerate(
    "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split(), 1)}
VERBAL_DATE = re.compile(r"\b(\d{1,2})\s+(" + "|".join(MONTHS) + r")\s+(\d{4})\b")
COORDINATION = re.compile(r"\s*(?:,\s*(?:(?:и|или|а\s+также)\s*)?|(?:и|или|а\s+также)\s+)\Z")
COORDINATION_START = re.compile(r"\s*(?:,\s*(?:(?:и|или|а\s+также)\s+)?|(?:и|или|а\s+также)\s+)")
DEFINITION = re.compile(r'\(\s*далее(?:\s+по\s+тексту)?\s*[-:]\s*[«"]?(?P<alias>[^)»"]{1,60})[»"]?\s*\)')
BACK_REFERENCE = re.compile(
    r"\s*(?:той\s+же|того\s+же|этой|этого|данной|данного|указанной|указанного|настоящей|настоящего)"
    r"\s+(?P<target>стать[еяию]|кодекс[ауе]?|закон[ауе]?)\b")


def document_kind(label: str) -> str:
    if "конституцион" in label or label == "фкз":
        return "фкз"
    if "федеральн" in label or label == "фз":
        return "фз"
    return normalize_word(label)


@dataclass(frozen=True)
class DocumentDate:
    key: tuple[int, int, int]
    end: int


def find_document_date(text: str) -> DocumentDate | None:
    candidates = []
    for pattern in (DOC_DATE, SLASH_DATE, ISO_DATE, VERBAL_DATE):
        match = pattern.search(text)
        if match is None:
            continue
        a, b, c = match.groups()
        if pattern is ISO_DATE:
            key = (int(c), int(b), int(a))
        elif pattern is VERBAL_DATE:
            key = (int(a), MONTHS[b], int(c))
        else:
            key = (int(a), int(b), int(c))
        candidates.append((match.start(), DocumentDate(key, match.end())))
    return min(candidates, key=lambda item: item[0])[1] if candidates else None


def number_key(number: str) -> str:
    number = re.sub(r"\s+", "", number).upper()
    return re.sub(r"-I$", "-1", number)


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
        # A comma followed by 'а/в/с/к ...' often starts prose, not another
        # numeric identifier. Explicitly quoted letters remain identifiers.
        if (current and values and values[0][0].isdigit() and current["value"].isalpha()
                and not text[current.start():current.start("value")].strip().startswith(('"', "'", "«", "„", "“"))):
            current = None
    return tuple(dict.fromkeys(values)), end


def is_connector(text: str) -> bool:
    if len(text) > 160:
        text = " ".join(text.split())
    if len(text) > 160 or re.search(r"[.!?]", text):
        return False
    # The only letters allowed between neighbouring citation components.
    return all(normalize_word(m[0]) in CONNECTOR_WORDS for m in WORD.finditer(text))


def parse_norms(norms: list[Norm], text: str = "") -> list[dict[str, str | None]]:
    """Parse both 'п. 1 ст. 2' and 'ст. 2 п. 1', with nested lists.

    Repeated parents delimit separate scopes. This avoids taking a cross
    product between unrelated references such as п. 1 ст. 2 и п. 3 ст. 4.
    """
    if not norms:
        return [{field: None for field in FIELDS}]
    level = min(n.level for n in norms)
    roots = [i for i, n in enumerate(norms) if n.level == level]
    postfix = roots[0] > 0
    scopes = [[] for _ in roots]
    scopes[0].extend(norms[:roots[0]])
    scopes[-1].extend(norms[roots[-1] + 1:])
    for j, (left, right) in enumerate(zip(roots, roots[1:])):
        middle = norms[left + 1:right]
        if not middle:
            continue
        left_boundary = bool(re.search(r",|;|\bи\b|\bили\b", text[norms[left].end:middle[0].start]))
        right_boundary = bool(re.search(r",|;|\bи\b|\bили\b", text[middle[-1].end:norms[right].start]))
        if left_boundary != right_boundary:
            scopes[j + 1 if left_boundary else j].extend(middle)
            continue
        lowest = min(n.level for n in middle)
        parents = [i for i, n in enumerate(middle) if n.level == lowest]
        if len(parents) >= 2:
            boundaries = [i for i in range(1, len(middle))
                          if re.search(r",|;|\bи\b|\bили\b", text[middle[i - 1].end:middle[i].start])]
            split = boundaries[-1] if boundaries else parents[-1]
            scopes[j].extend(middle[:split])
            scopes[j + 1].extend(middle[split:])
        else:
            scopes[j + 1 if postfix else j].extend(middle)
    result = []
    for j, index in enumerate(roots):
        for value, child in product(norms[index].values, parse_norms(sorted(scopes[j], key=lambda n: n.start), text)):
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
                    number, date = DOC_NUMBER.search(header), find_document_date(header)
                    if number:
                        self.numbers.setdefault(number_key(number[1]), set()).add(int(law_id))
                    if date:
                        self.dates.setdefault(date.key, set()).add(int(law_id))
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
            number, date = DOC_NUMBER.search(header), find_document_date(header)
            relevant = [law for law in aliases if law.start == start or
                        (document.end() <= law.start <= header_end + 2
                         and not text[header_end:law.start].strip(' \t«"„“'))]
            if not number and not date and not relevant:
                continue
            end = max([document.end()] + [law.end for law in relevant])
            if number:
                end = max(end, document.end() + number.end())
            if date:
                end = max(end, document.end() + date.end)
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
                constraints.append(self.dates.get(date.key, set()))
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

    @staticmethod
    def _local_aliases(text: str, laws: list[LawMention]) -> list[LawMention]:
        """Resolve explicitly declared aliases within this request only."""
        definitions = list(DEFINITION.finditer(text))
        if not definitions:
            return laws
        bindings = {}
        for definition in definitions:
            antecedent = next((law for law in reversed(laws) if law.end <= definition.start()
                               and is_connector(text[law.end:definition.start()])), None)
            name = tuple(normalize_word(m[0]) for m in WORD.finditer(definition["alias"]))
            if antecedent and name:
                bindings.setdefault(name, []).append((definition.end(), antecedent.candidates))
        # Mentioning an abbreviation in its definition does not create a
        # second reference to the same document.
        result = [law for law in laws if not any(d.start() <= law.start < d.end() for d in definitions)]
        tokens = list(WORD.finditer(text))
        normalized = [normalize_word(m[0]) for m in tokens]
        for i, token in enumerate(tokens):
            if any(d.start() <= token.start() < d.end() for d in definitions):
                continue
            if any(law.start <= token.start() < law.end for law in result):
                continue
            for name, versions in bindings.items():
                if tuple(normalized[i:i + len(name)]) != name:
                    continue
                active = [binding for binding in versions if binding[0] <= token.start()]
                if active:
                    end = tokens[i + len(name) - 1].end()
                    result.append(LawMention(token.start(), end, active[-1][1]))
        result.sort(key=lambda law: (law.start, -law.end))
        nonoverlapping = []
        for law in result:
            if not nonoverlapping or law.start >= nonoverlapping[-1].end:
                nonoverlapping.append(law)
        return nonoverlapping

    @staticmethod
    def _law_groups(text: str, laws: list[LawMention]) -> dict[int, tuple[int, ...]]:
        groups = []
        for i, law in enumerate(laws):
            if groups and COORDINATION.fullmatch(text[laws[groups[-1][-1]].end:law.start]):
                groups[-1].append(i)
            else:
                groups.append([i])
        return {index: tuple(group) for group in groups for index in group}

    @staticmethod
    def _elided_norms(text: str, laws: list[LawMention], norms: list[Norm]) -> list[Norm]:
        """Recover the repeated label in 'ст. 10 НК РФ и 20 ГК РФ'."""
        result = list(norms)
        for previous, current in zip(laws, laws[1:]):
            gap = text[previous.end:current.start]
            separator = COORDINATION_START.match(gap)
            if separator is None:
                continue
            start = previous.end + separator.end()
            parsed = read_values(text, start)
            if parsed is None:
                continue
            values, end = parsed
            if end > current.start or not is_connector(text[end:current.start]):
                continue
            antecedent = next((norm for norm in reversed(sorted(result, key=lambda n: n.start))
                               if norm.end <= previous.start and is_connector(text[norm.end:previous.start])), None)
            if antecedent:
                quoted = text[start:end].lstrip().startswith(('"', "'", "«", "„", "“"))
                if antecedent.values[0][0].isdigit() != values[0][0].isdigit() and not quoted:
                    continue
                result.append(Norm(start, end, antecedent.level, values))
        return sorted(result, key=lambda norm: norm.start)

    @staticmethod
    def _standalone_is_legal(text: str, law: LawMention) -> bool:
        tokens = list(WORD.finditer(text[law.start:law.end]))
        if (len(tokens) != 1 or len(tokens[0][0]) > 4
                or any(law_id > 20 for law_id in law.candidates)):
            return True
        if text.strip(' .,:;«»"') == text[law.start:law.end]:
            return True
        # Bare ЖК/УК/ТК/БК are common outside legal texts. A connected norm or
        # an explicit РФ qualifier is stronger evidence than the acronym alone.
        return bool(re.search(r"(?:согласно|в\s+соответствии\s+с|на\s+основании)\s*$",
                              text[max(0, law.start - 80):law.start]))

    def extract(self, source: str) -> list[dict[str, int | str | None]]:
        text = normalize_text(source)
        laws = self._local_aliases(text, self._laws(text))
        law_groups = self._law_groups(text, laws)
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
            if label == "ч" and re.match(r"\s*мин(?:\.|ут[а-я]*\b)", text[end:]):
                continue
            if label.startswith("стать") and values == ("о",):
                continue
            norms.append(Norm(match.start(), end, level, values))
        norms = self._elided_norms(text, laws, norms)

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
        previous_links = []
        previous_reference_end = None

        def gap_without_norms(start: int, end: int) -> str:
            pieces = []
            position = start
            for norm in norms:
                if start <= norm.start and norm.end <= end:
                    pieces.append(text[position:norm.start])
                    position = norm.end
            pieces.append(text[position:end])
            return "".join(pieces)

        def following_connector(gap: str) -> bool:
            if is_connector(gap):
                return True
            backward = BACK_REFERENCE.match(gap)
            return backward is not None and is_connector(gap[backward.end():])

        for cluster in clusters:
            start, end = cluster[0].start, cluster[-1].end
            following = next((i for i, law in enumerate(laws) if law.start >= end and following_connector(text[end:law.start])), None)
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
            group = law_groups[law_index] if law_index is not None else ()
            law_ids = [next(iter(laws[i].candidates)) if len(laws[i].candidates) == 1 else None for i in group] or [None]
            parsed_links = parse_norms(cluster, text)
            backward = BACK_REFERENCE.match(text[end:end + 120])
            explicit_qualification = (following is not None and backward is not None
                                      and BACK_REFERENCE.match(text[end:laws[following].start]) is not None)
            if backward and not explicit_qualification:
                target = backward["target"]
                context_end = previous_reference_end
                if context_end is None and laws:
                    antecedent = next((i for i in range(len(laws) - 1, -1, -1) if laws[i].end <= start), None)
                    context_end = laws[antecedent].end if antecedent is not None else None
                close = (context_end is not None and start - context_end <= 500
                         and re.search(r"\n[ \t]*\n", text[context_end:start]) is None)
                group, law_index, law_ids = (), None, [None]
                if close and target.startswith("стать"):
                    antecedents = {(x["law_id"], x["article"]) for x in previous_links}
                    if len(antecedents) == 1:
                        law_id, article = next(iter(antecedents))
                        if article is not None:
                            law_ids = [law_id]
                            parsed_links = [{**x, "article": x["article"] or article} for x in parsed_links]
                elif close:
                    if previous_links:
                        candidates = {x["law_id"] for x in previous_links}
                    else:
                        preceding_group = next((law_groups[i] for i in range(len(laws) - 1, -1, -1)
                                                if laws[i].end <= start), ())
                        candidates = set().union(*(laws[i].candidates for i in preceding_group))
                    if len(candidates) == 1 and None not in candidates:
                        candidate = next(iter(candidates))
                        if not target.startswith("кодекс") or candidate <= 20:
                            law_ids = [candidate]
            used_laws.update(group)
            current_links = [{"law_id": law_id, **parsed} for law_id in law_ids for parsed in parsed_links]
            for current in current_links:
                items.append((start, current))
            previous_links = current_links
            previous_reference_end = max([end] + [laws[i].end for i in group])
            previous_law, previous_cluster_end = law_index, end

        for i, law in enumerate(laws):
            if i not in used_laws and len(law.candidates) == 1 and self._standalone_is_legal(text, law):
                items.append((law.start, {"law_id": next(iter(law.candidates)), **{f: None for f in FIELDS}}))
        items.sort(key=lambda item: item[0])
        return [item for _, item in items]
