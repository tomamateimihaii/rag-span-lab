"""Check interval results against a simple word-by-word reference implementation."""

import unittest
from random import Random

from rag_span_lab.evaluate import best_run, budget_options, score
from rag_span_lab.types import Case, Span


def positions(chunks):
    return {(c.source, i) for c in chunks for i in range(c.start, c.end)}


def prefix_cost(chunks):
    return sum(c.length for c in chunks)


class ScoringTests(unittest.TestCase):
    def test_overlap_across_labels_and_sources(self):
        one = Span("one", 0, 4)
        other = Span("two", 0, 4)
        case = Case("a", "q", (one, Span("one", 2, 6), other))
        ranked = [one, Span("one", 2, 6), one, other]
        partial = score(case, ranked, 3, 100)
        self.assertEqual((partial["covered"], partial["required"]), (6, 10))
        self.assertEqual((partial["words"], partial["duplicates"]), (12, 6))
        self.assertEqual(partial["status"], "rank")
        self.assertEqual((partial["needed_rank"], partial["needed_words"]), (4, 16))
        self.assertEqual(score(case, ranked, 4, 15)["status"], "budget")
        self.assertEqual(score(case, ranked, 4, 16)["status"], "intact")

    def test_holes_are_not_counted(self):
        case = Case("q", "q", (Span("file", 2, 10),))
        result = score(case, [Span("file", 0, 3), Span("file", 6, 13)], 2, 30)
        self.assertEqual(result["spans"][0]["segments"], [[0, 1], [4, 8]])
        self.assertEqual(result["covered"], 5)
        self.assertIsNone(result["needed_rank"])
        self.assertEqual(result["status"], "absent")

    def test_later_containing_chunk_makes_quote_intact(self):
        quote = Span("file", 0, 4)
        case = Case("q", "q", (quote,))
        ranked = [Span("file", 0, 2), Span("file", 2, 4), quote]
        self.assertEqual(score(case, ranked, 3, 7)["status"], "joined")
        self.assertEqual(score(case, ranked, 3, 8)["status"], "intact")

    def test_randomized_reference(self):
        rng = Random(21)

        def sample():
            start = rng.randrange(12)
            return Span(rng.choice(["a", "b"]), start, rng.randint(start + 1, 16))

        for _ in range(500):
            case = Case("test", "q", tuple(sample() for _ in range(rng.randint(1, 4))))
            ranked = [sample() for _ in range(rng.randrange(15))]
            k, budget = rng.randint(1, 8), rng.randint(1, 50)
            actual = score(case, ranked, k, budget)
            wanted = positions(case.evidence)
            end = max(
                i for i in range(min(k, len(ranked)) + 1) if prefix_cost(ranked[:i]) <= budget
            )
            received = positions(ranked[:end])
            self.assertEqual(actual["required"], len(wanted))
            self.assertEqual(actual["covered"], len(received & wanted))
            self.assertEqual(actual["words"], prefix_cost(ranked[:end]))
            self.assertEqual(actual["duplicates"], actual["words"] - len(received))
            first = next(
                (i for i in range(1, len(ranked) + 1) if wanted <= positions(ranked[:i])), None
            )
            self.assertEqual(actual["needed_rank"], first)
            self.assertEqual(actual["needed_words"], prefix_cost(ranked[:first]) if first else None)
            whole = all(
                any(positions([s]) <= positions([chunk]) for chunk in ranked[:end])
                for s in case.evidence
            )
            self.assertEqual(actual["status"] == "intact", whole)
            self.assertEqual(actual["status"] in ("joined", "intact"), wanted <= received)


class PlanningTests(unittest.TestCase):
    def test_tie_breaks(self):
        field_sets = [(5, 2, 1, 0), (6, 2, 1, 0), (6, 3, 5, 0), (6, 3, 4, 2), (6, 3, 4, 1)]
        runs = [dict(complete=c, intact=i, words=w, duplicates=d) for c, i, w, d in field_sets]
        self.assertIs(best_run(runs), runs[-1])

    def test_tradeoffs_and_unreachable_target(self):
        pairs = [(1, 20), (1, 18), (2, 13), (2, 14), (3, 11), (4, 35), (None, None)]
        costs = [dict(needed_rank=k, needed_words=w) for k, w in pairs]
        self.assertEqual(
            budget_options(costs, 2),
            [
                {"top_k": 1, "budget": 20},
                {"top_k": 2, "budget": 14},
                {"top_k": 3, "budget": 13},
            ],
        )
        self.assertEqual(budget_options(costs, 7), [])

    def test_planner_matches_exhaustive_search(self):
        rng = Random(13)
        for _ in range(200):
            rows = [
                {"needed_rank": rng.randint(1, 6), "needed_words": rng.randint(1, 24)}
                for _ in range(rng.randint(2, 20))
            ]
            target = rng.randint(1, len(rows))
            expected = []
            for k in range(1, 7):
                for budget in range(1, 25):
                    count = sum(r["needed_rank"] <= k and r["needed_words"] <= budget for r in rows)
                    if count >= target:
                        if not expected or budget < expected[-1]["budget"]:
                            expected.append({"top_k": k, "budget": budget})
                        break
            self.assertEqual(budget_options(rows, target), expected)
