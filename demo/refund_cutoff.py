"""Run the openJiuwen policy on finance journal prefixes, with plain Python as independent replay."""
from community.openjiuwen import review_cutoff
from integrations.openjiuwen import refund_ledger as native


if __name__ == "__main__":
    raise SystemExit(review_cutoff.main(native))
