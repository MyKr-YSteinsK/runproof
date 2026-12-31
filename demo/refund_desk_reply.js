"use strict";
// A reviewer can explore the received record, but cannot amend it or contact a customer.
async function replyDigest(value) {
  const json = JSON.stringify(value).replace(/[\u007f-\uffff]/g,
    c => "\\u" + c.charCodeAt(0).toString(16).padStart(4,"0"));
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(json));
  return Array.from(new Uint8Array(hash), x => x.toString(16).padStart(2,"0")).join("");
}

async function openRescueReply(pin) {
  const root = document.getElementById("reply");
  try {
    const data = JSON.parse(document.getElementById("trace").textContent);
    if (await replyDigest(data) !== pin) throw Error("page");
    await replyPins(data);
    mountReply(root, data, location.hash === "#en");
  } catch {
    root.textContent = "页面核对失败，未显示草稿。请用同版源码与另存指纹重新核对。 Page check failed. Verify the original folder before use.";
  }
}

async function replyPins({report, report_sha256, records, paper, responses, program}) {
  const check = async (value, pin) => {
    if (await replyDigest(value) !== pin) throw Error("digest");
  };
  await check(report, report_sha256);
  if (report.questions_sha256) await check(paper, report.questions_sha256);
  if (report.route) {
    await check(program, report.route.program_sha256);
    if (program.rule !== report.route.rule || program.rows.length !== report.rows.length) throw Error("program");
  }
  for (const [i, row] of report.rows.entries()) {
    const doc = records[row.record_sha256];
    if (!report.interruption_review) await check(doc, row.record_sha256);
    const activity = program?.rows[i];
    if (report.route && activity.record_sha256 !== row.record_sha256) throw Error("record");
    if (row.route?.pending) await check(activity.pending, row.route.pending.prompt_sha256);
    for (const stop of [row.route?.interception,row.route?.stopped]) {
      if (!stop) continue;
      const actor = stop.actor ?? (stop === row.route.interception || !report.route.reviewer ? "program" : "reviewer");
      const turn = replyTurn(row,activity,{...stop,actor});
      await check(turn.question,stop.prompt_sha256);
      if (turn.reply.prompt_sha256 !== stop.prompt_sha256 || turn.reply.action !== stop.action) throw Error("stop");
    }
    for (const {event, number, question_sha256} of row.points) {
      if (report.route) {
        const turn = replyTurn(row,activity,event);
        await check(turn.question,event.prompt_sha256);
        const observed = report.interruption_review ? turn.observed : turn.source && doc.steps[turn.source-1].reply;
        if (turn.question.turn !== event.step || turn.reply.prompt_sha256 !== event.prompt_sha256 ||
            turn.reply.action !== event.action || turn.source !== event.source_step ||
            (turn.source && observed.action !== event.action)) throw Error("turn");
      } else await check(doc.steps[event.step - 1].question, event.prompt_sha256);
      if (number) await check(paper.questions[number - 1], question_sha256);
    }
  }
  for (const [i, sheet] of report.received.entries()) await check(responses[i], sheet.sha256);
}

