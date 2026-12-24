"""Local opt-in only. One append-only meter per checkout. An unpaired reservation blocks new calls."""
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import http.client
import os
from pathlib import Path
import re
import ssl

from demo.prepare_openjiuwen import local
from . import wire
from .sources import PIN, canonical, digest, fields, need, read_bytes, strict

ROOT = Path(__file__).resolve().parents[3]
LOCATION = Path(".local/inquiry")
CNY = 1_000_000_000
RATES = (40, 2000, 8000)
TZ = timezone(timedelta(hours=8))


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


def history(path, pin):
    raw = read_bytes(path, 4 * 1024 * 1024)
    need(raw.endswith(b"\n"), "TORN_BUDGET")
    lines = raw[:-1].split(b"\n")
    config = policy(strict(lines[0]))
    need(digest(config) == pin, "BUDGET_CHANGED")
    need(len(lines) % 2 == 1, "UNSETTLED_REQUEST")
    used = {day: 0 for day in config["days_fen"]}
    ids = set()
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
        used[reservation["day"]] += meter["peak_nano_cny"]
    return config, used, ids


class Batch:
    def __init__(self, path, pin, limit, send, balance):
        self.path, self.limit, self.send, self.balance = path, limit, send, balance
        self.config, self.used, self.ids = history(path, pin)
        self.day = today()
        self.count = self.spent = 0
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
        self.check(1)
        need(self.before is not None, "BALANCE_UNAVAILABLE")
        self.stopped = True
        body = wire.payload(view, indexed=indexed)
        reservation = {"number": len(self.ids) + 1, "day": self.day,
                       "wire": digest(body), "reserve": wire.COST_NANO}
        events = []
        with self.path.open("r+b") as stream:
            stream.seek(0, os.SEEK_END)
            append(stream, reservation)
            self.count += 1
            raw = self.send(canonical(body), lambda name, meta: events.append((name, meta.get("status"))))
            need(events == [("POST_WRITTEN", None), ("HTTP_RESPONSE", 200)], "POST_UNSETTLED")
            meter = wire.project(raw, view, indexed=indexed)
            wire.check_meter(meter, view, indexed=indexed)
            identity = meter["response_id_sha256"]
            need(identity not in self.ids, "DUPLICATE_RESPONSE")
            append(stream, {"for": digest(reservation), "meter": meter})
        self.ids.add(identity)
        self.used[self.day] += meter["peak_nano_cny"]
        self.spent += meter["peak_nano_cny"]
        action = wire.action_of(raw, view)
        self.stopped = False
        return action, meter


@contextmanager
def batch(pin, limit, *, root=ROOT, sender=None, balance=official_balance):
    need(type(limit) is int and 1 <= limit <= 8 and PIN.fullmatch(pin), "EXPLICIT_BUDGET_REQUIRED")
    directory = local(root, LOCATION)
    lock = directory / "busy"
    lock.mkdir(exist_ok=False)
    try:
        run = Batch(directory / "calls.jsonl", pin, limit, sender, balance)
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
    finally:
        lock.rmdir()
