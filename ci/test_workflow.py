"""Distinguish evidence of a step from whether the entire dependency chain is clear."""
from copy import deepcopy
import csv
from io import StringIO
import unittest

from integrations.openjiuwen.inquiry import changes, workflow
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def inventory(version, key, observed):
    case = changes.examples()["cases"][0]
    number = "REQ-" + key
    case.update(id=key, version=version, request=number, proposal="confirm")
    case["receipt"].update(version=version, request=number)
    case["history"][0].update(version=version, request=number)
    case["current"].update(version=21, values={"stock": observed, "reserved": 6})
    return {"case": case, "after": []}


def export(data, **override):
    columns = dict(zip(workflow.COLUMNS, ("步骤", "系统", "请求", "对象", "版本", "建议",
                                         "目标", "回执", "历史", "当前", "依赖")))
    stream = StringIO()
    writer = csv.writer(stream)
    writer.writerow(reversed(columns.values()))
    for step in data["steps"]:
        row = step["case"] | {"after": step["after"]}
        for key in workflow.JSON_CELLS:
            row[key] = canonical(row[key]).decode()
        row.update(override)
        writer.writerow([row[name] for name in reversed(columns)])
    return {"schema": workflow.CSV, "id": data["id"], "columns": columns, "csv": "\ufeff" + stream.getvalue()}


