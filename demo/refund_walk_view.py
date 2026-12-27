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
    if code in ("NO_NEW_STEP", "DIVERGED_ROUTE", "OTHER_ROUTE", "FINISHED_ROUTE"):
        say("只能续接未完成的同一题，原步骤和选择来源应完整保留。换题或重置后请单独核对。",
            "Extend an unfinished route without changing any prior step or source. Check a reset separately.")
    elif result["stage"] == "answer":
        say("请核对当前题目和答复文件各自的指纹。",
            "Check the separate digests of the current question and its reply.")
    elif result["stage"] in ("transfer", "originals") or code.startswith("TRANSFER_"):
        say("交班材料不符。向原交班人核对文件、单独留存的指纹和源码版本。不要重跑退款。",
            "Confirm the file, separate digest and source version with the sender. Do not resend.")
    elif code == "WALK_TEMPLATE":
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


# Only a receiving host adds this view. The originally sealed practice page remains byte-identical.
RESUME = """
<script>
{
  const saved=@@RESUME@@, initial=saved.record;
  const checked=record(initial.round-1,initial.steps);
  require(new TextDecoder().decode(encode(checked))===new TextDecoder().decode(encode(initial)));
  round=checked.round-1;moves=checked.steps.slice();
  const showHandover=()=>{
    const step=el("stage"), note=node("section","notice"+(saved.action==="retry"?" warn":""));
    note.id="received";
    note.style.marginBottom="1rem";
    const caption=t("已接班 · 练习 "+(round+1)+" · 恢复 "+moves.length+" 步",
                    "Handover · Round "+(round+1)+" · "+moves.length+(moves.length===1?" step":" steps")+" restored");
    note.append(node("strong","",caption));
    if(saved.action){
      note.append(node("p","",t("外部程序的单步建议 · ","Outside suggestion · ")+label("actions",saved.action)));
      note.append(node("p","",t("尚未采用。点具体动作自己选。“请程序走一步”仍用原练习的答复。",
                                "No action taken. Choose an action yourself. “Delegate one step” uses the original adviser.")));
    }else if(!initial.outcome){
      note.append(node("p","",t("继续查这笔。离开前下载新进度。","Continue this route. Save the next record before leaving.")));
    }else{
      note.append(node("p","",t("这份调查已结束。再试会另起一轮。","This route is complete. Trying again starts a separate route.")));
    }
    step.closest("section").prepend(note);
  };
  const equal=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
  let active=true;
  function markHistory(){
    if(en&&moves.length===1){
      const count=document.querySelector("#history .meta");
      if(count)count.textContent="1 step";
      if(el("loaded"))text("loaded","Record checked. Loaded 1 step.");
    }
    if(!active)return;
    text("verifyHint",t("本页只查步骤。交班文件和后续进度请用 receive 复核。练习指纹",
                        "This page checks steps only. Use receive for the transfer and later progress. Practice digest"));
    const advanced=moves.length>initial.steps.length;
    text("saveInfo",advanced
      ?t("把新记录和指纹分别交给持有同一份交班文件的人。用 receive 加 --progress 核对。",
         "Send this record and its digest separately to the same file holder. Check with receive --progress.")
      :t("你拿到的交班文件已含这些步骤。下载只保存记录，请另存交班文件和指纹。",
         "The transfer already contains these steps. This download saves only the record. Keep the transfer and digest."));
    const rows=document.querySelectorAll("#history li h3");
    for(let i=0;i<initial.steps.length&&i<rows.length;i++){
      rows[i].prepend(t("交班前 · ","Before handover · "));
    }
    if(moves.length!==initial.steps.length)return;
    const latest=el("latest")?.querySelector("strong"), last=initial.steps.at(-1);
    if(latest&&last?.source==="manual")latest.textContent=t("手动选择 · ","Manual · ")+label("actions",last.action);
    const hint=document.querySelector("#board .hint small");
    if(hint&&saved.action)hint.textContent=t("使用原练习的答复","Uses the original adviser");
    showHandover();
  }
  const stop=()=>{active=false};
  el("reset").addEventListener("click",stop);
  el("board").addEventListener("change",stop);
  el("board").addEventListener("click",event=>{if(el("original")&&event.target.closest("button"))stop()},true);
  draw();markHistory();
  new MutationObserver(()=>{
    if(round!==initial.round-1||!equal(moves.slice(0,initial.steps.length),checked.steps.slice(0,initial.steps.length)))stop();
    markHistory();
  }).observe(el("board"),{childList:true});
}
</script>
"""


def resume(doc, graph, progress, action):
    html = render(doc, graph).decode()
    need(html.count("</body>") == 1, "WALK_TEMPLATE")
    data = canonical({"record": progress, "action": action}).decode()
    script = RESUME.replace("@@RESUME@@", data.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026"))
    return html.replace("</body>", script + "</body>").encode()


def show_transfer(result, say, english):
    progress = result["progress"]
    if result["status"] == "TRANSFER_SAVED":
        say("已保存交班文件。只交给能查看整场原件的复核人，指纹从另一条可信渠道发送。",
            "Give this file only to a reviewer trusted with all originals. Send its digest separately.")
        print(result["file"], result["sha256"], sep="\n")
        say("接班人用 receive 核对并继续。当时未查清的仍须停手。",
            "Use receive to check and resume. Unresolved effects remain on hold.")
        return
    say("原案、练习与步骤核对通过。打开地址接手。", "Case, practice and steps checked. Open this address to resume.")
    print(Path(result["html"]).as_uri() + ("#en" if english else ""))
    steps = progress["steps"]
    unit = "step" if steps == 1 else "steps"
    say(f"已恢复第 {progress['round']} 题的 {steps} 步。", f"Restored {steps} {unit} of round {progress['round']}.")
    if result["question"]:
        say("尚未处置。只想请外部程序建议一步时，只给它这份题目和指纹。",
            "No decision yet. Only this question and digest may go to the outside adviser.")
        print(result["question"], result["question_sha256"], sep="\n")
        if result["suggestion"]:
            say("外部建议，尚未采用", "Outside suggestion, not applied")
            say(*consult.ACTIONS[result["suggestion"]])
    else:
        describe(progress, say)
        matched = result["handoff"]
        say("这一笔的原调查与指纹。后来的材料不改变当时的判断。",
            "This request's original investigation and digest. Later evidence does not change the earlier ruling.")
        print(matched["request"], Path(matched["html"]).as_uri(), matched["case_sha256"], sep="\n")
    say("继续交班时保留这一份和它的指纹。只交给能查看整场原件的人。",
        "Keep this file and digest for the next shift. It contains the full originals.")
    print(result["file"], result["sha256"], sep="\n")
