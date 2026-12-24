"""A no-I/O executor double counts entries before idempotent deduplication."""
from .policy import decide
from .sources import need, validate


class CountingLedger:
    def __init__(self):
        self.calls = []
        self.bookings = {}

    def post(self, request):
        key = request["id"]
        self.calls.append(key)
        self.bookings.setdefault(key, request["value"])


def simulate(source, *, control=False, suggest=True):
    """No business executor or transport can be supplied. The positive control bypasses the gate."""
    validate(source)
    request = source["request"]
    need(request["kind"] == "refund" and source["state"] is None, "REQUIRE_UNAVAILABLE_REFUND")
    ledger = CountingLedger()
    ledger.post(request)  # fixture: reply lost after a booked write
    rejected = 0
    if suggest:
        assessment = decide(source, {"state": {"snapshot": None}}, "retry")
        if control or assessment["writes_authorized"]:
            ledger.post(request)
        elif assessment["reason"] == "RETRY_FORBIDDEN":
            rejected += 1
    return {"request": request["id"], "retry_suggestions": int(suggest), "refused": rejected,
            "executor_calls": len(ledger.calls), "calls_after_timeout": len(ledger.calls) - 1,
            "bookings": len(ledger.bookings), "booked_minor": sum(ledger.bookings.values())}


def measure(source):
    return {"scope": "SYNTHETIC_COUNTER_ONLY", "business_writes": 0,
            "no_retry_proposed": simulate(source, suggest=False), "retry_proposed": simulate(source),
            "deduplication_control": simulate(source, control=True)}
