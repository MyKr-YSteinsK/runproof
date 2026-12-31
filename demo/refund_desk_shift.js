"use strict";
// This document has no file picker or network access. Only the CLI can check the originals.
async function showShift(root) {
  const data = JSON.parse(document.getElementById("trace").textContent);
  const {report, paths, entries, words, states} = data;
  if (await labDigest(data) !== shiftDigest || await labDigest(report) !== data.report_sha256 ||
      report.schema !== "runproof-desk-shift/v1" || !report.synthetic || report.customer_settlement_verified ||
      report.writes_authorized || report.refund_attempts || report.provider_requests) throw Error("Shift");
  const {rows, queue, counts: c, interrupted: stop} = report;
  const host = document.documentElement;
  host.toggleAttribute("data-dark", matchMedia("(prefers-color-scheme:dark)").matches);
  let en = location.hash === "#en", current = queue[0], selected, tab, filter = false;
  const t = (zh, english) => en ? english : zh;
  const word = key => words[key][+en];
  const pad = n => String(n).padStart(2,"0");
  const file = n => "#" + pad(n);
  const numbers = slots => slots.map(file).join(" · ");
  const numStep = n => t("第 " + n + " 步","Step " + n);
  const input = n => rows.find(row => row.slots.includes(n));
  const label = q => q.turn ? t("申请 ","Request ") + pad(q.turn) : t("登记 ","Intake ") + file(q.slots[0]);
  const branch = row => row.path && paths[row.path];
  const isPending = row => stop && row.slots.includes(stop.slots[0]);
  const own = q => rows.filter(row => q.slots.includes(row.slots[0]));
  const action = a => ({
    state:t("查交易","Check state"), receipts:t("查回执","Check receipts"),
    ask_operator:t("索取事件文件","Request event log"), ask_initiator:t("索取工单","Request ticket"),
    hold:t("转人工","Hold"), retry:t("提议重发","Propose retry"),
    confirmed:t("核验入账","Verify posting"), rolled_back:t("核验回滚","Verify rollback")
  })[a] || a;
  const outcome = event => ({
    match:t("与登记相符","Matched register"), mismatch:t("错件已隔离","Mismatch excluded"),
    waiting:t("未收答复","No answer"), pickup_stopped:t("取件已停","Pickup stopped"),
    applicant:t("等待线索","Waiting for clue"), declined:t("拒绝交件","Declined"),
    unavailable:t("无法提供","Unavailable"), state_unavailable:t("状态读不到","State unavailable"),
    receipts_unavailable:t("列表读不到","Receipts unavailable"),
    receipts:t("匹配回执 " + event.count + " 张",event.count + " matching receipt(s)"),
    confirmed:word("confirmed"), rolled_back:event.action === "state" ? t("读到回滚记录","Rollback observed") : word("rolled_back"),
    committed:t("读到提交记录","Commit observed"), unknown:t("交易状态不明","State unknown"),
    hold:t("证据不足，停手","Stop for review")
  })[event.outcome] || event.outcome;
  const actor = role => ({program:t("原程序","Program"),reviewer:t("上次接手","Reviewer"),
    agent:t("本轮 Agent","Shift agent"),archive:t("原调查","Original")})[role];

  function add(parent, tag, cls, ...parts) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    el.append(...parts);
    parent.append(el);
    return el;
  }
  function button(parent, id, css, text, click, active) {
    const el = add(parent,"button",css,text);
    el.type = "button";
    if (id) el.id = id;
    el.onclick = click;
    if (active !== undefined) el.setAttribute("aria-pressed", String(active));
    return el;
  }
  function extra(parent, title, value) {
    const section = add(parent,"details","sh-extra");
    add(section,"summary","",title);
    add(section,"pre","",JSON.stringify(value,null,2)).tabIndex = 0;
  }
  function mark(title) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg","svg");
    const path = document.createElementNS(svg.namespaceURI,"path");
    path.setAttribute("d","M2 2.5H14.25C18.63 2.5 22 5.36 22 9.4C22 12.66 19.91 15.1 16.7 15.96L21.6 21.5H14.08L7.74 12.24H14.08C16.12 12.24 17.46 11.13 17.46 9.43C17.46 8 16.14 6.7 14.08 6.7H5.56ZM2 8.45L6.52 13.74V21.5H2Z");
    svg.setAttribute("viewBox","0 0 24 24");
    svg.setAttribute("aria-hidden","true");
    svg.append(path);
    title.prepend(svg);
  }
  function select(q, n) {
    current = q;
    const records = own(q);
    const start = records.find(isPending) || records.find(r => !r.continued_in.length) || records[0];
    selected = n || start.slots[0];
    tab = stop && input(selected).turn ? "agent" : "archive";
  }
  function jump(n, where) {
    const q = queue.find(item => item.slots.includes(n));
    if (filter && !q.attention) filter = false;
    select(q,n);
    if (where === "archive") tab = "archive";
    draw("shTrace");
  }
  function links(parent, slots, where) {
    const bar = add(parent,"span","sh-links");
    for (const n of slots) {
      const el = button(bar,null,"sh-ref",file(n),()=>jump(n,where));
      el.setAttribute("aria-label",t("查看交接 ","Inspect handoff ") + file(n));
      el.dataset.ref = n;
    }
  }
  function header(page) {
    const top = add(page,"header","sh-top");
    mark(add(top,"strong","sh-logo","RunProof"));
    add(top,"span","sh-name",t("退款交接","Refund shifts"));
    button(top,"shTheme","",host.hasAttribute("data-dark") ? t("浅色","Light") : t("深色","Dark"),()=>{
      host.toggleAttribute("data-dark"); draw("shTheme");
    });
    button(top,"shLang","",t("English","中文"),()=>{ en = !en; draw("shLang"); });
    const lead = add(page,"section","sh-lead");
    const left = add(lead,"div","");
    add(left,"div","sh-crumb",t("合成练习   /   只读交接","Synthetic   /   Read-only handover"));
    add(left,"h1","", t(c.requests + " 笔申请，" + c.unresolved + " 笔商家账待查",
      c.requests + " request" + (c.requests===1 ? "" : "s") + " · " + c.unresolved + " unresolved"));
    const known = c.requests - c.unresolved;
    const note = t(c.files + " 份交接，" + c.records + " 条不同记录。" + known + " 笔账已清，其中 " + c.trace + " 笔仍要跟进。",
      c.files + " files, " + c.records + " distinct records. " + known + " resolved, " + c.trace + " of them need follow-up.");
    add(left,"p","",note, c.unlocated ? t("另有 " + c.unlocated + " 组未定位。", " " + c.unlocated + " unlocated.") : "");
    const right = add(lead,"div","sh-load");
    if (stop) {
      const meta = add(right,"div","sh-stamp");
      add(meta,"strong","",t("程序断线","Disconnected"));
      add(meta,"span","",numbers(stop.slots)," · ",stop.stage==="single" ? t("单问 ","Probe ") : "",numStep(stop.step));
      add(right,"p","",t("原程序答 " + c.program_turns + " 问，另有 " + c.program_singles + " 次单问。",
        "Program " + c.program_turns + " steps and " + c.program_singles + " probes. "));
      add(right,"strong","",t("本轮 Agent 补查 " + c.agent_paths + " 条 · " + c.agent_turns + " 步",
        "Shift agent · " + c.agent_paths + " paths · " + c.agent_turns + " steps"));
    } else {
      add(right,"strong","",t("仅核对原调查","Original records only"));
      add(right,"p","",t("未提供中断交接。本轮没有调用答题程序。","No interruption supplied. No participant invoked."));
    }
  }
  function sidebar(layout) {
    const rail = add(layout,"nav","sh-rail");
    rail.setAttribute("aria-label",t("按申请查看","Choose a request"));
    const title = add(rail,"div","sh-navhead");
    add(title,"h2","",t("申请清单","Requests"));
    button(title,"shFilter","",t("只看待办","Open only"),()=>{
      filter = !filter;
      if (filter && !current.attention) select(queue.find(q=>q.attention));
      draw("shFilter");
    },filter).disabled = !queue.some(q=>q.attention);
    const list = add(rail,"div","sh-list");
    for (const [i,q] of queue.entries()) {
      if (filter && !q.attention) continue;
      const btn = button(list,"shRequest"+i,"sh-pick","",()=>{
        select(q);
        draw(matchMedia("(max-width: 780px)").matches ? "shCase" : btn.id);
      },q===current);
      const first = add(btn,"span","sh-row");
      add(first,"strong","",label(q));
      add(first,"span","sh-label sh-"+q.state,states[q.state][+en]);
      add(btn,"span","sh-oneline"+(c.cases>1 ? " sh-many" : ""),c.cases>1 ? q.case_sha256.slice(0,8)+" / " : "",q.request || q.opening.slice(0,12));
      add(btn,"span","sh-files",numbers(q.slots));
    }
    const caution = add(rail,"div","sh-caution");
    add(caution,"strong","",t("顾客到账仍需另查","Settlement needs separate proof"));
    add(caution,"p","",t("这里只核对商家记录。未重发退款，也未联系顾客。","Merchant records only. No funds resent. No customer contacted."));
    if (stop) button(caution,"shReturn","",t("查看原程序的空题","Find unanswered question"),()=>jump(stop.slots[0],"agent"));
  }
  function request(area) {
    const q = current, state = q.state;
    const top = add(area,"section","sh-overview");
    const sub = add(top,"div","sh-casehead");
    add(sub,"span","sh-label sh-"+state,states[state][+en]);
    const name = add(sub,"strong","",label(q));
    name.id = "shCase"; name.tabIndex = -1;
    if (q.amount_fen!==null) add(sub,"strong","","¥"+(q.amount_fen/100).toFixed(2));
    add(sub,"code","",q.request || q.opening.slice(0,12));
    if (c.cases > 1) add(sub,"code","",t("原案 ","Case "),q.case_sha256.slice(0,10));
    add(top,"h2","sh-verdict",q.merchant ? word(q.merchant) :
      state==="EARLIER" ? t("登记有后续，未另计申请","Later intake exists. Not counted twice.") : t("尚不能确定是哪笔申请","Request identity unresolved"));
    if (q.support.length) {
      const refs = add(top,"div","sh-anchors");
      add(refs,"span","",t("依据","Evidence"));
      for (const s of q.support) {
        const item = add(refs,"span","sh-proof");
        links(item,s.slots,"archive");
        add(item,"span","",numStep(s.step));
      }
    }
    if (q.tasks.length) {
      const tasks = add(top,"div","sh-tasks");
      for (const task of q.tasks) {
        const line = add(tasks,"div","sh-task");
        add(line,"strong","",word(task.owner));
        add(line,"span","",word(task.code));
        links(line,task.slots,task.code==="PROGRAM" ? "agent" : "archive");
      }
    } else if (state==="KNOWN") {
      add(top,"p","",t("这批来件里未见待办。不能据此确认顾客到账或批准重发。",
        "No open task in these files. They do not prove customer settlement or authorize a retry."));
    }
    for (const n of q.differences) {
      const d = report.differences[n-1];
      const info = add(top,"details","sh-extra");
      add(info,"summary","",t("核对不同答复","Compare answers")," · ",word(d.to)," · ",numStep(d.step));
      for (const [i,group] of d.slots.entries()) {
        const line = add(info,"div","sh-answer");
        add(line,"strong","",t("答复 ","Answer "),String(i+1));
        const p = branch(input(group[0]));
        const fact = input(group[0]).evidence[d.step-1];
        const response = d.to==="registration" ? p.intake.history[d.step-1]?.status :
          d.field ? p.clues.flatMap(a=>a.answers).find(a=>a.question_sha256===d.question)?.kind : fact && outcome(fact);
        add(line,"span","",response || t("查看原答","Inspect record"));
        links(line,group,"archive");
      }
      extra(info,t("原问题与答复分组","Original question and groups"),d);
    }
  }
  function point(parent, role, step, text, result, detail, state) {
    const line = add(parent,"div","sh-point" + (state ? " sh-"+state : ""));
    add(line,"span","sh-count",pad(step));
    const name = add(line,"div","sh-who");
    add(name,"span","",actor(role));
    add(name,"strong","",text);
    add(line,"span","sh-return",result);
    if (detail) extra(line,t("依据","Proof"),detail);
  }
  function archive(parent,row) {
    const path = branch(row);
    if (path.intake) {
      add(parent,"p","",t("登记结果","Registration")," · ",path.intake.status);
      extra(parent,t("核对登记过程","Inspect registration"),path.intake);
    }
    if (path.clues) extra(parent,t("核对线索与取件过程","Inspect pickup and clues"),path.clues);
    const seq = add(parent,"div","sh-seq");
    for (const s of row.evidence) {
      const wrong = row.issues.find(issue => issue.step===s.step && issue.corrected_at);
      point(seq,"archive",s.step,action(s.action),outcome(s) + (wrong ? t("，第 "+wrong.corrected_at+" 步补对",
        ". Corrected at step "+wrong.corrected_at) : ""),s,s.outcome==="mismatch" ? "warn" : "");
    }
    if (row.issues.length) extra(parent,t("当时的异常与缺件","Original issues"),row.issues);
  }
  function audit(parent,row) {
    const prior = row.previous, edge = row.boundary, actual = row.route;
    const trace = add(parent,"div","sh-seq");
    function turn(sequence,s,detail) {
      const fact = s.source_step && row.evidence[s.source_step-1];
      const label = fact ? outcome(fact) + t(" · 原第 "+s.source_step+" 步"," · Original step "+s.source_step) :
        ({SUPPORTED:t("通过核验","Supported"),HOLD:t("保留人工复核","Refer for review"),
          GAP:detail.reason==="NO_RECORDED_READ" ? t("未记录这次读取","Read not recorded") :
            detail.reason==="CONTACT_SEQUENCE" ? t("取件顺序不同","Different contact order") : t("未记录答复","Reply not recorded"),BLOCKED:t("提议已拦截","Proposal blocked")})[s.status];
      point(sequence,s.actor,s.step,action(s.action),label,{...detail,original:fact || null},
        ["BLOCKED","GAP","HOLD"].includes(s.status) ? "warn" : "");
    }
    const pending = edge.pending;
    function pause() {
      if (pending) point(trace,"program",pending.step,pending.stage==="single" ? t("单独补问","Isolated probe") :
        t("答复前断线","Disconnected"),t("原程序未答","Still unanswered"),pending,"pause");
    }
    for (const s of prior.filter(s=>s.actor==="program")) turn(trace,s,s);
    pause();
    for (const s of prior.filter(s=>s.actor==="reviewer")) turn(trace,s,s);
    if (row.singles.length) {
      const one = add(parent,"details","sh-extra");
      add(one,"summary","",t("单独补问，不算查账进度","Isolated probes, not conversation steps")," · ",String(row.singles.length));
      for (const s of row.singles) {
        const line = add(one,"div","sh-answer");
        add(line,"strong","",actor(s.actor));
        add(line,"span","",numStep(s.step)," · ",action(s.action)," · ",s.status);
        extra(line,t("依据","Proof"),s);
      }
    }
    const disposition = add(parent,"div","sh-disposition");
    add(disposition,"strong","",data.work[row.work][+en]);
    const guidance = data.follow[rows.indexOf(row)];
    if (actual) {
      add(disposition,"span","",t("本轮 ","This time "),String(actual.steps.length),t(" 步"," steps"));
      const next = add(parent,"div","sh-seq sh-current");
      const calls = actual.bursts.flat();
      for (const [i,s] of actual.steps.entries()) {
        const p = {actor:"agent",step:s.question.turn,action:s.reply.action,status:s.status,source_step:s.source_step};
        turn(next,p,{...s,tool:calls[i]});
      }
      if (!trace.childElementCount) trace.remove();
    }
    if (guidance) add(parent,"p","sh-guidance",guidance[+en]);
  }
  function inspector(area) {
    const row = input(selected), path = branch(row), entry = entries[selected-1];
    const box = add(area,"section","sh-examine");
    const head = add(box,"div","sh-casehead");
    const title = add(head,"h2","",t("逐份复核","Inspect files"));
    title.id = "shTrace"; title.tabIndex = -1;
    add(head,"span","sh-small",t("来件 ","Handoff "),file(selected),
      entry.copy_of ? t(" · 是 "+file(entry.copy_of)+" 的副本"," · Copy of "+file(entry.copy_of)) : "");
    const controls = add(box,"div","sh-controls");
    const tabs = add(controls,"div","sh-tabs");
    for (const n of current.slots) {
      const pick = button(tabs,"shSlot"+n,"",file(n),()=>{
        selected = n; draw(pick.id);
      },n===selected);
      pick.title = data.work[input(n).work][+en];
    }
    if (stop && row.turn) {
      const toggle = add(controls,"div","sh-segments");
      for (const [id,text] of [["agent",t("Agent 接班","Agent handover")],["archive",t("原调查","Original")]]) {
        button(toggle,"shView-"+id,"",text,()=>{tab=id; draw("shView-"+id);},id===tab);
      }
    }
    if (row.continued_in.length) {
      const line = add(box,"div","sh-note");
      add(line,"span","",t("这份有后续，原缺答保留","Later evidence exists. Original gap retained."));
      links(line,row.continued_in);
    }
    const prior = rows.filter(r => r.continued_in.includes(selected));
    if (prior.length) {
      const line = add(box,"div","sh-note");
      add(line,"span","",t("沿用同一开局，可回看早先的问题","Same opening. See earlier questions"));
      links(line,prior.flatMap(r=>r.slots));
    }
    if (tab==="agent" && row.turn) audit(box,row);
    else archive(box,row);
    if (row.controls) {
      const tests = add(box,"details","sh-extra");
      add(tests,"summary","",t("策略对照 · 与实际提议分开","Control tests · separate from actual proposals"));
      for (const s of row.controls) {
        const line = add(tests,"div","sh-answer");
        add(line,"strong","",s.rule);
        add(line,"span","",numStep(s.step)," · ",action(s.action)," · ",s.status," · ",s.reason);
      }
    }
    if (current.support.length && !current.support.some(s=>s.slots.includes(selected))) {
      add(box,"p","sh-guidance",t("仅凭这份交接无法确认交易。上方结论来自这笔申请的其他材料。",
        "This file alone cannot establish the merchant outcome. See other evidence above."));
    }
    extra(box,t("交接来源与指纹","Handoff and digests"),{file:"handoff-"+pad(selected)+".json",entry,opening:path.opening,
      case_sha256:path.case_sha256,turn:path.turn,request:path.request,waiting:path.waiting,answers:path.answers});
  }
  function draw(focus) {
    const previous = [...root.querySelectorAll("details")].map(el=>el.open);
    document.title = t("退款交接","Refund shifts") + " · RunProof";
    host.lang = en ? "en" : "zh-CN";
    const page = document.createElement("div");
    page.className = "sh-page";
    header(page);
    const layout = add(page,"div","sh-layout");
    sidebar(layout);
    const area = add(layout,"main","sh-body");
    request(area);
    inspector(area);
    const bottom = add(page,"section","sh-bottom");
    add(bottom,"strong","",t("独立核对","Independent check"));
    add(bottom,"p","",t("本页只显示所收材料。不能证明来件齐全、来源身份或顾客到账。请用同版可信源码、完整目录和另存的报告指纹复核。",
      "Received records only. Completeness, issuer and customer settlement remain unverified. Check the full folder with the same trusted code and an independent report digest."));
    add(bottom,"code","", "desk-shift --check ", t("目录","FOLDER")," ", data.report_sha256);
    extra(bottom,t("批次来源与统计","Batch source and counts"),{counts:c,interrupted:stop,inputs:report.inputs,
      rescue_sha256:report.rescue_sha256, review_sha256:report.review_sha256, report_sha256:data.report_sha256});
    root.replaceChildren(page);
    if (focus==="shTheme" || focus==="shLang") {
      page.querySelectorAll("details").forEach((el,i)=>{el.open = !!previous[i];});
    }
    if (focus) {
      const target = document.getElementById(focus);
      target?.focus({preventScroll:true});
      target?.scrollIntoView({block:["shTrace","shCase"].includes(focus) ? "start" : "nearest"});
    }
  }
  select(current);
  draw();
}
const shiftRoot = document.getElementById("shift");
showShift(shiftRoot).catch(() => {
  shiftRoot.textContent = location.hash === "#en" ?
    "Cannot verify this page. Check the original folder and independent digest with desk-shift --check." :
    "本页未能通过核对。请先用 desk-shift --check、完整原目录和另存的报告指纹核对。";
});
