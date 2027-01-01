"use strict";

// Earlier receipts use only the state visible at that point. The queue always shows the current state.
async function showFollow(root) {
  const data = JSON.parse(document.getElementById("trace").textContent);
  const {report, report_sha256: pin, words, answers, steps} = data;
  if (await labDigest(data) !== followDigest || await labDigest(report) !== pin ||
      report.schema !== "runproof-desk-follow/v1" || !report.synthetic || report.provider_requests ||
      report.refund_attempts || report.writes_authorized || report.pickup_authorized ||
      report.holder_access_verified || report.customer_settlement_verified) throw Error("Follow");

  const {timeline, questions, queue, outlook, interrupted} = report;
  const html = document.documentElement;
  html.toggleAttribute("data-dark", matchMedia("(prefers-color-scheme:dark)").matches);
  let en = location.hash === "#en", selected = timeline.length - 1;
  const t = (zh, english) => en ? english : zh;
  const word = key => words[key][+en];
  const status = key => answers[key][+en];
  const pad = n => String(n).padStart(2,"0");
  const file = n => "#" + pad(n);
  const slots = list => list.map(file).join(" · ");
  const step = n => t("第 " + n + " 步","Step " + n);
  const request = row => !row.turn ? t("登记 ","Intake ") + file(row.slots[0]) :
    t("申请 ","Request ") + pad(row.turn) + (queue.some(g => g.turn === row.turn &&
      g.case_sha256 !== row.case_sha256) ? " / " + row.case_sha256.slice(0,10) : "");
  const label = q => request(q) + " · " + step(q.step) + " · " + word(q.owner);
  const next = state => state.suggestion ? label(state.suggestion) : word(state.priority.proposal);
  const candidates = state => {
    const {one,two} = state.priority.input;
    return t("候选中差一件 " + one + " · 差两件 " + two,
      "Eligible with one missing " + one + " · Two missing " + two);
  };
  const receipt = i => t("收件 ","Receipt ") + pad(i + 1);
  const tag = code => code === "MATCH" || code === "confirmed" ? "good" :
    ["MISMATCH","DISPUTED","CONFLICT","DECLINED"].includes(code) ? "danger" : "text";
  const add = (node, tag, cls, ...items) => {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    el.append(...items);
    node.append(el);
    return el;
  };
  function control(node, id, text, click, pressed) {
    const button = add(node,"button","",text);
    button.id = id;
    button.type = "button";
    button.onclick = click;
    if (pressed !== undefined) button.setAttribute("aria-pressed", String(pressed));
    return button;
  }
  function header(page) {
    const bar = add(page,"header","sh-top");
    const logo = add(bar,"strong","sh-logo");
    const svg = document.createElementNS("http://www.w3.org/2000/svg","svg");
    svg.setAttribute("viewBox","0 0 24 24");
    svg.setAttribute("aria-hidden","true");
    const path = document.createElementNS(svg.namespaceURI,"path");
    path.setAttribute("d","M2 2.5H14.25C18.63 2.5 22 5.36 22 9.4C22 12.66 19.91 15.1 16.7 15.96L21.6 21.5H14.08L7.74 12.24H14.08C16.12 12.24 17.46 11.13 17.46 9.43C17.46 8 16.14 6.7 14.08 6.7H5.56ZM2 8.45L6.52 13.74V21.5H2Z");
    svg.append(path);
    logo.append(svg,"RunProof");
    add(bar,"span","sh-name",t("退款调查 / 续查交接","Refunds / Later handoffs"));
    control(bar,"tone",html.hasAttribute("data-dark") ? t("浅色","Light") : t("深色","Dark"), () => {
      html.toggleAttribute("data-dark");
      draw("tone");
    });
    control(bar,"language",t("English","中文"),()=>{
      en = !en;
      location.hash = en ? "en" : "zh";
      draw("language");
    });
  }

  function overview(page) {
    const lead = add(page,"section","fl-overview");
    const title = add(lead,"div","");
    add(title,"p","sh-crumb",t("合成练习 / 最新待办","Synthetic exercise / Current queue"));
    const last = timeline.at(-1);
    const heading = last.after.merchant === last.before.merchant
      ? request(last) + " · " + word(last.relation)
      : request(last) + " · " + word(last.after.merchant);
    add(title,"h1","",heading);
    const open = questions.filter(q => q.status === "WAITING").length;
    add(title,"p","fl-caption",t("仍有 " + open + " 个原件问题待答。","Open file requests: " + open + ". ") +
      t("按本地收件顺序查看变化，不能据此判断哪份更新。",
        "Receipt order is local. It cannot establish freshness."));
    const stats = add(lead,"dl","fl-stats");
    for (const [name,n] of [[t("商家待查","Unresolved"),outlook.unresolved],
      [t("异常待追","Trace"),outlook.trace],[t("同问不同答","Disputed"),outlook.differences]]) {
      const group = add(stats,"div","");
      add(group,"dt","",name);
      add(group,"dd","",String(n));
    }
    const band = add(page,"div","fl-next");
    add(band,"strong","",t("Agent 当前建议","Current agent advice"));
    add(band,"span","",next(outlook));
    if (report.suggested_slot) add(band,"code","",file(report.suggested_slot));
    add(band,"span","fl-count",candidates(outlook));
    if (interrupted) add(page,"p","fl-warn",t("原程序仍有未答问题","Unanswered agent question") +
      " · " + slots(interrupted.slots) + " · " + step(interrupted.step));
    for (const item of report.unconfirmed)
      add(page,"p","fl-warn",t("原报告 ","Contribution ") + pad(item.part) + " · " + request(item) +
        " · " + file(item.origin_slot) + " · " + word(item.owner) + " · " + word("UNCONFIRMED"));
  }

  function navigation(parent) {
    const nav = add(parent,"nav","fl-nav");
    nav.setAttribute("aria-label",t("收件顺序","Receipt order"));
    add(nav,"h2","",t("收件记录","Receipts"));
    timeline.forEach((event,i) => {
      const id = "receipt-" + i;
      const item = control(nav,id,"",() => { selected = i; draw(id); },i === selected);
      item.setAttribute("aria-controls","impact");
      add(item,"span","fl-number",pad(i+1));
      const name = add(item,"span","");
      add(name,"strong","",request(event));
      add(name,"span","",word(event.relation));
      add(item,"code","",file(event.slot));
      item.onkeydown = e => {
        const moves = {ArrowUp:i-1,ArrowDown:i+1,Home:0,End:timeline.length-1};
        if (!Object.hasOwn(moves,e.key)) return;
        e.preventDefault();
        selected = Math.min(timeline.length-1,Math.max(0,moves[e.key]));
        draw("receipt-" + selected);
        document.activeElement.scrollIntoView({block:"nearest"});
      };
    });
  }

  function fact(parent, name, value, tone = "text") {
    const section = add(parent,"div","fl-fact");
    add(section,"dt","",name);
    add(section,"dd","fl-" + tone,value);
    return section;
  }

  function impact(parent) {
    const event = timeline[selected];
    const previous = selected ? timeline[selected-1].outlook : report.original;
    const row = report.rows.find(r => r.slots.includes(event.slot));
    const panel = add(parent,"section","fl-panel");
    panel.id = "impact";
    panel.setAttribute("aria-live","polite");
    panel.setAttribute("aria-atomic","true");
    const top = add(panel,"div","fl-line");
    add(top,"h2","",receipt(selected) + "  /  " + request(event));
    add(top,"code","",file(event.slot) + " · " + event.request);
    add(panel,"p","fl-caption",word(event.relation));
    const facts = add(panel,"dl","fl-facts");
    const merchant = event.after.merchant;
    const account = fact(facts,t("当时的商家结果","Merchant outcome then"),word(merchant),tag(merchant));
    add(account,"dd","fl-caption",t("收件前","Previously") + " · " + word(event.before.merchant));
    const path = event.focus || event.replies.at(-1)?.path;
    if (path) {
      const q = questions.find(question => question.path === path);
      const link = event.replies.find(reply => reply.path === path);
      const answer = link?.status || "WAITING";
      const replied = fact(facts,event.focus ? t("上次建议的原问","Previous suggested question") :
        t("这份交接涉及的原问","Earlier question addressed"),status(answer),tag(answer));
      add(replied,"dd","fl-caption",label(q) + " · " + slots(event.focus ? event.focus_slots : link.slots));
    } else {
      fact(facts,t("接上待答问题","Answered open questions"),event.answered_slots.length
        ? slots(event.answered_slots) : t("没有新答复","No new answer"));
    }
    const trace = add(panel,"ol","fl-trace");
    trace.setAttribute("aria-label",t("这份交接记录的调查步骤","Steps recorded in this handoff"));
    row.evidence.forEach((e,i) => {
      const li = add(trace,"li",["state","receipts"].includes(e.action) ? "fl-read" : "");
      add(li,"span","",step(e.step));
      add(li,"span","",steps[row.record_sha256][i][+en]);
    });
    const reasoning = add(panel,"dl","fl-change");
    fact(reasoning,t("收件前建议","Prior advice"),next(previous));
    fact(reasoning,t("收件后建议","Advice after receipt"),next(event.outlook));
    if (event.answered_slots.length) fact(reasoning,t("接上待答问题","Answered open questions"),slots(event.answered_slots));
    for (const link of event.replies) {
      const q = questions.find(row => row.path === link.path);
      fact(reasoning,slots(link.slots) + " · " + step(q.step),status(link.outcome) +
        (link.status === "DISPUTED" ? " · " + status(link.status) : ""));
    }
    const info = add(panel,"details","fl-source");
    info.id = "source-" + selected;
    add(info,"summary","",t("核对本次文件与前后报告","Inspect file and report digests"));
    const pins = add(info,"dl","");
    fact(pins,t("完整交接","Handoff"),event.handoff_sha256);
    fact(pins,t("调查记录","Record"),row.record_sha256);
    fact(pins,t("收件前报告","Before"),event.previous_sha256);
    fact(pins,t("收件后报告","After"),timeline[selected+1]?.previous_sha256 || pin);
    fact(pins,t("原案","Original case"),event.case_sha256);
    for (const e of row.evidence)
      fact(pins,step(e.step) + t(" · 提问"," · Prompt"),e.prompt_sha256);
    for (const issue of row.issues.filter(item => item.code === "MISMATCH")) {
      fact(pins,step(issue.step),status("MISMATCH") +
        (issue.corrected_at ? t("，补对于"," · Corrected at ") + step(issue.corrected_at) : ""));
    }
  }

  function remaining(page) {
    const section = add(page,"section","fl-remaining");
    add(section,"h2","",t("当前每笔还要查什么","What still needs attention"));
    for (const [i,group] of queue.entries()) {
      const row = add(section,"article","fl-request");
      const identity = add(row,"div","");
      add(identity,"h3","",request(group));
      add(identity,"code","",group.request || slots(group.slots));
      if (group.amount_fen != null) add(identity,"p","fl-caption",t("申请金额 ","Requested ") +
        "¥" + (group.amount_fen / 100).toFixed(2));
      const body = add(row,"div","");
      add(body,"strong","fl-" + tag(group.merchant),word(group.merchant || group.state));
      if (report.options[i].reason === "CHECK_HOLDER")
        add(body,"p","fl-warn",word("CHECK_HOLDER"));
      for (const task of group.tasks) {
        add(body,"p","",word(task.owner) + " · " + word(task.code) + " " + slots(task.slots));
      }
      const entries = questions.filter(q => q.slots.some(n => group.slots.includes(n)));
      for (const q of entries) {
        const block = add(body,"div","fl-answer");
        add(block,"span","",slots(q.slots) + " · " + step(q.step) + " · " + word(q.owner));
        add(block,"strong","fl-" + tag(q.status),status(q.status));
        for (const a of q.answers) add(block,"span","",slots(a.slots) + " " + status(a.outcome));
      }
      const proof = add(body,"details","fl-source");
      proof.id = "proof-" + i;
      add(proof,"summary","",t("查看原问和账目依据","Show questions and ledger evidence"));
      const facts = add(proof,"dl","");
      fact(facts,t("原案","Original case"),group.case_sha256);
      for (const q of entries) fact(facts,slots(q.slots) + " · " + step(q.step),q.question);
      for (const support of group.support)
        fact(facts,slots(support.slots) + " · " + step(support.step),word(support.decision));
      if (!group.support.length)
        add(proof,"p","",t("没有能确认商家结果的证据。","No evidence establishes a merchant outcome."));
    }
  }

  function verifyFolder(foot) {
    // Show only a portable, read-only command. Never interpolate a sender's path.
    if (location.protocol !== "file:" || location.hostname) return;
    const path = decodeURIComponent(location.pathname).split("/");
    const start = path.lastIndexOf(".local");
    const names = path.slice(start,-1);
    if (start < 0 || names.length < 2 || path.at(-1) !== "index.html" ||
        names.some(name => !/^[- A-Za-z0-9._\u3400-\u9fff]+$/.test(name) || /^\.{1,2}$/.test(name))) return;
    const block = add(foot,"div","fl-command");
    const command = "python -E -S -B -X utf8 -m demo.refund_walk desk-shift --check '" +
      names.join("/") + "' " + pin + (en ? " --en" : "");
    const value = add(block,"code","",command);
    control(block,"copy",t("复制复核命令","Copy check"),async event => {
      const button = event.currentTarget;
      try {
        await navigator.clipboard.writeText(command);
        button.textContent = t("已复制","Copied");
      } catch {
        const range = document.createRange();
        range.selectNodeContents(value);
        const selected = window.getSelection();
        selected.removeAllRanges();
        selected.addRange(range);
        button.textContent = t("请手动复制","Copy manually");
      }
    });
  }

  function draw(focus) {
    const opened = [...root.querySelectorAll("details[open]")].map(d => d.id);
    html.lang = en ? "en" : "zh-CN";
    document.title = t("续查交接","Later handoffs") + " · RunProof";
    const page = document.createElement("main");
    page.className = "sh-page";
    header(page);
    overview(page);
    const grid = add(page,"div","fl-grid");
    navigation(grid);
    impact(grid);
    remaining(page);
    const foot = add(page,"section","fl-end");
    add(foot,"strong","",report.review ? t("仍需复核","Review required") : t("没有待查标记","No review flag"));
    add(foot,"p","",t("本页只核对内嵌内容。请使用 desk-shift --check 和另存的指纹核对完整目录。未取件，未重发。不能证明顾客已到账、签发人或材料齐全。",
      "This page checks its embedded content only. Use desk-shift --check and a separately held digest to verify the folder. No pickup or retry. Customer settlement, issuer and completeness remain unverified."));
    add(foot,"code","","SHA-256  " + pin);
    verifyFolder(foot);
    add(foot,"a","",t("核对后查看最初的合并报告","Inspect the initial combined report after verification")).href =
      "before/index.html" + (en ? "#en" : "");
    root.replaceChildren(page);
    for (const id of opened) {
      const details = document.getElementById(id);
      if (details) details.open = true;
    }
    if (focus) document.getElementById(focus).focus({preventScroll:true});
  }
  draw();
}
const followRoot = document.getElementById("follow");
showFollow(followRoot).catch(() => {
  followRoot.textContent = location.hash === "#en" ?
    "Cannot verify this page. Run desk-shift --check with the complete folder and independent digest." :
    "本页未能通过核对。请使用 desk-shift --check、完整目录和独立指纹复算。";
});
