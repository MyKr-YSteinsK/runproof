"""Deterministic consistency checks, not a model score or a set of independent trials."""
from collections import Counter
from itertools import combinations, permutations
import unittest

from integrations.openjiuwen.inquiry import followup, review, rollback, shift, ticket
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
            for mode in followup.MODES:
                row = rollback.opinion(sheet, selection, case, mode)
                if row["suggestion"] != suggestion or row["check"] != check:
                    raise AssertionError("first suggestion was overwritten")
                extra = row.get("followup")
                if extra:
                    counts[mode + "_reads"] += 1
                    counts[mode + "_positions"] += len(extra["positions"])
                    counts[mode + "_bytes"] += extra["bytes"]
                    if extra["limited"] or set(extra["check"]["errors"]) - {"MISSING_CITATION", "MISSING_FINDING"}:
                        raise AssertionError((key, extra))
                matched = row.get("followup", row)["check"]["matched"]
                if check["matched"] and not matched:
                    raise AssertionError("complete flag degraded")
                counts[mode + ("_complete" if matched else "_partial")] += 1
        else:
            counts["abstained"] += 1
            counts["silent_holds"] += case["status"] == "manual_review"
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
        original = {k: counts[k] for k in ("abstained", "arrangements", "partial", "supported")}
        self.assertEqual(original, dict(abstained=1082, arrangements=951, partial=96, supported=144))
        for mode in followup.MODES:
            self.assertEqual(counts[mode + "_complete"], 240)
        self.assertEqual((counts["related_reads"], counts["all_reads"], counts["silent_holds"]), (152, 240, 754))
        self.assertLess(counts["related_positions"], counts["all_positions"])
        self.assertLess(counts["related_bytes"], counts["all_bytes"])
        print("Shift rule checks", original)
        print("Shift follow-up checks", {k: v for k, v in sorted(counts.items()) if k not in original})


if __name__ == "__main__":
    unittest.main()
