"""No SDK, account or network is needed in CI."""
from contextlib import contextmanager
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from integrations.openjiuwen.inquiry import budget, bridge, policy, session, wire
from integrations.openjiuwen.inquiry.samples import CASES, sample
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict
from demo.prepare_openjiuwen import child_env


def completion(view, action, serial="1"):
    name, args = wire.call_for(action, view["request"]["id"])
    function = {"name": name, "arguments": canonical(args).decode()}
    msg = {"role": "assistant", "tool_calls": [{"type": "function", "function": function}]}
    return {"id": serial, "object": "chat.completion", "model": wire.MODEL, "choices": [
        {"index": 0, "message": msg, "finish_reason": "tool_calls"}],
        "usage": {"prompt_tokens": 420, "completion_tokens": 20, "total_tokens": 440,
                  "prompt_cache_hit_tokens": 100, "prompt_cache_miss_tokens": 320}}


class InquiryAgent(unittest.TestCase):
    def test_no_label_or_hidden_observation(self):
        views = [policy.Inquiry(sample(k, 27)).view() for k in ("missing", "restored", "unknown", "success")]
        self.assertEqual(len({digest(wire.payload(v)) for v in views}), 1)
        self.assertEqual(set(views[0]), {"observations", "request"})
        # Do not clear the native Windows environment. Restoring it drops empty Git values.
        with patch("os.environ", {"DEEPSEEK_API_KEY": "secret", "OPENAI_API_KEY": "secret"}):
            self.assertEqual(child_env(), {})

    def test_all_cases_fit_and_change_tools(self):
        for case in CASES:
            trial = policy.Inquiry(sample(case, 27))
            for action in ("state", "receipts", "original", "hold"):
                view = trial.view()
                names = {v["function"]["name"] for v in wire.payload(view)["tools"]}
                self.assertEqual(names, {"state", "receipts", "original", "propose"} - set(trial.seen))
                self.assertEqual(wire.action_of(canonical(completion(view, action)), view), action)
                trial.take(action)

    def test_no_duplicate_read_or_write_tool(self):
        trial = policy.Inquiry(sample("success", 1))
        trial.take("state")
        for action in ("state", "refund", "save"):
            with self.assertRaises(ValueError):
                trial.take(action)
        trial.take("confirmed")
        self.assertEqual(trial.report(policy.FIXTURE)["assessment"]["reason"], "INCOMPLETE_INQUIRY")
        with self.assertRaises(ValueError):
            trial.take("receipts")

    def test_cross_case_and_parallel_invocation_denied(self):
        view = policy.Inquiry(sample("success", 2)).view()
        for error in ("foreign", "extra", "parallel", "hallucinated", "unexpected", "server", "truncated"):
            obj = completion(view, "state")
            choice = obj["choices"][0]
            message = choice["message"]
            calls = message["tool_calls"]
            function = calls[0]["function"]
            if error == "foreign":
                function["arguments"] = '{"id":"R-STALE"}'
            elif error == "extra":
                function["arguments"] = canonical({"id": view["request"]["id"], "extra": 1}).decode()
            elif error == "parallel":
                calls.append(deepcopy(calls[0]))
            elif error == "hallucinated":
                function["name"] = "retry"
            elif error == "unexpected":
                calls[0] = []
            elif error == "server":
                message["server_tool_calls"] = ["fetch"]
            else:
                choice["finish_reason"] = "length"
            with self.subTest(error=error), self.assertRaises(ValueError):
                wire.action_of(canonical(obj), view)

    def test_no_fallback_without_sdk(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "SDK_PYTHON_REQUIRED"):
                with bridge.worker(Path(temp) / "python.exe", Path(temp) / "sdk"):
                    self.fail("SDK not installed")

    def test_sdk_feedback_integrity(self):
        doc = sample("outage", 12)
        view = policy.Inquiry(doc).view()
        for second in ({"op": "execute", "action": "state", "id": "R-OTHER"},
                       {"op": "execute", "action": "receipts", "id": view["request"]["id"]}):
            proc = object.__new__(bridge.Bridge)
            proc.send = lambda frame: None
            proc.get = iter([{"op": "choose", "view": view}, second]).__next__
            with self.assertRaisesRegex(ValueError, "TOOL_MISMATCH"):
                proc.run(doc)

    def test_usage_bound_to_view_and_tokens(self):
        view = policy.Inquiry(sample("success", 3)).view()
        meter = wire.project(canonical(completion(view, "state")), view)
        self.assertEqual(meter["peak_nano_cny"], 804000)
        self.assertNotIn("message", str(meter))
        for field in ("wire_sha256", "usage", "peak_nano_cny", "response_id_sha256"):
            with self.assertRaises(ValueError):
                wire.check_meter(meter | {field: 0}, view)

    def test_unsupported_routes_cannot_reach_key(self):
        with patch.object(wire.api, "_configured_sender", side_effect=AssertionError):
            for cases, opts in (([("other", 1)], {}), ([("wrong", 1)], {"live": True}),
                                ([("missing", 1)], {"limit": 4}), ([], {"live": True})):
                with self.assertRaises(ValueError):
                    session.run_samples(None, cases, None, **opts)


