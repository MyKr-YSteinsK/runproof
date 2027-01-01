"""Reproducible local merchant order book, separate from the native timeout comparison."""
from datetime import datetime, timedelta
from hashlib import sha256

from community.openjiuwen import review_refunds as io
from demo import refund_relay_files as files
from integrations.openjiuwen.inquiry import refund_collection, refund_desk, refund_question, refund_relay
from integrations.openjiuwen.inquiry.sources import VERSION, canonical, digest, fields, need, strict

SCHEMA = "runproof-order-book/v1"
TRANSFER = "runproof-order-handoff/v1"
COUNT, BATCH = 240, 12
CHANNELS = ("wechat", "alipay", "unionpay", "card", "wallet", "corporate")
# Business, typical price range in fen, permitted reasons.
LINES = (
    ("retail", 1590, 68000, ("return", "damage", "short", "price")),
    ("travel", 7800, 286000, ("cancel", "reschedule", "duplicate")),
    ("software", 990, 459900, ("renewal", "duplicate", "downgrade")),
    ("hotel", 12800, 389900, ("cancel", "deposit", "reschedule")),
    ("food", 580, 16800, ("cancel", "short", "damage")),
    ("logistics", 100, 38000, ("freight", "duplicate", "damage")),
    ("devices", 7900, 989900, ("return", "damage", "price")),
    ("events", 3900, 168000, ("cancel", "reschedule", "duplicate")),
)
FINDINGS = ("REFUND_VERIFIED", "ROLLED_BACK_NO_EFFECT", "UNRESOLVED")


def entry(turn):
    # Independent stable variation. The first three requests make two exact
    # matches and a one-fen near match easy to find without using outcomes as IDs.
    seed = bytes.fromhex(digest([SCHEMA, turn]))
    line, low, high, reasons = LINES[seed[0] % len(LINES)]
    reason = reasons[seed[1] % len(reasons)]
    value = low + int.from_bytes(seed[2:5], "big") % (high - low)
    if turn <= 3:
        line, reason, value = "retail", "return", (12880, 12880, 12881)[turn - 1]
    elif turn % 13 == 0:
        value = (low + high) // 2
    if turn == COUNT:
        line, reason, value = "logistics", "freight", 1
    partial = reason in ("damage", "short", "price", "downgrade", "freight") or seed[5] < 60
    before = 100 * seed[6] if partial and seed[7] < 90 else 0
    paid = value + before + (100 * (1 + seed[8]) if partial else 0)
    at = datetime(2026, 12, 31, 22, 30) - timedelta(minutes=turn * 173 + seed[9] % 170)
    timestamp = at.strftime("%Y-%m-%d %H:%M")
    serial = at.strftime("%y%m%d") + f"{turn:04d}"
    identity = digest(["refund", serial]).upper()
    channel = CHANNELS[(turn - 1) % 6 if turn <= 6 else seed[10] % len(CHANNELS)]
    urgent = value >= 500000 or (reason == "duplicate" and value >= 150000)
    priority = "urgent" if urgent else "high" if value >= 50000 or reason == "deposit" else "normal"
    order = dict(number="SO" + serial, at=timestamp, channel=channel, line=line, reason=reason,
                 paid=paid, minor=value, priority=priority)
    outcome = (turn - 1) % 3 if turn <= 3 else seed[11] % 3
    posted = outcome != 1
    return dict(order=order, request="R-" + identity[:20], turn=turn, before=before,
                after=before + (value if posted else 0), available=outcome != 2,
                receipt="T-" + identity[20:40] if posted else None)


def catalogue():
    return dict(schema=SCHEMA, synthetic=True, currency="CNY", timezone="Asia/Shanghai",
                orders=[entry(n) for n in range(1, COUNT + 1)])


def create(folder):
    folder.mkdir()
    book = catalogue()
    io.write_new(folder / "case.json", canonical(book))
    return folder, digest(book)


