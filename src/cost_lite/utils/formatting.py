"""Formatting, similarity matching, and Excel text sanitization helpers."""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal
from difflib import SequenceMatcher

FORMULA_DANGEROUS_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def format_clp(value: Decimal | None, decimals: int = 0) -> str:
    """Format a Decimal amount in Chilean Peso style: '$ 1.234.567' or '$ 1.234,50'."""
    if value is None:
        return "—"
    quantum = Decimal("1") if decimals <= 0 else Decimal("1." + "0" * decimals)
    quantized = value.quantize(quantum, rounding=ROUND_HALF_UP)
    negative = quantized < 0
    quantized = abs(quantized)

    if decimals <= 0:
        int_part = f"{int(quantized):,}".replace(",", ".")
        formatted = f"$ {int_part}"
    else:
        s = f"{quantized:,.{decimals}f}"
        int_str, dec_str = s.split(".")
        int_part = int_str.replace(",", ".")
        formatted = f"$ {int_part},{dec_str}"
    return f"-{formatted}" if negative else formatted


def format_decimal_es(value: Decimal | None, max_decimals: int = 2) -> str:
    """Format a Decimal using Chilean separators, trimming unnecessary trailing zeros."""
    if value is None:
        return "—"
    quantum = Decimal("1") if max_decimals <= 0 else Decimal("1." + "0" * max_decimals)
    q = value.quantize(quantum, rounding=ROUND_HALF_UP)
    negative = q < 0
    q = abs(q)
    raw = format(q, "f")
    if "." in raw:
        int_str, dec_str = raw.split(".")
        dec_str = dec_str.rstrip("0")
    else:
        int_str, dec_str = raw, ""
    int_part = f"{int(int_str):,}".replace(",", ".")
    res = f"{int_part},{dec_str}" if dec_str else int_part
    return f"-{res}" if negative else res


def format_currency(value: Decimal | None, currency: str, decimals: int = 2) -> str:
    """Format an amount with its currency code."""
    if value is None:
        return "—"
    cur = (currency or "CLP").strip().upper()
    if cur == "CLP":
        return format_clp(value, decimals=0)
    return f"{cur} {format_decimal_es(value, max_decimals=decimals)}"


def format_percent(value: Decimal | None) -> str:
    """Format a percentage value or dash when undefined."""
    if value is None:
        return "—"
    return f"{format_decimal_es(value, max_decimals=2)}%"


def sanitize_excel_text(value: str | None) -> str:
    """Neutralize potentially active spreadsheet formula content on export (RF-10)."""
    if value is None:
        return ""
    text = str(value)
    if not text:
        return ""
    if text[0] in FORMULA_DANGEROUS_PREFIXES:
        return "'" + text
    return text


def normalize_name_for_match(name: str) -> str:
    """Normalize a product name for fuzzy similarity comparison."""
    cleaned = re.sub(r"\s+", " ", (name or "").strip().lower())
    return cleaned


def find_similar_names(
    candidate: str,
    existing_names: list[str],
    threshold: float = 0.74,
    limit: int = 3,
) -> list[str]:
    """Return existing names that are similar to candidate (excluding exact case-insensitive match).

    Used to warn users without automatically merging products (RF-02).
    """
    norm_candidate = normalize_name_for_match(candidate)
    if len(norm_candidate) < 3:
        return []

    scored: list[tuple[float, str]] = []
    seen: set[str] = set()
    for name in existing_names:
        norm_existing = normalize_name_for_match(name)
        if not norm_existing or norm_existing == norm_candidate or norm_existing in seen:
            continue
        seen.add(norm_existing)
        ratio = SequenceMatcher(None, norm_candidate, norm_existing).ratio()
        if ratio >= threshold or (
            len(norm_candidate) >= 4
            and (norm_candidate in norm_existing or norm_existing in norm_candidate)
        ):
            scored.append((ratio, name))

    scored.sort(key=lambda item: (-item[0], item[1].lower()))
    return [name for _, name in scored[:limit]]
