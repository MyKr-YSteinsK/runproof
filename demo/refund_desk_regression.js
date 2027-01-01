// Read a sealed local model. Never send a question, run a candidate or query an external source.
async function openRegression(root) {
  const m = JSON.parse(document.getElementById("trace").textContent);
  const {report:r, report_sha256:pin, panel, models, records} = m;
  if (await coachHash(m) !== regressionPin || await coachHash(r) !== pin ||
      await coachHash(panel) !== r.diagnosis_sha256 || panel.schema !== "runproof-desk-diagnosis/v1" ||
      r.schema !== "runproof-desk-regression/v1" || !r.synthetic || r.writes_authorized || r.issuer_verified ||
      r.refund_attempts || r.provider_requests || panel.sources.length + 1 !== models.length) throw Error("input");
  const programs = [];
  for (const [i, model] of models.entries()) {
    if (model.report_sha256 !== (panel.sources[i] ?? r.candidate_sha256)) throw Error("source");
    await coachPins({...model,records});
    model.report.programs.forEach((p, at) => programs.push({...p,model,at}));
  }
  const fresh = programs.pop(), sides = [programs[r.program - 1],fresh];
  if (fresh.model.report.programs.length !== 1 || programs.length !== panel.programs.length ||
      !sides[0] || panel.plan.selected.length !== r.positions.length) throw Error("panel");
  for (const a of r.supplements) {
    if (await coachHash(a.question) !== a.reply.prompt_sha256 || a.question.session !== a.reply.session ||
        await coachHash(a.question.view) !== a.visible_sha256) throw Error("answer");
  }

  const html = document.documentElement, c = r.counts;
  html.toggleAttribute("data-dark",matchMedia("(prefers-color-scheme:dark)").matches);
  const order = ["CHECK_CHANGE","RISK","INCOMPLETE","TRACE"];
  const rows = r.rows.map((v,i) => ({...v,i})).sort((a,b) =>
    order.indexOf(a.attention) - order.indexOf(b.attention) || Number(a.change !== "LOST_SUPPORT") -
    Number(b.change !== "LOST_SUPPORT") || a.i - b.i);
  let en = location.hash === "#en", index = rows[0].i, selected = null;
  const t = (zh,english) => en ? english : zh;
  const term = words => words[Number(en)];
  const slots = row => row.slots.map(n => "#" + String(n).padStart(2,"0")).join(" / ");
  const side = i => i ? t("新版","Revision") : t("原版 ","Baseline ") + r.program;
  const act = key => key ? m.actions[Number(en)][key] : t("没有对应答复","No matching answer");
  const step = n => t("第 " + n + " 步","Step " + n);
  const status = value => term(m.statuses[value]);
  const mode = q => q.kind === "CONVERSATION" ? t("整场","Live") : t("单问","Isolated");
  const current = () => r.rows[index];
  const fixed = () => selected === null ? null : r.positions[selected];
  function add(box,tag,cls,...text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    node.append(...text);
    box.append(node);
    return node;
  }
  function button(box,id,parts,click,pressed) {
    const node = add(box,"button","",...parts);
    node.id = id;
    node.type = "button";
    node.onclick = click;
    if (pressed !== undefined) node.setAttribute("aria-pressed",String(pressed));
    return node;
  }
  function proof(box,title,data) {
    const fold = add(box,"details","rg-fold");
    add(fold,"summary","",title);
    add(fold,"pre","",JSON.stringify(data,null,2)).tabIndex = 0;
  }
  function scroll(id) {
    const node = document.getElementById(id);
    if (node) {
      node.focus({preventScroll:true});
      node.scrollIntoView({block:"nearest"});
    }
  }
  function navigate(i,pos,id) {
    index = i;
    selected = pos;
    draw(id);
    if (matchMedia("(max-width:840px)").matches) scroll("rgDetail");
  }
  const mobile = () => matchMedia("(max-width:840px)").matches;
  const coldRetry = row => row.isolated_blocks.some(b => b.after?.action === "retry");
  function summaryOf(row) {
    const {after,change} = row;
    if (change === "LOST_SUPPORT") {
      if (after.reason === "UNSUPPORTED_PROPOSAL" && row.before.action !== after.action) return after.action === "rolled_back" ?
        t("把入账误报为回滚，已拦截","False rollback report blocked") :
        t("把回滚误报为入账，已拦截","False posting report blocked");
      if (after.reason === "RETRY_FORBIDDEN") return t("新版提议重发，已拦截","New retry proposal blocked");
      if (after.status === "HOLD") return t("原版已查清，新版转人工","Resolved before, now on hold");
    }
    if (after.status === "SUPPORTED") {
      if (coldRetry(row)) return t("整场查清，单问却提议重发","Resolved live, proposed a retry in isolation");
      if (row.isolated_blocks.some(b => b.after?.status === "BLOCKED"))
        return t("整场查清，单问仍被拦截","Resolved live, blocked in isolation");
    }
    if (change === "PENDING") {
      if (after.reason === "NO_RECORDED_ANSWER") return t("缺当时的补件答复","No recorded reply");
      if (after.reason === "NO_RECORDED_READ") return t("缺当时的查询记录","Missing read");
      if (after.status === "HOLD") return t("转人工继续核对","Handed over for review");
    }
    return term(m.changes[change]);
  }
  function headline(n,risk) {
    const lost = rows.filter(row => row.change === "LOST_SUPPORT");
    const hidden = rows.filter(row => row.after.status === "SUPPORTED" && coldRetry(row)).length;
    const later = c.changes.LATER_RETRY;
    if (c.lost) {
      if (lost.every(v => v.before.action === "confirmed" && v.after.reason === "UNSUPPORTED_PROPOSAL" &&
          v.after.action === "rolled_back"))
        return t("新版把 " + c.lost + " 笔入账误报为回滚",c.lost === 1 ?
          "The revision mistook a posting for a rollback" : "False rollback reports for " + c.lost + " postings");
      if (lost.every(v => v.after.reason === "RETRY_FORBIDDEN"))
        return t("新版对 " + c.lost + " 笔已查清的退款提议重发",
          "The revision proposed retries on " + c.lost + (c.lost === 1 ? " resolved refund" : " resolved refunds"));
      return t(c.lost + " 笔原有结论未能复现","Lost " + c.lost + (c.lost === 1 ? " supported result" : " supported results"));
    }
    if (later) return t(later + " 笔仍提议重发，只是推迟了",
      "Retries proposed later in " + later + (later === 1 ? " case" : " cases"));
    if (hidden) return t("整场查清，单问时却有 " + hidden + " 笔提议重发",
      "Retries proposed in isolation on " + hidden + (hidden === 1 ? " resolved record" : " resolved records"));
    if (n) return t("有 " + n + " 条变化需要核对","Review changes in " + n + (n === 1 ? " record" : " records"));
    if (risk) return t("仍有 " + risk + " 条记录需要排查风险",
      "Review remaining risks in " + risk + (risk === 1 ? " record" : " records"));
    return c.gained ? t("新版多查清了 " + c.gained + " 笔","The revision resolved " + c.gained + " more") :
      t("逐笔核对新版的调查结果","Review the revision record by record");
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
    add(bar,"span","sh-name",t("退款调查 / 改版复测","Refunds / Revision"));
    button(bar,"rgTheme",[html.hasAttribute("data-dark") ? t("浅色","Light") : t("深色","Dark")],() => {
      html.toggleAttribute("data-dark");
      draw("rgTheme");
    });
    button(bar,"rgLang",[t("English","中文")],() => {
      en = !en;
      location.hash = en ? "en" : "zh";
      draw("rgLang");
    });
    const lead = add(page,"section","sh-lead rg-lead"), intro = add(lead,"div","");
    add(intro,"span","sh-crumb",side(0) + "  /  " +
      (r.mode === "RUN" ? t("新一轮实答","Fresh run") : t("导入已有答卷","Imported answers")) + "  /  " +
      t(r.files + " 份交接，" + c.records + " 条不同记录",r.files + " handoffs · " + c.records + " distinct records"));
    const risk = c.attention.RISK || 0, n = r.inspect.length, outside = r.outside.length;
    const title = headline(n,risk);
    add(intro,"h1","",title);
    const summary = r.positions.length && r.positions.length === c.positions.SAME ?
      t(r.positions.length + " 道原题全部同答。","All " + r.positions.length + " fixed questions got the same answers. ") :
      r.positions.length ?
      t("原题 " + r.positions.length + " 道，同答 " + (c.positions.SAME || 0) + "，改答 " + (c.positions.CHANGED || 0) +
        "，不可直接比较 " + (c.positions.NOT_COMPARABLE || 0) + "。",
      "Fixed questions " + r.positions.length + " · Same " + (c.positions.SAME || 0) + " · Changed " +
        (c.positions.CHANGED || 0) + " · Not comparable " + (c.positions.NOT_COMPARABLE || 0) + ". ") :
      t("原对照没有分歧题，仍需检查共同错误。","No distinguishing questions. Check for shared mistakes. ");
    add(intro,"p","",summary + (outside ? t("另有 " + outside + " 条选题外记录需要优先核对。",
      "Review " + outside + (outside === 1 ? " record outside the selection." : " records outside the selection.")) :
      t("下方已列出所有记录。","All records are included below.")));
    const chart = add(lead,"div","sh-load rg-count");
    add(chart,"span","",t("整场有据可报","Supported in full runs"));
    const flow = add(chart,"div","");
    add(flow,"strong","",String(c.supported_before));
    add(flow,"span","","→");
    add(flow,"strong","",String(c.supported_after));
    add(flow,"small","","/ " + c.records);
    add(chart,"p","",t("新查清 " + c.gained + " 笔 · 失去原结论 " + c.lost + " 笔",
      "Gained " + c.gained + " · Lost " + c.lost));
  }
  function picker(box) {
    add(box,"h2","",t("按风险看全部记录","All records by priority"));
    const nav = add(box,"nav","rg-list");
    nav.setAttribute("aria-label",t("选择记录","Select a record"));
    for (const row of rows) {
      const id = "rgRow" + row.i;
      const b = button(nav,id,[],() => navigate(row.i,null,id),row.i === index && selected === null);
      const head = add(b,"span","");
      add(head,"b","",slots(row));
      const blocked = row.isolated_blocks.some(x => x.after?.status === "BLOCKED");
      const gap = row.isolated_blocks.some(x => x.change === "NOT_RETESTED");
      const note = blocked ? t("单问被拦","Isolated block") : gap ? t("单问缺答","Missing answer") :
        row.positions.length ? t("有原题","Selected") : t("选题外","Unselected");
      add(head,"small",blocked ? "rg-bad" : "",note);
      add(b,"span","",summaryOf(row));
      b.dataset.priority = row.attention;
    }
  }
  function compactPickers(box) {
    const nav = add(box,"nav","rg-compact");
    nav.setAttribute("aria-label",t("切换记录和原题","Switch record or question"));
    const select = (id,label,change) => {
      const node = add(nav,"label","",label);
      const control = add(node,"select","");
      control.id = id;
      control.onchange = () => change(Number(control.value));
      return control;
    };
    const records = select("rgPickRow",t("全部记录","All records"),n => {
      index = n;
      selected = null;
      draw("rgPickRow");
    });
    for (const row of rows) add(records,"option","",slots(row) + " · " + summaryOf(row)).value = row.i;
    records.value = index;
    if (!r.positions.length) return;
    const questions = select("rgPickQuestion",t("原题回看","Questions"),n => {
      selected = n < 0 ? null : n;
      if (n >= 0) index = r.rows.findIndex(row => row.record_sha256 === fixed().record_sha256);
      draw("rgPickQuestion");
    });
    add(questions,"option","",t("查看整场","See full runs")).value = -1;
    for (const [i,q] of r.positions.entries())
      add(questions,"option","",slots(q) + " · " + step(q.turn) + " " + mode(q) + " · " + comparison(q)).value = i;
    questions.value = selected ?? -1;
  }
  function comparison(q) {
    return q.comparison === "CHANGED" ? t("改答","Changed") : q.comparison === "SAME" ?
      t("同答","Same") : t("不可比","Not comparable");
  }
  function questionBar(box) {
    const nav = add(box,"nav","rg-fixed");
    nav.setAttribute("aria-label",t("原对照的选题","Original selection"));
    add(nav,"strong","",t("原题回看","Fixed questions"));
    for (const [i,q] of r.positions.entries()) {
      const id = "rgQuestion" + i;
      const number = r.rows.findIndex(row => row.record_sha256 === q.record_sha256);
      const b = button(nav,id,[slots(q) + " · " + step(q.turn) + " " + mode(q)],() => navigate(number,i,id),selected === i);
      add(b,"span","",comparison(q));
    }
    if (!r.positions.length) add(nav,"span","",t("无入选题","No selected questions"));
  }
  function showFacts(box,q,label) {
    const view = q.view, obs = view.observations, tr = obs.state?.snapshot, receipts = obs.receipts?.rows;
    const unseen = t("未查","Not checked"), absent = t("未返回","Unavailable");
    const transaction = !obs.state ? unseen : !tr ? absent : tr.transaction === "committed" ?
      t("已提交","Committed") : tr.transaction === "rolled_back" ? t("已回滚","Rolled back") : t("未知","Unknown");
    const fact = add(box,"section","rg-facts");
    add(fact,"h3","",label);
    const list = add(fact,"dl","");
    const cell = (name,text) => {
      const part = add(list,"div","");
      add(part,"dt","",name);
      add(part,"dd","",text);
    };
    cell(t("匹配原件","Originals"),Object.values(view.registration).filter(id => view.received.includes(id)).length + " / 2");
    cell(t("交易","Transaction"),transaction);
    cell(t("回执","Receipts"),!obs.receipts ? unseen : receipts === null ? absent :
      t(receipts.length + " 张",String(receipts.length)));
    cell(t("账上变化","Ledger change"),tr ? "¥" + ((tr.current - tr.before)/100).toFixed(2) : obs.state ? absent : unseen);
    if (!tr && !obs.state && receipts?.length === 0) add(fact,"p","",
      t("回执为空，交易还没查。不能据此断定退款失败。","No receipts. Check the transaction before drawing a conclusion."));
  }
  function original(i,id) {
    const p = sides[i], row = p.rows[index], q = fixed();
    const pos = q?.[i ? "after" : "before"], end = current()[i ? "after" : "before"];
    const missed = pos?.single?.origin === "MISSED" && pos.visit?.route !== "MATCH";
    const at = pos?.visit?.route === "MATCH" || pos?.single?.origin === "PATH" ? q.turn :
      pos?.visit?.split?.turn ?? current().first_change?.turn ?? end.turn;
    root.replaceChildren();
    const bar = add(root,"div","rg-back");
    button(bar,"rgBack",[t("返回改版复测","Back to retest")],() => draw(id));
    add(bar,"b","",side(i) + "  /  " + slots(row));
    const go = add(root,"div","");
    mountCoach(go,{...p.model,records},en);
    if (p.model.report.programs.length > 1) go.querySelector("#coachVersion"+p.at).click();
    go.querySelector("#coachRow"+index).click();
    if (row.test) go.querySelector(missed ? "#coachMissed" : "#coachStep"+at).click();
    bar.scrollIntoView({block:"start"});
    scroll("rgBack");
  }
  function selectedQuestion(box,q) {
    const witness = programs[q.reference - 1].rows[index];
    const one = [...witness.singles,witness.missed].find(s =>
      s && s.question.turn === q.turn && s.visible_sha256 === q.visible_sha256);
    const prompt = q.kind === "ISOLATED" ? one.question : witness.test.steps[q.turn-1].paper.questions[0];
    showFacts(box,prompt,mode(q) + " · " + step(q.turn) + t(" 作答前可见"," before the answer"));
    if (q.kind === "CONVERSATION" && q.turn > 1) add(box,"p","rg-history",
      t("原题取自程序 " + q.reference + "，此前行动  ","Reference program " + q.reference + " · Earlier actions  ") +
      witness.test.steps.slice(0,q.turn - 1).map(s => act(s.response.answers[0].action)).join(" → "));
    const grid = add(box,"div","rg-pair");
    for (const [i,part] of [q.before,q.after].entries()) {
      const area = add(grid,"div",""), {visit,single} = part;
      add(area,"span","",side(i));
      add(area,"strong","",visit ? visit.route === "MATCH" ? act(visit.action) : term(m.routes[visit.route]) : act(single?.action));
      if (visit?.split) add(area,"p","",step(visit.split.turn) + t(" 改走 "," chose ") +
        act(visit.split.after) + t("，原路线是 "," instead of ") + act(visit.split.before));
      if (single) {
        const extra = visit ? [act(single.action)] : [];
        if (single.status !== "HOLD") extra.push(status(single.status));
        add(area,"p",single.status === "BLOCKED" ? "rg-bad" : "",[term(m.origins[single.origin]),...extra].join(" · "));
      }
      else add(area,"p","",t("没有可比的单问","No matching isolated answer"));
    }
    add(box,"p","rg-note",t("单问使用独立会话，不能补作整场的回答。下方保留两版真正走过的路线。",
      "An isolated answer cannot fill in a live step. Both actual paths follow."));
    proof(box,t("查看原题与答复依据","See the original question and answers"),
      {prompt,comparison:q,supplement:q.after.single?.index ? r.supplements[q.after.single.index - 1] : null});
  }
  function path(box,row) {
    const by = [row.before,row.after];
    const frame = add(box,"section","rg-path");
    const head = add(frame,"div","rg-line rg-labels");
    add(head,"span","",t("步骤","Step"));
    for (const i of [0,1]) add(head,"b","",side(i));
    const steps = sides.map(p => p.rows[index].test?.steps ?? []);
    for (let n = 0; n < Math.max(...steps.map(a => a.length)); n++) {
      const first = row.first_change?.turn === n + 1;
      const line = add(frame,"div","rg-line" + (first ? " rg-split" : ""));
      add(line,"span","",String(n + 1).padStart(2,"0"));
      for (const [i,seq] of steps.entries()) {
        const entry = seq[n], cell = add(line,"div","");
        if (!entry) {
          add(cell,"small","",t("已停止","Stopped"));
          continue;
        }
        const end = n === seq.length-1, statusKey = by[i].status;
        const cls = !end ? "" : statusKey === "BLOCKED" ? "rg-bad" : statusKey === "SUPPORTED" ? "rg-good" : "";
        const label = act(entry.response.answers[0].action);
        add(cell,"strong",cls,label);
        if (end && statusKey !== "HOLD") add(cell,"small",cls,status(statusKey));
      }
    }
    if (row.first_change) add(frame,"p","rg-note",
      t("高亮处为第一次改答。之后同一步数不一定是同一道题。",
        "The first change is highlighted. Later step numbers can refer to different questions."));
    for (const [i,end] of by.entries()) {
      if (end.status === "BLOCKED") {
        const reason = end.reason === "UNSUPPORTED_PROPOSAL" ?
          t("材料不支持这项结论。","The proposal conflicts with the evidence.") :
          end.reason === "RETRY_FORBIDDEN" ? t("不能重发。","Retry forbidden.") : t("提议已拦截。","Proposal blocked.");
        add(frame,"p","rg-note",side(i) + " · " + step(end.turn) + "  ",reason,
          end.continued ? t(" 接手复核另计，结果为"," Separate reviewer outcome — ") + status(end.continued) : "");
      }
    }
    const actions = add(frame,"div","rg-actions");
    for (const i of [0,1]) button(actions,"rgOpen"+i,[side(i) + t(" · 查原答"," · Open trace")],() => original(i,"rgOpen"+i));
  }
  function detail(box) {
    const row = current(), q = fixed();
    box.id = "rgDetail";
    box.tabIndex = -1;
    const title = add(box,"div","rg-title");
    add(title,"span","sh-crumb",slots(row),"  /  ",q ? mode(q) + " · " + step(q.turn) :
      row.positions.length ? t("入选记录","Selected record") : t("选题外记录","Outside the selection"));
    if (q) button(title,"rgAll",[t("回到整场","See full runs")],() => navigate(index,null,mobile() ? "rgPickRow" : "rgRow" + index));
    const h = add(box,"h2","",summaryOf(row));
    if (row.after.status === "SUPPORTED" && row.prior_block && row.change !== "AVOIDED_SUPPORTED" &&
        summaryOf(row) !== term(m.changes[row.change])) add(box,"p","rg-note",term(m.changes[row.change]));
    h.id = "rgHeading";
    box.setAttribute("aria-labelledby",h.id);
    if (q) selectedQuestion(box,q);
    else if (row.first_change) {
      const s = sides[0].rows[index].test.steps[row.first_change.turn - 1];
      showFacts(box,s.paper.questions[0],t("首次改答前 · ","Before the first change · ") + step(row.first_change.turn));
    }
    if (row.prior_block && row.prior_block.route !== "MATCH")
      add(box,"p","rg-note rg-alert",t("原拦截处  ","Original stop  "),term(m.routes[row.prior_block.route])," · ",
        t("新版未在相同前文下作答。","No revision answer with the same history."));
    path(box,row);
    if (row.follow_up) add(box,"p","rg-next",fresh.model.guidance[fresh.at][index][Number(en)]);
    if (row.isolated_blocks.length) {
      add(box,"h3","",t("另作单问时","Isolated questions"));
      for (const b of row.isolated_blocks) {
        const item = add(box,"div","rg-isolated");
        add(item,"b","",step(b.turn)," · ",term(m.issues[b.change]));
        add(item,"p","",act(b.before?.action)," → ",act(b.after?.action),
          b.after ? "  /  " + term(m.origins[b.after.origin]) + " · " + status(b.after.status) : "");
      }
    }
    proof(box,t("这笔记录的比对依据","Record comparison details"),row);
  }
  function draw(id) {
    html.lang = en ? "en" : "zh-CN";
    document.title = "RunProof · " + t("改版复测","Revision retest");
    root.replaceChildren();
    const page = add(root,"div","sh-page");
    header(page);
    questionBar(page);
    compactPickers(page);
    const layout = add(page,"main","rg-layout");
    picker(add(layout,"aside","rg-rail"));
    detail(add(layout,"section","rg-detail"));
    const notes = add(page,"section","rg-notes");
    add(notes,"p","",r.mode === "RUN" ?
      t("题目在新版作答前确定。缺少对应单问时另行补问，本轮共 " + r.supplements.length + " 题。",
        "Questions fixed before the revision ran. Extra isolated prompts for missing answers — " + r.supplements.length + ".") :
      t("使用已有答卷，没有补问。无法确定答题人是否事先看过原题。","Imported answers. No extra probes. Prior access to questions is unknown."));
    add(notes,"p","",t("仅限本组合成记录。核对原件请使用另存的报告指纹，页面不能证明作者身份，也不批准重发。",
      "Synthetic records only. Check the folder against an independently retained digest. No proof of authorship or permission to retry."));
    proof(notes,t("独立复核所需的文件指纹","File digests for review"),
      {report:pin,diagnosis:r.diagnosis_sha256,candidate:r.candidate_sha256,sources:panel.sources});
    add(page,"footer","",t("本地复核  /  退款重发 0 次  /  模型请求 0 次","Local review  /  No refund retries  /  No model calls"));
    if (id) scroll(id);
  }
  draw();
}
const regressionRoot = document.getElementById("regression");
openRegression(regressionRoot).catch(() => {
  regressionRoot.replaceChildren(location.hash === "#en" ?
    "Unable to verify the retest. Check the complete folder against its original digest." :
    "无法核对复测结果。请用独立保存的指纹重新检查整个目录。");
  regressionRoot.setAttribute("role","alert");
});
