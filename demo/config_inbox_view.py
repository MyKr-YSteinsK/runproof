"""Portable, offline reader. Every downloadable file comes from the same checked byte sequence."""
from base64 import b64encode
import json
from pathlib import Path
import re


def render(files):
    payload = {name: b64encode(raw).decode("ascii") for name, raw in files.items()}
    html = Path(__file__).with_name("config_inbox.html").read_text("utf8")
    return html.replace("__CHECKED_FILES__", json.dumps(payload, sort_keys=True, separators=(",", ":"))).encode()


def show(result, en):
    def say(zh, english):
        return english if en else zh
    if result.get("status") == "INVALID":
        print(say("核对失败。保留原件，检查目录、范围和独立指纹。", "Check failed. Keep the originals and check scope, folders and digests."))
        print(result["reason"])
        return
    if result["command"] in ("ask", "offer"):
        print(result["folder"])
        if "cases" in result:
            print(say("原场数量", "Cases"), result["cases"])
            print("request.json SHA-256", result["request_sha256"])
        else:
            print(say("挑出原件", "Selected"), result["offered"], "·", say("副本", "Copies"), result["copies"],
                  "·", say("排除", "Excluded"), result["excluded"])
            print("register.json SHA-256", result["register_sha256"])
        print(say("仅在本机准备。请另行核实权限和指纹，没有发送文件。",
                  "Prepared locally. Check permission and digests separately. No files sent."))
        return
    print(say("原件复核完成", "Rechecked against originals") if result["checked_only"]
          else say("已核对各笔来件", "Checked the delivered files"))
    print(say("原保存已提交", "Confirmed commits"), result["confirmed"],
          "·", say("仍待查", "Pending"), result["pending"], "·", say("登记缺件", "Missing files"), result["missing"])
    print(say("未登记", "Unlisted"), result["outside"], "·", say("副本", "Copies"), result["copies"],
          "·", say("进入补查", "Inquiries"), result["inquiries"])
    print(say("保留原件。未执行重试，未授予写权限。", "Keep the originals. No retries or write permission."))
    print(result["html"] + ("#en" if en else ""))
    print("report.json SHA-256", result["report_sha256"])
    if result["command"] == "practice":
        from demo.config_save_case import ROOT
        folder = Path(result["received"]).relative_to(ROOT).as_posix()
        print(say("把 received 目录和另存的指纹交给接班人。保管人目录留在本机。",
                  "Share the received folder and an independent digest. Keep custodian files local."))
        if re.fullmatch(r"\.local/[A-Za-z0-9_./-]+", folder):
            print("python -E -S -B -X utf8 -m demo.config_inbox verify", folder, result["report_sha256"],
                  *(["--en"] if en else []))
