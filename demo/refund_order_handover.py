"""Portable, read-only shift evidence for one order worklist."""
from hashlib import sha256
import re

from demo import refund_orders as orders, refund_relay_files as files, refund_worklist as worklist
from integrations.openjiuwen.inquiry import refund_desk as desk
from integrations.openjiuwen.inquiry.sources import PIN, canonical, digest, fields, need, strict

SCHEMA = "runproof-order-queue/v1"
LIMIT = worklist.LIMIT + 1024 * 1024
ANCHOR = re.compile(r"([1-9][0-9]{0,2}):([0-9a-f]{64})")
LABELS = {
    "trace_mismatch": "追查错件来源", "supply_ticket": "补交原工单", "supply_events": "补交事件文件",
    "review_ticket": "已停止，人工核对原工单", "review_events": "已停止，人工核对事件文件",
    "check_state": "交易状态不明，人工核账", "review_record": "人工复核记录",
    "waiting": "待补件", "hold": "转人工", "confirmed": "已入账", "rolled_back": "已回滚",
    "entered": "新增待办", "updated": "待办有变化", "left": "离开待办", "unchanged": "待办未变",
    "other": "其他记录更新",
}


def summary(book, records):
    latest = {doc["route"]["turn"]: doc for doc in records}
    items = []
    for turn, doc in latest.items():
        order = book["orders"][turn - 1]["order"]
        result = doc["result"]
        actions = []
        if doc["excluded"]:
            actions.append("trace_mismatch")
        if doc["waiting"] or not result or result["review"] or result["decision"] == "hold":
            if doc["missing"]:
                prefix = "supply_" if doc["waiting"] else "review_"
                actions.extend(prefix + kind for kind in doc["missing"])
            elif result and result["decision"] == "hold":
                actions.append("check_state")
            elif not actions:
                actions.append("review_record")
        if actions:
            items.append(dict(turn=turn, order=order["number"], requested_fen=order["minor"],
                              decision=result["decision"] if result else "waiting",
                              actions=actions, record_sha256=digest(doc)))
    items.sort(key=lambda r: (-r["requested_fen"], r["turn"]))
    return dict(started=len(latest), count=len(items), requested_fen=sum(r["requested_fen"] for r in items),
                items=items)


def packet(book, records):
    return dict(schema=SCHEMA, case=book, records=records, queue=summary(book, records))


def changes(before, after):
    # Membership alone misses new evidence for an order still in the queue.
    old, new = [{r["turn"]: r for r in q["queue"]["items"]} for q in (before, after)]
    latest = {r["route"]["turn"]: r for r in after["records"]}
    previous = {r["route"]["turn"]: r for r in before["records"]}
    delta = []
    for turn, doc in latest.items():
        if turn in old and turn not in new:
            kind = "left"
        elif turn not in old and turn in new:
            kind = "entered"
        elif turn in old:
            kind = "unchanged" if old[turn] == new[turn] else "updated"
        elif doc == previous.get(turn):
            continue
        else:
            kind = "other"
        prior = previous.get(turn)
        delta.append(dict(turn=turn, order=after["case"]["orders"][turn-1]["order"]["number"],
                          change=kind, before=old.get(turn), after=new.get(turn),
                          previous_sha256=digest(prior) if prior else None, record_sha256=digest(doc)))
    return sorted(delta, key=lambda row: row["turn"])


def compare(current, anchor):
    match = ANCHOR.fullmatch(anchor)
    need(match and int(match[1]) <= len(current["records"]), "QUEUE_HISTORY")
    previous = packet(current["case"], current["records"][:int(match[1])])
    need(digest(previous) == match[2], "QUEUE_HISTORY")
    return changes(previous, current)


