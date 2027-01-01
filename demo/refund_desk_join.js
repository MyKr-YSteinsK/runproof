"use strict";
// Only render the host's sealed comparisons. Changing a view never changes the full-set decision.
async function showJoin(root) {
  const data = JSON.parse(document.getElementById("trace").textContent);
  const {report, before, words, report_sha256: pin} = data;
  if (await labDigest(data) !== joinDigest || await labDigest(report) !== pin ||
      await labDigest(before) !== report.before_sha256 || report.schema !== "runproof-desk-join/v1" ||
      !report.synthetic || report.writes_authorized || report.pickup_authorized || report.holder_access_verified ||
      report.provider_requests || report.refund_attempts || report.customer_settlement_verified) throw Error("Join");
  const {outlook, original, receipts, interrupted, queue, suggested_slot: slot} = report;
  const html = document.documentElement;
  html.toggleAttribute("data-dark", matchMedia("(prefers-color-scheme:dark)").matches);
  let en = location.hash === "#en", compare = 0;
  const t = (zh, english) => en ? english : zh;
  const word = key => words[key][+en];
  const pad = n => String(n).padStart(2,"0");
  const file = n => "#" + pad(n);
  const slots = list => list.map(file).join(" · ");
  const step = n => t("第 " + n + " 步","Step " + n);
  const name = o => o === "operator" ? t("事件文件","event log") : t("工单","ticket");
  const label = q => q.turn ? t("申请 ","Request ") + pad(q.turn) +
    (queue.some(g=>g.turn===q.turn && g.case_sha256!==q.case_sha256) ? " / " + q.case_sha256.slice(0,10) : "")
    : t("登记 ","Intake ") + file(q.slots[0]);
  const summary = o => o.suggestion ? label(o.suggestion) + "\n" + name(o.suggestion.owner) : word(o.priority.proposal);
  const part = n => t("报告 ","Report ") + pad(n);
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
    add(bar,"span","sh-name",t("退款调查 / 合并交接","Refunds / Combined shift"));
    control(bar,"tone",html.hasAttribute("data-dark") ? t("浅色","Light") : t("深色","Dark"), () => {
      html.toggleAttribute("data-dark");
      draw("tone");
    });
    control(bar,"language",t("English","中文"),()=>{
      en = !en;
      location.hash = en ? "en" : "zh";
      draw("language");
    });
    const lead = add(page,"section","sh-lead");
    const left = add(lead,"div","");
    add(left,"span","sh-crumb",t("合成练习 / 按全部报告给出的 Agent 建议","Synthetic exercise / Agent suggestion with all reports"));
    const target = outlook.suggestion;
    add(left,"h1","",target ? label(target) + t(" · 核对"," · Check the ") + name(target.owner) : summary(outlook));
    const subtitle = add(left,"p","",target ? [word(target.owner),step(target.step),file(slot)].join(" · ") :
      t("先看下方每笔申请的待查事项，保留已有进度。","Review the outstanding tasks below. Preserve the existing records."));
    if (target) add(subtitle,"code","jn-origin",target.request);
    const right = add(lead,"div","sh-load");
    add(right,"strong","",t("商家交易待查","Unresolved merchant outcomes"));
    add(right,"div","jn-change",String(original.unresolved)," → ",String(outlook.unresolved));
    add(right,"p","",t("账已清仍须追查 ","Known with issues ") + outlook.trace + t(" 笔",""));
    const strip = add(page,"div","jn-strip");
    add(strip,"span","",t("只读复核 · 未取件，未重发。商家入账不能证明顾客到账。",
      "Read-only. No pickup or retry. A merchant posting does not prove customer settlement."));
    add(strip,"a","",t("原清单 ↗","Original shift ↗")).href = "before/index.html" + (en ? "#en" : "");
    const pending = receipts.flatMap((r,i)=>r.kind === "UNCONFIRMED" ? [part(i+1) + " · " + label(r)] : []);
    if (pending.length) add(page,"p","jn-flag",pending.join(" / "),t(" 仅见选件，不能推断是否取过。请保管人另核记录。",
      " · Selection only. Access unknown. Check the separate holder logs."));
    if (interrupted) add(page,"p","jn-flag",t("原程序仍有未答的问题","Original unanswered question"),
      " · ",slots(interrupted.slots)," · ",step(interrupted.step)," · ",
      t("原程序调查 " + before.counts.program_turns + " 步，单独补问 " + before.counts.program_singles + " 题。合并不代答。",
        before.counts.program_turns + " program steps and " + before.counts.program_singles + " separate probes. Still unanswered."));
  }

  function panel(page) {
    const section = add(page,"section","jn-study");
    add(section,"h2","",t("漏看一份会怎样","What if a report was missed?"));
    add(section,"p","jn-sub",t("选择一项看对照。左侧为假设，同一报告的副本一起排除。",
      "Compare against the full set. Omitting a report excludes all its copies."));
    const grid = add(section,"div","jn-study-grid");
    const menu = add(grid,"div","jn-menu");
    menu.setAttribute("role","group");
    menu.setAttribute("aria-label",t("选择对照","Choose a comparison"));
    const body = add(grid,"div","jn-body");
    body.id = "comparison";
    body.setAttribute("aria-live","polite");
    body.setAttribute("aria-atomic","true");
    const show = n => {
      compare = n;
      Array.from(menu.children).forEach((b,i)=>b.setAttribute("aria-pressed",String(i===n)));
      const partInfo = receipts[n-1];
      const left = n ? report.without[n-1] : original;
      const test = n ? t("若漏看","Without ") + part(n) : t("只有原清单","Original shift only");
      body.replaceChildren();
      const matrix = add(body,"div","jn-matrix");
      for (const [col, head, o] of [["test",test,left],["full",t("全部报告 · 当前","All reports · Current"),outlook]]) {
        const side = add(matrix,"div","jn-col " + col);
        add(side,"span","jn-head",head);
        add(side,"strong","jn-decision",summary(o));
        const q = o.suggestion;
        const owner = add(side,"p","jn-sub jn-owner");
        if (q) {
          add(owner,"span","",word(q.owner));
          add(owner,"span","",step(q.step));
        }
        const {one,two} = o.priority.input;
        const gap = add(side,"p","jn-gap");
        add(gap,"span","",t(one+" 笔差一件","One missing · "+one));
        add(gap,"span","",t(two+" 笔差两件","Two missing · "+two));
        const counts = add(side,"p","jn-sub jn-gap");
        add(counts,"span","",t("待查 ","Unresolved "),String(o.unresolved));
        add(counts,"span","",t("异常 ","Trace "),String(o.trace));
        if (left.differences || outlook.differences) add(side,"p","jn-sub",t("同问不同答 ","Disputes "),String(o.differences));
        if (left.held || outlook.held) add(side,"p","jn-sub",t("待核保管记录 ","Held "),String(o.held));
      }
      const detail = add(body,"div","jn-why");
      if (partInfo) {
        const r = partInfo;
        add(detail,"strong","",part(n),r.turn ? " · " + label(r) : ""," · ",word(r.kind));
        if (r.slot) add(detail,"span","",file(r.slot),r.answered_slots.length ?
          t(" 补答了 "," answered ") + slots(r.answered_slots) : t(" 未补答原问题"," did not answer an original question"));
        add(detail,"code","",r.report_sha256.slice(0,12));
        add(detail,"p","jn-effect",data.effects[n-1][+en]);
      } else add(detail,"span","",t("同一批原清单。只在恰好一笔候选差最后一件时给出建议。差一件也可能查不到账。",
        "Same starting shift. Suggest only a unique one-file candidate. The ledger may still be unavailable."));
    };
    [null,...receipts].forEach((r,n)=>{
      const button = control(menu,"omit-" + n,n ? part(n) : t("原清单","Original"),()=>show(n),compare===n);
      button.setAttribute("aria-controls",body.id);
      if (r) {
        add(button,"span","",r.turn ? label(r) : word(r.kind));
        button.setAttribute("aria-label",t("漏看","Omit ") + part(n) + " · " + (r.turn ? label(r) : word(r.kind)));
      }
    });
    show(compare);
  }

  const action = a => ({
    state:t("查交易","Check state"),receipts:t("查回执","Check receipts"),
    ask_operator:t("索取事件文件","Request event log"),ask_initiator:t("索取工单","Request ticket"),
    hold:t("转人工","Refer for review"),confirmed:t("核验入账","Verify posting"),rolled_back:t("核验回滚","Verify rollback")
  })[a] || a;
  const outcome = e => ({
    match:t("与登记相符","Matched register"),mismatch:t("错件已隔离","Mismatch excluded"),waiting:t("此处未收答复","No answer here"),
    pickup_stopped:t("取件已停","Pickup stopped"),applicant:t("等待线索","Waiting for clue"),declined:t("拒绝交件","Declined"),
    unavailable:t("无法提供","Unavailable"),state_unavailable:t("状态读不到","State unavailable"),
    receipts_unavailable:t("列表读不到","Receipts unavailable"),receipts:t("匹配回执 " + e.count + " 张",e.count + " matching receipt(s)"),
    confirmed:word("confirmed"),rolled_back:e.action === "state" ? t("读到回滚记录","Rollback observed") : word("rolled_back"),
    committed:t("读到提交记录","Commit observed"),unknown:t("交易状态不明","State unknown"),hold:t("证据不足，停手","Stop for review")
  })[e.outcome] || e.outcome;

  function evidence(section, group, i) {
    const exp = add(section,"details","jn-detail");
    exp.id = "record-" + i;
    add(exp,"summary","",t("逐份查证","Inspect records")," · ",slots(group.slots));
    for (const row of report.rows.filter(r => group.slots.includes(r.slots[0]))) {
      const item = add(exp,"section","jn-path");
      add(item,"strong","",slots(row.slots),row.continued_in.length ?
        t(" · 后续见 "," · Continued in ") + slots(row.continued_in) : "");
      add(item,"code","",row.record_sha256);
      for (const event of row.evidence) {
        const line = add(item,"div","jn-event");
        add(line,"span","",step(event.step));
        add(line,"span","",action(event.action));
        const finding = add(line,"span","",outcome(event));
        if (Number.isInteger(event.change_fen)) {
          add(finding,"span","jn-amount",t("账面变化 ","Ledger change ") + "¥" + (event.change_fen / 100).toFixed(2));
        }
        add(line,"code","",event.prompt_sha256.slice(0,12));
      }
    }
    for (const n of group.differences) {
      const diff = report.differences[n-1];
      add(exp,"p","jn-flag",word(diff.to)," · ",step(diff.step)," · ",diff.slots.map(slots).join(" / "));
      add(exp,"code","",diff.question);
    }
  }

  function ledger(page) {
    const title = add(page,"div","jn-title");
    add(title,"h2","",t("逐笔核对","Request by request"));
    add(title,"span","jn-sub",String(receipts.length),t(" 份不同报告 · "," distinct reports · "),
      String(report.histories),t(" 条调查经过"," histories"));
    queue.forEach((g,i)=>{
      const selected = g.slots.includes(slot);
      const record = add(page,"article","jn-request" + (selected ? " selected" : ""));
      const {reason,question} = report.options[i];
      const left = add(record,"div","jn-id");
      add(left,"strong","",label(g));
      if (selected) add(left,"span","sh-crumb",t("当前建议","Current suggestion"));
      if (g.request) add(left,"code","",g.request);
      const info = add(record,"div","jn-info");
      add(info,"strong","",word(g.merchant || g.state));
      if (reason === "CHECK_HOLDER" || reason === "MULTIPLE_PATHS" || reason === "NO_OPEN_QUESTION")
        add(info,"p","jn-flag",word(reason));
      if (question) add(info,"p","",word(question.owner)," · ",step(question.step)," · ",
        t("还缺 " + question.missing.length + " 件","Missing " + question.missing.length));
      for (const s of g.support)
        add(info,"p","jn-sub",t("商家依据 ","Merchant evidence "),slots(s.slots)," · ",step(s.step)," · ",word(s.decision));
      for (const task of g.tasks) {
        if (task.code === "WAITING" && (question || reason === "CHECK_HOLDER")) continue;
        add(info,"p","",word(task.owner)," · ",word(task.code)," ",slots(task.slots));
      }
      evidence(info,g,i);
    });
  }

  function command() {
    if (location.protocol !== "file:" || location.hostname) return null;
    const parts = decodeURIComponent(location.pathname).split("/");
    // The checkout itself can live under another .local, as in a clean-room recheck.
    const j = parts.lastIndexOf(".local");
    const names = parts.slice(j,-1);
    if (j < 0 || names.length < 2 || parts.at(-1) !== "index.html" ||
        names.some(x=>!/^[- A-Za-z0-9._\u3400-\u9fff]+$/.test(x) || /^\.{1,2}$/.test(x))) return null;
    return "python -E -S -B -X utf8 -m demo.refund_walk desk-shift --check '" + names.join("/") + "' " + pin + (en ? " --en" : "");
  }
  function footer(page) {
    const box = add(page,"section","jn-check");
    add(box,"h2","",t("独立复核","Independent check"));
    add(box,"p","",t("目录只交可信接收人。先与另存的指纹比对，再从可信源码根目录复算。网页不能核实此前的取件经过。",
      "Share privately. Compare the independent digest first. Recheck from trusted source. This page cannot verify earlier access."));
    const cmd = command();
    if (cmd) {
      const row = add(box,"div","jn-command");
      const text = add(row,"code","",cmd);
      control(row,"copy",t("复制命令","Copy command"),async e=>{
        const button = e.currentTarget;
        try {
          await navigator.clipboard.writeText(cmd);
          button.textContent = t("已复制","Copied");
        } catch {
          const range = document.createRange();
          range.selectNodeContents(text);
          const s = window.getSelection();
          s.removeAllRanges();
          s.addRange(range);
          button.textContent = t("请手动复制","Copy manually");
        }
      });
    } else add(box,"p","",t("请用 desk-shift --check、完整目录和独立指纹复核。",
      "Use desk-shift --check with this folder and its independent digest."));
    const pins = add(box,"details","jn-detail");
    pins.id = "pins";
    add(pins,"summary","",t("核对各份文件的指纹","Compare file digests"));
    const show = (title,value) => {
      add(pins,"p","",title);
      add(pins,"code","",value);
    };
    show(t("本次报告","Combined report"),pin);
    show(t("原清单","Original shift"),report.before_sha256);
    if (outlook.suggestion) {
      show(t("建议对应的原案","Case for the suggestion"),outlook.suggestion.case_sha256);
      show(t("建议对应的问题","Question for the suggestion"),outlook.suggestion.prompt_sha256);
    }
    receipts.forEach((r,i)=>{
      show(part(i+1) + " · part-" + pad(i+1) + ".json · " + word(r.kind),r.report_sha256);
      if (r.slot) show(file(r.slot) + " · " + (r.slot <= before.counts.files ? "before/" : "") +
        "handoff-" + pad(r.slot) + ".json",r.handoff_sha256);
    });
  }
  function draw(focus) {
    const opened = [...root.querySelectorAll("details[open]")].map(d=>d.id);
    html.lang = en ? "en" : "zh-CN";
    document.title = t("合并交接","Combined shift") + " · RunProof";
    const page = document.createElement("main");
    page.className = "sh-page";
    header(page);
    panel(page);
    ledger(page);
    footer(page);
    root.replaceChildren(page);
    for (const id of opened) document.getElementById(id).open = true;
    if (focus) document.getElementById(focus).focus({preventScroll:true});
  }
  draw();
}
const joinRoot = document.getElementById("join");
showJoin(joinRoot).catch(()=>{
  joinRoot.textContent = location.hash === "#en" ?
    "Cannot verify this page. Run desk-shift --check with the complete folder and independent digest." :
    "本页未能通过核对。请使用 desk-shift --check、完整目录和独立指纹复算。";
});
