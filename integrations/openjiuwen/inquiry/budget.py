"""One local chain of append-only meters. An unpaired reservation blocks new calls."""
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
import http.client
import os
from pathlib import Path
import re
import ssl
import stat

from demo.prepare_openjiuwen import local
from . import wire
from .sources import PIN, canonical, digest, fields, need, read_bytes, strict

ROOT = Path(__file__).resolve().parents[3]
LOCATION = Path(".local/inquiry")
CNY = 1_000_000_000
RATES = (40, 2000, 8000)
TZ = timezone(timedelta(hours=8))
BOOK_LIMIT = 4 * 1024 * 1024


def today():
    return datetime.now(TZ).date().isoformat()


def official_balance():
    # The sender validates the key before opening the balance connection.
    conn = http.client.HTTPSConnection(wire.api.HOST, timeout=20, context=ssl.create_default_context())
    try:
        conn.request("GET", "/user/balance", headers={"Authorization": "Bearer " + os.environ["DEEPSEEK_API_KEY"],
                                                     "Connection": "close"})
        with conn.getresponse() as response:
            need(response.status == 200, "BALANCE_UNAVAILABLE")
            raw = response.read(8193)
            need(len(raw) <= 8192, "BALANCE_SIZE")
            obj = strict(raw)
        need(obj["is_available"] is True, "BALANCE_UNAVAILABLE")
        [account] = obj["balance_infos"]
        value = account["total_balance"]
        need(account["currency"] == "CNY" and re.fullmatch(r"\d{1,9}(\.\d{1,9})?", value), "CNY_REQUIRED")
        return int(Decimal(value) * CNY)
    finally:
        conn.close()


def policy(config):
    fields(config, "days_fen", "floor_fen", "total_fen", "rates_nano")
    days = config["days_fen"]
    need(type(days) is dict and 1 <= len(days) <= 7, "DAYS")
    for day, amount in days.items():
        need(date.fromisoformat(day).isoformat() == day and type(amount) is int and 1 <= amount <= 100, "DAY_LIMIT")
    need(type(config["floor_fen"]) is int and 1 <= config["floor_fen"] <= 99999999, "FLOOR")
    need(type(config["total_fen"]) is int and 1 <= config["total_fen"] <= 200, "TOTAL_LIMIT")
    need(canonical(config["rates_nano"]) == canonical(RATES) and wire.api.RATES["CNY"] == RATES, "PRICING_CHANGED")
    return config


def append(stream, item):
    data = canonical(item) + b"\n"
    need(stream.write(data) == len(data), "BUDGET_WRITE")
    stream.flush()
    os.fsync(stream.fileno())


def initialize(config, root=ROOT):
    policy(config)
    directory = local(root, LOCATION)
    directory.mkdir(parents=True, exist_ok=False)
    with (directory / "calls.jsonl").open("xb") as stream:
        append(stream, config)
    return digest(config)


def _history(raw, pin, previous=None):
    need(raw.endswith(b"\n"), "TORN_BUDGET")
    lines = raw[:-1].split(b"\n")
    header = strict(lines[0])
    need(digest(header) == pin, "BUDGET_CHANGED")
    if previous is not None:
        fields(header, "policy", "previous_sha256", *(["previous_loss"] if "previous_loss" in header else []))
        need(header["previous_sha256"] == previous, "PREVIOUS_LEDGER_CHANGED")
        header = header["policy"]
    config = policy(header)
    need(len(lines) % 2 == 1, "UNSETTLED_REQUEST")
    used = {day: 0 for day in config["days_fen"]}
    ids, wires = set(), set()
    for i in range(1, len(lines), 2):
        reservation, settlement = strict(lines[i]), strict(lines[i + 1])
        fields(reservation, "day", "number", "wire", "reserve")
        fields(settlement, "for", "meter")
        meter = settlement["meter"]
        need(type(reservation["number"]) is int and reservation["number"] == (i + 1) // 2
             and reservation["reserve"] == wire.COST_NANO and reservation["day"] in used
             and settlement["for"] == digest(reservation), "BUDGET_SEQUENCE")
        wire.check_usage(meter, reservation["wire"])
        need(meter["response_id_sha256"] not in ids, "DUPLICATE_RESPONSE")
        ids.add(meter["response_id_sha256"])
        wires.add(reservation["wire"])
        used[reservation["day"]] += meter["peak_nano_cny"]
    return config, used, ids, wires


def read_book(path):
    info = path.lstat()
    need(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
         and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT, "LEDGER_FILE")
    return read_bytes(path, BOOK_LIMIT)


def history(path, pin):
    return _history(read_book(path), pin)[:3]