def export(board, anchor):
    board.check()
    # Records have been produced by the desk or replayed at restore. Bind the
    # export to that exact persisted history, including non-pending positions.
    work = board.worklist
    records = work.records
    need(canonical(records) == canonical(strict(work.raw)["snapshot"]["records"]), "WORKLIST_CHANGED")
    book = strict(files.pinned(board.pair, "case.json"))
    current = packet(book, records)
    latest = {r["route"]["turn"]: digest(r) for r in records}
    need(set(board.cases) == set(latest), "QUEUE_CASES")
    for turn, (path, item) in board.cases.items():
        need(sha256(files.read(path, desk.LIMIT)).hexdigest() == item["pin"] == latest[turn], "RECORD_CHANGED")
    raw = canonical(current)
    need(len(raw) <= LIMIT, "QUEUE_SIZE")
    result = dict(sha256=sha256(raw).hexdigest(), revision=work.revision, count=len(records),
                  record_sha256=board.pin, queue=current["queue"])
    if anchor:
        try:
            result.update(previous=anchor, changes=compare(current, anchor))
        except ValueError as exc:
            if str(exc) != "QUEUE_HISTORY":
                raise
            result = dict(error="QUEUE_HISTORY")
    else:
        result.update(content=raw.decode(), bytes=len(raw))
    board.check()
    return result


def load(path, pin):
    need(PIN.fullmatch(pin), "CHECK_DIGEST")
    raw = files.read(path, LIMIT)
    need(sha256(raw).hexdigest() == pin, "WRONG_TRANSFER")
    saved = strict(raw)
    fields(saved, "schema", "case", "records", "queue")
    records = saved["records"]
    need(saved["schema"] == SCHEMA and canonical(saved) == raw and type(records) is list
         and 1 <= len(records) <= orders.COUNT * 4, "QUEUE_FORMAT")
    return saved


def verify(args):
    current = load(args.file, args.pin)
    case = orders.Orders(current["case"])
    latest = {}
    for doc in current["records"]:
        need(len(canonical(doc)) <= desk.LIMIT, "DESK_SIZE")
        worklist.validate_step(latest, desk.verify(case, doc))
    queue = summary(current["case"], current["records"])
    need(canonical(queue) == canonical(current["queue"]), "QUEUE_SUMMARY")
    count = len(current["records"])
    result = dict(status="QUEUE_CHECKED", queue=queue, positions=count, anchor=f"{count}:{args.pin}",
                  new_refund_attempts=0, provider_requests=0, sdk_calls_this_command=0, writes_authorized=False)
    if args.previous:
        old = load(*args.previous)
        # The entire earlier packet must equal a projection of the replayed
        # prefix. A shared catalogue or a matching list of IDs is insufficient.
        anchor = f"{len(old['records'])}:{args.previous[1]}"
        result.update(previous=anchor, changes=compare(current, anchor))
        need(sha256(files.read(args.previous[0], LIMIT)).hexdigest() == args.previous[1], "TRANSFER_CHANGED")
    need(sha256(files.read(args.file, LIMIT)).hexdigest() == args.pin, "TRANSFER_CHANGED")
    return result


def run(args):
    result = verify(args)
    queue = result["queue"]
    if args.json:
        print(canonical(result).decode())
    else:
        def say(zh, en):
            return en if args.en else zh

        def label(key):
            return say(LABELS[key], key.replace("_", " "))

        def actions(item):
            return ", ".join(map(label, item["actions"])) if item else say("无待办", "No follow-up")

        print(say("已复核保存记录", "Verified saved positions"), result["positions"],
              say("待跟进", "Follow-up"), queue["count"],
              say("申请额", "Requested"), f"CNY {queue['requested_fen']/100:.2f}")
        print(result["anchor"])
        for row in queue["items"]:
            print(row["order"], f"CNY {row['requested_fen']/100:.2f}", label(row["decision"]),
                  actions(row), row["record_sha256"])
        for row in result.get("changes", []):
            print(row["order"], label(row["change"]), actions(row["before"]), "->", actions(row["after"]))
        print(say("仅复核所给历史。离开待办不证明到账，不授权重发。",
                  "Supplied history only. Leaving the queue proves no customer receipt or retry approval."))
    return 2 if queue["count"] else 0