def projection(item, manifest, position):
    order, receipt = item["order"], item["receipt"]
    key = dict(id=item["request"], target=order["number"])
    request = dict(**key, kind="refund", value=order["minor"])
    state = receipts = None
    if item["available"]:
        state = dict(**key, transaction="committed" if receipt else "rolled_back",
                     before=item["before"], current=item["after"])
        receipts = [dict(**key, ref=receipt, value=order["minor"])] if receipt else []
    source = dict(schema=VERSION, request=request, state=state, receipts=receipts,
                  original=None, original_sha256=None)
    origin = dict(kind="refund", manifest_sha256=manifest, turn=position,
                  events_sha256=digest(item), source_sha256=digest(source))
    return dict(source=source, origin=origin, currency="CNY", closed_receipt=receipt)


class Orders:
    """Global order numbers map to small independent custody registers."""

    def __init__(self, book):
        need(canonical(book) == canonical(catalogue()), "ORDER_EVIDENCE")
        self.pin = digest(book)
        self.entries, self.groups = book["orders"], {}
        self.rows = []
        for item in self.entries:
            turn = item["turn"]
            receipt = item["receipt"]
            finding = FINDINGS[2 if not item["available"] else 0 if receipt else 1]
            self.rows.append(dict(turn=turn, request=item["request"], cell=item["order"]["number"],
                                  order=item["order"], finding=finding, events_sha256=digest(item),
                                  receipts={"refund": int(bool(receipt))}, refund_retries=0))

    def row(self, number):
        need(type(number) is int and 1 <= number <= COUNT, "REQUEST_NUMBER")
        return self.rows[number - 1]

    def group(self, offset):
        entries = self.entries[offset:offset + BATCH]
        manifest = digest([self.pin, offset])
        sources = [projection(item, manifest, i) for i, item in enumerate(entries, 1)]
        directory = refund_question.Directory(dict(schema=refund_question.SCHEMA, manifest_sha256=manifest, rows=sources))
        rows = [dict(self.row(offset + n), turn=n) for n in range(1, BATCH + 1)]
        events = {row["cell"]: canonical(item) for row, item in zip(rows, entries, strict=True)}
        pairs = {}

        def pair(cell):
            if cell not in pairs:
                n = directory.by_key["events:" + sha256(events[cell]).hexdigest()]
                key = ["events:" + rows[n - 1]["events_sha256"]]
                note = rows[n - 1]["request"]
                ticket = canonical(directory.packets[n])
                other = events[rows[n % BATCH]["cell"]]
                first = refund_collection.collect(directory, note, key, [sha256(ticket).hexdigest()])
                pins = [sha256(data).hexdigest() for data in (ticket, other)]
                second = refund_collection.collect(directory, note, key, pins, previous=first)
                proof = dict(kind="order", source_sha256=self.pin, cell=cell, branch="other")
                pairs[cell] = refund_relay.Origin(directory, note, key, proof, [first, second], [ticket, other])
            return pairs[cell], events[cell]

        return refund_desk.Originals(manifest, rows, events, pair)

    def exercise(self, route, *, supplied=None):
        fields(route, "nonce", "turn", "start", "answers", "engines")
        need(type(route["answers"]) is list and len(route["answers"]) <= 4, "DELIVERIES")
        self.row(route["turn"])
        offset = (route["turn"] - 1) // BATCH * BATCH
        answers = []
        for answer in route["answers"]:
            fields(answer, "to", "item")
            item = answer["item"]
            if type(item) is int:
                need(offset < item <= offset + BATCH, "ORDER_BATCH")
                item -= offset
            answers.append(dict(to=answer["to"], item=item))
        if offset not in self.groups:
            self.groups[offset] = self.group(offset)
        local = dict(route, turn=route["turn"] - offset, answers=answers)
        return self.groups[offset].exercise(local, supplied=supplied)


def open_book(pair, raw):
    book = Orders(strict(raw))
    need(pair[1] == book.pin, "ORDER_DIGEST")

    def guard():
        need(files.pinned(pair, "case.json") == raw, "ORDER_CHANGED")

    guard()
    return book, 1, guard


def restore(packet, ready):
    folder = ready / "case"
    folder.mkdir(parents=True)
    io.write_new(folder / "case.json", canonical(packet["case"]))
    case, _, guard = open_book((folder, digest(packet["case"])), canonical(packet["case"]))
    return case, guard
