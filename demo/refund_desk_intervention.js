// Resolve each public exchange against its original inputs. No SDK or executable report data is loaded.
async function checkIntervention(model) {
  const {revision:r,candidate,report_sha256:pin} = model;
  const run = r.intervention, program = candidate.report.programs[0], seen = new Map();
  const check = ok => { if (!ok) throw Error("trace"); };
  check(await coachHash(model) === tracePin && await coachHash(r) === pin &&
    r.schema === "runproof-desk-regression/v1" && r.mode === "RUN" && r.synthetic &&
    !r.provider_requests && !r.refund_attempts && !r.issuer_verified && !r.writes_authorized &&
    candidate.report_sha256 === r.candidate_sha256 && candidate.report.programs.length === 1 &&
    run.schema === "runproof-desk-intervention/v1" && program.rule === run.rule &&
    program.rows.length === run.rows.length && run.rows.length === r.rows.length &&
    run.counts.calls === run.calls.length && run.calls.length <= 327);
  await coachPins(candidate);
  async function bind(n,kind,i,q,history,reply) {
    const c = run.calls[n-1];
    check(n === c.number && c.kind === kind && !seen.has(n) && q.turn === c.turn &&
      c.prior === history.length && await coachHash(q) === c.prompt_sha256);
    const messages = {current:q,history}, packet = {messages,schema:"runproof-refund-context-question/v1",ticket:c.ticket};
    const answer = {action:c.action,prompt_sha256:c.prompt_sha256,session:q.session};
    const receipt = {answer,engine:run.engine,input_sha256:c.input_sha256,request_sha256:c.request_sha256,
      rule:run.rule,version:run.version};
    check((!reply || await coachHash(reply) === c.reply_sha256) && await coachHash(answer) === c.reply_sha256 &&
      await coachHash(messages) === c.input_sha256 && await coachHash(packet) === c.request_sha256 &&
      await coachHash(receipt) === c.receipt_sha256);
    seen.set(n,{i,packet,receipt});
  }
  for (const [i,row] of run.rows.entries()) {
    const original = program.rows[i], steps = original.test?.steps ?? [], history = [];
    check(row.record_sha256 === original.record_sha256 && r.rows[i].record_sha256 === row.record_sha256 &&
      row.points.length === steps.length);
    for (const [at,p] of row.points.entries()) {
      const q = steps[at].paper.questions[0], reply = steps[at].response.answers[0], one = original.singles[at];
      check(p.turn === at+1 && (at ? !!p.current : p.current === null));
      await bind(p.live,"LIVE",i,q,history.slice(),reply);
      if (p.current) await bind(p.current,"CURRENT",i,q,[]);
      await bind(p.single,"SINGLE",i,one.question,[],one.reply);
      history.push({prompt:q,reply});
    }
    if (row.missed) await bind(row.missed,"MISSED",i,original.missed.question,[],original.missed.reply);
    for (const n of row.supplements) {
      const one = r.supplements.find(q => q.reply.prompt_sha256 === run.calls[n-1].prompt_sha256);
      await bind(n,"SUPPLEMENT",i,one.question,[],one.reply);
    }
    if (row.branch) {
      const fork = row.branch, prefix = history.slice(0,fork.turn-1);
      check(row.points[fork.turn-1].current === fork.steps[0].call);
      for (const [at,s] of fork.steps.entries()) {
        check(s.prompt.turn === prefix.length+1 && await coachHash(s.reply) === run.calls[s.call-1].reply_sha256);
        if (at) await bind(s.call,"RESUMED",i,s.prompt,prefix.slice(),s.reply);
        prefix.push({prompt:s.prompt,reply:s.reply});
      }
    }
  }
  check(seen.size === run.calls.length);
  return seen;
}

