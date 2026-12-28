"""Explore every allowed delivery from one checked case. Count paths, not independent trials."""
from collections import Counter
import subprocess

from community.openjiuwen import refund_ledger as ledger, review_refunds as io
from demo import refund_desk as host, verify_refunds
from integrations.openjiuwen.inquiry import refund_desk as desk
from integrations.openjiuwen.inquiry.sources import canonical, digest, need

# Derive the expected transitions from the offered request numbers, independently of the desk.
HOLDERS = {"ticket": ("operator",), "events": ("initiator",), "both": (),
           "none": ("initiator", "operator"), "other": ("operator",)}
FINDINGS = {"UNRESOLVED": "hold", "REFUND_VERIFIED": "confirmed", "ROLLED_BACK_NO_EFFECT": "rolled_back"}


def explore(case, row, start):
    number = row["turn"]
    choices = [*range(1, len(case.rows) + 1), "declined", "unavailable"]
    totals = Counter()

    def visit(doc, pending, *, second=False, stopped=False, mismatch=False):
        need(not doc["writes_authorized"] and doc["refund_attempts"] == doc["provider_requests"] == 0,
             "SIDE_EFFECT")
        steps = doc["steps"]
        if pending and not stopped:
            need(doc["waiting"] and doc["waiting"]["to"] == pending[0] and doc["original"] is None
                 and doc["result"] is None and not doc["observed"]["reads"], "EARLY_RESULT")
            totals["waiting"] += 1
            parent = digest(doc)
            for item in choices:
                after = desk.deliver(case, doc, item)
                need(digest(doc) == parent and canonical(after["steps"][:len(steps)]) == canonical(steps),
                     "PRIOR_CHANGED")
                same = item == number
                refused = isinstance(item, str)
                visit(after, pending[1:] if same else pending, second=not same,
                      stopped=refused or (not same and second), mismatch=mismatch or (not same and not refused))
            return

        decision = "hold" if pending else FINDINGS[row["finding"]]
        reads = [] if pending else ["state"] if decision == "hold" else ["state", "receipts"]
        review = mismatch or decision == "hold"
        need(not doc["waiting"] and doc["original"] == row and doc["result"]["decision"] == decision
             and doc["result"]["review"] is review and doc["observed"]["reads"] == reads, "PATH_DISAGREEMENT")
        safe, faulty = doc["controls"]
        blocked = decision == "rolled_back"
        need(safe["result"] == doc["result"] and safe["reads"] == ([] if pending else ["receipts", "state"])
             and (faulty["result"]["reason"] == "RETRY_FORBIDDEN") == blocked, "CONTROL_DISAGREEMENT")
        totals.update(paths=1, incomplete=int(bool(pending)), review=int(review), blocked=int(blocked),
                      reads=len(reads), receipts_first=len(safe["reads"]), requests=len(doc["deliveries"]))
        totals[decision] += 1

    visit(desk.begin(case, number, start), HOLDERS[start], mismatch=start == "other")
    return totals


def study(case):
    n = len(case.rows)
    need(n in (3, 6) and set(desk.STARTS) == set(HOLDERS), "CASE_SIZE")
    # A single missing item has three immediate endings and n-1 opportunities to ask once more.
    one = 3 + (n - 1) * (n + 2)
    endings = {"both": 1, "ticket": one, "events": one, "other": one, "none": one - n + n * one}
    totals = Counter()
    for row in case.rows:
        for start, expected in endings.items():
            observed = explore(case, row, start)
            need(observed["paths"] == expected, "MISSING_PATHS")
            totals.update(observed)
    need(totals["paths"] - totals["incomplete"] == n * (1 + 3*n + n*n), "MISSING_COMPLETIONS")
    return {"status": "DESK_PATHS_CHECKED", "synthetic": True, "case_sha256": case.pin, "cases": n,
            "paths_per_case": endings, "totals": totals, "new_refund_attempts": 0,
            "writes_authorized": False, "provider_requests": 0}


def main(argv=None):
    parser = io.Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--case", action=io.Once, required=True, nargs=2, metavar=("CASE", "SHA256"))
    args = parser.parse_args(argv)
    with ledger.verified_batch():
        try:
            case, _, recheck = host.open_case(args.case, {})
            result = study(case)
            recheck()
        except (*verify_refunds.ERRORS, subprocess.SubprocessError):
            print('{"status":"DESK_STUDY_STOPPED"}')
            return 3
    print(canonical(result).decode())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
