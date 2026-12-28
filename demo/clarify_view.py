"""Terminal instructions and a self-contained, byte-preserving replay of one exchange."""
from base64 import b64encode
from pathlib import Path
import re

from community.openjiuwen import clarify
from integrations.openjiuwen.inquiry.sources import canonical, digest

ROOT = Path(__file__).resolve().parents[1]
RECOVERY = {
    "LOOKUP_OPTIONS": ("按登记取件时不向申请人提问。请去掉 --limit 和提问条件。换件对照只适用完整登记。",
                       "Lookup uses no questions. Omit question options. Substitution needs the complete index."),
    "REFUND_DESK_SCOPE": ("请把完整退款原案复制到源码的 .local/rpf-128-129/ 下，改用新路径复核。",
                          "Copy the complete refund source under .local/rpf-128-129/ in this checkout and check that copy."),
    "REPORT_PIN": ("记录摘要不符。请用取件记录的 SHA-256，保留原有文件。",
                   "Use the separately saved record SHA-256. Keep the original files."),
    "WRONG_DESK": ("原案目录与预期摘要不符。请核对完整的 desk 目录。",
                   "The expected desk digest does not match. Check the entire desk folder."),
    "NEED_DESK": ("单张下载记录还要配原件。请加 --desk 和完整的原案目录。",
                  "Include --desk and the complete original desk folder with a downloaded record."),
    "PAGE_CHANGED": ("页面与记录不符。请取回同一源码版本产生的原页面。",
                     "The page does not match. Recover the original page from the same source revision."),
    "CANDIDATE_CHANGED": ("取件期间文件发生变化。请保留原件并转人工核对。",
                          "The file changed during collection. Preserve the originals for review.")}
LABEL = {"channel": ("申请渠道", "channel"), "station": ("受理窗口", "station"), "batch": ("受理时段", "time slot"),
         "web": ("线上", "online"), "shop": ("门店", "store"), "am": ("上午", "morning"),
         "pm": ("下午", "afternoon"), "eve": ("晚间", "evening")}
STOP = {
    "NO_ENTRY": ("登记中没有这份原件。请核对归档批次。", "No entry for this file. Check the deposit batch."),
    "OUTSIDE_GRANT": ("登记里有记录，允许读取的位置里没有。请保管人核对范围。",
                      "The indexed copy is outside your grant. Ask the custodian to confirm the scope."),
    "MULTIPLE_COPIES": ("范围内有多份匹配。请保管人确认取哪一处。", "Several copies match. Confirm one permitted location."),
    "INCOMPLETE_INDEX": ("位置缺少登记。请取回完整的归档清单。", "An allowed location is missing. Request the full index."),
    "WRONG_FILE": ("原件和登记不符，不再尝试另一份。", "The file did not match the register. No second try."),
    "LIMIT": ("已用完提问次数，仍有多份可能。", "Question budget exhausted with multiple candidates."),
    "NO_UNIQUE_BRANCH": ("剩余次数无法区分任何一份。", "No question can isolate a file within the remaining budget."),
    "INDISTINGUISHABLE": ("记录没有可区分的线索。", "No distinguishing fields are available."),
    "REFUSED": ("对方拒绝回答，已停止取件。", "The respondent declined. Collection stopped."),
    "CONFLICT": ("答复与所有候选冲突。", "No entry fits the answers.")}
FINDING = {
    "confirmed": ("已核实退款入账。", "Refund confirmed."),
    "rolled_back": ("原退款已回滚，没有入账。", "The original refund rolled back. No credit."),
    "hold": ("已收齐附件，当时的交易状态仍无法核实。事后回执不能改写当时的判断。",
             "All files matched. Transaction status at the time remains unknown. Later evidence cannot change that decision."),
    "CONFIRMED_COMMITTED": ("原回执和历史记录都确认第 2 版保存成功。", "The receipt and history confirm the save at version 2.")}
AFTER = {"restore": ("第 3 版已恢复蓝色。", "Version 3 restored blue."),
         "keep": ("第 3 版沿用原设置。", "Version 3 kept those settings."),
         "note": ("第 3 版改了说明。", "Version 3 changed the note."),
         "value": ("第 3 版换成红色。", "Version 3 changed the color to red.")}


def instructions(en, clues):
    # Give the human a role card on this terminal only. Never put this in a model or SDK request.
    channel, station, period = [LABEL.get(code, (code.upper(),) * 2)[en] for code in clues]
    print((f"你是申请人。记得是{channel}、{station} 窗口、{period}。只回答问到的线索，也可以拒答。",
           f"You are the applicant. You remember {channel}, station {station}, {period}. "
           "Answer only what is asked, or decline.")[en])


