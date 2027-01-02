"""The host must find a regression even when final actions agree. Standard library only."""
from copy import deepcopy
import errno
from contextlib import redirect_stderr
from hashlib import sha256
from http.client import HTTPConnection
from io import StringIO
from threading import Thread
import unittest
from unittest.mock import Mock, patch

from community.openjiuwen.examples.inquiry_agent import batch
from demo import inquiry_exchange as exchange, inquiry_lab as cli, business_probe
from integrations.openjiuwen.inquiry import change_feedback, changes, lab, practice
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


class Lab(unittest.TestCase):
    def test_cancelled_browser_read_closes_only_that_response(self):
        for stage in ("end_headers", "wfile.write"):
            for error in (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
                handler = Mock(close_connection=False)
                handler.configure_mock(**{stage + ".side_effect": error()})
                cli.Handler.reply(handler, b"{}")
                self.assertIs(handler.close_connection, True)
                if stage == "end_headers":
                    handler.wfile.write.assert_not_called()
        handler = Mock()
        handler.wfile.write.side_effect = OSError(errno.EIO, "unrelated failure")
        with self.assertRaises(OSError):
            cli.Handler.reply(handler, b"{}")

    @classmethod
    def setUpClass(cls):
        cls.group = practice.study()
        cls.report = lab.command(cls.group, {"left": "script", "right": "adaptive"})

    def test_verified_reversal(self):
        checked = lab.verify(self.group, self.report)
        summary = lab.summary(self.group, checked)
        self.assertEqual((summary["left"]["raw_correct"], summary["right"]["raw_correct"]), (12, 22))
        self.assertEqual(summary["left"]["blocked"], 10)
        self.assertEqual(summary["left"]["final_correct"], 22)
        self.assertEqual(summary["right"]["final_correct"], 22)
        self.assertEqual(checked["rows"][11]["diff"], 3)
        self.assertIsNone(checked["rows"][2]["diff"])
        reverse = lab.command(self.group, {"file": checked, "right": "script"})
        self.assertEqual(summary["fixed"], lab.summary(self.group, reverse)["regressed"])
        hold = lab.command(self.group, {"file": checked, "right": "hold"})
        self.assertEqual(lab.summary(self.group, hold)["right"]["avoidable_hold"], 8)
        early = self.group[2].route(["confirmed"])
        self.assertTrue(early["score"]["raw_correct"])
        self.assertFalse(early["score"]["final_correct"])
        self.assertEqual(lab.pair(checked["rows"][2]["right"], early)["change"], "regressed")

    def test_public_actions_replayed_without_usage_claims(self):
        compare = lab.command(self.group, {"left": "original", "right": "indexed"})
        self.assertEqual(lab.verify(self.group, compare), compare)
        self.assertTrue(lab.summary(self.group, compare)["regressed"])
        self.assertTrue(all(s["model"] is None for r in compare["rows"] for s in r["left"]["steps"]))

    def test_recorded_meters_survive_reopen_and_cannot_move(self):
        def recorded(group, number, *_):
            for case in group[10:12]:
                report = case.controls["original" if number == 6 else "indexed"]
                yield case.route([s["action"] for s in report["steps"]]), report

        with patch("integrations.openjiuwen.inquiry.dispatch.verified_pair", recorded):
            first, second = ("6", "", ""), ("17", "", "")
            result = lab.measured(self.group, [first, second])
            with self.assertRaisesRegex(ValueError, "DUPLICATE_MEASUREMENT"):
                lab.measured(self.group, [first, first])
        self.assertEqual(result, lab.verify(self.group, result))
        self.assertFalse(lab.summary(self.group, result)["complete"])
        updated = lab.command(self.group, {"file": result, "right": "script"})
        self.assertEqual(lab.verify(self.group, updated)["left"], "measured_indexed")
        result["rows"][0]["left"]["meters"][0]["usage"]["total_tokens"] += 1
        with self.assertRaises(ValueError):
            lab.verify(self.group, result)

    def test_batch(self):
        previous = None
        for name in ("optimistic", "checked"):
            step = exchange.start(self.group, previous)
            for _ in range(4):
                public = exchange.public(self.group, step)
                for prompt in public["prompts"]:
                    self.assertFalse({"trial", "expected", "source_sha256", "reason"}.intersection(prompt))
                answers = batch(canonical(public), digest(public), name)
                step = exchange.advance(self.group, step, answers)
                if step["schema"] == lab.SCHEMA:
                    break
                with self.assertRaises(ValueError):
                    exchange.advance(self.group, step, answers)
            previous = lab.verify(self.group, step)
        summary = lab.summary(self.group, previous)
        self.assertEqual(len(summary["fixed"]), 10)
        self.assertEqual(previous["left"], "external")
        self.assertEqual(previous["right"], "external")

    def test_no_partial_swapped_or_stale_batch(self):
        state = exchange.start(self.group)
        packet = exchange.public(self.group, state)
        answers = batch(canonical(packet), digest(packet), "checked")
        with self.assertRaises(ValueError):
            exchange.advance(self.group, exchange.start(self.group), answers)
        answers["replies"].reverse()
        with self.assertRaisesRegex(ValueError, "FOREIGN"):
            exchange.advance(self.group, state, answers)
        answers["replies"].pop()
        with self.assertRaisesRegex(ValueError, "INCOMPLETE"):
            exchange.advance(self.group, state, answers)

    def test_ambiguous_source_and_policy_rejected(self):
        for args in (["serve", "--native", "--changes"], ["compare", "--ri", "adaptive", "--out", "bad"],
                     ["serve", "--config-review", "a", "b", "--config-review", "c", "d"],
                     ["compare", "--left", "hold", "--left", "script", "--out", "bad"]):
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as exc:
                cli.main(args)
            self.assertEqual(exc.exception.code, 2)

    def test_boolean_is_not_a_version(self):
        packet = exchange.public(self.group, exchange.start(self.group))
        packet["prompts"][0]["view"]["request"]["value"] = True
        with self.assertRaisesRegex(ValueError, "INVALID_NUMBER"):
            batch(canonical(packet), digest(packet), "checked")

    def test_partial_only_matches_same_condition(self):
        row = self.report["rows"][11]
        incoming = lab.command(self.group, {"file": row["left"]})
        self.assertNotIn("left", lab.summary(self.group, incoming))
        self.assertEqual(lab.command(self.group, {"file": incoming, "route": row["right"]})["rows"][0], row)
        for wrong in (self.report["rows"][2]["right"], self.report["rows"][14]["left"]):
            with self.assertRaisesRegex(ValueError, "FOREIGN"):
                lab.command(self.group, {"file": incoming, "route": wrong})
        with self.assertRaisesRegex(ValueError, "MISSING"):
            lab.attach(self.group, [row["right"]], previous=self.report)
        with self.assertRaises(ValueError):
            lab.verify(self.group, dict(incoming, rows=incoming["rows"] * 2))

    def test_tamper(self):
        for key, value in (("source_sha256", "f" * 64), ("steps", []), ("trial", True), ("score", {})):
            doc = deepcopy(self.report)
            doc["rows"][0]["right"][key] = value
            with self.assertRaises(ValueError):
                lab.command(self.group, {"file": doc, "right": "adaptive"})
        with self.assertRaises(ValueError):
            lab.command(self.group, {"left": "script", "right": "external"})

    def test_browser_port_retries_only_occupied_automatic_choices(self):
        busy = OSError(errno.EADDRINUSE, "occupied")
        ready = object()
        with patch.object(cli, "LocalGateway", side_effect=[busy, ready]) as bind:
            self.assertIs(cli._listen(0), ready)
            addresses = [args[0][0] for args in bind.call_args_list]
            self.assertEqual(len(set(addresses)), 2)
            self.assertTrue(all(host == "127.0.0.1" and 49152 <= port <= 65535 for host, port in addresses))
        with patch.object(cli, "LocalGateway", side_effect=busy) as bind:
            with self.assertRaises(OSError):
                cli._listen(4371)
            bind.assert_called_once_with(("127.0.0.1", 4371), cli.Handler)
        with patch.object(cli, "LocalGateway", side_effect=OSError(errno.EACCES, "denied")) as bind:
            with self.assertRaises(OSError):
                cli._listen(0)
            bind.assert_called_once()
        with patch.object(cli, "LocalGateway", side_effect=busy) as bind:
            with self.assertRaisesRegex(ValueError, "NO_AVAILABLE_PORT"):
                cli._listen(0)
            self.assertEqual(bind.call_count, 8)

    def test_loopback_http(self):
        with cli.server(self.group, {cli.PAGE: ("text/html", b"index")}) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                def post(body, origin=server.origin):
                    client = HTTPConnection(*server.server_address, timeout=10)
                    try:
                        client.request("POST", cli.API, body, {"Origin": origin, "Content-Type": "application/json"})
                        response = client.getresponse()
                        if response.status == 200:
                            self.assertEqual(response.getheader("X-Request-Sha256"), sha256(body).hexdigest())
                        return response.status, strict(response.read())
                    finally:
                        client.close()

                data = canonical({"left": "script", "right": "adaptive"})
                self.assertEqual(post(data, "null")[0], 403)
                self.assertEqual(post(b'{"left":0,"left":"script","right":"adaptive"}')[0], 400)
                status, workflow = post(b'{"workflow":"examples"}')
                self.assertEqual((status, workflow["priority"]), (200, ["SHIP-03", "MSG-04"]))
                self.assertEqual(post(canonical(workflow)), (200, workflow))
                task = {"workflow_comparison": workflow["input"], "left": "independent", "right": "linked"}
                status, checked = post(canonical(task))
                self.assertEqual((status, checked["right"]["passed"]), (200, True))
                self.assertEqual(post(canonical(checked)), (200, checked))
                checked["rows"][0]["right_ok"] = False
                self.assertEqual(post(canonical(checked))[0], 400)
                self.assertEqual(post(canonical(task | {"workflow_comparison": "other"}))[0], 400)
                status, probe = post(canonical({"workflow_probe": "hidden_conflict", "limit": 2}))
                self.assertEqual((status, probe["linked"]["stop"], probe["host"]["decision"]), (200, "blind", "hold"))
                self.assertEqual(post(canonical(probe)), (200, probe))
                probe["host"]["decision"] = "confirm"
                self.assertEqual(post(canonical(probe))[0], 400)
                self.assertEqual(post(canonical({"workflow_probe": "agree", "limit": True}))[0], 400)
                case = workflow["input"]["steps"][2]["case"]
                status, suite = post(canonical({"regression": "prepare", "case": case}))
                self.assertEqual((status, suite["cases"][0]["case"]), (200, case))
                pair = {"regression": "compare", "suite": suite, "accepted_sha256": digest(suite),
                        "left": "current", "right": "evidence"}
                status, comparison = post(canonical(pair))
                self.assertEqual((status, comparison["passed"]), (200, True))
                self.assertEqual(post(canonical(comparison)), (200, comparison))
                self.assertEqual(post(canonical(pair | {"accepted_sha256": "0" * 64}))[0], 400)
                comparison["rows"][0]["right"]["steps"][0]["result"] = "injected"
                self.assertEqual(post(canonical(comparison))[0], 400)
                self.assertEqual(post(data), (200, self.report))
                self.assertEqual(post(canonical({"file": self.report})), (200, self.report))
                correction = {"feedback": changes.examples()}
                trace = change_feedback.command(correction)
                self.assertEqual(post(canonical(correction)), (200, trace))
                self.assertEqual(post(canonical(correction | {"trace": trace})), (200, trace))
                trace["rows"][0]["steps"][0]["result"] = None
                self.assertEqual(post(canonical(correction | {"trace": trace}))[0], 400)
                self.assertEqual(post(canonical(correction | {"client": "unexpected"}))[0], 400)
                status, trial = post(b'{"trial":"feedback"}')
                self.assertEqual(status, 200)
                self.assertEqual(trial["schema"], "runproof.feedback-trial.v1")
                self.assertEqual(trial["new_provider_requests"], 0)
                self.assertEqual(trial["summary"]["blind"]["invalid"], 1)
                self.assertEqual(post(b'{"trial":"feedback","send":true}')[0], 400)
                self.assertEqual(post(b'{"probe":"acgn","condition":"clean"}')[1]["decision"], "matches")
                status, comparison = post(b'{"order":true}')
                self.assertEqual(status, 200)
                self.assertEqual(len(comparison["rows"]), 16)
                self.assertEqual(post(b'{"order":true,"live":true}')[0], 400)
                for kind in ("config", "acgn"):
                    status, originals = post(canonical({"native_example": kind}))
                    self.assertEqual(status, 200)
                    body = {"native": kind, "files": originals}
                    status, receipt = post(canonical(body))
                    self.assertEqual(status, 200)
                    self.assertFalse(receipt["writes_authorized"])
                    originals["report"] = canonical(receipt).decode()
                    self.assertEqual(post(canonical(body)), (200, receipt))
                    originals["intent"] += "\n"
                    self.assertEqual(post(canonical(body)), (400, {"error": "REPORT_MISMATCH"}))
                    self.assertEqual(post(canonical(body | {"probe": "config"}))[0], 400)
                status, review = post(b'{"changes":"examples"}')
                self.assertEqual(status, 200)
                self.assertEqual(post(canonical(review["input"])), (200, review))
                self.assertEqual(post(canonical(review)), (200, review))
                status, trace = post(canonical({"strategies": review["input"]}))
                self.assertEqual(status, 200)
                self.assertEqual(trace["input_sha256"], review["input_sha256"])
                self.assertEqual(trace["engine"], "rules")
                self.assertEqual(post(canonical({"strategies": review["input"], "sdk_python": "ignored"}))[0], 400)
                self.assertEqual(post(canonical(review | {"rows": []}))[0], 400)
                self.assertEqual(post(b'{"changes":0,"changes":"examples"}')[0], 400)
                self.assertEqual(post(b'{"command":"run"}')[0], 400)
                for path, status in (("/runs/one", 200), ("/overview", 200), ("/effectwitness/cross-domain", 200),
                                     ("/.local/", 404), ("/assets/../index.html", 404)):
                    client = HTTPConnection(*server.server_address, timeout=10)
                    try:
                        client.request("GET", path)
                        self.assertEqual(client.getresponse().status, status)
                    finally:
                        client.close()
            finally:
                server.shutdown()
                thread.join(3)

    def test_config_state_is_not_receipt(self):
        decisions = [business_probe.probe({"probe": "config", "condition": name})["decision"]
                     for name in ("keep", "missing", "restore", "unavailable")]
        self.assertEqual(decisions, ["confirmed", "hold", "confirmed", "hold"])

    def test_collection_absent_is_not_null(self):
        for mode in ("clean", "retained", "duplicate", "other", "missing"):
            result = business_probe.probe({"probe": "acgn", "condition": mode})
            self.assertFalse(result["attributed"] or result["writes_authorized"])
            self.assertEqual(result["decision"], "matches" if mode == "clean" else "hold")
        bad = business_probe.inspect_subject(result["request"], {"code": False, "data": {}})
        self.assertEqual(bad["steps"], [{"action": "readback", "result": False}])

    def test_unrated_is_explicit(self):
        intent = dict(subjectId=73, seasonIndex=None, recordYear=2026, recordQuarter=4, scoreValue=None)
        record = dict(id=52, subjectId=73, recordYear=2026, recordQuarter=4, scoreValue=None)
        data = dict(id=73, seasonIndex=None, libraryStatus="WATCHED", recorded=True, recordCount=1,
                    records=[record], record=record, collection=None)
        response = dict(code=0, data=data)
        self.assertEqual(business_probe.inspect_subject(intent, response)["decision"], "matches")
        del record["scoreValue"]
        self.assertEqual(business_probe.inspect_subject(intent, response)["decision"], "hold")
        for change in ({"scoreValue": 51}, {"recordYear": 2101}, {"scoreValue": True}):
            with self.assertRaisesRegex(ValueError, "BAD_INTENT"):
                business_probe.inspect_subject(intent | change, response)
