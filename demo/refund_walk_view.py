"""Offline presentation. All offered moves and their outcomes come from Consultation."""
from pathlib import Path

from demo import refund_consult_view as consult
from demo.refund_case_view import GUIDANCE
from demo.refund_report import FINDINGS, PROPOSALS, VERDICTS
from integrations.openjiuwen.inquiry.refund_walk import RECORD
from integrations.openjiuwen.inquiry.sources import canonical, digest, need

LABELS = {"actions": consult.ACTIONS, "decisions": consult.DECISIONS, "reasons": consult.REASONS,
          "answers": consult.RESPONSES, "findings": FINDINGS, "proposals": PROPOSALS, "verdicts": VERDICTS,
          "guidance": {k: v[1] for k, v in GUIDANCE.items()}, "later": {k: v[2] for k, v in GUIDANCE.items()},
          "engine": {"python": ("本机规则", "Local rule"), "participant": ("外部答卷", "Submitted replies"),
                     "openjiuwen": ("openJiuwen 离线工作流", "Offline openJiuwen workflow")}}


def page_template():
    try:
        template = Path(__file__).with_name("refund_walk.html").read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise ValueError("WALK_TEMPLATE") from exc
    need(template.count("@@DATA@@") == 1, "WALK_TEMPLATE")
    return template


def render(doc, graph):
    template = page_template()
    value = {"pin": digest(doc), "record": RECORD, "advisor": doc["advisor"], "engine": doc["engine"],
             "graph": graph, "labels": LABELS}
    raw = canonical(value).decode().replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return template.replace("@@DATA@@", raw).encode()


def describe(saved, say):
    result, row = saved["result"], saved["original"]
    say("本轮处置", "This route")
    say(*consult.DECISIONS[result["decision"]])
    say(*consult.REASONS[result["reason"]])
    if result["review"]:
        say("请保留记录并转人工复核。", "Preserve this record for manual review.")
    say("原案中的判断、提议、执行方处置", "Original finding, proposal and controller decision")
    print(saved["cell"])
    say(*FINDINGS[row["finding"]])
    say(*PROPOSALS[row["proposal"]])
    say(*VERDICTS[row["verdict"]])


def recovery(result, say):
    code = result["reason"]
    if code == "WALK_TEMPLATE":
        say("先检查可信源码中的 demo/refund_walk.html。", "Check demo/refund_walk.html in your trusted source.")
    elif code == "UNFINISHED_ROUTE":
        say("还未做出处置。回到原练习，读入进度再继续。", "Resume the original page and finish the route first.")
    elif code in ("OUTPUT_EXISTS", "OUTPUT_INSIDE_INPUT", "INSIDE_EVIDENCE", "OUTPUT_DIRECT_CHILD"):
        say("选一个尚不存在的输出目录，放在原件和练习目录外。", "Choose a new output folder outside all received evidence.")
    elif code == "WRONG_CASE" or result["stage"] == "case":
        say("检查整份原案、配套练习和各自单独留存的指纹。不要重跑退款。",
            "Check the complete case, matching practice set and separate digests. Do not resend.")
    elif result["stage"] == "record":
        say("记录未通过。核对原文件、单独留存的记录指纹及当时那份练习。重新出题会更换指纹。",
            "Check the unedited record, its separate digest and the original practice set. New sets get new digests.")
    elif result["stage"] in ("environment", "workflow") or code == "USE_PINNED_PROJECT_SDK":
        say("核对项目锁定的 SDK 环境和源码。已有原案可省略 --sdk-python 用本机规则练习。",
            "Check the pinned SDK and source. Omit --sdk-python for a local rule on an existing case.")
    else:
        say("保留所收文件，逐项核对目录、原始文件及单独留存的指纹。",
            "Keep the received files. Check the folders, original bytes and independent digests.")
