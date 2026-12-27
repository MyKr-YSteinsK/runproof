"""Route selected originals through a verified openJiuwen worker. No model or business calls."""
from community.openjiuwen import review_evidence
from demo.refund_case_source import check_sdk
from integrations.openjiuwen import refund_ledger as native


def invoke(python, folder, case):
    check_sdk(python)
    with native.session(python, folder) as bridge:
        return native.run_registered(bridge, case, "evidence_review")


if __name__ == "__main__":
    raise SystemExit(review_evidence.main(invoke, native.ENGINE))