class Workflow(unittest.TestCase):
    def setUp(self):
        self.data = workflow.examples()

    def test_partial_order_is_not_a_retry_plan(self):
        report = workflow.command({"workflow": "examples"})
        self.assertEqual(report["status"], "partial")
        self.assertEqual(report["input"], self.data)
        self.assertEqual(report["input_sha256"], digest(self.data))
        self.assertEqual(report["priority"], ["SHIP-03", "MSG-04"])
        self.assertEqual(report["summary"], dict(verified=2, blocked=1, unknown=1, conflict=0, duplicate=0, reads=8))
        self.assertFalse(report["writes_authorized"])
        self.assertEqual(report["new_provider_requests"], 0)
        shipment, notice = report["rows"][2:]
        self.assertEqual(shipment["next"], "receipt")
        self.assertEqual(shipment["review"]["assessment"], "blocked")
        self.assertEqual(shipment["review"]["current"], "same")
        self.assertEqual([s["action"] for s in shipment["agent"]["steps"]], ["receipt", "hold"])
        self.assertEqual(notice["blocked_by"], ["SHIP-03"])
        self.assertEqual(notice["next"], "upstream")
        self.assertEqual(workflow.command(strict(canonical(report))), report)

    def test_dependency_is_not_business_truth(self):
        cfg, inv, ship, notice = self.data["steps"]
        cfg["case"]["history"] = []
        notice["after"] = ["INV-02", "SHIP-03"]
        self.data["steps"].reverse()
        report = workflow.command(self.data)
        self.assertEqual(report["status"], "hold")
        self.assertEqual(report["priority"], ["CFG-01", "INV-02", "SHIP-03", "MSG-04"])
        msg, carrier, stock, config = report["rows"]
        self.assertEqual(stock["status"], "blocked")
        self.assertTrue(stock["review"]["committed"])
        self.assertEqual(stock["agent"]["proposal"], "confirm")
        self.assertEqual(config["next"], "history")
        self.assertEqual(carrier["blocked_by"], ["INV-02"])
        self.assertEqual(msg["blocked_by"], ["INV-02", "SHIP-03"])
        ship["after"] = []
        self.assertEqual(workflow.command(self.data)["rows"][1]["next"], "receipt")

    def test_receipt_restored_does_not_authorize_a_write(self):
        shipment = self.data["steps"][2]["case"]
        shipment["receipt"] = {k: shipment[k] for k in changes.KEYS}
        report = workflow.command(self.data)
        self.assertEqual(report["priority"], ["MSG-04"])
        self.assertEqual(report["rows"][2]["review"]["assessment"], "blocked")
        self.assertEqual(report["rows"][3]["next"], "receipt")
        self.data["steps"].pop()
        report = workflow.command(self.data)
        self.assertEqual(report["status"], "verified")
        self.assertFalse(report["writes_authorized"])
        self.assertEqual(report["priority"], [])

    def test_receipt_with_no_current_read_still_requires_current(self):
        self.data["steps"][0]["case"]["current"] = None
        self.assertEqual(workflow.command(self.data)["rows"][0]["next"], "current")

    def test_matching_current_observations_do_not_hide_other_conflicting_observations(self):
        rows = [inventory(18, "A", 44), inventory(19, "B", 44), inventory(20, "C", 46)]
        self.data["steps"] = rows
        report = workflow.command(self.data)
        self.assertEqual(report["summary"]["conflict"], 3)
        self.assertTrue(all(r["review"]["committed"] for r in report["rows"]))
        self.assertEqual([r["conflicts"] for r in report["rows"]], [["C"], ["C"], ["A", "B"]])
        self.assertTrue(all(r["next"] == "reconcile" for r in report["rows"]))
        rows[2]["case"]["current"]["values"]["stock"] = 44
        self.assertEqual(workflow.command(self.data)["status"], "verified")

    def test_scope_is_union_of_business_fields_with_exact_types(self):
        a, b = inventory(18, "A", 1), inventory(19, "B", True)
        self.data["steps"] = [a, b]
        del b["case"]["expected"]["stock"]
        self.assertEqual(workflow.command(self.data)["summary"]["conflict"], 2)
        for step in [a, b]:
            step["case"]["current"]["values"]["note"] = step["case"]["id"]
        b["case"]["current"]["values"]["stock"] = 1
        self.assertEqual(workflow.command(self.data)["status"], "verified")
        b["case"]["current"]["values"]["stock"] = 2
        b["case"]["current"]["version"] = 22
        self.assertEqual(workflow.command(self.data)["status"], "verified")
        b["case"]["current"]["version"] = 21
        b["case"]["system"] = "Other"
        self.assertEqual(workflow.command(self.data)["status"], "verified")

    def test_current_and_another_history_conflict_is_carried_forward(self):
        a, b = inventory(18, "A", 46), inventory(21, "B", 48)
        downstream = self.data["steps"][2] | {"after": ["B"]}
        self.data["steps"] = [a, b, downstream]
        old, new, ship = workflow.command(self.data)["rows"]
        self.assertEqual(old["conflicts"], ["B"])
        self.assertEqual(new["conflicts"], ["A"])
        self.assertEqual(ship["blocked_by"], ["B"])
        b["case"]["current"].update(version=22)
        self.assertEqual(workflow.command(self.data)["summary"]["conflict"], 2)

    def test_same_step_history_and_current_conflict(self):
        self.data["steps"] = [inventory(21, "A", 46)]
        row = workflow.command(self.data)["rows"][0]
        self.assertEqual(row["review"]["reason"], "CONFLICT")
        self.assertEqual(row["conflicts"], ["A"])
        self.assertEqual(row["next"], "reconcile")

    def test_two_claims_on_one_revision_or_shared_receipt_need_investigation(self):
        a, b = inventory(18, "A", 46), inventory(18, "B", 46)
        self.data["steps"] = [a, b]
        report = workflow.command(self.data)
        self.assertEqual(report["summary"]["duplicate"], 2)
        self.assertEqual(report["rows"][0]["duplicates"], ["B"])
        self.assertEqual(report["rows"][1]["next"], "deduplicate")
        b = inventory(19, "B", 46)
        b["case"]["receipt"] = deepcopy(a["case"]["receipt"])
        self.data["steps"] = [a, b]
        self.assertEqual(workflow.command(self.data)["summary"]["duplicate"], 2)
        b["case"]["request"] = a["case"]["request"]
        with self.assertRaisesRegex(ValueError, "DUPLICATE_CASE"):
            workflow.command(self.data)

    def test_duplicate_missing_or_cyclic_dependencies_fail_closed(self):
        for after in (["INV-02"], ["missing"], ["CFG-01", "CFG-01"], [[1]], "CFG-01"):
            self.data["steps"][1]["after"] = after
            with self.assertRaisesRegex(ValueError, "DEPENDENCY"):
                workflow.command(self.data)
        self.data["steps"][1]["after"] = ["MSG-04"]
        with self.assertRaisesRegex(ValueError, "DEPENDENCY_CYCLE"):
            workflow.command(self.data)

    def test_replay_rejects_changes_to_dependency_order_evidence_agent_and_authority(self):
        report = workflow.command(self.data)
        for path, value in [(("input", "steps", 2, "after"), []), (("input_sha256",), "0" * 64),
                            (("summary", "reads"), 0), (("priority",), ["MSG-04", "SHIP-03"]),
                            (("rows", 0, "agent", "steps", 0, "result"), None),
                            (("rows", 1, "status"), "unknown"), (("extra",), {}),
                            (("new_provider_requests",), False), (("writes_authorized",), 0)]:
            copy = deepcopy(report)
            obj = copy
            for key in path[:-1]:
                obj = obj[key]
            obj[path[-1]] = value
            with self.assertRaisesRegex(ValueError, "REPORT_MISMATCH"):
                workflow.command(copy)

    def test_csv_maps_by_header_and_recovers_typed_values(self):
        self.data["steps"][0]["case"]["system"] = '服务,"运营"'
        csv_doc = export(self.data)
        self.assertEqual(workflow.command(csv_doc), workflow.command(self.data))
        self.assertFalse("csv" in workflow.command(csv_doc)["input"])

    def test_csv_rejects_ambiguous_mapping_duplicate_json_keys_or_short_rows(self):
        csv_doc = export(self.data)
        for update, code in [({"columns": csv_doc["columns"] | {"after": "目标"}}, "CSV_COLUMNS"),
                             ({"csv": csv_doc["csv"].replace("步骤", "对象", 1)}, "CSV_COLUMNS"),
                             ({"csv": csv_doc["csv"] + "a,b\r\n"}, "CSV_ROW"),
                             ({"csv": csv_doc["csv"] + '"a'}, "CSV_ROW")]:
            with self.assertRaisesRegex(ValueError, code):
                workflow.command(csv_doc | update)
        for fields, code in [({"version": "01"}, "CSV_VERSION"), ({"version": "1.0"}, "CSV_VERSION"),
                             ({"history": "NaN"}, "CSV_JSON"), ({"after": "[" * 1500}, "CSV_JSON"),
                             ({"expected": '{"a":true,"a":false}'}, "CSV_JSON")]:
            with self.assertRaisesRegex(ValueError, code):
                workflow.command(export(self.data, **fields))

    def test_strict_input_limits(self):
        for change in ({"id": "a/b"}, {"steps": []}, {"steps": self.data["steps"] * 9},
                       {"schema": "v2"}, {"write": True}, {"id": "a" * changes.LIMIT}):
            with self.assertRaises(ValueError):
                workflow.command(self.data | change)
        with self.assertRaisesRegex(ValueError, "FIELDS"):
            workflow.command({"workflow": "examples", "write": True})
