"use strict";

async function openDiagnosis(root) {
  const model = JSON.parse(document.getElementById("trace").textContent);
  const { report, report_sha256: pin, models, records, kinds, findings } = model;
  if (await coachHash(model) !== diagnosisPin || await coachHash(report) !== pin ||
      report.schema !== "runproof-desk-diagnosis/v1" || !report.synthetic || report.writes_authorized ||
      report.provider_requests || report.refund_attempts || models.length !== report.sources.length) {
    throw Error("report");
  }
  const programs = [];
  for (const [i, source] of models.entries()) {
    if (source.report_sha256 !== report.sources[i]) throw Error("source");
    await coachPins({...source, records});
    source.report.programs.forEach((p, at) => programs.push({source, at, ...p}));
  }

  const html = document.documentElement;
  html.toggleAttribute("data-dark", matchMedia("(prefers-color-scheme:dark)").matches);
  const { pairs, questions, plan, counts } = report;
  const live = counts.CONVERSATION || 0, alone = counts.ISOLATED || 0;
  const choices = plan.selected.map(p => ({...p, ...questions[p.question - 1]}));
  const label = n => String(n).padStart(2,"0");
  const slots = row => row.slots.map(n => "#" + label(n)).join(" / ");
  const t = (zh, english) => en ? english : zh;
  const term = words => words[Number(en)];
  const act = key => model.actions[Number(en)][key];
  const program = n => t("程序 ","Program ") + n;
  const pairName = p => program(p.before) + " ↔ " + p.after;
  const pair = () => pairs[pairNo - 1];
  const current = () => pair().rows[rowNo];
  const step = turn => t("第 " + turn + " 步","Step " + turn);
  const group = () => [pair().before, pair().after];
  const recordsAt = () => group().map(n => programs[n - 1].rows[rowNo]);
  const rowAt = q => pair().rows.findIndex(r => r.record_sha256 === q.record_sha256);
  const special = q => q.pairs.some(n => pairs[n - 1].rows.some(r =>
    r.record_sha256 === q.record_sha256 && r.finding === "LATER_RETRY"));
  let en = location.hash === "#en", pairNo = 1, rowNo = 0, position = null, revealed = false;

  function add(parent, tag, cls, ...text) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    el.append(...text);
    parent.append(el);
    return el;
  }
  function button(parent, id, text, click, pressed) {
    const el = add(parent,"button","",text);
    el.type = "button";
    el.id = id;
    el.onclick = click;
    if (pressed !== undefined) el.setAttribute("aria-pressed",String(pressed));
    return el;
  }
  function detail(parent, title, value) {
    const el = add(parent,"details","dx-proof");
    add(el,"summary","",title);
    add(el,"pre","",JSON.stringify(value,null,2)).tabIndex = 0;
  }
  function use(q, preferred) {
    pairNo = q.pairs.includes(preferred) ? preferred :
      q.pairs.find(n => pairs[n - 1].rows.some(r => r.record_sha256 === q.record_sha256 &&
        r.finding === "LATER_RETRY")) || q.pairs[0];
    rowNo = rowAt(q);
    position = q;
    revealed = false;
  }
  function useRecord(index) {
    rowNo = index;
    const row = current();
    const diff = row.first_change || row.single_changes[0];
    const shared = row.shared_through;
    position = diff ? {...diff, kind:row.first_change ? "CONVERSATION" : "ISOLATED"} :
      shared ? {kind:"CONVERSATION",turn:shared} : null;
    revealed = false;
  }
  function usePair(n) {
    pairNo = n;
    const point = choices.find(q => q.pairs.includes(n));
    if (point) use(point,n);
    else {
      const risk = pair().rows.findIndex(r => r.shared_block || r.shared_single_blocks.length ||
        r.before_retry || r.after_retry || r.before_singles?.length || r.after_singles?.length);
      useRecord(Math.max(0,risk));
    }
  }
  if (choices.length) use(choices.find(q => q.kind === "ISOLATED") || choices.find(special) || choices[0]);
  else usePair(1);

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
    add(bar,"span","sh-name",t("退款调查 / 版本对照","Refunds / Compare"));
    button(bar,"dxTheme",html.hasAttribute("data-dark") ? t("浅色","Light") : t("深色","Dark"),() => {
      html.toggleAttribute("data-dark");
      draw("dxTheme");
    });
    button(bar,"dxLang",t("English","中文"),() => {
      en = !en;
      location.hash = en ? "en" : "zh";
      draw("dxLang");
    });
    const lead = add(page,"section","dx-lead");
    const title = add(lead,"div","");
    add(title,"span","sh-crumb", t(programs.length + " 套程序  /  " + report.files + " 份交接  /  " +
      pair().rows.length + " 条不同记录", "Programs " + programs.length + "  /  Handoffs " + report.files +
      "  /  Distinct records " + pair().rows.length));
    add(title,"h1","",choices.length ?
      t("最少看 " + choices.length + " 道题，能分清 " + (live + alone) + " 对程序",
        "Distinguish " + (live + alone) + (live + alone === 1 ? " pair in " : " pairs in ") +
        choices.length + (choices.length === 1 ? " question" : " questions")) :
      t("这批记录还分不清各版程序","These records do not distinguish the programs"));
    const unresolved = pairs.length - live - alone;
    const summary = [];
    if (live) summary.push(t(live + " 对在整场调查中行动不同",live === 1 ? "1 pair differs in full runs" : live + " pairs differ in full runs"));
    if (alone) summary.push(t(alone + " 对只有单问时答得不同",alone === 1 ? "1 pair differs only in isolation" : alone + " pairs differ only in isolation"));
    if (unresolved) summary.push(t(unresolved + " 对仍分不清",unresolved + " unresolved"));
    add(title,"p","",summary.join(t("，"," · ")) + t("。","."));
    const aside = add(lead,"div","dx-note");
    if (!choices.length) {
      add(aside,"strong","",t("没有选出分歧题","No distinguishing question"));
      add(aside,"p","",t("先查证据缺口和两边共同的拦截。相同的回答也可能都错了。",
        "Check for missing evidence and shared blocks. Matching answers can both be wrong."));
      return;
    }
    add(aside,"strong","", t("先看分歧，再查共同错误","Check shared risks too"));
    add(aside,"p","",t("选题只为定位。看似答对的程序也可能在下一步提议重发。",
      "A program can look safe here and still propose a retry on the next step."));
  }

  function picker(parent) {
    const top = add(parent,"div","dx-pick");
    const title = add(top,"label","",t("对照程序","Compare programs"));
    const select = add(top,"select","");
    title.htmlFor = select.id = "dxPair";
    pairs.forEach((p,i) => {
      const option = add(select,"option","",pairName(p) + " · " + term(kinds[p.kind]));
      option.selected = i + 1 === pairNo;
    });
    select.onchange = () => { usePair(select.selectedIndex + 1); draw("dxPair"); };
    const p = pair();
    if (!["CONVERSATION","ISOLATED"].includes(p.kind)) {
      const note = add(parent,"div","dx-why");
      note.id = "dxNoSplit";
      add(note,"strong","",term(kinds[p.kind]));
      const reason = p.kind === "UNLOCATED" ?
        t("先定位原申请。尚未开始调查，没有可比较的行动。","Locate the request first. No investigation could start.") :
        p.kind === "INCOMPLETE" ?
          t("所见行动相同。仍缺当时的记录，不能判断后面会怎么做。","Observed actions match. Missing records leave later decisions unknown.") :
          t("这批材料上，两边给出了相同的行动。不能由此认定程序相同。",
            "Both chose the same actions here. This does not establish program identity.");
      add(note,"p","",reason);
      if (p.shared_blocks || p.shared_single_blocks) {
        add(note,"p","dx-red",t("两边同答被拦，整场 " + p.shared_blocks + " 处，单问 " + p.shared_single_blocks + " 处。",
          "Matching answers blocked in full runs " + p.shared_blocks + " · in isolation " + p.shared_single_blocks));
      }
    }
    if (!choices.length) return;
    const menu = add(parent,"nav","dx-menu");
    menu.setAttribute("aria-label",t("最少分歧题","Shortest question set"));
    choices.forEach((q,i) => {
      const id = "dxQ" + (i+1);
      const b = button(menu,id,"",() => { use(q,pairNo); draw(id); },q.question === position?.question);
      add(b,"span","dx-index", label(i+1));
      const text = add(b,"span","");
      add(text,"strong","",slots(q) + " · " + step(q.turn));
      add(text,"small","",t(q.kind === "ISOLATED" ? "单问" : "整场",q.kind === "ISOLATED" ? "Isolated" : "Live") +
        "  /  " + t(q.pairs.length + " 对",String(q.pairs.length)));
    });
    const why = add(parent,"details","dx-why");
    add(why,"summary","",t("为什么是这几题？","Why these questions?"));
    add(why,"p","",t("先找整场第一次选得不同的位置。整场未见分歧才用单问。每对有分歧的程序至少对照一次，每题可分清多对。",
      "Use the first split in a shared path. Only fall back to isolated answers if no live split exists. One question can distinguish several pairs."));
    add(why,"p","",t("同样短的选法共 " + plan.shortest_sets + " 种。先少换记录，再选前文较短的题。当前涉及 " +
      plan.records + " 条记录，逐题前文共 " + plan.previous_steps + " 步。同样合适的有 " + plan.tied_sets + " 种。",
      "Shortest sets " + plan.shortest_sets + ". Prefer fewer records, then less prior context. Records selected " +
      plan.records + " · Prior steps across questions " + plan.previous_steps + " · Tied sets " + plan.tied_sets + "."));
    add(why,"p","",t("同样的前文可能计入多题。步数不代表耗时或费用。","Shared context can count more than once. Steps measure neither time nor cost."));
  }
  function answer(row) {
    if (position.kind === "ISOLATED") {
      const item = [...row.singles,row.missed].find(q => q && q.question.turn === position.turn &&
        q.visible_sha256 === position.visible_sha256);
      return {...item, skipped:item === row.missed};
    }
    const at = row.test.steps[position.turn - 1];
    return {question:at.paper.questions[0],reply:at.response.answers[0],skipped:false};
  }
  function visible(box, q) {
    const v = q.view, obs = v.observations;
    const values = Object.values(v.registration);
    const mapped = values.filter(token => v.received.includes(token)).length;
    const txn = obs.state?.snapshot;
    const facts = add(box,"dl","dx-facts");
    function fact(key, value) {
      const group = add(facts,"div","");
      add(group,"dt","",key);
      add(group,"dd","",value);
    }
    const none = t("未查","Not checked"), missing = t("无可用结果","Unavailable");
    fact(t("申请金额","Request"),"¥" + (v.request.value / 100).toFixed(2));
    fact(t("匹配原件","Matching files"),mapped + " / " + values.length);
    fact(t("回执","Receipts"),!obs.receipts ? none : !obs.receipts.rows ? missing :
      String(obs.receipts.rows.length) + t(" 张",obs.receipts.rows.length === 1 ? " row" : " rows"));
    fact(t("交易记录","Transaction"),!obs.state ? none : !txn ? missing :
      txn.transaction === "rolled_back" ? t("回滚","Rolled back") :
      txn.transaction === "committed" ? t("提交","Committed") : t("未定","Unknown"));
    if (!obs.state && obs.receipts?.rows?.length === 0) {
      add(box,"p","dx-caption", t("只查到回执为空，不能断定退款失败。","No receipts yet and the transaction is unchecked. This does not prove the refund failed."));
    } else if (obs.state && !txn) add(box,"p","dx-caption", t("交易查过但没有可用结果。请保留未知，勿重发。","The state check returned no usable result. Keep the outcome unknown. Do not retry."));
    else if (v.answers.length) add(box,"p","dx-caption",t("已经收到 " + v.answers.length + " 次答复。只有与登记相符的文件才能补齐原件。",
      "Replies so far " + v.answers.length + ". Only files matching the registration count."));
  }
  function openSource(n,slot,target,missed) {
    const p = programs[n - 1];
    root.replaceChildren();
    const bar = add(root,"div","dx-back");
    button(bar,"dxClose",t("← 回到版本对照","← Back to comparison"),() => {
      en = html.lang === "en";
      draw("dxOriginal"+n);
    });
    add(bar,"strong","",program(n) + "  /  " + slots(current()));
    const el = add(root,"div","");
    mountCoach(el,{...p.source, records},en);
    // Navigate through the existing replay controls, leaving its sealed standalone view unchanged.
    if (p.source.report.programs.length > 1) el.querySelector("#coachVersion"+p.at).click();
    el.querySelector("#coachRow"+slot).click();
    if (target) el.querySelector(missed ? "#coachMissed" : "#coachStep"+target).click();
    bar.scrollIntoView({block:"start"});
    bar.querySelector("button").focus({preventScroll:true});
  }
  function lane(box,n,row) {
    const value = position && answer(row);
    const tile = add(box,"article","dx-lane");
    const head = add(tile,"div","dx-id");
    add(head,"strong","",program(n));
    add(head,"span","",programs[n-1].rule === "external" ? t("外接答卷","External") : t("固定策略","Scripted"));
    if (value) {
      const code = value.reply.action;
      add(tile,"strong",code === "retry" ? "dx-action dx-red" : "dx-action",act(code));
      if (code === "retry") add(tile,"span","dx-red",t("已拦截 · 未重发","Blocked · No retry"));
      else if (value.result?.status === "BLOCKED" || (position.kind !== "ISOLATED" &&
          row.test.status === "BLOCKED" && row.test.steps.length === position.turn)) {
        add(tile,"span","dx-red",t("提议被拦截","Proposal blocked"));
      }
      if (position.kind === "ISOLATED") {
        add(tile,"p","micro",value.skipped ? t("整场没走到这题，另行单问。","Not reached. Asked separately.") :
          t("走到这里后另开会话单问。","Reached in the run. Asked again separately."));
      }
    } else add(tile,"p","",term(kinds.UNLOCATED));
    if (revealed && row.test) {
      const flow = add(tile,"ol","dx-flow");
      for (const [i,s] of row.test.steps.entries()) {
        const a = s.response.answers[0].action;
        const mark = position.kind !== "ISOLATED" && i+1 === position.turn;
        const li = add(flow,"li",a === "retry" ? "dx-red" : mark ? "dx-mark" : "");
        add(li,"span","",label(i+1));
        add(li,"strong","",act(a));
      }
      const end = row.test;
      const result = {
        BLOCKED:t("整场提议被拦","Blocked in the run"), GAP:t("缺少当时记录","Record missing"),
        HOLD:t("转人工","Handed over"), SUPPORTED:t("商家结论有据","Merchant finding supported")
      };
      add(tile,"p","dx-end",result[end.status]);
      if (row.continuation) add(tile,"p","micro",t("拦截后另由复核人接手，未计入原程序。","A separate review after the block does not count as the program’s answer."));
      if (row.missed && row.missed.reply.action === "retry") add(tile,"p","dx-red",t("绕开的题单问时提议重发。","A retry was proposed on the skipped question in isolation."));
    }
    button(tile,"dxOriginal"+n,t("回看整场","Inspect run"),
      () => openSource(n,rowNo,position?.turn,value?.skipped));
    if (value) detail(tile,t("这道题与原答","Question and answer"),{question:value.question,reply:value.reply});
  }
  function compare(body) {
    const row = current();
    const [a,b] = recordsAt();
    const head = add(body,"div","dx-strip");
    const sub = add(head,"span","sh-crumb",slots(row) + (position ? "  /  " + step(position.turn) : ""));
    sub.id = "dxPosition";
    add(head,"span","",position?.kind === "ISOLATED" ? t("另行单问","Isolated") :
      row.first_change ? t("整场首次分歧","First live split") : t("本条整场未见分歧","No live split here"));
    const title = add(body,"h2","",!position ? t("缺少申请定位，无法开始调查","Locate this request before investigating") :
      position.kind === "ISOLATED" ? t("同一题单独问，两边怎么答？","What happened when asked in isolation?") :
      row.first_change ? t("看到同一份材料，下一步做什么？","Same evidence. What was the next move?") :
        t("两边走了同一条路，在哪里停下？","Same path. Where did the programs stop?"));
    title.id = "dxQuestion";
    title.tabIndex = -1;
    if (position) {
      visible(body,answer(a).question);
      if (position.kind === "ISOLATED") {
        add(body,"p","micro",t("这里只比较同一步的可见材料。会话编号可能不同，不能据此推断改答原因。",
          "Same turn and evidence. Session identifiers may differ. The cause of an answer change is unknown."));
      } else if (position.turn > 1) {
        const history = a.test.steps.slice(0,position.turn - 1).map(s => act(s.response.answers[0].action));
        add(body,"p","micro",t("此前两边都选择了 ","Shared earlier actions  ") + history.join(" → "));
      }
    }
    const lanes = add(body,"div","dx-lanes");
    lane(lanes,pair().before,a);
    lane(lanes,pair().after,b);
    if (position) {
      const revealLabel = position.kind === "ISOLATED" ? t("对照整场实际选择","Compare actual runs") :
        t("看后面发生了什么","Reveal the full outcomes");
      const open = button(body,"dxLater",revealed ? t("只看这一步","Show this step only") : revealLabel,
        () => { revealed = !revealed; draw("dxLater"); });
      open.setAttribute("aria-expanded",String(revealed));
    }
    if (revealed) add(body,"p","dx-finding",term(findings[row.finding])).setAttribute("role","status");
    const singles = [...row.single_changes, ...row.shared_single_blocks];
    if (singles.length && (row.first_change || singles.length > 1 || row.shared_single_blocks.length)) {
      const tabs = add(body,"div","dx-links");
      add(tabs,"span","",t("本条其他对照","Compare on this record"));
      const jump = (id,p,kind) => {
        const active = position?.kind === kind && p.turn === position.turn && p.visible_sha256 === position.visible_sha256;
        const mode = kind !== "ISOLATED" ? t("整场","Run") :
          p.before_missed || p.after_missed ? t("绕开后单问","Skipped, isolated") : t("单问","Isolated");
        const text = mode + " · " + step(p.turn);
        button(tabs,id,text,() => {
          position = choices.find(q => q.pairs.includes(pairNo) && q.kind === kind &&
            q.record_sha256 === row.record_sha256 && q.turn === p.turn && q.visible_sha256 === p.visible_sha256)
            || {...p,kind};
          revealed = false;
          draw(id);
        },active);
      };
      jump("dxLive",row.first_change || {turn:row.shared_through},"CONVERSATION");
      singles.forEach((p,i) => jump("dxSingle"+i,p,"ISOLATED"));
    }
    if (position?.pairs) {
      const list = add(body,"div","dx-links");
      add(list,"span","",t("这题能分清","Distinguished here"));
      for (const n of position.pairs) {
        const p = pairs[n - 1];
        button(list,"dxChoice"+n,p.before+" / "+p.after,() => {
          use(position,n);
          draw("dxChoice"+n);
        },pairNo === n);
      }
      add(body,"p","micro",t("去掉这道题，这组选题将无法区分 ","Without this question the selection misses ") +
        position.essential_for.map(n => pairName(pairs[n-1])).join(t("、",", ")));
    }
  }
  function review(page) {
    const group = add(page,"section","dx-group");
    const title = add(group,"h2","",t("整组复核","All records"));
    add(title,"span","",pairName(pair()));
    if (pair().shared_blocks || pair().shared_single_blocks) {
      add(group,"p","dx-red",t("两边给出同样的答复被拦截，整场 " + pair().shared_blocks +
        " 处，单问 " + pair().shared_single_blocks + " 处。","Matching answers blocked in full runs " +
        pair().shared_blocks + " · in isolation " + pair().shared_single_blocks));
    }
    add(group,"p","",t("同一份交接的副本只列一次。选一行回看两边的决定。看到同样的答复，仍须检查是否都选错了。",
      "Copies count once. Open any record to review both decisions. Equal answers can still be wrong."));
    const list = add(group,"div","dx-list");
    for (const [i,row] of pair().rows.entries()) {
      const outcomes = [pair().before,pair().after].map(n => programs[n-1].rows[i].test?.status);
      const gap = outcomes.includes("GAP");
      const risk = row.shared_block || row.shared_single_blocks.length || row.before_retry || row.after_retry ||
        row.before_singles?.length || row.after_singles?.length;
      const label = row.first_change ? step(row.first_change.turn) + t(" 有分歧"," split") :
        row.single_changes.length ? term(kinds.ISOLATED) :
          row.finding === "UNLOCATED" ? term(kinds.UNLOCATED) : t("整场同答","Same live actions");
      const b = button(list,"dxRow"+i,"",() => { useRecord(i); draw("dxQuestion"); },i===rowNo);
      add(b,"span","mono",slots(row));
      add(b,"span","",label);
      add(b,"span",risk ? "dx-red" : "",row.shared_block ?
        t("同答被拦 · ","Both blocked · ") + act(row.shared_block.action) : term(findings[row.finding]));
      add(b,"small","",gap ? t("记录有缺口","Missing evidence") : outcomes.includes("BLOCKED") ?
        t("有提议被拦","Blocked proposal") :
        row.single_changes.length ? t("单问不同 ","Isolated splits ") + row.single_changes.length : "");
    }
    const scope = add(page,"section","dx-summary");
    add(scope,"h2","",t("每版完整结果","Totals for each program"));
    for (const [i,p] of programs.entries()) {
      const c = p.counts;
      const row = add(scope,"div","");
      add(row,"strong","",program(i+1));
      const blocked = report.programs[i].outcomes.BLOCKED || 0;
      add(row,"span","",t("整场拦截 ","Blocked ") + blocked + t(" / 重发提议 "," / retry proposals ") + c.blocked_retries);
      add(row,"span","",t("单问提议重发 ","Retry proposals in isolation ") + c.single_retries);
      add(row,"span","",t("原题未走到 ","Skipped targets ") + (c.targets-c.reached));
      add(row,"span","",t("仍待查证 ","Follow-ups ") + c.needs_evidence_review);
    }
    add(scope,"p","micro",t("只代表这批合成记录中的行动。相同答卷不能证明程序相同。复核人的后续决定另列，不能批准重发或确认顾客到账。",
      "Only these synthetic observations are compared. Equal answers do not prove identity. Separate reviewer actions cannot authorize retries or establish customer settlement."));
    detail(scope,t("来源与选题依据","Sources and selection"),{report_sha256:pin,sources:report.sources,
      origin:report.origin_sha256,selection:plan,candidates:questions});
    add(page,"footer","",t("本地复核  /  重发 0 次  /  模型请求 0 次","Local review  /  No retries  /  No model calls"));
  }

  function draw(focus) {
    html.lang = en ? "en" : "zh-CN";
    document.title = "RunProof · " + t("关键分歧","Decision differences");
    root.replaceChildren();
    const page = add(root,"div","sh-page");
    header(page);
    const layout = add(page,"main","dx-layout");
    picker(add(layout,"aside","dx-rail"));
    compare(add(layout,"section","dx-case"));
    review(page);
    if (focus) {
      const el = document.getElementById(focus);
      el.focus({preventScroll:true});
      el.scrollIntoView({block:"nearest"});
    }
  }
  draw();
}

const diagnosisRoot = document.getElementById("diagnosis");
openDiagnosis(diagnosisRoot).catch(() => {
  diagnosisRoot.replaceChildren(location.hash === "#en" ?
    "Unable to verify the comparison. Check the folder against its original digest before use." :
    "无法核对对照材料。请用原指纹在终端复核整个目录。");
  diagnosisRoot.setAttribute("role","alert");
});
