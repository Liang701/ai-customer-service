"""Deterministic BM25 for the active, small Chinese catalog."""

import math
import re
import unicodedata
from collections import Counter


def normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", text).casefold()


def terms(text: str) -> list[str]:
    # Keep SKU/spec tokens intact. Adjacent Han pairs need no external dictionary.
    result = []
    for token in re.findall(
        r"[a-z0-9]+(?:[-_][a-z0-9]+)*|[\u4e00-\u9fff]+", normalize(text)
    ):
        if token.isascii():
            if not token.isnumeric() or len(token) > 1:
                result.append(token)
        else:
            result.extend(token[i : i + 2] for i in range(len(token) - 1))
    return result


def document(item: dict) -> str:
    return " ".join(
        " ".join(v) if isinstance(v, list) else str(v) for v in item.values()
    )


def bm25(question: str, facts: dict) -> dict[str, float]:
    query = set(terms(question))
    if not facts or not query:
        return {}
    counts = {key: Counter(terms(document(item))) for key, item in facts.items()}
    freq = Counter(term for bag in counts.values() for term in bag)
    size = len(counts)
    mean = sum(bag.total() for bag in counts.values()) / size or 1
    k, b = 1.5, 0.75
    scores = {}
    for key, bag in counts.items():
        length_penalty = k * (1 - b + b * bag.total() / mean)
        score = sum(
            math.log1p((size - freq[t] + 0.5) / (freq[t] + 0.5))
            * bag[t]
            * (k + 1)
            / (bag[t] + length_penalty)
            for t in sorted(query.intersection(bag))
        )
        if score:
            scores[key] = score
    return dict(sorted(scores.items(), key=lambda kv: (-kv[1], kv[0])))
