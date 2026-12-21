"""Measure evidence by source positions independently of retrieval method."""

import heapq
from collections.abc import Iterable
from itertools import groupby

from .types import Case, Span


def union(spans: Iterable[Span]) -> list[Span]:
    """Merge touching intervals in each file without double counting."""
    result = []
    for span in sorted(spans):
        if result and result[-1].source == span.source and result[-1].end >= span.start:
            prev = result[-1]
            result[-1] = Span(span.source, prev.start, max(prev.end, span.end))
        else:
            result.append(span)
    return result


def _overlap(a, b):
    return a.source == b.source and a.start < b.end and b.start < a.end


def _first_complete(required, ranked):
    """Remove seen regions until every required source position has been retrieved."""
    missing = required
    cost = 0
    for rank, chunk in enumerate(ranked, 1):
        cost += chunk.length
        remaining = []
        for span in missing:
            if not _overlap(span, chunk):
                remaining.append(span)
                continue
            if span.start < chunk.start:
                remaining.append(Span(span.source, span.start, chunk.start))
            if span.end > chunk.end:
                remaining.append(Span(span.source, chunk.end, span.end))
        missing = remaining
        if not missing:
            return rank, cost
    return None, None


def _segments(span, context):
    for chunk in context:
        if _overlap(span, chunk):
            yield [max(span.start, chunk.start) - span.start, min(span.end, chunk.end) - span.start]


def _detail(span, used, context):
    return {
        "source": span.source,
        "start": span.start,
        "end": span.end,
        "segments": list(_segments(span, context)),
        "intact": any(
            c.source == span.source and c.start <= span.start and c.end >= span.end for c in used
        ),
    }


def score(case: Case, ranked: list[Span], top_k: int, budget: int) -> dict:
    """Pack a contiguous prefix. Every repeated word position still costs space."""
    if type(top_k) is not int or type(budget) is not int or min(top_k, budget) < 1:
        raise ValueError("top_k and budget must be positive integers")
    top = ranked[:top_k]
    used = []
    words = 0
    for chunk in top:
        if words + chunk.length > budget:
            break
        used.append(chunk)
        words += chunk.length

    context = union(used)
    required = union(case.evidence)
    needed_rank, needed_words = _first_complete(required, ranked)
    details = [_detail(span, used, context) for span in case.evidence]
    covered = sum(b - a for span in required for a, b in _segments(span, context))
    if needed_rank is None:
        status = "absent"
    elif needed_rank > top_k:
        status = "rank"
    elif needed_words > budget:
        status = "budget"
    else:
        status = "intact" if all(item["intact"] for item in details) else "joined"
    return {
        "id": case.id,
        "status": status,
        "covered": covered,
        "required": sum(span.length for span in required),
        "words": words,
        "duplicates": words - sum(c.length for c in context),
        "needed_rank": needed_rank,
        "needed_words": needed_words,
        "spans": details,
        "chunks": [
            {
                "rank": i,
                "source": chunk.source,
                "start": chunk.start,
                "end": chunk.end,
                "used": i <= len(used),
            }
            for i, chunk in enumerate(top, 1)
        ],
    }


def trial(label, cases, retrieve, top_k, budget):
    results = [score(case, retrieve(case), top_k, budget) for case in cases]
    return {
        "label": label,
        "complete": sum(c["status"] in ("joined", "intact") for c in results),
        "intact": sum(c["status"] == "intact" for c in results),
        "words": sum(c["words"] for c in results),
        "duplicates": sum(c["duplicates"] for c in results),
        "cases": results,
    }


def best_run(runs):
    """Prefer complete evidence, then intact quotes, then a smaller context."""
    return max(runs, key=lambda r: (r["complete"], r["intact"], -r["words"], -r["duplicates"]))


def budget_options(results, target):
    """Find all nondominated (top_k, budget) pairs for a target number of cases.

    At each rank, keep the target cheapest complete prefixes seen so far.
    The most expensive one in that set sets the minimum per-query budget.
    """
    if target < 1:
        raise ValueError("the target must be positive")
    costs = sorted(
        (c["needed_rank"], c["needed_words"]) for c in results if c["needed_rank"] is not None
    )
    options = []
    cheapest = []
    for rank, group in groupby(costs, key=lambda pair: pair[0]):
        for _, words in group:
            if len(cheapest) < target:
                heapq.heappush(cheapest, -words)
            else:
                heapq.heappushpop(cheapest, -words)
        if len(cheapest) == target:
            minimum = -cheapest[0]
            if not options or minimum < options[-1]["budget"]:
                options.append({"top_k": rank, "budget": minimum})
    return options
