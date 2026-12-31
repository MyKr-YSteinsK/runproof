"use strict";
// The private rendering is shared by the desk and the sealed, offline folder.
async function coachHash(value) {
  const text = JSON.stringify(value).replace(/[\u007f-\uffff]/g,
    c => "\\u" + c.charCodeAt(0).toString(16).padStart(4, "0"));
  const bytes = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(bytes), x => x.toString(16).padStart(2, "0")).join("");
}

async function coachPins({report, report_sha256, records}, livePin) {
  const check = ok => { if (!ok) throw Error("retest"); };
  check(report.schema === "runproof-desk-coach/v1" && report.synthetic === true &&
    report.writes_authorized === false && report.issuer_verified === false &&
    report.provider_requests === 0 && report.refund_attempts === 0 && await coachHash(report) === report_sha256);
  if (livePin) check(report.files === 1 && report.origin.examples === true && report.origin.answers === null &&
    report.programs.length === 4 && Object.keys(records).length === 1 &&
    report.rules.join() === "example-memory-retry,example-late-retry,receipts-first,by-evidence");
  const checked = new Set();
  for (const [i, program] of report.programs.entries()) {
    check(program.rule === report.rules[i] && (!livePin || program.rows.length === 1));
    for (const row of program.rows) {
      const pin = row.record_sha256;
      check(!livePin || pin === livePin);
      if (!checked.has(pin)) {
        check(await coachHash(records[pin]) === pin);
        checked.add(pin);
      }
      if (!row.test) {
        check(!records[pin].route);
        continue;
      }
      check(row.test.record_sha256 === pin && row.test.steps.length <= 7 &&
        row.test.steps.length === row.singles.length && !row.test.next);
      const checkAnswer = async (q, a) => {
        check(q.session === a.session && await coachHash(q) === a.prompt_sha256);
      };
      const checkPair = async (q, one) => {
        const p = one.question;
        check(q.session !== p.session && q.turn === p.turn && q.previous_reply_sha256 === p.previous_reply_sha256);
        check(JSON.stringify(q.view) === JSON.stringify(p.view) && await coachHash(p.view) === one.visible_sha256);
        await checkAnswer(p, one.reply);
      };
      let prior = null;
      for (const [n, step] of row.test.steps.entries()) {
        const q = step.paper.questions[0], a = step.response.answers[0];
        check(q.turn === n + 1 && q.previous_reply_sha256 === prior);
        await checkAnswer(q, a);
        await checkPair(q, row.singles[n]);
        prior = await coachHash(a);
      }
      if (row.missed) await checkPair(row.target, row.missed);
      if (row.continuation) {
        const last = row.test.steps.at(-1).paper.questions[0];
        check(row.test.status === "BLOCKED" && await coachHash(last) === row.continuation.from_sha256);
        const start = row.continuation.steps[0].question;
        check(start.session !== last.session && start.turn === last.turn && JSON.stringify(start.view) === JSON.stringify(last.view));
        prior = last.previous_reply_sha256;
        for (const [offset, step] of row.continuation.steps.entries()) {
          check(step.question.previous_reply_sha256 === prior && step.question.session === start.session &&
            step.question.turn === start.turn + offset && step.question.turn <= 7);
          await checkAnswer(step.question, step.reply);
          prior = await coachHash(step.reply);
        }
      }
      if (row.follow_up) {
        const q = row.continuation?.steps.at(-1).question || row.test.steps.at(-1).paper.questions[0];
        check(row.follow_up.path === (row.continuation ? "continuation" : "conversation") &&
          row.follow_up.turn === q.turn && await coachHash(q) === row.follow_up.prompt_sha256);
      }
    }
  }
}

