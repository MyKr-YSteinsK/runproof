"""Private, self-contained view of a checked lab. No HTML, path or script comes from the sender."""
from base64 import b64encode
from hashlib import sha256
from pathlib import Path

from demo import refund_desk_recovery as recovery
from integrations.openjiuwen.inquiry.sources import canonical, digest


def show(result, en):
    def say(zh, english):
        return english if en else zh

    report, counts = result["report"], result["counts"]
    n = len(report["probes"])
    print(say("已复核" if result["status"] == "LAB_CHECKED" else "已生成",
              "Checked" if result["status"] == "LAB_CHECKED" else "Created"),
          say("退款风险实验台", "Refund decision lab"))
    print(say("操作页", "Open"), Path(result["page"]).as_uri() + ("#en" if en else ""))
    print(say("原交接 %d 份，%d 条不同记录。B 没遇到的重发题 %d 道。",
              "%d handoffs, %d distinct records. %d retry questions not seen by B.")
          % (counts["b"]["files"], counts["b"]["records"], n))
    if report["examples"]:
        steps = counts["b"]["questions"]
        print(say("两套本机对照规则沿原路各答 %d 步，实答相同。", "Both local controls gave identical answers over %d steps.")
              % steps)
    if n:
        slots = ", ".join(f"#{q['slots'][0]:02}" for q in report["probes"])
        print(say("事后补问", "Separate follow-up"), slots)
        print(say("只向答题方提供这份匿名题与另传的指纹。", "Give participants only this handout and a separate digest."))
        print(result["questions"], report["questions_sha256"], sep="\n")
    if received := report["received"]:
        decisions = received["decisions"]
        for item, row in zip(report["probes"], decisions, strict=True):
            print(f"#{item['slots'][0]:02}", row["action"], row["reason"])
        print(say("补答只记录下一步建议，没有追加查询。", "The new answers propose steps only. No new queries."))
    elif result.get("attach"):
        print(say("另收答卷后，再填答卷路径和指纹。", "To attach a new response, replace its path and digest."))
        print(recovery.desk_command(result["attach"], en))
    print(say("整份目录仅供复核。另存末尾的核对命令和指纹，收到文件后先核对再打开网页。",
              "Private folder. Save the command and digest separately. Verify before opening a received page."))
    print(recovery.desk_command(result["check"], en))
    if report["review"]:
        print(say("仍有待复核项。请保留原调查，勿重发。", "Review remains open. Keep the desk record. Do not retry."))
    print(say("复测重发 0 次，模型请求 0 次。", "No retries or model requests during replay."))


def stopped(result, en):
    def say(zh, english):
        return english if en else zh

    roles = {"review": say("原交接组", "Review"), "a": say("基准 A", "Baseline A"),
             "b": say("候选 B", "Candidate B"), "answers": say("补答", "Answers"),
             "bundle": say("实验目录", "Lab folder")}
    print(say("核对中止", "Check stopped"), roles.get(result["side"], ""), result["reason"])
    if result["position"]:
        print(say("第 %d 个输入目录", "Input directory %d") % result["position"])
    if result["slot"]:
        print(say("原交接第 %02d 份", "Handoff #%02d") % result["slot"])
    if result.get("answer"):
        print(say("补题第 %d 题的答复不符。", "Check the reply at question %d.") % result["answer"])
    if result.get("inspect") or result.get("recovery"):
        recovery.explain(result, en)
    elif result["reason"] == "OUTPUT_EXISTS":
        print(say("输出已存在。不要覆盖，先用原指纹核对。", "Output exists. Check it with the original digest first."))
    elif result["reason"] == "LAB_NO_QUESTIONS":
        print(say("没有需要补问的题。不要代交别组的答卷。", "No questions to attach. Do not substitute other answers."))
    elif result["side"] == "answers" or result["reason"] in ("LAB_ALREADY_ANSWERED", "LAB_ANSWERS"):
        print(say("请核对未收答的原目录、本次 questions.json 和完整有序答卷。保留原件。",
                  "Check the unanswered lab, its questions.json and the complete ordered response. Keep the originals."))
    elif result["reason"] in ("LAB_MISSING_INPUT", "LAB_UNKNOWN_DIGEST", "LAB_ROLE", "LAB_PINS",
                              "LAB_DUPLICATE", "LAB_FOLDERS", "BENCH_BASELINE"):
        print(say("需要原组、A、B 三个不同目录。按原组、A、B 的顺序填入三份独立指纹。不要从来件猜指纹。",
                  "Provide three distinct folders. Enter trusted digests in review, A, B order. Do not infer from files."))
    else:
        print(say("保留原件，核对目录、交接位置、页面和单独取得的指纹。不要重发退款。",
                  "Keep originals. Check folders, handoff positions, pages and independent digests. Do not retry."))


def detail(data, report, paper, response):
    """The browser hashes the same ordered objects as the host, including the original record."""
    records = {digest(item.record): item.record for item in data.items}
    return {"report": report, "report_sha256": digest(report), "review": data.source, "records": records,
            "paper": paper, "response": response, "a": data.a, "b": data.b}


def script():
    """Use one renderer in the local desk and in the portable document."""
    def source(name):
        return Path(__file__).with_name("refund_desk_lab" + name + ".js").read_text(encoding="utf-8")

    return source("_proof") + "\n" + source("")


def page(data, report, paper, response):
    css = Path(__file__).with_name("refund_desk_lab.css").read_text(encoding="utf-8")
    js = script() + ('\nmountLab(document.getElementById("lab"), JSON.parse(document.getElementById("trace").textContent),'
                     ' location.hash === "#en");')
    return document("退款风险实验台", "lab", css, js, detail(data, report, paper, response))


def document(title, root, css, js, model):
    """Only model varies with the input. Both offline views use the same restrictive policy."""
    def pin(text):
        return b64encode(sha256(text.encode("utf8")).digest()).decode("ascii")

    raw = canonical(model).decode().replace("<", r"\u003c")
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{pin(js)}'; style-src 'sha256-{pin(css)}'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>RunProof · {title}</title><style>{css}</style></head>
<body><div id="{root}"></div><noscript>请用终端核对原件。Use the terminal to check this folder.</noscript>
<script type="application/json" id="trace">{raw}</script><script>{js}</script></body></html>""".encode("utf8")
