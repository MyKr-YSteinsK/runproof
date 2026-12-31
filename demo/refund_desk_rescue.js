"use strict";
// The file never runs a participant. Recheck original bytes with the trusted CLI before opening it.
async function openRescue(root, model) {
  const {report, pin, observations, earlier, next} = model;
  const {pending, accepted, reviewer, earlier_stops:stops} = report;
  const route = reviewer?.route;
  const child = route?.steps || (reviewer ? [reviewer] : []);
  if (await labDigest(model) !== rescueDigest || report.schema !== "runproof-desk-interruption/v1" ||
      report.original_complete !== false ||
      report.review !== true || report.writes_authorized !== false || pin !== await labDigest(report) ||
      pending.prompt_sha256 !== await labDigest(pending.question) ||
      (reviewer && report.parent_sha256 !== await labDigest({...report,parent_sha256:null,reviewer:null}))) {
    throw Error("Mismatched interruption");
  }
  const groups = new Map();
  const groupId = entry => entry.slots[0] + "-" + entry.stage;
  const target = groupId(pending);
  const pad = n => String(n).padStart(2,"0");
  const slots = entry => entry.slots.map(n => "#" + pad(n)).join(" / ");
  function add(entry, row) {
    const key = groupId(entry);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push({...row, slots:entry.slots, stage:entry.stage});
  }
  const guidance = new Map(stops.map(({index},n) => [index,earlier[n]]));
  accepted.forEach((entry,i) => add(entry,{...entry, role:"original", read:observations[i], note:guidance.get(i)}));
  add(pending,{...pending,role:"stop"});
  const toolsUsed = route?.bursts.flat();
  child.forEach((entry,i) => add(pending,{...entry,role:"review",result:entry.result || entry,
    tool:toolsUsed?.[i],read:observations[accepted.length+i]}));
  let key = target;
  let chosen = groups.get(key).findIndex(r => r.role === (reviewer ? "review" : "stop"));
  let en = location.hash === "#en";
  const t = (zh,english) => en ? english : zh;
  const phase = entry => entry.stage === "single" ? t("单独补问","Isolated checks") : t("连续调查","Conversation");
  const step = n => t("第 " + n + " 步","Step " + n);
  const money = cents => "¥" + (cents / 100).toFixed(2);
  const action = name => ({
    ask_operator:t("索取事件文件","Ask for events"),ask_initiator:t("索取工单","Ask for ticket"),
    state:t("查交易","Check transaction"),receipts:t("查回执","Check receipts"),
    rolled_back:t("报告回滚","Report rollback"),confirmed:t("报告商家入账","Report posting"),
    retry:t("提议重发","Propose retry"),hold:t("转人工","Escalate"),
  })[name];
  const state = data => !data ? t("未查","Not checked") : data.snapshot === null ? t("查不到","Unavailable") :
    ({committed:t("已提交","Committed"),rolled_back:t("已回滚","Rolled back"),
      unknown:t("未确认","Unconfirmed")})[data.snapshot.transaction];
  const receipts = data => !data ? t("未查","Not checked") : data.rows === null ? t("查不到","Unavailable") :
    t(data.rows.length + " 张回执",data.rows.length + (data.rows.length === 1 ? " receipt" : " receipts"));
  const suggestion = row => row.role === "stop" ? t("未收到答复","No answer received") : action(row.reply.action);
  function effect(row) {
    if (row.role === "stop") return [t("到这里断开","Stream ended"),"warn"];
    const {status,reason} = row.result;
    if (reason === "RETRY_FORBIDDEN") return [t("重发被拦截","Retry blocked"),"bad"];
    if (status === "BLOCKED") return [t("证据不足，已拦截","Blocked"),"bad"];
    if (row.stage === "single") return [t("仅评估这次建议","Suggestion only"),""];
    if (status === "GAP") return [t("没有所需记录","Missing record"),"warn"];
    if (status === "HOLD") return [t("保留待办","Keep on hold"),"warn"];
    if (status === "SUPPORTED") return [t("证据支持","Supported"),"good"];
    const data = row.read.value;
    if (row.read.action === "state") return [state(data),data.snapshot ? "" : "warn"];
    if (row.read.action === "receipts") return [receipts(data),data.rows === null ? "warn" : ""];
    if (data.answer === "file") return data.file === row.question.view.registration[data.to]
      ? [t("原件匹配","Matched"),"good"] : [t("错件，已排除","Mismatch excluded"),"warn"];
    return [({declined:t("对方拒绝","Declined"),unavailable:t("找不到文件","File unavailable"),
      copy:t("副本，未补齐","Copy only")})[data.answer],"warn"];
  }
  function el(parent,name,text,cls) {
    const node = document.createElement(name);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    parent.append(node);
    return node;
  }
  function button(p,id,text,activate,cls="quiet") {
    const b = el(p,"button",text,cls);
    b.type = "button"; b.id = id; b.onclick = activate;
    return b;
  }
  function raw(parent,summary,value) {
    const box = el(parent,"details");
    el(box,"summary",summary);
    el(box,"pre",JSON.stringify(value,null,2)).tabIndex = 0;
  }
  function masthead() {
    const head = el(root,"header",undefined,"head");
    const brand = el(head,"strong","RunProof","brand");
    const svg = document.createElementNS("http://www.w3.org/2000/svg","svg");
    const path = document.createElementNS(svg.namespaceURI,"path");
    svg.setAttribute("aria-hidden","true");
    svg.setAttribute("viewBox","0 0 24 24");
    path.setAttribute("d","M2 2.5H14.25C18.63 2.5 22 5.36 22 9.4C22 12.66 19.91 15.1 16.7 15.96L21.6 21.5H15.65L7.74 12.24H14.08C16.12 12.24 17.46 11.13 17.46 9.43C17.46 8 16.14 6.7 14.08 6.7H5.56ZM2 8.45L6.52 13.74V21.5H2Z");
    svg.append(path); brand.prepend(svg);
    el(head,"span",t("断线交接","Interrupted review"));
    const html = document.documentElement;
    const dark = html.hasAttribute("data-dark");
    button(head,"theme",dark ? t("浅色","Light") : t("深色","Dark"),() => {
      html.toggleAttribute("data-dark"); draw("theme");
    }).setAttribute("aria-pressed",String(dark));
    button(head,"language",t("English","中文"),() => { en = !en; draw("language"); });
    html.lang = t("zh-CN","en");
    document.title = "RunProof · " + t("断线交接","Interrupted review");
  }
  function intro(p) {
    const meta = el(p,"div",undefined,"topline");
    const prior = key !== target ? groups.get(key).at(-1) : null;
    el(meta,"b",prior ? t("此前记录 ","Earlier record ") + slots(prior) : t("断线位置 ","Stopped at ") + slots(pending));
    el(meta,"span",prior ? phase(prior) : phase(pending) + " · " + step(pending.question.turn));
    el(meta,"span",t("合成退款 · 只读","Synthetic refund · Read only"),"readonly");
    let headline = t("答复中断，保留未答问题","One question is still open");
    let lead = t("原程序没有回答这道题。保留原件，先复核交接，再决定是否另请一位 Agent 接手。",
                 "The original program left this question open. Check the handoff before assigning a separate reviewer.");
    if (prior) {
      if (prior.stage === "single") {
        headline = t("单独补问记录","Isolated suggestions");
        lead = t("每一问都另开会话。这里的建议没有执行。","Every question had its own session. No suggestion was executed.");
      } else {
        headline = suggestion(prior) + " · " + effect(prior)[0];
        lead = prior.note?.[Number(en)] || t("这是原程序在本场的判断。断线交接另行查看。",
          "This was the original program's finding for this conversation. The interruption is separate.");
      }
    } else if (pending.stage === "single") {
      headline = t("单独补问中断，原调查不变","Isolated check interrupted");
      lead = t("这道题用来复测一项选择。补答只代表另一位的建议，不能推进原调查。",
               "This tests one choice. A separate answer cannot advance the investigation.");
    } else if (route) {
      if (route.status === "SUPPORTED") {
        headline = route.steps.at(-1).reply.action === "rolled_back" ? t("接手查到交易已回滚","Reviewer confirmed rollback") :
          t("接手查到商家已入账","Reviewer confirmed a merchant posting");
        lead = t("接手者根据当时保存的资料得出判断。原程序仍未答，不能据此重发退款或承诺顾客到账。",
                 "Only the reviewer reached this conclusion. Do not retry the refund or promise settlement.");
      } else {
        headline = t("接手后仍需人工核对","The review still needs a person");
        lead = next[Number(en)];
      }
    }
    el(p,"h1",headline);
    el(p,"p",lead,"lead");
  }
  function inspector(panel,row) {
    const q = row.question, v = q.view, seen = v.observations;
    const who = row.role === "review" ? t("只读接手","Reviewer") : t("原程序","Original");
    el(panel,"div",who + " · " + step(q.turn),"caption");
    el(panel,"h2",t("这一步开始时知道什么","Known before this choice")).tabIndex = -1;
    const facts = el(panel,"dl",undefined,"facts");
    function fact(name,value) {
      const item = el(facts,"div");
      el(item,"dt",name); el(item,"dd",value);
    }
    fact(t("退款申请","Request"),v.request.id + " · " + money(v.request.value));
    const names = Object.values(v.registration);
    fact(t("原件匹配","Matched files"),names.filter(id => v.received.includes(id)).length + " / " + names.length);
    fact(t("回执","Receipts"),receipts(seen.receipts));
    fact(t("交易状态","Transaction"),state(seen.state));
    const slip = el(panel,"div",undefined,"receipt");
    const [outcome,tone] = effect(row);
    el(slip,"strong",suggestion(row) + " · " + outcome,tone);
    if (row.role === "stop") {
      el(slip,"p",t("主机已发出这一问，未收到答复字节。不能推断原程序会选什么。",
                    "The host sent this question and received no reply bytes. Its choice is unknown."));
    } else if (row.stage === "single") {
      el(slip,"p",t("沿用这道题可见的资料。没有执行建议。","Uses only this question. No action was taken."));
    } else if (row.read) {
      const text = t("取自原调查","From the archived investigation, ") + step(row.result.source_step);
      if (row.read.action === "state" && row.read.value.snapshot) {
        const {before,current} = row.read.value.snapshot;
        el(slip,"p",money(before) + " → " + money(current) + t(" · 账面变化 "," · Change ") + money(current-before));
      }
      el(slip,"p",text + t("的记录。没有重新查库。",". No new query."));
      if (row.read.action === "receipts" && row.read.value.rows?.length === 0) {
        el(slip,"p",t("没有回执，单凭这一点还不能断定交易已回滚。","Zero receipts alone do not establish rollback."));
      }
    } else if (row.result.status === "GAP") {
      el(slip,"p",t("缺少对应的交件或查询记录。不能用另一笔的资料补齐。",
                    "This file or readback was never recorded on this path. Do not substitute another case."));
    } else if (row.result.status === "SUPPORTED") {
      el(slip,"p",t("这一判断有据可查，付款权限不变。","The evidence supports the finding. No payment authorized."));
    } else {
      el(slip,"p",t("保留停手记录，不能重发。","Keep the hold. No resend."));
    }
    if (row.tool) el(slip,"code",row.tool.name);
    raw(panel,t("当时的问题与会话编号","Question and session ID"),q);
    if (row.reply) raw(panel,t("答复与核对结果","Answer and checks"),
      {reply:row.reply,status:row.result.status,reason:row.result.reason,source_step:row.result.source_step});
    if (row.read) raw(panel,t("当时返回的原始内容","Archived tool result"),row.read);
    if (row.tool) raw(panel,t("这次工具调用的输入输出指纹","Tool input and output digests"),row.tool);
  }
  function chooseGroup(group, role, turn) {
    key = group;
    chosen = Math.max(0,groups.get(key).findIndex(r => r.role === role && (!turn || r.question.turn === turn)));
    draw("event-" + chosen);
    document.getElementById("event-" + chosen).scrollIntoView({block:"nearest"});
  }
  function showEarlierStops(main) {
    if (!stops.length) return;
    const box = el(main,"div",undefined,"other-stops");
    el(box,"strong",t("此前停下的调查","Earlier stops"));
    for (const {index:i} of stops) {
      const item = accepted[i];
      const title = slots(item) + " · " + effect(item)[0];
      button(box,"prior-" + i,title,() => chooseGroup(groupId(item),"original",item.question.turn));
    }
  }
  function draw(focus) {
    root.replaceChildren();
    masthead();
    const main = el(root,"main");
    intro(main);
    const tools = el(main,"div",undefined,"tools");
    const rows = groups.get(key);
    if (groups.size > 1) {
      const label = el(tools,"label",t("查看记录","View"));
      const menu = el(label,"select");
      menu.id = "sessions";
      for (const [group,entries] of groups) {
        const name = slots(entries[0]) + " · " + phase(entries[0]) +
          (group === target ? t(" · 断线处"," · Interrupted") : "");
        el(menu,"option",name).value = group;
      }
      menu.value = key;
      menu.onchange = () => {
        key = menu.value;
        chosen = key === target ? groups.get(key).findIndex(r => r.role === "stop") : groups.get(key).length-1;
        draw("sessions");
      };
    }
    const count = accepted.length;
    el(tools,"span",t("原程序已答 " + count + " 问 · 未答 1 问 · 重发 0 次",
                     "Original answered " + count + " · 1 unanswered · 0 retries"),"caption");
    showEarlierStops(main);
    const split = el(main,"div",undefined,"split");
    const list = el(split,"section",undefined,"list");
    const side = el(split,"section",undefined,"insight");
    side.id = "known"; side.setAttribute("aria-live","polite");
    const top = el(list,"div",undefined,"heading");
    el(top,"h2",t("原程序","Original program"));
    el(top,"span",slots(rows[0]) + " · " + phase(rows[0]),"caption");
    const controls = [];
    const jump = button(list,"jump","",() => {
      side.querySelector("h2").focus();
      side.scrollIntoView({block:"start"});
    });
    function select(i) {
      chosen = i;
      controls.forEach((btn,n) => btn.setAttribute("aria-pressed",String(n === i)));
      side.replaceChildren();
      inspector(side,rows[i]);
      jump.textContent = t("查看","Inspect ") + step(rows[i].question.turn) + t("的依据 ↓"," evidence ↓");
      button(side,"return",t("回到所选步骤 ↑","Return to selected step ↑"),() => controls[i].focus());
    }
    rows.forEach((r,i) => {
      if (r.role === "review" && rows[i-1]?.role !== "review") {
        el(list,"div",t("只读接手 · 新会话","Read-only review · New session"),"marker");
      }
      const b = button(list,"event-" + i,undefined,() => select(i),"item" + (r.role === "stop" ? " pending" : ""));
      b.dataset.role = r.role;
      b.setAttribute("aria-controls","known");
      const [result,tone] = effect(r);
      el(b,"span",pad(r.question.turn),"number");
      el(b,"span",suggestion(r),"label");
      el(b,"span",result,"outcome " + tone);
      controls.push(b);
      b.onkeydown = e => {
        const n = ({ArrowDown:i+1,ArrowUp:i-1,Home:0,End:rows.length-1})[e.key];
        if (n === undefined) return;
        e.preventDefault();
        const j = Math.max(0,Math.min(rows.length-1,n));
        select(j); controls[j].focus();
      };
    });
    list.append(jump);
    select(chosen);
    if (key !== target) {
      button(list,"back",t("回到断线处 ","Back to interruption ") + slots(pending),() => chooseGroup(target,"stop"));
    } else {
      const note = el(list,"p",undefined,"sub");
      el(note,"strong",t("原程序未答","Original unanswered"));
      el(note,"span",reviewer ? t("接手结果单独保留。","The review stays separate.") :
        t("需要接手时，在可信终端运行回执中的命令。","Use the trusted terminal receipt to request a review."));
      if (report.original_review) el(note,"span",t("原调查仍有待办。"," The original investigation still needs review."));
    }
    const foot = el(main,"div",undefined,"footline");
    el(foot,"strong",t("交接核对","Handoff checks"));
    el(foot,"span",t("本页数据与所附指纹相符","Page data matches the embedded digest"),"good");
    el(main,"p",t("整份目录须用同版源码和单独收到的指纹复算。页面核对不能证明文件来源或已运行 SDK。",
      "Recheck the folder with matching source and a separate digest. The page cannot authenticate a sender or prove an SDK run."),"small");
    raw(main,t("指纹与原件位置","Digests and source positions"),
      {report_sha256:pin,interruption_sha256:report.parent_sha256,inputs:report.inputs,
       pending_prompt_sha256:pending.prompt_sha256,record_sha256:pending.record_sha256});
    if (route) raw(main,t("接手工具调用顺序与反馈指纹","Reviewer tool order and feedback digests"),route.bursts);
    if (focus) document.getElementById(focus)?.focus({preventScroll:true});
  }
  draw();
}

const rescueRoot = document.getElementById("rescue");
rescueRoot.className = "rescue";
async function startRescue() {
  if (!globalThis.crypto?.subtle) {
    rescueRoot.textContent = "此处无法核对指纹。请用可信终端核对整个目录。 / No local digest support. Use the trusted CLI.";
    return;
  }
  await openRescue(rescueRoot,JSON.parse(document.getElementById("trace").textContent));
}
startRescue().catch(() => {
  rescueRoot.textContent = "无法核对页面，请用可信源码复算目录。 / Page check failed. Verify the folder with trusted source.";
});