def prompt(en):
    def ask(step, values):
        field = step["field"]
        name = LABEL[field][en]
        print((f"还有 {len(step['remaining'])} 份。请确认{name}。", f"{len(step['remaining'])} left. Which {name}?")[en])
        print("  ".join(f"{i} {LABEL.get(value, (value.upper(),) * 2)[en]}" for i, value in enumerate(values, 1)))
        try:
            answer = input(("输入序号，? 不知道，! 拒答，0 都不符 > ",
                            "Choose a number, ? unknown, ! decline, 0 none > ")[en]).strip()
        except (EOFError, KeyboardInterrupt) as exc:
            raise ValueError("NO_ANSWER") from exc
        if answer in ("?", "!"):
            return clarify.reply(step, "unavailable" if answer == "?" else "refused")
        if answer not in {str(i) for i in range(len(values)+1)}:
            raise ValueError("ANSWER_NUMBER")
        return clarify.reply(step, "value", values[int(answer)-1] if answer != "0" else "other")
    return ask


def render(doc):
    path = Path(__file__).with_suffix(".html")
    if "lookup" in doc["options"]:
        path = path.with_name("lookup_view.html")
    template = path.read_text(encoding="utf-8")
    return (template.replace("@@PAYLOAD@@", b64encode(canonical(doc)).decode("ascii"))
            .replace("@@PIN@@", digest(doc))).encode("utf-8")


def _safe(path):
    try:
        name = Path(path).relative_to(ROOT).as_posix()
    except ValueError:
        return None
    if name.startswith(".local/") and re.fullmatch(r"[A-Za-z0-9._/-]+", name):
        return name
    return None


def _reuse(result, en):
    desk = _safe(result["desk"])
    if desk:
        print(("换一种答法，沿用原案，不再发起业务", "Answer it yourself using the same original cases")[en])
        print(f"python -B -X utf8 -m demo.clarify reuse {desk} {result['desk_sha256']} "
              f"--turn {result.get('turn', 1)} --condition interactive" + (" --en" if en else ""))


def show(result, en):
    def say(zh, english):
        print(english if en else zh)

    if result["status"] == "CLARIFICATION_STOPPED":
        say("已停止。请先核对原件、目录和摘要，不要重新发起业务。",
            "Stopped. Check the original files, folder and digest before proceeding. Do not reissue.")
        print(result["stage"], result["reason"])
        if result["reason"] in RECOVERY:
            print(RECOVERY[result["reason"]][en])
        if result.get("work"):
            print(result["work"])
        if result["stage"] == "clarify" and result["reason"] in ("NO_ANSWER", "ANSWER_NUMBER"):
            _reuse(result, en)
        return
    if result["status"] == "CLARIFICATION_CHECKED":
        say("已从原件重新核对这次取件。", "Exchange checked against its sources.")
    else:
        say("已保存一次合成调查。", "Synthetic investigation saved.")
    if result["html"]:
        print(("在浏览器打开", "Open in a browser")[en], Path(result["html"]).as_uri() + ("#en" if en else ""))
    if "lookup" in result:
        places, count = result["inventory_size"], result["deposits"]
        say(f"核对 {count} 条归档登记，允许取件的位置有 {places} 个。没有向申请人提问。",
            f"Checked {count} deposit entries against {places} permitted locations. No questions asked.")
        if result["position"]:
            pos = result["position"]
            say(f"按登记定位到第 {pos} 份。", f"The index points to position {pos}.")
    if result["business"]:
        finding = result["business"]
        print(FINDING[finding["decision"]][en], AFTER.get(finding.get("settings"), ("", ""))[en])
    else:
        print(STOP[result["reason"]][en])
    if result["review"]:
        say("转人工核查，禁止重发。", "Escalate for review. Do not retry.")
    else:
        say("仅确认原结果，不授权下一笔写入。", "Original outcome only. No new write is authorized.")
    path = " → ".join(LABEL[key][en] for key in result["questions"]) or "—"
    new, reads, checked = (result[k] for k in ("new_synthetic_requests", "candidate_reads", "sources_checked"))
    say(f"已问 {path}  ·  新建样例 {new}  ·  选件读取 {reads}/1  ·  受信复核原案 {checked}  ·  重发 0",
        f"Asked {path}  ·  New examples {new}  ·  Candidate reads {reads}/1  ·  Source cases checked {checked}  ·  Retries 0")
    print(("原案", "Desk")[en], result["desk"])
    print("SHA-256", result["desk_sha256"])
    print(("取件记录", "Record")[en], result["record"])
    print("SHA-256", result["report_sha256"])
    if result["status"] != "CLARIFICATION_CHECKED":
        folder, desk = _safe(Path(result["record"]).parent), _safe(result["desk"])
        if folder and desk:
            say("换人从原件复算", "Verify this record against the originals")
            print(f"python -B -X utf8 -m demo.clarify check {folder} {result['report_sha256']} --desk {desk}"
                  + (" --en" if en else ""))
        if "lookup" not in result:
            _reuse(result, en)