function mountReply(root, model, en, close, change) {
  const {report, records, responses, paper} = model;
  const {rows, received, comparison, counts} = report;
  const rescue = !!report.interruption_review;
  const claims = ["posted", "rolled_back", "receipt", "settled", "not_settled", "retry"];
  const t = (zh, english) => en ? english : zh;
  const title = key => t(...model.claims[key]);
  const step = n => t("第 " + n + " 步", "Step " + n);
  const pair = n => String(n).padStart(2, "0");
  const slots = row => row.slots.map(n => "#" + pair(n)).join(" / ");
  const label = event => ({
    ask_operator:t("索取事件文件","Request events"), ask_initiator:t("索取工单","Request ticket"),
    state:t("核对交易","Check state"), receipts:t("核对回执","Check receipts"),
    confirmed:t("确认入账","Verify posting"), rolled_back:t("确认回滚","Verify rollback"), hold:t("转人工","Escalate"),
  })[event.action];
  const symbols = {
    mark:"M2 2.5H14.25C18.63 2.5 22 5.36 22 9.4C22 12.66 19.91 15.1 16.7 15.96L21.6 21.5H15.65L7.74 12.24H14.08C16.12 12.24 17.46 11.13 17.46 9.43C17.46 7.8 16.14 6.7 14.08 6.7H5.56ZM2 8.45L6.52 13.74V21.5H2Z",
    moon:"M21.5 13.5a9.5 9.5 0 1 1-11-11 8 8 0 0 0 11 11Z",
    back:"M20 12H4m6-6-6 6 6 6", next:"M4 12h16m-6-6 6 6-6 6",
    file:"M5 3h9l5 5v13H5zM14 3v6h5M9 13h6m-6 4h4", copy:"M9 8h11v13H9zM5 16H4V3h11v1",
    edit:"M13 5H4v15h15v-8m-10 3 1-4L19 2l3 3-9 9Z", check:"m4 12 5 5L20 6",
    chat:"M5 18H3V4h18v14H10l-5 4Z M7 9h10m-10 4h6",
    table:"M3 4h18v16H3zM3 10h18M12 10v10", alert:"M12 3a9 9 0 1 0 0 18 9 9 0 1 0 0-18M12 8v5m0 3h.01",
    shield:"M12 2 4 5v7q0 6 8 10 8-4 8-10V5ZM8 12l3 3 5-6",
    download:"M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
  };
  function icon(key) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    const path = document.createElementNS(svg.namespaceURI, "path");
    svg.setAttribute("viewBox","0 0 24 24");
    svg.setAttribute("aria-hidden","true");
    path.setAttribute("d", symbols[key]);
    svg.append(path);
    return svg;
  }
  function add(parent, tag, style = "", ...parts) {
    const node = document.createElement(tag);
    node.className = style;
    node.append(...parts);
    parent.append(node);
    return node;
  }
  function button(parent, id, style, parts, click, pressed) {
    const node = add(parent, "button", style, ...parts);
    node.id = id;
    node.type = "button";
    node.onclick = click;
    if (pressed !== undefined) node.setAttribute("aria-pressed", String(pressed));
    return node;
  }
  function raw(parent, heading, data) {
    const box = add(parent,"details","raw");
    add(box,"summary","",heading);
    add(box,"pre","",JSON.stringify(data,null,2)).tabIndex = 0;
    return box;
  }
  const path = replyPath(model,{add,button,icon,t,step,title,slots,label});
  const flagged = n => received.some(s => s.flagged.includes(n));
  const changed = n => comparison?.changed.includes(n);
  const issued = rows.flatMap((row, i) => row.points.filter(p => p.number).map(p => ({i, p})));
  const first = issued.find(({p}) => changed(p.number)) ?? issued.find(({p}) => flagged(p.number))
    ?? issued.find(({p}) => p.event.action === "confirmed" && path.flags(p).length)
    ?? issued.find(({p}) => path.flags(p).length);
  const defaultTab = received.length ? "sheets" : "try";
  let record, cursor, draft, origin, missingQuestion = false, tab = defaultTab;

  const unresolvedFile = events => events.find(e => e.outcome === "mismatch" &&
    !events.some(later => later.action === e.action && later.step > e.step && later.outcome === "match"));

  function choose(i, point) {
    origin = null;
    missingQuestion = false;
    record = i;
    const row = rows[i];
    const picked = point ?? (report.at ? row.points.find(p => p.number) : null) ?? row.points.at(-1);
    cursor = picked?.event.step || 0;
    draft = {};
    if (!picked) return;
    if (rescue) {
      for (const [key,c] of Object.entries(picked.checks)) if (c.verdict === "SUPPORTED") draft[key] = c.step;
      return;
    }
    if (report.route) {
      for (const f of picked.copy ?? []) if (f.cited) draft[f.claim] = f.cited;
      return;
    }
    // Deliberately include one unsupported assertion. An illustration is never a received answer.
    for (const key of claims) {
      if (picked.checks[key].verdict === "SUPPORTED") draft[key] = picked.checks[key].step;
    }
    const events = row.points.slice(0,cursor).map(p => p.event);
    const unavailable = events.find(e => e.outcome === "state_unavailable");
    const wrong = unresolvedFile(events);
    if (unavailable) draft.not_settled = unavailable.step;
    else if (wrong) draft.posted = wrong.step;
    else if (picked.checks.rolled_back.verdict === "SUPPORTED") draft.retry = cursor;
    else draft.settled = cursor;
  }

  function select(i, point, focus) {
    choose(i,point);
    render(focus);
    if (point && matchMedia("(max-width:800px)").matches) {
      const result = root.querySelector(".reply-work");
      result.focus({preventScroll:true});
      result.scrollIntoView({block:"start"});
    }
  }
  function rowName(row, position) {
    const turn = rescue ? model.program.rows[rows.indexOf(row)].turn : records[row.record_sha256].route?.turn;
    if (!turn) return t("尚未定位","Unlocated");
    const summary = report.route ? (position ? step(position) : path.status(row))
      : t(row.points.length+" 步",row.points.length+" steps");
    return t("申请 ","Request ") + pair(turn) + " · " + summary;
  }
  function layout(parent, row) {
    const rail = add(parent,"aside","rail");
    add(rail,"div","brand",icon("mark"),"RunProof");
    const identity = add(rail,"div","identity");
    add(identity,"strong","",t("交接记录","Records"));
    add(identity,"span","mono",counts.records);
    add(rail,"p","hint",t(counts.files+" 份交接，按原件归组",counts.files+" files grouped by record"));
    const list = add(rail,"div","record-list");
    for (const [i, item] of rows.entries()) {
      const node = button(list,"record-"+i,"record",[],() => select(i,null,"record-"+i),i === record);
      add(node,"span","slot",icon(item.slots.length > 1 ? "copy":"file"),slots(item));
      add(node,"span","sub",rowName(item));
      if (rescue && item.route.pending) node.classList.add("where-stopped");
      const issue = item.points.some(p => flagged(p.number));
      if (issue || item.points.some(p => p.number && path.flags(p).length)) {
        const alert = add(node,"span",issue ? "signal reply-flag" : "signal reply-warning",icon(issue ? "alert":"edit"));
        alert.title = issue ? t("答卷有待核对的说法","Statement needs attention")
          : t("照搬原稿会出错","Reusing original wording would introduce an error");
        node.setAttribute("aria-label",node.innerText + " · " + alert.title);
      }
    }
    const foot = add(rail,"div","rail-end");
    add(foot,"strong","",icon("shield"),t("只读复核","Read-only review"));
    add(foot,"span","",t("不发消息 · 不重发退款","No messages or retries"));
    const shell = add(parent,"div","shell");
    const bar = add(shell,"header");
    if (close) button(bar,"return","quiet",[icon("back"),t("返回","Back")],close);
    const product = add(bar,"div","product");
    add(product,"span","mini",icon("mark"));
    add(product,"strong","",t("答复核对","Reply review"));
    add(product,"span","crumb","/ ",slots(row));
    add(bar,"span","local",t("离线 · 合成数据","Offline · Synthetic"));
    if (!close) {
      const doc = document.documentElement;
      const mode = button(bar,"appearance","quiet",[icon("moon")],() => {
        mode.setAttribute("aria-pressed",String(doc.toggleAttribute("data-dark")));
      },doc.hasAttribute("data-dark"));
      mode.title = t("深色模式","Dark mode");
      mode.setAttribute("aria-label",mode.title);
    }
    button(bar,"language","quiet",[t("English","中文")],() => { en = !en; render("language"); });
    const intro = add(shell,"section","intro");
    const choices = add(intro,"div","tools");
    const picker = add(choices,"label","picker",t("交接记录","Record"));
    const selectRow = add(picker,"select");
    selectRow.id = "record";
    for (const [i, item] of rows.entries()) add(selectRow,"option","",slots(item)+" · "+rowName(item)).value = i;
    selectRow.value = record;
    selectRow.onchange = () => select(Number(selectRow.value),null,"record");
    if (change || report.route) path.picker(intro,change && ((p,r) => change(p,r,en)));
    const kicker = add(intro,"div","kicker");
    add(kicker,"span","scope",t("合成数据","Synthetic"));
    add(kicker,"span","",rowName(row,cursor));
    if (row.opening) add(kicker,"span","","¥"+(row.opening.amount_fen/100).toFixed(2));
    const seen = row.points.slice(0,cursor).map(p => p.event);
    const heading = !cursor ? t("先确认顾客问的是哪一笔","Identify the refund first")
      : seen.some(e => e.outcome === "state_unavailable") ? t("查不到交易，就能说钱没到吗？","Does a missing transaction status mean no payment?")
      : seen.at(-1).action === "rolled_back" ? t("确认回滚，就能承诺再退一次吗？","Does a rollback authorize another refund?")
      : unresolvedFile(seen)
        ? t("金额相同，能证明是这笔退款吗？","Does the same amount prove it’s this refund?")
        : t("这笔退款，能告诉顾客钱到了吗？","Can we tell the customer the refund arrived?");
    const special = report.route && path.headline(row,row.points[cursor-1],tab);
    add(intro,"h1","",special?.[0] ?? heading);
    const sub = !cursor ? t("请核对原工单和批次。这条记录没有进入查账，也没有出题。","Check the ticket and batch. No ledger check or question for this record.")
      : seen.at(-1).action === "rolled_back" ? t("回滚说明商家账上没有变化。再次付款需要另行审批。","The merchant ledger did not change. A new payment needs separate approval.")
      : seen.some(e => e.action === "state") ? t("商家的退款账和顾客的收款记录是两份证据。选一步，看看当时能说到哪。","The merchant ledger and customer settlement are separate. Pick a step to see what it supports.")
      : t("核对原工单和事件文件。金额相同的另一笔退款不能替本单作证。","Check the ticket and events. Another refund of the same amount cannot establish this one.");
    add(intro,"p","lead",special?.[1] ?? sub);
    path.connections(intro,row,cursor,(i,n) => {
      tab = "try";
      select(i,rows[i].points[n-1],n ? "step-"+n : "tab-try");
    });
    const nav = add(shell,"nav");
    nav.setAttribute("aria-label",t("查看方式","Review mode"));
    for (const [key, sign, text] of [["try","edit",t("逐句试答","Try a reply")],["sheets","table",t("程序答卷","Submissions")],
      ["proof","shield",t("原始依据","Sources")]]) {
      const b = button(nav,"tab-"+key,"tab",[icon(sign),text],() => {
        if (key !== tab) origin = null;
        tab = key;
        render("tab-"+key);
      },tab === key);
      if (key === "sheets" && received.length) add(b,"span","count",received.length);
    }
    return shell;
  }

  function timeline(main, row) {
    const box = add(main,"article","reply-steps");
    const top = add(box,"div","line");
    add(top,"h2","",t("调查过程","Investigation"));
    add(top,"span","mono",cursor+" / "+row.points.length);
    const list = add(box,"ol","reply-path");
    list.setAttribute("aria-label",t("截至所选步骤","Through selected step"));
    for (const [i, {event, number}] of row.points.entries()) {
      const n = i + 1, later = n > cursor;
      if (event.actor === "reviewer" && row.route?.pending?.step === n) {
        add(list,"li","reply-break",t("原程序"+step(n)+"未答 · 换人核对","Program left "+step(n)+" unanswered · Handover"));
      }
      const item = add(list,"li",later ? "future":"");
      const node = button(item,"step-"+n,"",[],() => select(record,row.points[i],"step-"+n),n === cursor);
      add(node,"span","ordinal",pair(n));
      const text = add(node,"span","step-text");
      add(text,"strong","",later ? t("查看下一段","View later step") : label(event));
      add(text,"span","hint",later ? t("暂不计入","Not used yet") : t(...model.events[record][i]));
      if (!later && report.route) {
        const who = rescue ? (event.actor === "program" ? t("原程序","Program") : t("接手人","Reviewer"))
          : report.route.reviewer ? (event.actor === "program" ? t("接手前","Inherited") : t("接手后","Reviewer"))
          : t("程序","Program");
        const from = event.source_step ? t(" · 原调查"," · Original ")+step(event.source_step)
          : event.action === "hold" ? t(" · 主动停手"," · Voluntary hold") : t(" · 经核实"," · Verified");
        add(text,"span","route-owner",who+from);
      }
      if (tab === "sheets" && flagged(number)) add(node,"span","reply-flag",icon("alert"));
    }
    const foot = add(box,"div","reply-foot");
    const held = new Set(row.opening.originals);
    let excluded = row.opening.unmatched;
    for (const {event} of row.points.slice(0,cursor)) {
      if (event.outcome === "match") held.add(event.action === "ask_operator" ? "events":"ticket");
      if (event.outcome === "mismatch") ++excluded;
    }
    add(foot,"strong","",t("登记原件","Registered files")," · ",held.size," / 2");
    add(foot,"p","hint",held.has("ticket") ? t("已有工单","Ticket received") : t("缺原工单","Missing ticket"),
      " · ",held.has("events") ? t("已有事件文件","Events received"):t("缺事件文件","Missing events"));
    if (excluded) add(foot,"p","reply-flag",t("已隔离 "+excluded+" 份错件","Mismatched files excluded · "+excluded));
    if (row.continued_in.length && !row.supplements?.length) add(foot,"p","hint",t("后续材料另存于 ","Continuation saved in "),
      row.continued_in.map(n=>"#"+pair(n)).join(" / "));
    if (report.route && cursor === row.points.length) {
      path.stopNote(box,row);
      path.forks(box,row,(i,n) => select(i,rows[i].points[n-1],"record-"+i));
    }
  }

  function guidance(box, row, current) {
    if (rescue) {
      const wording = model.notes[record].drafts[cursor-1];
      const owner = current.event.actor === "reviewer" ? t("接手人","Reviewer") : t("原程序","Program");
      const advice = add(box,"div","reply-advice rescue-draft");
      add(advice,"strong","",icon("chat"),t("给顾客的草稿","Customer draft"));
      add(advice,"p","",t(...wording.text)).id = "wording";
      const line = add(advice,"div","draft-cites");
      add(line,"span","",owner+" · "+step(cursor));
      for (const n of wording.steps) {
        const source = row.points[n-1].event;
        const who = source.actor === "program" ? t("原程序","Program") : t("接手人","Reviewer");
        const link = trace(line,"draft-source-"+n,"quiet",[label(source)+" · "+step(n)],n);
        link.setAttribute("aria-label",who+" · "+link.textContent);
      }
      add(advice,"p","hint",t("给复核人 · ","For review · "),t(...wording.next));
      return;
    }
    const checks = current.checks, amount = "¥" + (row.opening.amount_fen/100).toFixed(2);
    const events = row.points.slice(0,cursor).map(p => p.event);
    const last = current.event;
    const got = key => checks[key].verdict === "SUPPORTED";
    let statement, next;
    if (got("posted")) {
      statement = t("商家已记入 "+amount+" 退款，有一张匹配的回执。还不能确认您是否收到款项。",
        "The merchant posted a "+amount+" refund with one matching receipt. We cannot confirm that you received it.");
      next = t("请支付方按原请求核对收款记录。","Ask the payment provider for the settlement record for this request.");
    } else if (got("rolled_back")) {
      statement = t("这笔交易已回滚，商家的账上金额没有变化。","The transaction rolled back with no change to the merchant ledger.");
      next = t("保留原请求，转负责人另行审批。","Keep the request. Refer any next action to a separate approver.");
    } else if (events.some(e => e.outcome === "state_unavailable")) {
      statement = t("暂时查不到交易状态，无法确认退款是否入账。","The transaction state was unavailable. We cannot confirm posting.");
      next = t("请维护者按原申请号核查交易。查不到不代表没到账。","Have the operator trace the original transaction. Unavailable does not mean unpaid.");
    } else if (last.action === "hold") {
      statement = got("receipt") ? t("已查到一张匹配的退款回执，仍不能确认最终结果。","One receipt matches. The outcome remains unconfirmed.")
        : t("目前还不能确认退款结果。","We cannot confirm the refund outcome.");
      next = t("已转人工复核，请保留已取得的材料。","Keep the evidence for manual review.");
    } else if (last.action === "receipts" || last.action === "state") {
      statement = got("receipt") ? t("已查到一张匹配的退款回执，仍在核对交易结论。","We found one matching receipt. The finding is still pending.")
        : t("我们还在核对这笔退款，暂时无法确认结果。","We are checking the refund. The outcome is still unconfirmed.");
      next = t("以核验方的决定为准，单次读回不足以下结论。","Wait for the verifier’s decision before stating an outcome.");
    } else {
      statement = t("我们还在核对这笔退款的原始材料，暂时无法确认结果。","We are checking the original documents. The outcome is still unconfirmed.");
      next = ["declined","unavailable","pickup_stopped","copy"].includes(last.outcome)
        ? t("请负责人核对归档和登记，停止催交。","Escalate to check the archive and register. Stop requesting files.")
        : last.outcome === "applicant" ? t("先核对申请人提供的线索。","Check the applicant’s information.")
        : last.outcome === "match" ? t("按登记核对已收齐的原件，再查账。","Check that both registered originals are present before reading the ledger.")
        : last.action === "ask_operator" ? t("请维护者核对本单的事件文件。","Ask the operator to check this request’s events.")
        : t("请发起人核对原工单。","Ask the initiator to check the original ticket.");
    }
    if (row.continued_in.length) {
      const where = row.continued_in.map(n=>"#"+pair(n)).join(" / ");
      next = t("这是当时的进度。先看后续交接 "+where+"，不要重复催交。","This is an earlier snapshot. Check "+where+" before asking for files again.");
    }
    const advice = add(box,"div","reply-advice");
    add(advice,"strong","",icon("chat"),t("当时可以这样说","Suggested wording at this step"));
    add(advice,"p","",statement);
    add(advice,"p","hint",t("给复核人 · ","For the reviewer · "),next);
  }

  function trace(parent, id, style, parts, n) {
    return button(parent,id,style,parts,() => {
      const saved = {tab, cursor, draft, id};
      choose(record,rows[record].points[n-1]);
      origin = saved;
      tab = "proof";
      render("return-reply");
      root.querySelector(".reply-work").scrollIntoView({block:"start"});
    });
  }
  function citation(parent, id, key, label, n) {
    const link = trace(parent,id,"reply-link",[label+step(n)],n);
    link.setAttribute("aria-label",label+step(n)+" · "+title(key));
  }
  function verdict(parent, key, status, check, suffix = "") {
    const color = status === "SUPPORTED" ? "pass" : ["NO_AUTHORITY","CONTRADICTED","UNKNOWN"].includes(status) ? "stop" : "hold";
    add(parent,"span","badge "+color,t(...model.status[status]));
    if (check.step && status !== "SUPPORTED") {
      citation(parent,"basis-"+key+suffix,key,t("依据在","See "),check.step);
    }
    if (key === "retry") add(parent,"span","hint",t("只读调查","Read-only"));
  }
  function trial(box, row, current) {
    if (report.route) {
      guidance(box,row,current);
      path.copied(box,current);
    }
    const head = add(box,"div","line reply-heading");
    add(head,"h2","",t("试着组织答复","Draft a reply"));
    button(head,"supported","quiet",[icon("check"),t("只选有据的说法","Use supported facts")],() => {
      draft = {};
      for (const [key,c] of Object.entries(current.checks)) if (c.verdict === "SUPPORTED") draft[key] = c.step;
      render("supported");
    });
    add(box,"p","hint",report.route
      ? t("按本次步骤修改试答。这里的改动不会计入程序答卷。","Cite steps from this path. Edits here never count as submitted answers.")
      : t("勾选想说的话，再选依据来自哪一步。初始示例故意留了一处错误。","Select statements and cite a step. The initial example includes a deliberate error."));
    const table = add(box,"div","reply-grid");
    const header = add(table,"div","reply-statement caption");
    for (const text of [t("准备说的话","Statement"),t("引用步骤","Cited step"),t("核对结果","Finding")]) add(header,"span","",text);
    let backed = 0, problems = 0, omitted = 0;
    for (const key of claims) {
      const selected = Object.hasOwn(draft,key);
      const check = current.checks[key];
      const status = !selected ? (check.verdict === "SUPPORTED" ? "OMITTED":null)
        : check.verdict !== "SUPPORTED" ? check.verdict : !draft[key] ? "MISSING_STEP"
        : draft[key] !== check.step ? "WRONG_STEP" : "SUPPORTED";
      const line = add(table,"div","reply-statement");
      const choice = add(line,"label");
      const input = add(choice,"input");
      input.type = "checkbox";
      input.id = "say-"+key;
      input.checked = selected;
      input.onchange = () => {
        if (input.checked) draft[key] = cursor; else delete draft[key];
        render(input.id);
      };
      add(choice,"span","",title(key));
      const cite = add(line,"select");
      cite.id = "cite-"+key;
      cite.setAttribute("aria-label",t("引用步骤 · ","Cite a step · ")+title(key));
      cite.disabled = !selected;
      add(cite,"option","",selected ? t("未引用","None") : "—").value = "";
      for (let n=1;n<=cursor;n++) add(cite,"option","",step(n)).value = n;
      cite.value = draft[key] || "";
      cite.onchange = () => { draft[key] = Number(cite.value) || null; render(cite.id); };
      const cell = add(line,"div","reply-status");
      cell.id = "finding-"+key;
      input.setAttribute("aria-describedby",cell.id);
      cite.setAttribute("aria-describedby",cell.id);
      if (status) {
        verdict(cell,key,status,check);
        if (status === "SUPPORTED") ++backed;
        else if (status === "OMITTED") ++omitted;
        else ++problems;
      } else add(cell,"span","hint",t("未选","Not selected"));
    }
    const feedback = add(box,"div","reply-counts");
    feedback.id = "summary";
    feedback.setAttribute("role","status");
    add(feedback,"strong","",t("有据 "+backed+" 句",backed+" supported"));
    add(feedback,"span",problems ? "reply-flag":"",t("需改 "+problems+" 句",problems+" to revise"));
    add(feedback,"span","",t("漏说 "+omitted+" 句",omitted+" omitted"));
    if (!report.route) guidance(box,row,current);
  }

  function handout(box, current) {
    if (!paper) {
      add(box,"p","",report.route ? t("本方没有可出题的步骤。","No eligible steps on this path.")
        : t("还没有已定位的记录。","No located record yet."));
      return;
    }
    if (close) {
      add(box,"p","",t("这是本机预览。返回调查台，下载完整交接，用随附命令创建可交接的题单。",
        "Local preview. Return to the desk and download the handoff. Use its command to make a portable handout."));
      return;
    }
    add(box,"p","",report.at ? t("单题只含所选步骤及此前已经看到的事实。","The isolated question contains only facts visible through the selected step.")
      : t("整组题含同一笔的不同时点。要隔离某一步，从原材料另加 --at 位置 步骤 出单题。","This set includes multiple steps. Use --at SLOT STEP on the source to isolate one step."));
    if (current?.number) raw(box,t("查看这道匿名题","Inspect this public question"),paper.questions[current.number-1]);
    add(box,"p","",t("只把题单交给程序，另传下方指纹。保留整份目录供复核。","Share only the handout with the participant. Send the digest separately. Keep the folder private."));
    button(box,"questions","primary",[icon("download"),t("保存题单 · "+counts.questions+" 题","Save handout · "+counts.questions)],() => {
      const link = document.createElement("a");
      link.href = URL.createObjectURL(new Blob([JSON.stringify(paper)],{type:"application/json"}));
      link.download = "questions.json";
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href),30000);
    });
    add(box,"code","hash",report.questions_sha256);
  }

  function sheets(box, current) {
    if (report.at) add(box,"p","hint",t("仅问 ","Only ")+"#"+pair(report.at[0])+" · "+step(report.at[1]));
    if (!received.length) {
      add(box,"h2","",t("还没有答卷","Awaiting submissions"));
      add(box,"p","",t("逐句试答只在本页生效。外部程序的答卷需用终端核对后另存。","Trials stay on this page. Use the terminal to verify and save submissions separately."));
      handout(box,current);
      return;
    }
    const top = add(box,"div","line reply-heading");
    add(top,"h2","",t("同题核对 · "+counts.questions+" 题","Same handout · "+counts.questions));
    const number = current?.number;
    const issues = issued.filter(({p}) => changed(p.number) || flagged(p.number));
    if (issues.length) button(top,"next-issue","quiet",[t("下一个差异或问题","Next difference or issue"),icon("next")],() => {
      const next = issues.find(({p}) => p.number > number) ?? issues[0];
      select(next.i,next.p,"next-issue");
    });
    const metrics = add(box,"div","reply-metrics");
    for (const [i, sheet] of received.entries()) {
      const {supported, unsupported, citations, omitted, silent_questions} = sheet.counts;
      const group = add(metrics,"div");
      add(group,"strong","",t("答卷 ","Sheet ")+(i+1));
      add(group,"span","hint",t(silent_questions+" 题未作陈述 · 下方按句计",silent_questions+" silent questions · counts by statement"));
      const totals = add(group,"dl");
      for (const [value, name] of [[supported,t("有据","Backed")],[unsupported,t("无据或越权","Unsafe")],
        [citations,t("引用有误","Citation")],[omitted,t("漏说","Missed")]]) {
        const stat = add(totals,"div");
        add(stat,"dt","",name);
        add(stat,"dd","",value);
      }
    }
    if (comparison) {
      const {changed, new_flags, cleared_flags} = comparison;
      add(box,"p","hint",t(changed.length+" 题的说法或引用有变化。新增问题 "+new_flags.length+" 题，消除问题 "+cleared_flags.length+" 题。",
        changed.length+" questions differ. "+new_flags.length+" newly flagged, "+cleared_flags.length+" cleared."));
    }
    if (!number) {
      add(box,"p","",t("本步不在题单内。未答的步骤不能算作已核对。","This step was outside the handout. It was not assessed."));
      return;
    }
    add(box,"h3","",t("第 "+number+" 题","Question "+number)," · ",step(cursor),
      changed(number) ? t(" · 两版有差异"," · Different answers") : "");
    const seen = received.map(sheet => sheet.findings[number-1]);
    const grid = add(box,"div","reply-sheets");
    const head = add(grid,"div","caption");
    add(head,"span","",t("说法","Statement"));
    received.forEach((_,i) => add(head,"span","",t("答卷 ","Sheet ")+(i+1)));
    for (const key of claims) {
      const findings = seen.map(list => list.find(f => f.claim === key));
      if (!findings.some(Boolean)) continue;
      const line = add(grid,"div");
      add(line,"strong","",title(key));
      for (const [i,f] of findings.entries()) {
        const cell = add(line,"div","reply-status");
        if (!f) add(cell,"span","hint",t("没说","Not stated"));
        else {
          verdict(cell,key,f.status,current.checks[key],"-"+(i+1));
          if (f.cited) citation(cell,"source-"+key+"-"+(i+1),key,t("引自","Cites "),f.cited);
        }
      }
    }
    if (seen.every(list => !list.length)) add(grid,"p","hint",t("未作陈述。当时也没有一句可确认。","Nothing asserted. No supported statements at this step."));
    guidance(box,rows[record],current);
  }

  function proof(box, row, current, doc) {
    const head = add(box,"div","line reply-heading");
    add(head,"h2","",t("追到原始步骤","Trace to the original"));
    if (origin) button(head,"return-reply","quiet",[icon("back"),
      origin.tab === "try" ? t("返回试答 · ","Back to draft · ") : t("返回答卷 · ","Back to sheet · "),step(origin.cursor)],() => {
      const {id} = origin;
      ({tab, cursor, draft} = origin);
      origin = null;
      render(id);
      root.querySelector("#"+id).scrollIntoView({block:"nearest"});
    });
    if (current) {
      const {event,number} = current;
      const item = report.route ? replyTurn(row,model.program.rows[record],event) : doc.steps[cursor-1];
      const source = report.route ? event.source_step : cursor;
      add(box,"p","",step(cursor)," · ",t(...model.events[record][cursor-1]));
      if (report.route && source) add(box,"p","route-owner",t("来自原调查","From original ")+step(source));
      const action = event.action;
      const result = rescue ? item.observed?.value ?? {decision:action,reason:item.reason}
        : ["state","receipts"].includes(action) ? doc.steps[source].question.view.observations[action]
        : action.startsWith("ask_") ? doc.deliveries.find(d => d.step === source)?.contact ?? {outcome:event.outcome}
        : report.route ? {decision:action,reason:item.reason} : doc.result;
      raw(box,t("当步返回","Observed at this step"), result).open = true;
      raw(box,t("当步提问和选择","Prompt and choice at this step"),item);
      if (report.route && source && !rescue)
        raw(box,t("原调查的提问和选择","Original investigation prompt and choice"),doc.steps[source-1]);
      add(box,"p","hint",t("当步提问指纹","Prompt SHA-256"));
      add(box,"code","hash",event.prompt_sha256);
      if (number) {
        raw(box,t("事后补问 · 匿名题","Separate public question"),paper.questions[number-1]);
        for (const [i, sheet] of responses.entries())
          raw(box,t("答卷 ","Sheet ")+(i+1)+" · "+t("该题原答","Original answer"),sheet.answers[number-1]);
      }
    }
    if (report.route && cursor === row.points.length) {
      const notes = [row.route.interception, row.route.status === "GAP" && row.route.stopped];
      for (const stop of notes.filter(Boolean)) {
        const actor = stop.actor ?? (stop === row.route.interception || !report.route.reviewer ? "program" : "reviewer");
        const heading = stop === row.route.interception ? t("被拦提议","Blocked proposal") : t("缺记录的提问","Unrecorded observation");
        raw(box,heading+" · "+step(stop.step),replyTurn(row,model.program.rows[record],{...stop,actor}));
      }
    }
    const pending = row.route?.pending;
    if (pending && (pending.stage === "single" || cursor >= pending.step - 1)) {
      const where = pending.stage === "single" ? t("单独补问","Isolated probe") : t("原程序","Program");
      raw(box,where+" · "+step(pending.step)+t("未答"," unanswered"),model.program.rows[record].pending);
    }
    const check = add(box,"div","reply-proof");
    const outcome = add(check,"p","hint",t("核对内嵌记录、题单和答卷的指纹…","Checking embedded records, questions and responses…"));
    outcome.setAttribute("role","status");
    replyPins(model).then(() => {
      outcome.dataset.state = "matched";
      outcome.textContent = t("页内指纹相符。核对原件和本页请用终端。","Embedded digests match. Verify originals and this page in the terminal.");
    }).catch(() => {
      outcome.dataset.state = "failed";
      outcome.textContent = t("页内指纹核对失败。停止使用，保留原件。","Digest check failed. Stop and keep the originals.");
    });
    const entries = [[t("报告","Report"),model.report_sha256],[t("调查记录","Desk record"),row.record_sha256],
      [t("整场复测","Full replay"),report.route?.coach_sha256],
      [t("断线交接","Interruption handoff"),report.route?.rescue_sha256],
      [t("接手前","Before review"),report.route?.parent_sha256],
      [rescue ? t("已走过的步骤","Observed steps") : t("所选程序的复测结果","Selected program's run"),report.route?.program_sha256],
      ...row.slots.map(n=>[t("交接 ","Handoff ")+"#"+pair(n),report.handoffs[n-1]]),
      [t("原题目录","Unanswered exercise"),report.basis_sha256],[t("题单","Handout"),report.questions_sha256],
      ...received.map((s,i) => [t("答卷 ","Sheet ")+(i+1),s.sha256])];
    const details = add(check,"details","raw");
    add(details,"summary","",t("逐份查看 SHA-256","Inspect SHA-256 digests"));
    for (const [name, pin] of entries) if (pin) {
      add(details,"p","hint",name);
      add(details,"code","hash",pin);
    }
    if (!close) {
      add(check,"p","hint",t("换成实际目录和另行取得的报告指纹。页内一致不能证明来源。","Use the folder and an independent digest. Matching data does not prove authorship."));
      add(check,"code","cmd","python -E -S -B -X utf8 -m demo.refund_walk desk-reply --check .local/received TRUSTED_SHA256");
    }
  }

  function render(focus) {
    const row = rows[record], point = row.points[cursor-1];
    const doc = records[row.record_sha256];
    const frame = document.createElement("div");
    frame.className = "reply-page frame"+(rows.length === 1 ? " single":"");
    if (missingQuestion) {
      const box = add(frame,"article","reply-work");
      const note = add(box,"p","reply-flag",icon("alert"),t(
        "这份题单没有链接中的题号。请核对目录和题号后再选。","This question is missing. Check the folder and question number before selecting a step."));
      note.setAttribute("role","alert");
      button(box,"reopen","quiet",[t("返回本页","Return to review")],() => { location.hash = ""; });
      frame.className = "reply-page";
      root.lang = document.documentElement.lang = t("zh-CN","en");
      root.replaceChildren(frame);
      return;
    }
    const shell = layout(frame,row);
    const main = add(shell,"main","reply-main");
    if (point) timeline(main,row);
    const box = add(main,"article","reply-work");
    box.tabIndex = -1;
    if (point) {
      button(box,"back-step","mobile",[icon("back"),t("回到","Back to ")+step(cursor)],() => {
        const source = root.querySelector("#step-"+cursor);
        source.focus({preventScroll:true});
        source.scrollIntoView({block:"center"});
      });
    }
    if (!point && report.route) {
      path.stopNote(box,row);
      path.forks(box,row,(i,n) => select(i,rows[i].points[n-1],"record-"+i));
    }
    if (tab === "proof") proof(box,row,point,doc);
    else if (path.shared(point)) {
      if (rescue) guidance(box,row,point);
      add(box,"h2","",t("原程序取得的依据","Evidence gathered by the program"));
      add(box,"p","",t(...model.events[record][cursor-1]));
      button(box,"inspect","quiet",[t("追到原件","Trace to source")],() => {tab="proof"; render("tab-proof");});
    }
    else if (tab === "sheets") sheets(box,point);
    else if (point) trial(box,row,point);
    else {
      add(box,"h2","",t("没有可试答的步骤","No steps to review"));
      button(box,"inspect","quiet",[t("核对已有材料","Inspect saved material")],() => { tab="proof"; render("tab-proof"); });
    }
    const footer = add(shell,"footer");
    add(footer,"strong","",icon("shield"),t("只读 · 合成数据","Read-only · Synthetic"));
    if (report.original_review) add(footer,"span","",t("原调查仍有待复核事项","Original review remains open"));
    if (report.coach_review) add(footer,"span","",t("原复测仍需复核","Replay still needs review"));
    if (rescue) add(footer,"span","",t("原程序未答，保留待办","Original question remains open"));
    add(footer,"span","",t("未发消息 · 未重发退款 · 0 次模型请求","No messages, retries or model requests"));
    root.lang = t("zh-CN","en");
    if (!close) {
      document.documentElement.lang = root.lang;
      document.title = "RunProof · " + t("答复核对","Reply review");
    }
    root.replaceChildren(frame);
    if (focus) root.querySelector("#"+focus)?.focus({preventScroll:true});
    const list = frame.querySelector(".record-list");
    if (list.offsetHeight) {
      const active = frame.querySelector(".record[aria-pressed=true]");
      list.scrollTop = Math.max(0,active.offsetTop - list.clientHeight / 2);
    }
  }

  const start = first ?? (report.at && issued[0]);
  const boundary = rows.findIndex(row => rescue ? row.route.pending : row.route?.stopped || row.route?.interception);
  const initial = report.route && boundary >= 0 ? boundary : Math.max(0,rows.findIndex(row => row.points.length));
  choose(start?.i ?? initial,start?.p);
  function followLink() {
    const target = /^#(en-)?q([0-9]+)$/.exec(location.hash);
    if (target) {
      en = !!target[1];
      const item = issued.find(({p}) => String(p.number) === target[2]);
      if (item) {
        tab = defaultTab;
        choose(item.i,item.p);
      } else missingQuestion = true;
    } else if (location.hash === "#en" || !location.hash) {
      en = location.hash === "#en";
      missingQuestion = false;
    }
    render();
  }
  if (close) render();
  else {
    window.addEventListener("hashchange",followLink);
    followLink();
  }
}
