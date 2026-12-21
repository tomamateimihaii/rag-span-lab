"""Fixed word windows and an in-memory BM25 retrieval baseline."""

import math
import re
from collections import Counter, defaultdict

from .types import Span


def windows(documents: dict[str, list[str]], size: int, overlap: int) -> list[Span]:
    """Split each document separately, retaining the last partial window."""
    if type(size) is not int or size < 1:
        raise ValueError("size must be a positive integer")
    if type(overlap) is not int or not 0 <= overlap < size:
        raise ValueError("overlap must be an integer from zero to size minus one")

    chunks = []
    for source in sorted(documents):
        length = len(documents[source])
        for start in range(0, length, size - overlap):
            end = min(start + size, length)
            chunks.append(Span(source, start, end))
            if end == length:
                break
    return chunks


def _terms(text: str) -> list[str]:
    return re.findall(r"\w+", text.casefold())


class BM25:
    """Score each query term once, using chunks as the documents for BM25."""

    def __init__(self, documents: dict[str, list[str]], chunks: list[Span]):
        self._chunks = tuple(chunks)
        postings = defaultdict(list)
        lengths = []
        for index, chunk in enumerate(self._chunks):
            words = documents.get(chunk.source)
            if words is None or not 0 <= chunk.start < chunk.end <= len(words):
                raise ValueError(f"chunk outside source document: {chunk}")
            # Keep original word offsets even when punctuation splits a word
            # into multiple search terms or contributes no terms at all.
            counts = Counter(_terms(" ".join(words[chunk.start : chunk.end])))
            lengths.append(counts.total())
            for term, frequency in counts.items():
                postings[term].append((index, frequency))

        self._index: dict[str, list[tuple[int, float]]] = {}
        if not postings:
            return

        k1, b = 1.2, 0.75
        n = len(self._chunks)
        average = sum(lengths) / n
        norms = [k1 * (1 - b + b * length / average) for length in lengths]
        # A term's contribution is fixed for this corpus across all queries.
        for term, hits in postings.items():
            df = len(hits)
            idf = math.log1p((n - df + 0.5) / (df + 0.5))
            self._index[term] = [
                (index, idf * tf * (k1 + 1) / (tf + norms[index])) for index, tf in hits
            ]

    def rank(self, query: str) -> list[Span]:
        """Return positive matches in score order, breaking ties by location."""
        scores = defaultdict(float)
        for term in sorted(set(_terms(query))):
            for index, weight in self._index.get(term, ()):
                scores[index] += weight

        def order(index: int):
            chunk = self._chunks[index]
            return -scores[index], chunk.source, chunk.start, chunk.end

        return [self._chunks[index] for index in sorted(scores, key=order)]
