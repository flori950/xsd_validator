"""Infer the narrowest XSD built-in type that fits every observed value."""

from __future__ import annotations

import re
from collections.abc import Iterable

_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("xs:boolean", re.compile(r"^(true|false)$")),
    ("xs:integer", re.compile(r"^[+-]?\d+$")),
    ("xs:decimal", re.compile(r"^[+-]?(\d+\.\d*|\.\d+|\d+)$")),
    ("xs:date", re.compile(r"^\d{4}-\d{2}-\d{2}(Z|[+-]\d{2}:\d{2})?$")),
    (
        "xs:dateTime",
        re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})?$"),
    ),
    ("xs:anyURI", re.compile(r"^https?://\S+$")),
]

# A type later in a chain accepts everything an earlier one accepts.
_WIDENING = {"xs:integer": "xs:decimal"}


def _fits(xsd_type: str, value: str) -> bool:
    return any(name == xsd_type and pattern.match(value) for name, pattern in _PATTERNS)


def infer_type(values: Iterable[str]) -> str:
    """xs:string unless every non-empty value fits one stricter type."""
    samples = [v.strip() for v in values if v is not None and v.strip()]
    if not samples:
        return "xs:string"
    for xsd_type, _ in _PATTERNS:
        if all(_fits(xsd_type, v) for v in samples):
            return xsd_type
        widened = _WIDENING.get(xsd_type)
        if widened and all(_fits(xsd_type, v) or _fits(widened, v) for v in samples):
            return widened
    return "xs:string"
