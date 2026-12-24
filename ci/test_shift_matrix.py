"""Deterministic consistency checks, not a model score or a set of independent trials."""
from collections import Counter
from itertools import combinations, permutations
import unittest

from integrations.openjiuwen.inquiry import review, rollback, shift, ticket
from integrations.openjiuwen.inquiry.samples import CASES, sample
from integrations.openjiuwen.inquiry.sources import digest


def matrix():
    for seed in (100, 101):
        pool = {case: ticket.issue(sample(case, seed)) for case in CASES}
        for x, y in combinations(pool.values(), 2):
            yield [(x, y), (y, x)]
        for triple in (("success", "rollback", "outage"), ("config", "config_rollback", "later")):
            yield list(permutations(pool[name] for name in triple))
    for count in (2, 8, 24):
        packets = []
        for n in range(count):
            src = sample("success", n + 50)
            src["receipts"] = [src["receipts"][0] | {"ref": "REF-ONE"} for _ in range(12)]
            packets.append(ticket.issue(src))
        yield [packets]


def inspect(packets, counts):
    batch, _ = shift.send(packets)
    sheet = review.worksheet(batch, digest(batch["register"]))
    counts["arrangements"] += 1
    result = {}
    for case in batch["report"]["cases"]:
        heads = [packets[i - 1]["entries"][-1] for i in case["heads"]]
        dispositions = {head["handoff"]["status"] for head in heads}
        if "manual_review" in dispositions or len(dispositions) > 1:
            if case["status"] != "manual_review":
                raise AssertionError("a second opinion silently cleared a hold")
        issues = {item["code"] for item in case["findings"]}
        positions = {p for item in case["findings"] for p in item["at"]} | set(case["support"])
        if not positions or not positions <= sheet["facts"].keys():
            raise AssertionError("missing citation in worksheet")
        key = review.name(case)
        selection = next(c for c in sheet["cases"] if c["case"] == key)
        facts = rollback.observations(sheet, selection)
        suggestion = rollback.suggest(key, facts[rollback.STATES], facts[rollback.ROWS])
        if suggestion:
            check = review.assess(case, suggestion)
            if set(check["errors"]) - {"MISSING_CITATION", "MISSING_FINDING"}:
                raise AssertionError("unsupported advice, action or citation")
            counts["supported" if check["matched"] else "partial"] += 1
        else:
            counts["abstained"] += 1
        result[case["key"]] = (case["status"], issues, set(case["next"]))
    return result


class ShiftMatrix(unittest.TestCase):
    def test_order_never_decides_or_hides_a_hold_and_citations_are_available(self):
        counts = Counter()
        for orders in matrix():
            first = inspect(orders[0], counts)
            for order in orders[1:]:
                self.assertEqual(first, inspect(order, counts))
        self.assertTrue(all(counts[k] for k in ("partial", "supported", "abstained")))
        print("Shift rule checks", dict(sorted(counts.items())))


if __name__ == "__main__":
    unittest.main()