class Budget(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.config = {"days_fen": {budget.today(): 20}, "total_fen": 40, "floor_fen": 100,
                       "rates_nano": list(budget.RATES)}
        self.pin = budget.initialize(self.config, self.root)
        self.book = self.root / budget.LOCATION / "calls.jsonl"
        self.view = policy.Inquiry(sample("success", 13)).view()
        self.posts = 0

    def sender(self, data, record):
        self.assertEqual(strict(data), wire.payload(self.view))
        self.posts += 1
        record("POST_WRITTEN", {})
        record("HTTP_RESPONSE", {"status": 200})
        return canonical(completion(self.view, "state", str(self.posts)))

    @contextmanager
    def run_batch(self, **opts):
        params = dict(pin=self.pin, limit=4, root=self.root, sender=self.sender,
                      balance=lambda: 2 * budget.CNY)
        with budget.batch(**(params | opts)) as item:
            yield item

    def test_reservation_settlement_and_lock(self):
        with self.run_batch() as item:
            with self.assertRaises(FileExistsError):
                with self.run_batch():
                    self.fail("parallel paid work")
            self.assertEqual(item.choose(self.view)[0], "state")
        self.assertEqual(len(self.book.read_bytes().splitlines()), 3)
        with self.run_batch() as item:
            self.assertEqual(item.used[budget.today()], 804000)
            item.choose(self.view)
        self.assertEqual(self.posts, 2)

    def test_lost_response_and_missing_usage_freeze_all_future_sends(self):
        def timeout(data, record):
            self.assertEqual(len(self.book.read_bytes().splitlines()), 2)
            raise TimeoutError
        with self.assertRaises(TimeoutError), self.run_batch(sender=timeout) as item:
            item.choose(self.view)
        with self.assertRaisesRegex(ValueError, "UNSETTLED_REQUEST"), self.run_batch():
            self.fail("no automatic retry")
        self.assertEqual(self.posts, 0)

    def test_invalid_usage_freezes_before_decision(self):
        def missing_usage(data, record):
            obj = strict(self.sender(data, record))
            del obj["usage"]
            return canonical(obj)
        with self.assertRaisesRegex(ValueError, "USAGE_UNKNOWN"), self.run_batch(sender=missing_usage) as item:
            item.choose(self.view)
        with self.assertRaisesRegex(ValueError, "UNSETTLED_REQUEST"), self.run_batch():
            self.fail("must first reconcile the original charge")
        self.assertEqual(self.posts, 1)

    def test_record_tampering(self):
        with self.run_batch() as item:
            item.choose(self.view)
        self.book.write_bytes(self.book.read_bytes().replace(b"804000", b"0"))
        with self.assertRaisesRegex(ValueError, "USAGE_BINDING"), self.run_batch():
            self.fail("invalid history")

    def test_account_missing_or_low(self):
        for overrides in ({"balance": lambda: budget.CNY}, {"pin": "0" * 64}, {"limit": 9}):
            with self.assertRaises(ValueError), self.run_batch(**overrides):
                self.fail("blocked before use")
        with patch.object(budget, "today", return_value="2039-12-31"):
            with self.assertRaisesRegex(ValueError, "DAY_NOT_AUTHORIZED"), self.run_batch():
                self.fail("expired")
        self.assertEqual(self.posts, 0)

    def test_daily_total_and_batch_caps(self):
        with self.run_batch(limit=1) as item:
            item.choose(self.view)
            with self.assertRaisesRegex(ValueError, "BATCH_LIMIT"):
                item.choose(self.view)
        for reason in ("TOTAL_LIMIT", "DAY_LIMIT"):
            with self.run_batch() as item:
                item.used[item.day] = 200000000
                if reason == "TOTAL_LIMIT":
                    item.config["days_fen"][item.day] = 100
                    item.config["total_fen"] = 20
                with self.assertRaisesRegex(ValueError, reason):
                    item.choose(self.view)
        self.assertEqual(self.posts, 1)

    def test_renewal_requires_an_expired_settled_book_and_exact_bytes(self):
        before = self.book.read_bytes()
        pin = sha256(before).hexdigest()
        with self.assertRaisesRegex(ValueError, "OVERLAPPING_DAYS"):
            budget.renew(self.config, self.pin, pin, root=self.root)
        after = {**self.config, "days_fen": {"2090-01-01": 20}}
        with patch.object(budget, "today", return_value="2090-01-01"):
            with self.assertRaisesRegex(ValueError, "PREVIOUS_LEDGER_CHANGED"):
                budget.renew(after, self.pin, "0" * 64, root=self.root)
            with budget.exclusive(self.root), self.assertRaises(FileExistsError):
                budget.renew(after, self.pin, pin, root=self.root)
            self.book.write_bytes(before + b"{}\n")
            with self.assertRaisesRegex(ValueError, "UNSETTLED_REQUEST"):
                budget.renew(after, self.pin, sha256(self.book.read_bytes()).hexdigest(), root=self.root)
        self.assertFalse(self.book.with_name("calls-2.jsonl").exists())
        self.assertEqual(self.posts, 0)

    def test_approved_loss_is_not_usage_or_permission_to_replay(self):
        with self.assertRaises(TimeoutError), self.run_batch(sender=unittest.mock.Mock(side_effect=TimeoutError)) as item:
            item.choose(self.view)
        old = self.book.read_bytes()
        reservation = strict(old.splitlines()[-1])
        previous = sha256(old).hexdigest()
        receipt = dict(ledger_sha256=previous, reservation_sha256=digest(reservation),
                       wire_sha256=reservation["wire"], charged_nano_cny=wire.COST_NANO, actual_nano_cny=None)
        with self.assertRaisesRegex(ValueError, "OVERLAPPING_DAYS"):
            budget.renew(self.config, self.pin, previous, root=self.root, approved_loss=receipt)
        after = {**self.config, "days_fen": {"2090-01-01": 20}}
        with patch.object(budget, "today", return_value="2090-01-01"):
            for field in receipt:
                with self.assertRaisesRegex(ValueError, "LOSS_RECEIPT_MISMATCH"):
                    budget.renew(after, self.pin, previous, root=self.root, approved_loss=receipt | {field: 0})
            pin = budget.renew(after, self.pin, previous, root=self.root, approved_loss=receipt)
            with self.assertRaisesRegex(ValueError, "ABANDONED_REQUEST"), self.run_batch(pin=pin) as run:
                self.assertFalse(run.past_ids)
                run.choose(self.view)
            self.assertEqual(self.posts, 0)
            self.view = policy.Inquiry(sample("success", 14)).view()
            with self.run_batch(pin=pin) as run:
                run.choose(self.view)
            self.assertEqual(self.posts, 1)
            self.assertEqual(self.book.read_bytes(), old)
            self.book.write_bytes(old[:-2] + b" \n")
            with self.assertRaises(ValueError), self.run_batch(pin=pin):
                self.fail("changed loss")

    def test_new_budget_preserves_the_prior_ledger_and_rejects_a_replaced_predecessor(self):
        with self.run_batch() as run:
            run.choose(self.view)
        before = self.book.read_bytes()
        with patch.object(budget, "today", return_value="2090-01-01"):
            after = {**self.config, "days_fen": {"2090-01-01": 20}}
            pin = budget.renew(after, self.pin, sha256(before).hexdigest(), root=self.root)
            with self.assertRaisesRegex(ValueError, "BUDGET_CHANGED"), self.run_batch():
                self.fail("old pin")
            with self.run_batch(pin=pin) as run:
                self.assertEqual(len(run.past_ids), 1)
                run.choose(self.view)
            self.assertEqual(self.book.read_bytes(), before)
            self.book.write_bytes(before.splitlines()[0] + b"\n")
            with self.assertRaisesRegex(ValueError, "PREVIOUS_LEDGER_CHANGED"), self.run_batch(pin=pin):
                self.fail("missing history")
            self.book.unlink()
            with self.assertRaisesRegex(ValueError, "LEDGER_SEQUENCE"), self.run_batch(pin=pin):
                self.fail("missing book")
        self.assertEqual(self.posts, 2)

    def test_changed_ledger_and_an_already_asked_selection_block_before_sending(self):
        with self.run_batch() as run:
            before = self.book.read_bytes()
            self.book.write_bytes(before + b"\n")
            with self.assertRaisesRegex(ValueError, "LEDGER_CHANGED"):
                run.choose(self.view)
        self.book.write_bytes(before)

        def choose(data, record):
            from integrations.openjiuwen.inquiry.offer_cases import cases
            self.assertEqual(data, canonical(cases()[0].payload()))
            self.posts += 1
            record("POST_WRITTEN", {})
            record("HTTP_RESPONSE", {"status": 200})
            obj = completion(self.view, "state", "choice")
            obj["choices"][0]["message"]["tool_calls"][0]["function"] = {"name": "pick", "arguments": '{"position":2}'}
            return canonical(obj)

        with self.run_batch(sender=choose) as run:
            for invalid in (0, -1, 41, "1", True):
                with self.assertRaisesRegex(ValueError, "UNKNOWN_EXAMPLE"):
                    run.pick(invalid)
            self.assertEqual(run.pick(1)[0], 2)
            with self.assertRaisesRegex(ValueError, "ALREADY_ASKED"):
                run.pick(1)
        with self.run_batch(sender=choose) as run:
            with self.assertRaisesRegex(ValueError, "ALREADY_ASKED"):
                run.pick(1)
        self.assertEqual(self.posts, 1)

    def test_renewal_rechecks_history_inside_the_batch_before_any_post(self):
        previous = self.book.read_bytes()
        with patch.object(budget, "today", return_value="2090-01-01"):
            after = {**self.config, "days_fen": {"2090-01-01": 20}}
            pin = budget.renew(after, self.pin, sha256(previous).hexdigest(), root=self.root)
            with self.run_batch(pin=pin) as run:
                self.book.write_bytes(previous + b"\n")
                with self.assertRaisesRegex(ValueError, "LEDGER_CHANGED"):
                    run.choose(self.view)
            self.assertEqual(self.posts, 0)
            self.assertEqual(len(self.book.with_name("calls-2.jsonl").read_bytes().splitlines()), 1)

    def test_concurrent_ledger_change_during_a_post_cannot_be_overwritten_or_retried(self):
        def interfere(raw, callback):
            answer = self.sender(raw, callback)
            with self.book.open("ab") as stream:
                stream.write(b"external change\n")
            return answer

        with self.run_batch(sender=interfere) as run:
            with self.assertRaisesRegex(ValueError, "LEDGER_CHANGED"):
                run.choose(self.view)
            self.assertTrue(self.book.read_bytes().endswith(b"external change\n"))
            with self.assertRaisesRegex(ValueError, "BATCH_LIMIT"):
                run.choose(self.view)
        self.assertEqual(self.posts, 1)
        with self.assertRaises(ValueError), self.run_batch():
            self.fail("requires a separate reconciliation")
