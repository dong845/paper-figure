"""Counting words in any script. Chinese and Japanese write no spaces: `str.split()` read a whole Chinese method chapter as 48 words, and a
reason of twenty characters as one (2026-12-29)."""
from __future__ import annotations

import re

CJK = "\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af"
WORD = rf"[{CJK}]{{1,2}}|[^\s{CJK}]+"  # two characters make a word, about


def count(text) -> int:
    return len(re.findall(WORD, str(text or "")))


def cut(text: str, n: int) -> str:
    """The first `n` words, spacing kept."""
    return "".join(m[0] for _, m in zip(range(max(0, n)), re.finditer(rf"\s*(?:{WORD})", text))).strip()


def weight(letters: str) -> int:
    """How much a quote pins down: a Chinese character says about as much as two letters."""
    return len(letters) + len(re.findall(f"[{CJK}]", letters))
