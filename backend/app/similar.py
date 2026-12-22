"""Spot items that are probably already in the inventory.

Compares the words in the names. Words that few items use count for more, so
"10k" says more than "resistor". No Claude call: it also works for items typed
by hand.
"""

import math
import re
from collections import Counter
from collections.abc import Iterable
from typing import Any

MIN_SCORE = 0.5
_WORD = re.compile(r"\w+(?:[./-]\w+)*")


def _words(name: str) -> set[str]:
    out = set()
    for w in _WORD.findall(name.casefold()):
        # "resistors" and "resistor" are the same thing; leave "glass" and "m3s" alone
        if len(w) > 3 and w.isalpha() and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.add(w)
    return out


def _has_digit(words: set[str]) -> bool:
    return any(any(ch.isdigit() for ch in w) for w in words)


def _norm(value: Any) -> str:
    try:
        return f"{float(value):g}"
    except (TypeError, ValueError):
        return str(value).strip().casefold()


def find_similar(
    name: str,
    category_id: int | None,
    attributes: dict[str, Any],
    rows: Iterable[Any],  # with id, name, category_id, attributes
    limit: int = 3,
) -> list[int]:
    want = _words(name)
    if not want:
        return []
    items = [(r, _words(r.name)) for r in rows]
    used_by = Counter(w for _, words in items for w in words)

    def weight(words: set[str]) -> float:
        return sum(math.log(1 + (len(items) + 1) / (used_by[w] + 1)) for w in words)

    scored = []
    for r, words in items:
        shared = want & words
        if not shared:
            continue
        score = weight(shared) / weight(want | words)
        # One name is a longer version of the other: "Bosch 18V cordless drill"
        if len(shared) >= 2:
            score = max(score, 0.7 * weight(shared) / min(weight(want), weight(words)))
        # Both names have a number the other lacks: 10k vs 22k, M3x8 vs M3x12
        if _has_digit(want - words) and _has_digit(words - want):
            score *= 0.4
        theirs = r.attributes or {}
        if any(
            _norm(v) != _norm(theirs[k])
            for k, v in attributes.items()
            if k in theirs and str(v).strip()
        ):
            score *= 0.6
        if category_id is not None and r.category_id == category_id:
            score *= 1.15
        if score >= MIN_SCORE:
            scored.append((score, r.id))
    scored.sort(key=lambda s: (-s[0], s[1]))
    return [item_id for _, item_id in scored[:limit]]