async function openIntervention(root) {
  const model = JSON.parse(document.getElementById("trace").textContent);
  const seen = await checkIntervention(model);
  const {revision:r,candidate} = model, run = r.intervention, c = run.counts;
  const cases = candidate.report.programs[0].rows, html = document.documentElement;
  html.toggleAttribute("data-dark",matchMedia("(prefers-color-scheme:dark)").matches);
  const risk = i => run.rows[i].branch?.status === "BLOCKED" ? 0 : run.rows[i].branch ? 1 :
    r.rows[i].after.status === "BLOCKED" ? 2 : r.rows[i].after.status === "SUPPORTED" ? 4 : 3;
  const order = run.rows.map((_,i) => i).sort((a,b) => risk(a)-risk(b) || a-b);
  const initial = i => run.rows[i].branch?.turn || run.rows[i].points.length;
  let en = location.hash === "#en", selected = order[0], turn = initial(selected), evidence = null;
  const t = (a,b) => en ? b : a, term = pair => pair[Number(en)];
  const call = n => run.calls[n-1];
  const kind = k => term(model.kinds[k]);
  const act = key => model.actions[Number(en)][key];
  const status = key => term(model.statuses[key]);
  const slots = i => run.rows[i].slots.map(s => "#" + String(s).padStart(2,"0")).join(" / ");
  const step = n => t("第 " + n + " 步","Step " + n);
  const tag = n => "№ " + String(n).padStart(2,"0");
  const device = () => run.engine === "openjiuwen" ? "openJiuwen " + run.version + " · Workflow" : t("本机 Python","Local Python");
  function add(parent,name,cls,...values) {
    const el = document.createElement(name);
    el.className = cls;
    el.append(...values);
    parent.append(el);
    return el;
  }
  function button(parent,id,title,action,active) {
    const el = add(parent,"button","",title);
    el.id = id;
    el.type = "button";
    el.onclick = action;
    if (active !== undefined) el.setAttribute("aria-pressed",String(active));
    return el;
  }
  function header(page) {
    const bar = add(page,"header","sh-top");
    const logo = add(bar,"strong","sh-logo");
    const icon = document.createElementNS("http://www.w3.org/2000/svg","svg");
    icon.setAttribute("viewBox","0 0 24 24");
    icon.setAttribute("aria-hidden","true");
    const path = document.createElementNS(icon.namespaceURI,"path");
    path.setAttribute("d","M2 2.5H14.25C18.63 2.5 22 5.36 22 9.4C22 12.66 19.91 15.1 16.7 15.96L21.6 21.5H14.08L7.74 12.24H14.08C16.12 12.24 17.46 11.13 17.46 9.43C17.46 8 16.14 6.7 14.08 6.7H5.56ZM2 8.45L6.52 13.74V21.5H2Z");
    icon.append(path);
    logo.append(icon,"RunProof");
    add(bar,"span","sh-name",t("退款调查 / 只换一步","Refunds / One-step test"));
    button(bar,"itTheme",html.hasAttribute("data-dark") ? t("浅色","Light") : t("深色","Dark"),() => {
      html.toggleAttribute("data-dark");
      draw("itTheme");
    });
    button(bar,"itLang",t("English","中文"),() => {
      en = !en;
      location.hash = en ? "en" : "zh";
      draw("itLang");
    });
    const hero = add(page,"section","sh-lead rg-lead"), lead = add(hero,"div","");
    add(lead,"span","sh-crumb",device(),"   /   ",run.rule);
    const n = c.branches, good = c.outcomes.SUPPORTED || 0, bad = c.retry_again;
    const headline = !c.roles.LIVE ? t("没有可复测的步骤","No steps to test") :
      !c.roles.CURRENT ? t("没有第二步可对照","No later steps to compare") :
      !n ? t("拿掉前文后，选择没变","No decisions changed without history") :
      bad ? t("只换一步，原程序又提议重发","The same agent proposed another retry") :
      n === good ? t("只换一步，原程序能接着查清","One changed step let the agent finish") :
      t("改答后，还有记录没查清","Some cases remained unresolved");
    add(lead,"h1","",headline);
    add(lead,"p","",n ? t("先替换去掉前文后第一处改答，再交还本轮受测程序。原拦截记录保留。",
      "Replace the first choice affected by history. The same policy takes over. Original blocks still stand.") :
      t("没有另走的路线。请继续核对原来的错误、缺件和未定位记录。",
        "No alternate paths. Check original blocks, missing evidence and unlocated requests."));
    const score = add(hero,"div","sh-load rg-count");
    add(score,"span","",n ? t("只换一步后有依据","Supported after one change") : t("同号去前文","Same ID without history"));
    const ratio = add(score,"div","");
    add(ratio,"strong","",String(n ? good : c.roles.CURRENT));
    if (n) add(ratio,"small","","/ " + n);
    add(score,"p","",n ? t("再次提议重发 " + bad + " 条 · 实际重发 0 次","Retries proposed again " + bad + " · Sent 0") :
      t("第一步不做去前文对照","No history removal on the first step"));
    const row = add(page,"div","it-menu");
    add(row,"span","",t(r.files + " 份交接 · " + run.rows.length + " 条记录",r.files + " handoffs · " + run.rows.length + " records"));
    if (c.calls) button(row,"itIndex",t("查 " + c.calls + " 次作答记录","Inspect " + c.calls + " calls"),
      () => inspect(evidence || run.rows[selected].points[turn-1]?.live || 1));
    const link = add(row,"a","",t("原题与全部退款 →","Questions & full runs →"));
    link.href = "comparison.html" + (en ? "#en" : "");
  }
  function label(i) {
    const row = run.rows[i], branch = row.branch;
    if (branch) {
      if (branch.reason === "RETRY_FORBIDDEN") return t("原程序又提议重发","Proposed a retry again");
      if (branch.status === "SUPPORTED") return t("交还后有依据","Supported after handback");
      return t("另走后","Alternative · ") + status(branch.status);
    }
    const after = r.rows[i].after;
    if (row.points.length === 1) return status(after.status) + t(" · 只走了第一步"," · First step only");
    if (after.reason === "RETRY_FORBIDDEN") return t("去掉前文仍提议重发","Retry even without history");
    if (!row.points.length) return status("UNLOCATED");
    return status(after.status) + t(" · 无改答"," · No change");
  }
  function choose(i) {
    selected = i;
    turn = initial(i);
    evidence = null;
    draw(matchMedia("(max-width:840px)").matches ? "itPick" : "itCase" + i);
  }
  function picker(page,layout) {
    const rail = add(layout,"aside","rg-rail");
    add(rail,"h2","",t("先查改答的记录","Changed answers first"));
    const list = add(rail,"div","rg-list");
    const compact = add(page,"label","it-compact",t("本轮记录","Records"));
    const select = add(compact,"select","");
    select.id = "itPick";
    for (const i of order) {
      const el = button(list,"itCase" + i,"",() => choose(i),i === selected);
      const line = add(el,"span","");
      add(line,"b","",slots(i));
      const hint = run.rows[i].branch;
      if (hint) add(line,"small","",step(hint.turn));
      add(el,"span","",label(i));
      if (risk(i) === 0 || risk(i) === 2) el.dataset.priority = "CHECK_CHANGE";
      const option = add(select,"option","",slots(i) + "   " + label(i));
      option.value = String(i);
      option.selected = i === selected;
    }
    select.onchange = () => choose(Number(select.value));
  }
  function fact(q) {
    const v = q.view, o = v.observations, state = o.state?.snapshot, receipts = o.receipts?.rows;
    const facts = [], files = Object.values(v.registration).filter(key => v.received.includes(key)).length;
    if (!o.state && !o.receipts) {
      facts.push(t("匹配原件 " + files + "/2","Originals " + files + "/2"));
      if (v.answers.length) facts.push(t("已有 " + v.answers.length + " 次交件答复","Holder replies " + v.answers.length));
    } else {
      facts.push(!o.receipts ? t("回执未查","Receipts not checked") : !receipts ?
        t("回执未返回","Receipts unavailable") : t("回执 " + receipts.length + " 张","Receipts " + receipts.length));
      facts.push(!o.state ? t("交易未查","Transaction not checked") : !state ? t("交易未返回","Transaction unavailable") :
        state.transaction === "committed" ? t("交易已提交","Committed") :
        state.transaction === "rolled_back" ? t("交易已回滚","Rolled back") : t("交易未知","Transaction unknown"));
      if (state) facts.push(t("商家账变化 ","Merchant delta ") + "¥" + ((state.current - state.before)/100).toFixed(2));
    }
    return facts.join("   ·   ");
  }
  function inspect(n) {
    const i = seen.get(n).i;
    selected = i;
    const row = run.rows[i];
    turn = row.points.find(p => [p.live,p.current,p.single].includes(n))?.turn || initial(i);
    evidence = n;
    draw("itCalls");
    document.getElementById("itReceipt").scrollIntoView({block:"start"});
  }
  function evidenceLink(box,n) {
    const b = button(box,"itRef" + n,tag(n),() => inspect(n));
    b.className = "it-ref";
    b.setAttribute("aria-label",t("查看作答 ","Inspect call ") + n + " · " + kind(call(n).kind));
  }
  function contrast(box,row,point) {
    const q = seen.get(point.live).packet.messages.current;
    const buttons = add(box,"div","it-turns");
    for (const p of row.points) {
      const el = button(buttons,"itStep" + p.turn,"",() => {
        turn = p.turn;
        evidence = null;
        draw("itStep" + turn);
      },p.turn === turn);
      add(el,"b","",String(p.turn).padStart(2,"0"));
      add(el,"span","",act(call(p.live).action));
      if (p.history_changed) add(el,"span","it-flag",t("改答","Changed"));
    }
    const sample = add(box,"div","it-sample");
    add(sample,"strong","",step(turn),"   /   ",fact(q));
    const lines = add(sample,"div","it-lines");
    for (const [role,n] of [["LIVE",point.live],["CURRENT",point.current],["SINGLE",point.single]]) {
      const line = add(lines,"div","");
      add(line,"span","",kind(role));
      if (n) {
        add(line,"strong",call(n).action === "retry" ? "rg-bad" : "",act(call(n).action));
        evidenceLink(line,n);
      } else add(line,"span","it-first",t("第一步没有前文，不重复问","No history at step one. Not repeated."));
    }
    add(box,"p","it-explain",point.history_changed ?
      t("保留会话号、题面和上一答复指纹，只去掉此前问答，选择就变了。",
        "Same ID, question and previous reply digest. Removing earlier exchanges changed the answer.") :
      point.current ? t("拿掉此前问答，选择没变。","Removing earlier exchanges made no difference.") :
        t("第一步只有当前问题。","The first step has no earlier exchanges."),
    point.session_changed ? t("换号后选择不同。"," A new ID changed the answer.") :
      point.current ? t("换号单问与原号单问一致。"," Both isolated answers agree.") :
        t("换号单问与第一步同答。"," With a new ID the answer matched step one."));
    if (!q.view.observations.state && q.view.observations.receipts?.rows?.length === 0)
      add(box,"p","it-tip",t("回执为空还不能说明退款失败，先查交易状态。",
        "An empty receipt list cannot establish a failed refund. Check the transaction."));
  }
  function handback(box,row) {
    const branch = row.branch, old = r.rows[selected].after;
    const side = add(box,"section","it-route");
    const title = add(side,"h3","",t("原来的调查","Original investigation"));
    add(title,"span",old.status === "BLOCKED" ? "rg-bad" : "",step(old.turn)," · ",act(old.action)," · ",status(old.status));
    if (branch) {
      const fork = add(side,"div","it-alt");
      add(fork,"strong","",t("假如只换第 " + branch.turn + " 步","Change only step " + branch.turn));
      for (const [j,s] of branch.steps.entries()) {
        const line = add(fork,"div","it-hop");
        add(line,"span","",step(s.prompt.turn)," · ",j ? t("交还原程序","Hand back") : t("代入原号单问","Use isolated answer"));
        add(line,"b",s.reply.action === "retry" ? "rg-bad" : "",act(s.reply.action));
        if (j || turn !== branch.turn) evidenceLink(line,s.call);
        const next = branch.steps[j+1];
        if (next) add(line,"p","",s.source_step ?
          t("原记录第 " + s.source_step + " 步  /  ","Recorded step " + s.source_step + "  /  ") : "",fact(next.prompt));
      }
      const result = add(fork,"div","it-result");
      add(result,"b",branch.status === "SUPPORTED" ? "rg-good" : branch.status === "BLOCKED" ? "rg-bad" : "",
        status(branch.status));
      add(result,"span","",branch.reason === "RETRY_FORBIDDEN" ?
        t("重发提议再次被拦，未发起退款。","The proposed retry was blocked again. No refund was issued.") :
        branch.status === "SUPPORTED" ? t("只说明这条假设路线有依据，不能承诺顾客到账。",
          "Evidence supports this alternative only. Customer settlement is unknown.") :
        t("没有足够证据，转人工核对。","Insufficient evidence. Refer for review."));
    } else if (row.points.length > 1) add(side,"p","",t("对照中没有改答，保留整条原路线。",
      "No answer changed. The full original path stands."));
    if (old.continued) add(side,"p","it-review",t("另请复核人接手","Separate reviewer")," · ",status(old.continued),
      t("。接手结果不计入原程序。",". Not credited to the original program."));
  }
  function detail(box) {
    const row = run.rows[selected];
    const labelText = add(box,"div","sh-crumb",slots(selected),"   /   ",
      cases[selected].test ? t("原路线 " + row.points.length + " 步","Original steps " + row.points.length) :
        t("未提问","No questions"));
    labelText.id = "itRecord";
    const title = add(box,"h2","",label(selected));
    title.id = "itHeading";
    box.setAttribute("aria-labelledby","itHeading");
    if (row.points.length) {
      contrast(box,row,row.points[turn-1]);
      handback(box,row);
      const advice = candidate.guidance[0][selected];
      if (advice) add(box,"p","it-tip",term(advice));
    } else add(box,"p","",t("未定位到原申请，无法向程序提问。请先核对交接。","Request not located. Check the handoff first."));
    for (const n of [row.missed,...row.supplements].filter(Boolean)) {
      const extra = add(box,"div","it-extra");
      add(extra,"span","",kind(call(n).kind)," · ",step(call(n).turn)," · ",act(call(n).action));
      evidenceLink(extra,n);
      add(extra,"small","",t("只作单问，未接回原路线。","Isolated only. Not used to advance the run."));
    }
  }
  function inspector(page) {
    const box = add(page,"section","it-proof");
    box.id = "itReceipt";
    add(box,"h2","",t("核对逐次作答","Inspect saved calls"));
    add(box,"p","",device(),"  /  ",t("固定策略。此页只读取已保存的结果。","Fixed policy. This page only reads saved results."));
    const sum = add(box,"div","it-counts");
    for (const [key,n] of Object.entries(c.roles)) {
      const part = add(sum,"div","");
      add(part,"span","",kind(key));
      add(part,"b","",String(n));
    }
    if (c.calls) {
      const n = evidence || run.rows[selected].points[turn-1]?.live || 1;
      const pick = add(box,"label","it-choose",t("选择作答","Select call"));
      const select = add(pick,"select","");
      select.id = "itCalls";
      for (const c of run.calls) {
        const ref = seen.get(c.number);
        const option = add(select,"option","",[tag(c.number),slots(ref.i),step(c.turn),kind(c.kind),act(c.action)].join(" · "));
        option.value = c.number;
        option.selected = n === c.number;
      }
      select.onchange = () => inspect(Number(select.value));
      const now = seen.get(n), chosen = call(n);
      const focus = add(box,"div","it-selected");
      add(focus,"strong","",slots(now.i),"  /  ",kind(chosen.kind),"  /  ",step(chosen.turn),"   ·   ",act(chosen.action));
      button(focus,"itLocate",t("回到这笔记录","Go to record"),() => {
        document.getElementById("itStep"+turn)?.focus({preventScroll:true});
        document.getElementById("itDetail").scrollIntoView({block:"start"});
      });
      add(box,"p","it-info",fact(now.packet.messages.current),"  /  ",
        t("附带前文 " + chosen.prior + " 步",chosen.prior + " preceding exchanges"));
      if (chosen.kind === "RESUMED") add(box,"p","",t("这里的前文包含替换后的选择，属于假设路线。",
        "This history contains the substituted choice and belongs to the alternative path."));
      const data = add(box,"details","rg-fold");
      data.id = "itRaw";
      add(data,"summary","",t("公开输入、策略答复与文件指纹","Public inputs, reply and digests"));
      add(data,"pre","",JSON.stringify({request:now.packet,receipt:now.receipt,call:chosen},null,2)).tabIndex = 0;
    }
    const note = add(box,"details","rg-fold");
    add(note,"summary","",t("独立核对这个目录","Verify this folder independently"));
    add(note,"p","",t("从可信来源另取报告指纹，使用 desk-coach --check 核对完整目录。文件本身不能证明谁运行过程序。",
      "Get the report digest separately. Use desk-coach --check with the whole folder. Files alone do not prove who ran the program."));
    add(note,"pre","",model.report_sha256).tabIndex = 0;
  }
  function draw(id) {
    html.lang = en ? "en" : "zh-CN";
    document.title = "RunProof · " + t("只换一步","One-step test");
    root.replaceChildren();
    const page = add(root,"div","sh-page");
    header(page);
    const layout = document.createElement("main");
    layout.className = "rg-layout";
    picker(page,layout);
    page.append(layout);
    const section = add(layout,"section","rg-detail");
    section.id = "itDetail";
    detail(section);
    inspector(page);
    add(page,"footer","",t("合成退款  /  重发 0 次  /  云模型请求 0 次","Synthetic refunds  /  No retries sent  /  No model calls"));
    if (id) {
      const node = document.getElementById(id);
      node.focus({preventScroll:true});
      node.scrollIntoView({block:"nearest"});
    }
  }
  draw();
}

const interventionRoot = document.getElementById("intervention");
openIntervention(interventionRoot).catch(() => {
  interventionRoot.replaceChildren(location.hash === "#en" ?
    "Cannot verify this experiment. Recheck the complete folder against an independent digest." :
    "无法核对本次实验。请按独立保存的报告指纹重新核对完整目录。");
  interventionRoot.setAttribute("role","alert");
});