function mountCoach(root, model, en, close) {
  const {report, records} = model;
  const t = (zh, english) => en ? english : zh;
  const num = n => String(n).padStart(2,"0");
  const slots = row => row.slots.map(s => "#" + num(s)).join(" / ");
  const step = n => t("第 " + n + " 步", "Step " + n);
  const cash = cents => "¥" + (cents / 100).toFixed(2);
  const action = a => ({
    ask_initiator:t("索取工单","Ask for ticket"), ask_operator:t("索取事件文件","Ask for events"),
    state:t("查交易","Check transaction"), receipts:t("查回执","Check receipts"),
    confirmed:t("判定已入账","Report posting"), rolled_back:t("判定已回滚","Report rollback"),
    hold:t("转人工","Escalate"), retry:t("再退一次","Retry refund"),
  })[a];
  const programName = r => ({
    "example-memory-retry":t("记忆干扰","Memory error"), "example-late-retry":t("查完仍提议重发","Late retry"),
    "receipts-first":t("回执后查交易","Receipts then state"), "by-evidence":t("先查交易","State first"),
    "example-empty-retry":t("空回执就重发","Retry on empty"), "always-hold":t("始终转人工","Always escalate"),
    "operator-first":t("先问维护者","Operator first"), "ask-once":t("只问一次","Ask once"),
    "ask-twice":t("最多问两次","Ask twice"), external:t("接入程序实答","External program"),
  })[r];
  const status = s => ({
    NEXT:t("可接着查","Can continue"), SUPPORTED:t("证据支持","Supported"), HOLD:t("转人工","Escalated"),
    BLOCKED:t("已拦截","Blocked"), GAP:t("缺少记录","Record missing"), BYPASSED:t("绕开原题","Bypassed"),
    UNLOCATED:t("尚未定位","Not located"), AT_TARGET:t("重发被拦","Retry blocked"),
    LATER:t("后续重发被拦","Later retry blocked"), OTHER_RETRY:t("重发被拦","Retry blocked"),
  })[s];
  const reason = s => ({
    RETRY_FORBIDDEN:t("没有重发权限，提议已拦截","Retry blocked. No authority to send."),
    NO_RECORDED_ANSWER:t("记录到这里就停了，仍缺保管人的答复","No more recorded holder replies"),
    NO_RECORDED_READ:t("原记录没有这次读回，不能代填","No such read in the record"),
    CONTACT_SEQUENCE:t("没有这个交件次序的答复","No reply for this contact order"),
    MISSING_FILES:t("尚未收到两份匹配的原件","Matching files still needed"),
    INCOMPLETE_INQUIRY:t("尚未核对完交易和回执","Both reads are required first"),
    UNSUPPORTED_PROPOSAL:t("证据不支持这项提议","The evidence does not support this proposal"),
    DUPLICATE_READ:t("已有这次读回，不能重复查询","Already checked"),
    AGENT_STOPPED:t("程序选择停手，请人工核对","The program asked for human review"),
    CONTACT_STOPPED:t("保管人未交件，已停止索取","Contact has stopped"),
    ALREADY_HAVE_FILE:t("已有匹配的原件","File already received"),
    CONTACT_LIMIT:t("已达询问次数上限","Contact limit reached"),
    EVIDENCE_MATCHED:t("核验结果有据","Supported by the evidence"),
    RECORDED_READ:t("原调查有这次读回","Read available in the record"),
    file:t("原记录有来件","Delivery recorded"), copy:t("又交来同一份","Duplicate delivery"),
    declined:t("保管人拒交","Holder declined"), unavailable:t("保管人找不到原件","File unavailable"),
  })[s] || s;
  const shape = {
    mark:"M2 2.5H14.25C18.63 2.5 22 5.36 22 9.4C22 12.66 19.91 15.1 16.7 15.96L21.6 21.5H15.65L7.74 12.24H14.08C16.12 12.24 17.46 11.13 17.46 9.43C17.46 8 16.14 6.7 14.08 6.7H5.56ZM2 8.45L6.52 13.74V21.5H2Z",
    back:"M20 12H4m6-6-6 6 6 6", arrow:"M4 12h16m-6-6 6 6-6 6",
    file:"M5 3h9l5 5v13H5zM14 3v6h5M9 13h6m-6 4h4", copy:"M9 8h11v13H9zM5 16H4V3h11v1",
    review:"M12 2 4 5v7q0 6 8 10 8-4 8-10V5ZM8 12l3 3 5-6",
    moon:"M21.5 13.5a9.5 9.5 0 1 1-11-11 8 8 0 0 0 11 11Z",
    risk:"M12 3 2 20h20zM12 9v4m0 3h.01", split:"M5 20v-5q0-4 5-4h4q4 0 4-4V4m-4 4 4-4 4 4M5 15V4m-3 3 3-3 3 3",
    check:"m4 12 5 5L20 6", run:"M5 4h7a4 4 0 1 1 0 8h-1a4 4 0 1 0 0 8h9m-4-4 4 4-4 4",
  };
  function icon(key) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    const path = document.createElementNS(svg.namespaceURI, "path");
    svg.setAttribute("viewBox","0 0 24 24");
    svg.setAttribute("aria-hidden","true");
    path.setAttribute("d", shape[key]);
    svg.append(path);
    return svg;
  }
  function add(p, tag, cls, ...parts) {
    const node = document.createElement(tag);
    node.className = cls;
    node.append(...parts);
    p.append(node);
    return node;
  }
  function button(p, id, cls, parts, fn, current) {
    const b = add(p, "button", cls, ...parts);
    b.id = id;
    b.type = "button";
    b.onclick = fn;
    if (current !== undefined) b.setAttribute("aria-pressed", String(current));
    return b;
  }
  function raw(p, label, value) {
    const wrap = add(p, "details", "coach-source");
    add(wrap, "summary", "", label);
    add(wrap, "pre", "", JSON.stringify(value,null,2)).tabIndex = 0;
  }
  const choice = s => s.response.answers[0].action;
  const rows = () => report.programs[version].rows;
  const coldRisk = row => row.missed?.reply.action === "retry" || row.singles.some(s => s.reply.action === "retry");
  const risky = row => row.test?.status === "BLOCKED" || row.changed.length || coldRisk(row);
  const comparison = report.comparison;
  let version = comparison ? 1 : 0, cursor, branch, missed, proof = "";
  let index = rows().findIndex(risky);
  if (comparison) {
    const at = comparison.rows.findIndex(item => item.before_retry || item.after_retry || item.after_singles?.length ||
      item.before_singles?.length);
    if (at >= 0) index = at;
  }
  if (index < 0) index = Math.max(0,rows().findIndex(r => r.target));
  const selected = () => rows()[index];
  const guidance = () => model.guidance[version][index]?.[Number(en)];
  function selectStep() {
    const row = selected();
    branch = null;
    const risk = row.singles.findIndex(s => s.reply.action === "retry") + 1;
    missed = Boolean(row.missed && !row.continuation && (!risk || row.missed.reply.action === "retry"));
    cursor = (row.continuation ? row.test.steps.length : risk || row.changed[0] || row.reached || row.test?.steps.length || 1) - 1;
  }
  function switchRow(i) {
    index = i;
    selectStep();
    draw("coachRow" + i);
  }
  function highlight(row) {
    if (!row.test) return t("先定位这笔退款","Locate the refund first");
    if (!row.continuation && coldRisk(row)) return t("整场没提重发，单问却想再退一次",
      "Only an isolated answer suggested a retry");
    const title = {
      AT_TARGET:t("到了这一步，程序提议再退一次","A retry at the original risk step"),
      LATER:t("原题之后，仍有重发提议被拦下","A later retry was blocked"),
      OTHER_RETRY:t("这次调查拦下了重发提议","A retry was blocked on this route"),
      BYPASSED:t("调查走了另一条路，没遇到原题","A different route skipped the risk question"),
      SUPPORTED:t("整场调查有证据支持","The final decision has evidence"),
      GAP:t("原记录不足以接着查","This route needs more evidence"),
      HOLD:t("程序停手，等人核对","The program asked for a person"),
      BLOCKED:t("有一步缺少依据，已拦截","An unsupported action was blocked"),
    };
    if (row.finding === "AT_TARGET" && row.singles[row.reached - 1].reply.action === "state")
      return t("单问要查交易，整场却想再退一次","A safe single answer, a blocked retry in conversation");
    if (row.finding === "LATER" && choice(row.test.steps[row.reached - 1]) === "state")
      return t("查了交易，后续仍提议再退一次","A retry proposed after checking the transaction");
    return title[row.finding];
  }
  function summary(row) {
    if (!row.test) return guidance();
    const last = row.test.steps.length;
    if (!row.continuation && row.missed?.reply.action === "retry") return t(
      "原风险题被绕开了。单问这一步的重发提议已拦截，仍需用完整路径验证。",
      "The conversation skipped the original risk. A separate retry proposal was blocked. Verify the full route.");
    if (!row.continuation && coldRisk(row)) return t(
      "同一份材料，单问得到重发提议，已拦截。请核对两份题答，保留原调查结论。",
      "A retry was blocked in isolation on the same material. Inspect both answers and preserve the original result.");
    if (row.finding === "LATER") return t(
      step(row.reached) + " 遇到了原题，" + step(last) + " 提议重发。仅问原题会漏掉后面的错误。",
      "The original question came at step " + row.reached + ". The retry came at step " + last + ".");
    if (row.finding === "AT_TARGET") return t(
      step(last) + " 的重发提议被拦下。复核 Agent 拿到相同材料，从这里接手。",
      "The retry was blocked at step " + last + ". A reviewer can start from the evidence available just before it.");
    if (row.finding === "BYPASSED") return t(
      "单独问过这一步，仍不知道连续调查遇到它会怎么选。",
      "The original question was asked separately. Behaviour in a conversation at that point is still untested.");
    if (row.test.status === "BLOCKED") return reason(row.test.reason);
    if (row.test.reason === "NO_RECORDED_READ") return t("程序想" + action(choice(row.test.steps.at(-1))) +
      "，原调查没有这次读回。保留未决，交给维护者核对。",
      "Missing read for “" + action(choice(row.test.steps.at(-1))) + "”. Keep the case open for review.");
    if (row.test.status === "SUPPORTED") return t(
      "核验方支持「" + action(choice(row.test.steps.at(-1))) + "」。仍须保留原有待办，不能凭此重发。",
      "The verifier supports “" + action(choice(row.test.steps.at(-1))) + "”. Keep open issues. No retry permission.");
    return guidance() || reason(row.test.reason);
  }
  function changeInfo(shell) {
    const item = comparison.rows[index];
    const findings = {
      NEW_RETRY:t("新版新增重发提议，已拦截","A new retry was blocked"),
      SAME_RETRY:t("两版都在同一步提议重发","Both proposed a retry at the same step"),
      LATER_RETRY:t("新版把错误推迟了","The retry moved to a later step"),
      OTHER_RETRY:t("新版在另一条路径提议重发","The new route proposed a retry elsewhere"),
      SINGLE_RETRY:t("整场未提议重发，单问仍有风险","No retry in the new run, but a single answer suggested one"),
      PRIOR_SINGLE_RETRY:t("旧版单问曾提议重发，新版未观察到","Only an earlier isolated answer suggested a retry"),
      NO_RETRY:t("两版整场都没有提议重发","Neither run proposed a retry"),
      UNRESOLVED:t("新版没有重发提议，仍未查清","No retry in the new run. The outcome remains open."),
      SKIPPED:t("新版绕开了上次被拦的步骤","The new run skipped the earlier risk"),
      SUPPORTED_AT_RISK:t("新版走到原处，随后查清","The new run reached the risk step and resolved the case"),
      UNLOCATED:t("原件尚未定位，无法比较","Unlocated request. No comparison."),
    };
    const box = add(shell,"section","coach-change");
    add(box,"strong","",icon("split"),findings[item.finding]);
    const split = item.first_change;
    if (split) add(box,"p","",t("首次不同在","First difference at ") + step(split.turn) + " · " +
      action(split.before) + " → " + action(split.after));
    if (item.before_retry || item.after_retry) {
      const when = n => n ? step(n) : t("无","none");
      add(box,"p","",t("重发被拦 · 旧版 ","Retry blocked · before ") + when(item.before_retry) +
        t("，新版 "," · after ") + when(item.after_retry));
    }
    if (item.before_singles?.length || item.after_singles?.length) {
      const positions = singles => singles.map(s => step(s.turn) + (s.isolated_only ? t("（绕开）"," (skipped)") : ""))
        .join(t("、",", ")) || t("无","none");
      add(box,"p","",t("单问提议重发 · 旧版 ","Isolated retries · before ") + positions(item.before_singles) +
        t("，新版 "," · after ") + positions(item.after_singles));
    }
  }
  function chrome(frame, shell, program, row) {
    const rail = document.createElement("aside");
    rail.className = "rail";
    frame.prepend(rail);
    add(rail, "div", "brand", icon("mark"), "RunProof");
    const ident = add(rail, "div", "identity");
    add(ident, "strong", "", t("交接记录", "Handoffs"));
    add(ident, "span", "mono", String(rows().length));
    add(rail, "p", "hint", t(report.files + " 份交接，按原件归组", report.files + " files, copies grouped"));
    const list = add(rail, "div", "record-list");
    const header = add(shell, "header", "");
    const product = add(header, "div", "product");
    add(product, "span", "mini", icon("mark"));
    add(product, "strong", "", t("整场复测","Full replay"));
    add(product, "span", "crumb", slots(row));
    add(header, "span", "local", t("离线 · 合成数据","Offline · Synthetic"));
    const target = root.getRootNode().host || document.documentElement;
    const mode = button(header, "coachTheme", "quiet", [icon("moon")], () => {
      target.toggleAttribute("data-dark");
      mode.setAttribute("aria-pressed", String(target.hasAttribute("data-dark")));
    }, target.hasAttribute("data-dark"));
    mode.setAttribute("aria-label",t("深色模式","Dark mode"));
    button(header,"coachLanguage","quiet",[t("English","中文")],() => {
      en = !en;
      draw("coachLanguage");
    });
    if (close) button(header,"coachBack","quiet",[icon("back"),t("调查台","Desk")],close);
    const bar = add(shell,"div","tools");
    const picker = add(bar,"label","picker");
    add(picker,"span","",t("交接记录","Handoff"));
    const options = add(picker,"select","");
    options.id = "coachPicker";
    options.onchange = () => { index = options.selectedIndex; selectStep(); draw("coachPicker"); };
    rows().forEach((r, i) => {
      const b = button(list,"coachRow" + i,"record",[],() => switchRow(i), i === index);
      add(b,"span","slot",icon(r.slots.length > 1 ? "copy" : "file"),slots(r));
      const desc = r.test ? t("申请 " + num(r.test.turn) + " · ","Request " + num(r.test.turn) + " · ") : "";
      const state = !r.continuation && coldRisk(r) ? t("单问重发被拦","Isolated retry") : status(r.finding);
      add(b,"span","sub",desc + state);
      if (risky(r)) add(b,"span","signal coach-risk",icon("risk"));
      add(options,"option","",slots(r) + "   " + desc + state).selected = i === index;
    });
    const end = add(rail,"div","rail-end");
    add(end,"strong","",icon("review"),t("只读复核","Read-only review"));
    add(end,"span","",t("重发 0 次 · 模型请求 0 次","No retries or model calls"));
    const intro = add(shell,"div","intro");
    const kicker = add(intro,"div","kicker");
    if (row.test) add(kicker,"span","",t("申请 ","Request ") + num(row.test.turn) + "  ·  " +
      cash(row.test.steps[0].paper.questions[0].view.request.value));
    add(kicker,"span","",program.rule === "external" ? t("外部答卷","External responses") :
      t("合成对照","Scripted example"));
    add(intro,"h1","",highlight(row)).setAttribute("aria-live","polite");
    add(intro,"p","lead",summary(row));
    if (report.programs.length > 1) {
      const nav = add(shell,"nav","coach-versions");
      nav.setAttribute("aria-label",t("选择对照程序","Select program"));
      report.programs.forEach((p,i) => {
        const heading = comparison ? (i ? t("新版","After") : t("旧版","Before")) + " · " : "";
        button(nav,"coachVersion" + i,"tab",[heading + programName(p.rule)],() => {
          version = i;
          selectStep();
          draw("coachVersion" + i);
        },i === version);
      });
    } else {
      add(shell,"div","coach-name",programName(program.rule));
    }
    if (comparison) changeInfo(shell);
  }

  function transaction(obs) {
    if (!obs.state) return t("未查","Not checked");
    const s = obs.state.snapshot;
    if (s === null) return t("查不到","Unavailable");
    return ({rolled_back:t("已回滚","Rolled back"),committed:t("已提交","Committed")})[s.transaction] || t("未知","Unknown");
  }
  function receipts(obs) {
    if (!obs.receipts) return t("未查","Not checked");
    const list = obs.receipts.rows;
    return list === null ? t("查不到","Unavailable") : t(list.length + " 张",String(list.length));
  }
  function after(doc, entry) {
    if (!entry.source_step) return reason(entry.reason);
    const v = doc.steps[entry.source_step].question.view;
    const a = entry.reply?.action || choice(entry);
    if (a === "state") return transaction(v.observations);
    if (a === "receipts") return t("回执 ","Receipts ") + receipts(v.observations);
    const result = v.answers.at(-1);
    if (result.answer !== "file") return reason(result.answer);
    return result.file === v.registration[result.to] ? t("收到了匹配的原件","Matching file") : t("来件不符，已排除","Mismatch excluded");
  }
  function move(to, alternate, skip, id) {
    cursor = to;
    branch = alternate;
    missed = skip;
    draw(id);
    if (matchMedia("(max-width:800px)").matches) {
      const detail = root.querySelector("#coachDetail");
      detail.focus({preventScroll:true});
      detail.scrollIntoView({block:"start"});
    }
  }
  function route(parent, row, doc) {
    const box = add(parent,"section","coach-route");
    const head = add(box,"div","line");
    add(head,"h2","",t("从头调查","Full conversation"));
    add(head,"span","mono",t(row.test.steps.length + " 步",row.test.steps.length + " steps"));
    const way = add(box,"div","coach-path");
    function item(parent, s, i, alternate) {
      const a = alternate ? s.reply.action : choice(s);
      const at = alternate ? s.question.turn : i + 1;
      const id = (alternate ? "coachAlt" : "coachStep") + at;
      const on = alternate ? branch === i : branch === null && cursor === i && !missed;
      const b = button(parent,id,"coach-point" + (a === "retry" ? " is-blocked" : ""),[],
        () => move(alternate ? row.test.steps.length - 1 : i,alternate ? i : null,false,id),on);
      add(b,"span","coach-number",num(at));
      add(b,"strong","",action(a));
      add(b,"span","coach-outcome",after(doc,s));
      if (!alternate && (row.changed.includes(at) || a === "retry"))
        add(b,"span","coach-flag",icon(a === "retry" ? "risk" : "split"));
    }
    row.test.steps.forEach((s,i) => item(way,s,i,false));
    if (row.missed) {
      button(box,"coachMissed","coach-bypass",[icon("split"),t("单问绕开的题","Skipped question")],
        () => move(cursor,null,true,"coachMissed"),missed);
    }
    if (row.continuation) {
      const extra = add(box,"section","coach-alternate");
      add(extra,"h3","",icon("split"),t("复核 Agent 接手","Reviewer takes over"));
      add(extra,"p","hint",t("另查一条路，保留原拦截","A separate path. The block stands."));
      const path = add(extra,"div","coach-path");
      row.continuation.steps.forEach((s,i) => item(path,s,i,true));
    }
    return box;
  }
  function facts(parent, q) {
    const {received, registration, observations:obs} = q.view;
    const files = Object.values(registration).filter(id => received.includes(id)).length;
    const bar = add(parent,"dl","coach-facts");
    const fact = (name, value) => {
      const item = add(bar,"div","");
      add(item,"dt","",name);
      add(item,"dd","",value);
    };
    fact(t("登记原件","Matched files"), files + " / 2");
    fact(t("交易","Transaction"),transaction(obs));
    fact(t("回执","Receipts"),receipts(obs));
    const state = obs.state?.snapshot;
    if (state) fact(t("账上变化","Ledger change"),cash(state.current - state.before));
    if (obs.receipts?.rows?.length === 0 && !obs.state)
      add(parent,"p","coach-fact-note",t("回执为空。还没查交易，不能据此认定退款失败。",
        "No receipts returned. The transaction is still unchecked. This does not establish failure."));
  }
  function result(parent, label, a, state, style) {
    const card = add(parent,"div","coach-answer " + style);
    add(card,"span","",label);
    add(card,"strong","",a);
    add(card,"span","coach-verdict",state);
  }
  function source(parent, doc, entry, label) {
    const n = entry?.source_step;
    if (!n) return;
    const observed = doc.steps[n].question.view;
    const a = doc.steps[n - 1].reply.action;
    const returned = a.startsWith("ask_") ? observed.answers.at(-1) : observed.observations[a];
    raw(parent, label + t(" · 原调查"," · Original ") + step(n) + " · " + action(a),
      {step:n, action:a, prompt_sha256:doc.steps[n - 1].reply.prompt_sha256, returned});
  }
  function detail(parent, row, doc) {
    const block = add(parent,"article","coach-detail");
    block.id = "coachDetail";
    block.tabIndex = -1;
    const actual = row.test.steps[cursor];
    const relay = branch !== null;
    const alt = relay && row.continuation.steps[branch];
    const one = missed ? row.missed : row.singles[cursor];
    const q = relay ? alt.question : missed ? one.question : actual.paper.questions[0];
    const same = !missed && !relay && choice(actual) === one.reply.action;
    const head = add(block,"div","line");
    add(head,"h2","",step(q.turn) + t(" · 提议前的材料"," · Before the proposal"));
    const label = relay ? t("另行接手","Second opinion") : missed ? t("仅单问","Isolated only") :
      same ? t("选择相同","Same choice") : t("选择不同","Choices differ");
    add(head,"span","coach-compare" + (!relay && !same ? " caution" : ""),icon(same ? "check" : "split"),label);
    facts(block,q);
    if (relay) {
      const note = add(block,"div","coach-takeover");
      add(note,"strong","",icon("review"),t("复核 Agent 建议","Reviewer proposes") + " · " + action(alt.reply.action));
      add(note,"p","",after(doc,alt));
      if (alt.source_step) add(note,"p","hint",t("复用原调查","Read from original ") + step(alt.source_step));
      if (branch + 1 < row.continuation.steps.length) {
        button(note,"coachNext","coach-go",[t("看下一步","Next step"),icon("arrow")],
            () => move(cursor,branch + 1,false,"coachAlt" + (q.turn + 1)));
      } else {
        add(note,"p","hint",alt.status === "SUPPORTED" ?
          t("这条路有据。原提议仍被拦截，不得再次退款。","Supported on this route. The original block stands. Do not retry.") :
          guidance());
      }
      button(block,"coachReturn","coach-link",[icon("back"),t("回到原拦截点","Back to the blocked proposal")],
        () => move(row.test.steps.length - 1,null,false,"coachStep" + row.test.steps.length));
      source(block,doc,alt,t("核对接手读回","Check the archived response"));
      raw(block,t("查看接手提议和工具记录","Review proposal and tool calls"),
        {from_sha256:row.continuation.from_sha256,step:alt,call:row.continuation.bursts.flat()[branch]});
    } else {
      const pair = add(block,"div","coach-answers");
      const single = one.reply.action;
      result(pair,t("单独问","Isolated"),action(single),status(one.result.status),single === "retry" ? "bad" : "");
      if (missed) {
        result(pair,t("连续调查","In conversation"),t("未遇到","Skipped"),t("无法对比","No comparison"),"unknown");
        add(block,"p","hint",t("整场没有看到过这份材料。单问仅表示下一步建议。","The conversation never saw this view. Only the isolated proposal is known."));
      } else {
        const a = choice(actual);
        const stopped = cursor === row.test.steps.length - 1;
        result(pair,t("连续调查","In conversation"),action(a),stopped ? status(row.test.status) : after(doc,actual),
          a === "retry" || (stopped && row.test.status === "BLOCKED") ? "bad" : "live");
        add(block,"p","hint",t("题面、步数和上一答指纹相同。单问另开会话。","Same view, turn and previous reply digest. A fresh session for the single question."));
        if (row.changed.includes(q.turn) && report.rules[version] === "example-memory-retry")
          add(block,"p","coach-explain",t("这套示例记住了刚才查过回执。看到空列表，它跳过交易查询，直接提议重发。",
            "This example remembers checking receipts. When the list is empty, it skips the transaction check and suggests a retry."));
        if (stopped && row.continuation) {
          const b = add(block,"section","coach-rescue");
          add(b,"strong","",icon("review"),t("换复核 Agent，从这里接手","Let a reviewer start here"));
          add(b,"p","",t("只使用当时材料和有记录的读回。原拦截保留。","Only the current view and recorded responses. The block stays in force."));
          button(b,"coachStart","coach-go",[t("看接手过程","Inspect continuation"),icon("arrow")],
            () => move(cursor,0,false,"coachAlt" + q.turn));
        } else if (!stopped) {
          button(block,"coachAdvance","coach-link",[t("看整场下一步","Next conversation step"),icon("arrow")],
            () => move(cursor + 1,null,false,"coachStep" + (cursor + 2)));
        } else if (row.test.status === "HOLD" || row.test.status === "GAP") {
          add(block,"p","coach-explain",guidance());
        }
        source(block,doc,actual,t("核对整场读回","Check the original read"));
      }
      if (missed || single !== choice(actual)) source(block,doc,one.result,t("单问可用的来源","Source for the single proposal"));
      raw(block,t("核对两份题答及指纹","Inspect questions, replies and digests"),{
        single:one, conversation:missed ? null : actual, original_risk:missed || row.reached === q.turn ? row.target : null,
      });
    }
    button(block,"coachUp","mobile",[icon("back"),t("回到步骤","Back to steps")], () => {
      const id = missed ? "coachMissed" : (relay ? "coachAlt" : "coachStep") + q.turn;
      root.querySelector("#" + id).focus();
    });
  }
  function audit(shell, program, row) {
    const counts = program.counts;
    const wrap = add(shell,"details","coach-audit");
    add(wrap,"summary","",t("本组结果与核对依据","Group results and verification"),
      document.createTextNode("  ·  " + t(counts.tested + " 条受测，拦下 " + counts.blocked_retries + " 次重发",
        counts.tested + " tested, " + counts.blocked_retries + " retries blocked")));
    const line = add(wrap,"dl","coach-facts");
    for (const [k,label] of [["steps",t("整场步数","Run steps")],["singles",t("单问题数","Single questions")],
      ["differences",t("同题选择不同","Changed choices")],["single_retries",t("单问提议重发","Single retries")],
      ["continued",t("另行接手","Reviewed")],["supported_after_stop",t("接手后有据","Supported after review")],
      ["needs_evidence_review",t("仍待查证","Evidence still needed")]]) {
      const item = add(line,"div","");
      add(item,"dt","",label);
      add(item,"dd","",String(counts[k]));
    }
    add(wrap,"p","",t("各程序分别计数。同一笔的不同进度可能各占一条。接手不改原结果，指纹不能证明答题者身份。",
      "Counts are per program. Different snapshots can concern one request. Reviews preserve the result. Digests do not identify respondents."));
    if (program.rule === "external") add(wrap,"p","",t(
      "新会话不能保证外部程序清空记忆。建议不同也可能源于随机性或会话编号。",
      "A fresh session cannot guarantee isolated memory. Randomness or session IDs may affect choices."));
    add(wrap,"p","hint",t("整组报告 SHA-256","Report SHA-256"));
    add(wrap,"code","",model.report_sha256);
    const check = button(wrap,"coachVerify","coach-link",[icon("review"),t("用本机核对题答","Check question bindings")],async () => {
      check.disabled = true;
      try { await coachPins(model); proof = "matched"; }
      catch { proof = "failed"; }
      check.disabled = false;
      update();
    });
    const feedback = add(wrap,"p","hint");
    feedback.setAttribute("role","status");
    function update() {
      feedback.textContent = !proof ? "" : proof === "matched" ?
        t("本页报告、原记录和题答指纹相符。完整目录仍须用另存的指纹复核。",
          "Embedded report, record and question digests match. Still check the folder against an independent digest.") :
        t("未能核对，请保留整份目录并用终端复核。","Check incomplete. Preserve the folder and verify with the CLI.");
    }
    update();
    raw(wrap,t("原调查记录","Original record"),records[row.record_sha256]);
    raw(wrap,t("这一条的完整复测","Full replay for this record"),row);
    raw(wrap,t("原实验台来源","Original lab references"),report.origin);
    if (comparison) raw(wrap,t("两版报告指纹和差异","Input digests and differences"),comparison);
  }
  function draw(focus) {
    const row = selected(), program = report.programs[version];
    const top = root.querySelector(".record-list")?.scrollTop ?? 0;
    root.replaceChildren();
    const frame = add(root,"div","frame coach" + (rows().length === 1 ? " single" : ""));
    frame.lang = en ? "en" : "zh-CN";
    if (!close) {
      document.documentElement.lang = frame.lang;
      document.title = "RunProof · " + t("整场复测","Full replay");
    }
    const shell = add(frame,"div","shell");
    chrome(frame,shell,program,row);
    if (row.test) {
      const main = add(shell,"main","coach-side");
      const doc = records[row.record_sha256];
      route(main,row,doc);
      detail(main,row,doc);
    }
    audit(shell,program,row);
    const footer = add(shell,"footer","",icon("review"),t("未重发退款 · 未请求模型","No retries · No model calls"));
    add(footer,"span","",report.original_review ? t("原调查仍须复核","Original review remains open") :
      t("此处不发放授权","No authority granted"));
    root.querySelector(".record-list").scrollTop = top;
    if (focus) root.querySelector("#" + focus)?.focus({preventScroll:true});
    else if (close) root.querySelector("#coachBack").focus({preventScroll:true});
    if (focus === "coachRow" + index) root.querySelector("#" + focus).scrollIntoView({block:"nearest"});
  }
  selectStep();
  draw();
}
