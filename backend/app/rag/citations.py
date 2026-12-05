"""Source numbers in an answer: which ones it cites, and removing numbers that point to nothing.

Models sometimes write "[4]" when only three sources exist, or use other brackets ("【2】").
`clean_citations` keeps only real numbers and writes them one way: "[2]". Code is never touched:
inside ``` blocks, `inline code`, directly after a name (items[4]) or as a Markdown link.
"""

import re

# "[1]", "[1, 3]" and the lenticular form some models write: "【2†L1-L3】"
_CITATION = re.compile(r"(?:\[\s*(\d+(?:\s*,\s*\d+)*)\s*\]|【\s*(\d+(?:\s*,\s*\d+)*)[^【】]{0,30}】)")
_CODE = re.compile(r"(```.*?(?:```|$)|~~~.*?(?:~~~|$)|`[^`\n]*`)", re.DOTALL)


def _numbers(match: re.Match) -> list[int]:
    return [int(number) for number in (match[1] or match[2]).split(",")]


def cited_numbers(answer: str) -> set[int]:
    outside = "".join(_CODE.split(answer)[::2])
    return {number for match in _CITATION.finditer(outside) for number in _numbers(match)}


def clean_citations(answer: str, valid: set[int]) -> str:
    """Keep only citations of numbers in `valid`."""

    def replace(match: re.Match) -> str:
        text = match.string
        if text[match.end() : match.end() + 1] == "(":
            return match[0]  # a Markdown link: [1](https://...)
        good = [n for n in _numbers(match) if n in valid]
        after_name = match.start() > 0 and (text[match.start() - 1].isalnum() or text[match.start() - 1] == "_")
        if not good and after_name and match[1]:
            return match[0]  # most likely an index in code written as text: items[4]
        if good:
            return "".join(f"[{n}]" for n in good)
        return "\x00"  # removed; the space before it is tidied below

    pieces = _CODE.split(answer)
    for index in range(0, len(pieces), 2):
        cleaned = _CITATION.sub(replace, pieces[index])
        pieces[index] = re.sub(r"[ \t]*\x00", "", cleaned)
    return "".join(pieces)
