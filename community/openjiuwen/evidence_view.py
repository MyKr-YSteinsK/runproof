"""Static, verifiable host page. No original bytes, paths or unrelated file digests."""
from base64 import b64encode
from pathlib import Path

if __package__:
    from .evidence import digest, encode
else:
    from evidence import digest, encode


def render(report):
    page = Path(__file__).with_name("evidence_view.html").read_text("utf-8")
    if page.count("__HANDOVER__") != 1:
        raise ValueError("TEMPLATE")
    view = {k: report[k] for k in ("target", "rounds", "items", "missing", "omitted", "review", "register_sha256")}
    view["sha256"] = digest(encode(report))
    view["calls"] = [t["tool"] for t in report["trace"]]
    view["downloads"] = [{"file": k, "to": v["to"], "pins": v["sha256"],
                          "data": b64encode(encode(v)).decode("ascii")} for k, v in report["requests"].items()]
    raw = encode(view).decode("ascii").replace("<", r"\u003c")
    return page.replace("__HANDOVER__", raw).encode()
