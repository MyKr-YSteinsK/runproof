"""Read one ConfigCenter setting and format a separate rehearsal handout."""

from contextlib import closing
from http.client import HTTPConnection, HTTPException

from runtime.runproof_runtime.effectwitness.product_local_contracts import strict


APP = "runproof-demo"
ENV = "local"
KEY = "runproof.demo.brief.locale"
SETTING = f"/api/configs/{KEY}?app={APP}&env={ENV}"
DEFAULT_LOCALE = "zh-CN"
LOCALES = (DEFAULT_LOCALE, "en-US")
MAX_RESPONSE_BYTES = 8192


def _default(reason):
    return {"status": "DEFAULT", "locale": DEFAULT_LOCALE, "version": None, "reason": reason}


def read_locale(port):
    try:
        with closing(HTTPConnection("127.0.0.1", port, timeout=2)) as connection:
            connection.request("GET", SETTING, headers={"Accept": "application/json"})
            with connection.getresponse() as response:
                status = response.status
                if status not in (200, 404):
                    return _default("HTTP_STATUS")
                if response.headers.get_content_type() != "application/json":
                    return _default("INVALID_RESPONSE")
                body = response.read(MAX_RESPONSE_BYTES + 1)
    except TimeoutError:
        return _default("TIMEOUT")
    except (OSError, HTTPException):
        return _default("UNAVAILABLE")
    if len(body) > MAX_RESPONSE_BYTES:
        return _default("RESPONSE_TOO_LARGE")
    try:
        envelope = strict(body)
    except (ValueError, RecursionError):
        return _default("INVALID_RESPONSE")
    if not isinstance(envelope, dict) or type(envelope.get("code")) is not int:
        return _default("INVALID_RESPONSE")
    item = envelope.get("data")
    if status == 404 and envelope["code"] == 4041 and item is None:
        return _default("MISSING")
    if status != 200 or envelope["code"] != 0 or not isinstance(item, dict):
        return _default("INVALID_RESPONSE")
    if (item.get("app"), item.get("env"), item.get("key")) != (APP, ENV, KEY):
        return _default("WRONG_SETTING")
    version = item.get("version")
    if type(version) is not int or not 0 < version < 2**63:
        return _default("INVALID_VERSION")
    if item.get("value") not in LOCALES:
        return _default("UNSUPPORTED_LOCALE")
    return {"status": "CONFIGURED", "locale": item["value"], "version": version, "reason": None}


COPY = {
    "zh-CN": {
        "title": "RunProof 演练讲解稿",
        "run": "运行编号",
        "projection": "投影 SHA-256",
        "configured": "本次使用 ConfigCenter 的 `{locale}`，版本 `{version}`。",
        "default": "本次使用内置的 `{locale}`，读取结果为 `{reason}`。",
        "columns": "| 场景 | 决策 | 事后退款收据 | 事后配置收据 |",
        "decisions": {
            "APPROVED": "退款已核验，允许一次配置写入",
            "NO_EFFECT_REPORTED": "已证实回滚，结束",
            "HUMAN_REVIEW_NO_RETRY": "当时读回不可用，停止并转人工",
        },
        "verify": "接手人用[演练页](index.html)与同目录的 `run/` 复核原始证据。",
    },
    "en-US": {
        "title": "RunProof rehearsal handout",
        "run": "Run ID",
        "projection": "Projection SHA-256",
        "configured": "Presentation uses ConfigCenter locale `{locale}` at version `{version}`.",
        "default": "Presentation uses the default locale `{locale}`. Read result `{reason}`.",
        "columns": "| Case | Decision | Refund receipts after close | Configuration receipts after close |",
        "decisions": {
            "APPROVED": "Verified the refund and allowed one configuration write",
            "NO_EFFECT_REPORTED": "Proved rollback and closed the case",
            "HUMAN_REVIEW_NO_RETRY": "Readback was unavailable, so the run stopped for human review",
        },
        "verify": "Verify the [rehearsal page](index.html) with the original evidence in `run/`.",
    },
}


def render_brief(package, setting):
    copy = COPY[setting["locale"]]
    projection = package["projection"]
    source = copy["configured"] if setting["status"] == "CONFIGURED" else copy["default"]
    lines = [f"# {copy['title']}", "", source.format(**setting), "",
             f"{copy['run']} `{projection['run_id']}`",
             f"{copy['projection']} `{package['projection_sha256']}`", "",
             copy["columns"], "| --- | --- | ---: | ---: |"]
    for row in projection["cases"]:
        readback = row["readback_after"]
        decision = copy["decisions"][row["controller"]]
        lines.append(f"| {row['case']} | {decision} | {readback['refund_receipts']} | {readback['configuration_receipts']} |")
    return "\n".join([*lines, "", copy["verify"], ""]).encode("utf-8")
