"""Figures, dates and traffic lights a Spanish text states and the data do not hold (RGB-42).

The check is deliberately strict: anything that looks like a figure or a date must be found in
the data, so an honest but computed value («10 días») is refused too. It does not understand
the sentence: a wrong claim made without figures, dates or colours is left to the person who
reviews the draft.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

_MONTHS = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)
_MONTH_NUMBER = {**{name: n for n, name in enumerate(_MONTHS, 1)}, "setiembre": 9}
_MONTH = "|".join(_MONTH_NUMBER)
_WEEKDAYS = {
    "lunes": 0,
    "martes": 1,
    "miércoles": 2,
    "miercoles": 2,
    "jueves": 3,
    "viernes": 4,
    "sábado": 5,
    "sabado": 5,
    "domingo": 6,
}
_LIGHTS = {"verde": "green", "ámbar": "amber", "ambar": "amber", "amarillo": "amber", "rojo": "red"}
_WORDS = (
    "cero _ dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince "
    "dieciséis diecisiete dieciocho diecinueve veinte veintiuno veintidós veintitrés "
    "veinticuatro veinticinco veintiséis veintisiete veintiocho veintinueve treinta"
).split()
_WORD_NUMBER = {word: Decimal(n) for n, word in enumerate(_WORDS) if word != "_"}
# Quantities no datum holds, whatever the figure next to them.
_NEVER = re.compile(
    r"[%‰]|\bpor ciento\b|\bporcentaje\b|\by medi[oa]\b|\bmedia semana\b|\bmitad\b|\bdoble\b"
    r"|\btriple\b|\bdocenas?\b|\bdecenas?\b|\bcuarenta\b|\bcincuenta\b|\bsesenta\b|\bsetenta\b"
    r"|\bochenta\b|\bnoventa\b|\bcien(?:to|tos)?\b|\bmil(?:es)?\b|\bmill(?:ón|ones)\b"
)

# What each noun counts. A noun that no datum measures (days, months, euros) maps to nothing.
WEEKS, HIGH_RISKS, ISSUES, COMMITMENTS, PROJECTS = (
    "weeks",
    "high_risks",
    "issues",
    "commitments",
    "projects",
)
_NOUNS = (
    (r"semanas?", WEEKS),
    (r"riesgos?", HIGH_RISKS),
    (r"problemas?|incidencias?", ISSUES),
    (r"compromisos?", COMMITMENTS),
    (r"proyectos?|pausas?|promociones|promoción", PROJECTS),
    (r"días?|dias?|mes(?:es)?|años?|horas?|euros?|fases?|tareas?|hitos?", None),
)
_NOUN = "|".join(f"(?:{pattern})" for pattern, _ in _NOUNS)

_ISO = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
_NUMERIC = re.compile(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{4}|\d{2}))?\b")
_LONG = re.compile(rf"\b(\d{{1,2}}) de ({_MONTH})\b(?: del? (\d{{4}})\b)?")
_MONTH_ONLY = re.compile(rf"\b({_MONTH})\b(?: del? (\d{{4}})\b)?")
_PHASE = re.compile(r"\bfase (\d+)\b")
_FIGURE = re.compile(rf"(\d+(?:[.,]\d+)*)(?:\s+({_NOUN})\b)?")
_WORD_FIGURE = re.compile(rf"\b({'|'.join(_WORD_NUMBER)})\b(?:\s+({_NOUN})\b)?")
_ONE = re.compile(rf"\b(?:una?|uno)\s+({_NOUN})\b")

# «Un/una» is read as the figure 1 except in these closed forms, where it only describes. The
# article alone is dropped: every date or figure around it is still checked. Any other form is
# refused, because «una semana parada» and «una semana tranquila» look the same to a pattern.
_BE = r"(?:es|fue|era|ha sido|está siendo)"
_WEEK_DESCRIPTION = (
    r"(?:con(?! respecto)\b|(?:(?:muy|bastante) )?(?:tranquil|intens|complicad|buen|mal|movid|"
    r"cargad|positiv|atípic)a\b|(?:(?:muy|bastante) )?(?:normal|difícil|estable)\b)"
)
_DESCRIBED_WEEK = re.compile(
    rf"((?:^|[.;:])\s*(?:esta (?:semana )?)?{_BE} )una (?=semana {_WEEK_DESCRIPTION})"
)
_DESCRIBED_PROJECT = re.compile(rf"(\b{_BE} )un (?=proyecto\b)")
_DATED_MILESTONE = re.compile(
    r"()\bun (?=hito (?:previsto |fijado )?(?:para )?(?:el|en) "
    rf"(?:\d|{_MONTH}|{'|'.join(_WEEKDAYS)}))"
)
_NEW_PHASE = re.compile(r"()\buna (?=fase (?:nueva|siguiente)\b)")
_CURRENT_PAUSE = re.compile(r"(\ben )una (?=pausa\b)")
_WEEKDAY = re.compile(rf"\b({'|'.join(_WEEKDAYS)})\b")
_LIGHT = re.compile(rf"\b({'|'.join(_LIGHTS)})\b")


@dataclass(frozen=True)
class Evidence:
    """What a text may state."""

    amounts: Mapping[str, Decimal | Iterable[Decimal]] = field(default_factory=dict)
    dates: frozenset[date] = frozenset()
    phases: frozenset[int] = frozenset()
    lights: frozenset[str] = frozenset()
    paused: bool = False
    # Verbatim fragments that are data themselves (own codes, catalogue labels).
    literals: tuple[str, ...] = ()

    def values(self, kind: str | None) -> frozenset[Decimal]:
        found = self.amounts.get(kind, ()) if kind is not None else ()
        return frozenset((found,) if isinstance(found, Decimal) else found)

    def any_value(self) -> frozenset[Decimal]:
        return frozenset().union(*(self.values(kind) for kind in self.amounts))


def unsupported_claim(text: str, evidence: Evidence) -> str | None:
    """The first fragment the data do not support, or None when there is none."""
    rest = text.lower()
    for literal in sorted(evidence.literals, key=len, reverse=True):
        # Whole fragments only: the code `P-1` must not hide part of `P-10`.
        rest = re.sub(rf"(?<!\w){re.escape(literal.lower())}(?![\w-])", " ", rest)
    found = _NEVER.search(rest)
    if found:
        return found.group()
    odd = next((c for c in rest if c.isnumeric() and c not in "0123456789"), None)
    if odd:
        return odd

    for pattern in _descriptions(evidence):
        rest = pattern.sub(r"\1", rest)

    # Each pattern consumes what it recognises, so a day is not read again as a figure.
    for pattern, supported in (
        (_ISO, lambda m: _is_day(evidence, m[3], m[2], m[1])),
        (_LONG, lambda m: _is_day(evidence, m[1], _MONTH_NUMBER[m[2]], m[3])),
        (_NUMERIC, lambda m: _is_day(evidence, m[1], m[2], m[3])),
        (_MONTH_ONLY, lambda m: _is_day(evidence, None, _MONTH_NUMBER[m[1]], m[2])),
        (_WEEKDAY, lambda m: any(d.weekday() == _WEEKDAYS[m[1]] for d in evidence.dates)),
        (_LIGHT, lambda m: _LIGHTS[m[1]] in evidence.lights),
        (_PHASE, lambda m: int(m[1]) in evidence.phases),
        (_FIGURE, lambda m: _is_amount(evidence, _decimal(m[1]), m[2])),
        (_WORD_FIGURE, lambda m: _is_amount(evidence, _WORD_NUMBER[m[1]], m[2])),
        (_ONE, lambda m: _is_amount(evidence, Decimal(1), m[1])),
    ):
        for match in pattern.finditer(rest):
            if not supported(match):
                return match.group()
        rest = pattern.sub(" ", rest)
    return None


def _descriptions(evidence: Evidence) -> tuple[re.Pattern[str], ...]:
    """The forms where the article is not a quantity. The summary speaks of the week and counts
    projects; an item speaks of one project, so there «es un proyecto» counts nothing."""
    if PROJECTS in evidence.amounts:
        return (_DESCRIBED_WEEK,)
    pause = (_CURRENT_PAUSE,) if evidence.paused else ()
    return (_DESCRIBED_PROJECT, _DATED_MILESTONE, _NEW_PHASE, *pause)


def _is_day(evidence: Evidence, day, month, year) -> bool:
    """Whether some date of the data has these parts; the ones the text leaves out are free."""
    wanted_year = None if year is None else int(year) + (2000 if len(year) == 2 else 0)
    return any(
        d.month == int(month)
        and (day is None or d.day == int(day))
        and (wanted_year is None or d.year == wanted_year)
        for d in evidence.dates
    )


def _decimal(text: str) -> Decimal | None:
    """`1,5` or `1.5`; thousands separators are not a figure any datum has."""
    whole, *fraction = re.split(r"[.,]", text)
    if len(fraction) > 1 or (fraction and len(fraction[0]) > 2):
        return None
    return Decimal(".".join([whole, *fraction]))


def _is_amount(evidence: Evidence, value: Decimal | None, noun: str | None) -> bool:
    if noun is None:
        return value in evidence.any_value()
    kind = next(kind for pattern, kind in _NOUNS if re.fullmatch(pattern, noun))
    return value in evidence.values(kind)