def _charge_loss(raw, expected, previous, receipt):
    """Account for a single abandoned reservation. No synthetic usage or provider reply."""
    need(raw.endswith(b"\n"), "TORN_BUDGET")
    prefix, _, tail = raw[:-1].rpartition(b"\n")
    config, used, ids, wires = _history(prefix + b"\n", expected, previous)
    reservation = strict(tail)
    fields(reservation, "number", "day", "wire", "reserve")
    number, day, request = reservation["number"], reservation["day"], reservation["wire"]
    need(type(number) is int and number == len(ids) + 1 and day in used
         and isinstance(request, str) and PIN.fullmatch(request)
         and type(reservation["reserve"]) is int and reservation["reserve"] == wire.COST_NANO
         and canonical(reservation) == tail, "INVALID_RESERVATION")
    charged = {"ledger_sha256": sha256(raw).hexdigest(), "reservation_sha256": digest(reservation),
               "wire_sha256": request, "charged_nano_cny": wire.COST_NANO, "actual_nano_cny": None}
    need(canonical(receipt) == canonical(charged), "LOSS_RECEIPT_MISMATCH")
    used[day] += wire.COST_NANO
    need(used[day] <= config["days_fen"][day] * (CNY // 100)
         and sum(used.values()) <= config["total_fen"] * (CNY // 100), "LOSS_LIMIT")
    return config, used, ids, wires


def ledgers(directory, pin, *, approved_loss=None, retired=None):
    """Validate the entire chain, including expired reservations, before opening a new budget."""
    names = {p.name for p in directory.glob("calls*.jsonl")}
    order = ["calls.jsonl"] + [f"calls-{i}.jsonl" for i in range(2, len(names) + 1)]
    need(names == set(order), "LEDGER_SEQUENCE")
    previous, last_day, past_ids, fingerprints = None, "", set(), {}
    losses = set()
    following = read_book(directory / order[0])
    for index, name in enumerate(order):
        path = directory / name
        raw = following
        expected = pin if name == order[-1] else digest(strict(raw.partition(b"\n")[0]))
        if name == order[-1]:
            loss = approved_loss
        else:
            following = read_book(directory / order[index + 1])
            successor = strict(following.partition(b"\n")[0])
            need(type(successor) is dict, "LEDGER_SEQUENCE")
            loss = successor.get("previous_loss")
            need(loss is not None or "previous_loss" not in successor, "LOSS_RECEIPT_MISMATCH")
        if loss is None:
            config, used, ids, wires = _history(raw, expected, previous)
        else:
            need(not losses, "LOSS_ALREADY_RECORDED")
            config, used, ids, wires = _charge_loss(raw, expected, previous, loss)
            losses.add(loss["wire_sha256"])
        need(not losses.intersection(wires) or loss is not None, "ABANDONED_REQUEST")
        need(min(used) > last_day and not ids.intersection(past_ids), "LEDGER_SEQUENCE")
        previous, last_day = sha256(raw).hexdigest(), max(used)
        fingerprints[path] = previous
        if name != order[-1]:
            past_ids.update(ids)
    if retired is not None:
        retired.update(losses)
    return path, config, used, ids, wires, past_ids, fingerprints


@contextmanager
def exclusive(root):
    directory = local(root, LOCATION)
    lock = directory / "busy"
    lock.mkdir(exist_ok=False)
    try:
        yield directory
    finally:
        lock.rmdir()


def renew(config, pin, previous_sha256, *, root=ROOT, approved_loss=None):
    """No network or in-place edits. Ordinary renewals require a fully settled chain."""
    policy(config)
    with exclusive(root) as directory:
        path, _, used, _, _, _, books = ledgers(directory, pin, approved_loss=approved_loss)
        previous = books[path]
        need(previous == previous_sha256, "PREVIOUS_LEDGER_CHANGED")
        need(max(used) < today() <= min(config["days_fen"]), "OVERLAPPING_DAYS")
        header = {"policy": config, "previous_sha256": previous}
        if approved_loss is not None:
            header["previous_loss"] = approved_loss
        with (directory / f"calls-{len(books) + 1}.jsonl").open("xb") as stream:
            append(stream, header)
        return digest(header)


class Batch:
    def __init__(self, directory, pin, limit, send, balance):
        self.limit, self.send, self.balance = limit, send, balance
        self.retired = set()
        (self.path, self.config, self.used, self.ids, self.wires, self.past_ids,
         self.books) = ledgers(directory, pin, retired=self.retired)
        self.day = today()
        self.count = self.spent = 0
        self.rejections = []
        self.before = self.after = None
        self.stopped = False
        self.check(limit)

    def check(self, count):
        need(not self.stopped and self.count + count <= self.limit, "BATCH_LIMIT")
        projected = count * wire.COST_NANO
        cfg = self.config
        need(today() == self.day and self.day in self.used, "DAY_NOT_AUTHORIZED")
        need(self.used[self.day] + projected <= cfg["days_fen"][self.day] * (CNY // 100), "DAY_LIMIT")
        need(sum(self.used.values()) + projected <= cfg["total_fen"] * (CNY // 100), "TOTAL_LIMIT")
        if self.before is not None:
            need(self.before - self.spent - projected >= cfg["floor_fen"] * (CNY // 100), "LOW_BALANCE")

    def choose(self, view, *, indexed=False):
        body = wire.payload(view, indexed=indexed)
        raw, meter = self._exchange(body)
        action = wire.action_of(raw, view)
        self.stopped = False
        return action, meter

    def pick(self, number, **options):
        """Only the built-in synthetic catalogue can reach the provider. Never upload a caller's files."""
        from . import offer_policy, offer_run, one_question
        deck, _ = offer_run.catalogue(**options)
        cases = deck()
        need(type(number) is int and 1 <= number <= len(cases), "UNKNOWN_EXAMPLE")
        body = cases[number - 1].payload()
        need(digest(body) not in self.wires, "ALREADY_ASKED")
        raw, meter = self._exchange(body)
        task = cases[number - 1]
        note = isinstance(task, one_question.ReviewedNote)
        reviewed = note or options.get("review") or options.get("cite")
        result = task.response(raw) if reviewed else offer_policy.position(raw)
        if reviewed and result is None:
            reason = task.rejection(raw) if note else offer_run.invalid_reason(task, raw)
            self.rejections.append({"number": number, "reason": reason})
        self.stopped = False
        return result, meter

    def _append_checked(self, item):
        # A response can arrive much later. Never write a settlement at an old file offset.
        directory = self.path.parent
        need(directory.resolve() == directory and set(directory.glob("calls*.jsonl")) == set(self.books),
             "LEDGER_CHANGED")
        for path, expected in self.books.items():
            need(sha256(read_book(path)).hexdigest() == expected, "LEDGER_CHANGED")
        flags = os.O_RDWR | os.O_APPEND | getattr(os, "O_BINARY", 0)
        with os.fdopen(os.open(self.path, flags), "r+b") as stream:
            raw = stream.read(BOOK_LIMIT + 1)
            need(sha256(raw).hexdigest() == self.books[self.path], "LEDGER_CHANGED")
            updated = raw + canonical(item) + b"\n"
            # Reserve space for the small, bounded meter before allowing a post.
            need(len(updated) + (4096 if "reserve" in item else 0) <= BOOK_LIMIT, "LEDGER_FULL")
            stream.seek(0, os.SEEK_END)
            need(stream.tell() == len(raw) and os.path.samestat(os.fstat(stream.fileno()), self.path.stat()),
                 "LEDGER_CHANGED")
            append(stream, item)
        need(read_book(self.path) == updated, "LEDGER_CHANGED")
        self.books[self.path] = sha256(updated).hexdigest()

    def _exchange(self, body):
        self.check(1)
        need(digest(body) not in self.retired, "ABANDONED_REQUEST")
        need(self.before is not None, "BALANCE_UNAVAILABLE")
        self.stopped = True
        reservation = {"number": len(self.ids) + 1, "day": self.day,
                       "wire": digest(body), "reserve": wire.COST_NANO}
        events = []
        self._append_checked(reservation)
        self.count += 1
        raw = self.send(canonical(body), lambda name, meta: events.append((name, meta.get("status"))))
        need(events == [("POST_WRITTEN", None), ("HTTP_RESPONSE", 200)], "POST_UNSETTLED")
        meter = wire.usage_meter(raw, reservation["wire"])
        wire.check_usage(meter, reservation["wire"])
        identity = meter["response_id_sha256"]
        need(identity not in self.ids and identity not in self.past_ids, "DUPLICATE_RESPONSE")
        self._append_checked({"for": digest(reservation), "meter": meter})
        self.ids.add(identity)
        self.wires.add(reservation["wire"])
        self.used[self.day] += meter["peak_nano_cny"]
        self.spent += meter["peak_nano_cny"]
        return raw, meter


@contextmanager
def batch(pin, limit, *, root=ROOT, sender=None, balance=official_balance):
    need(type(limit) is int and 1 <= limit <= 8 and PIN.fullmatch(pin), "EXPLICIT_BUDGET_REQUIRED")
    with exclusive(root) as directory:
        run = Batch(directory, pin, limit, sender, balance)
        if sender is None:
            need(not os.environ.get("SSLKEYLOGFILE"), "DISABLE_TLS_LOGGING")
            run.send = wire.api._configured_sender()
        run.before = balance()
        run.check(limit)
        try:
            yield run
        finally:
            run.after = balance()
            need(run.after >= run.config["floor_fen"] * (CNY // 100), "LOW_BALANCE")
