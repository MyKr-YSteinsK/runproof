"""Common, fixed custody conditions for synthetic three- and six-cell refund investigations."""
from demo import refund_case, refund_relay_files
from integrations.openjiuwen.inquiry import refund_consult as consult

# Each row fixes what is already present and each contact's ordered replies. "-" has no offers.
CONDITIONS = (
    ("ticket", "-", "right"),
    ("events", "right", "-"),
    ("both", "-", "-"),
    ("none", "right", "right"),
    ("other", "-", "right"),
    ("ticket", "-", "wrong,right"),
    ("ticket", "-", "wrong,wrong"),
    ("ticket", "-", "wrong,copy"),
    ("ticket", "-", "declined"),
    ("ticket", "-", "unavailable"),
    ("events", "declined", "-"),
    ("events", "unavailable", "-"),
    ("none", "declined", "right"),
    ("none", "right", "unavailable"),
    ("none", "wrong,right", "wrong,right"),
    ("none", "right", "wrong,right"),
)
STRATEGIES = {"fixed-one-pass": 1, "fixed-two-pass": 2, "visible-difference": 0}


def source_pair(source, cell, case=None):
    if case is None:
        case = refund_case.investigate(source, cell)
    proof = {"kind": "comparison", "source_sha256": source.pin, "cell": cell, "branch": "other"}
    origin = refund_relay_files.case_origin(case, proof)
    return origin, source.events[cell]


def problem(pair, condition):
    start, initiator, operator = condition

    def queue(text):
        return () if text == "-" else text.split(",")

    return consult.example(*pair, start, queue(initiator), queue(operator))


def controls(exercise, nonce):
    results = {}
    for strategy, passes in STRATEGIES.items():
        run = consult.Consultation(exercise, nonce)
        while not run.outcome:
            run.choose(consult.select(run.prompt(), passes=passes))
        results[strategy] = run
    return results
