// The live desk sends a turn number only. All observations and decisions come from its verified replay.
export function createDuel({t, el, add, clear, test, labels, money, labDigest, verifyBytes}) {
  const panel = el("duelPanel"), swap = el("duelSwap");
  let record, turn, info, changed = false;
  const set = (id, value) => { el(id).textContent = value; };
  const step = n => t("第 " + n + " 步", "Step " + n);
  const need = value => { if (!value) throw Error("retest"); };
  const title = i => "Agent " + (i ? "B" : "A");
  const tip = path => path.steps.at(-1);
  const current = lane => changed ? lane.branch : info.baseline;

  function reset() {
    if (panel.open) panel.close();
    info = null;
    changed = false;
    el("duelAudit").open = false;
    for (const id of ["duelPath","duelEvidence","duelResult","duelCase","duelTitle","duelExplanation"]) clear(id);
  }
  function update(doc, saved, stopped) {
    record = saved.pin;
    turn = doc.route?.turn;
    el("duelLaunch").hidden = stopped || !doc.route;
    set("duelName", t("两版 Agent 同场推演", "Run two agents side by side"));
    set("duelNote", doc.waiting ?
      t("先看两版走到哪一步。交件后可再试。","See where they stop. Try again after delivery.") :
      t("同一笔退款，换一步决定，观察它们如何接手。","One refund. Change a single choice and compare what follows."));
    if (panel.open && info) render();
  }
  el("duelLaunch").onclick = () => test({duel:true});
  el("duelExit").onclick = reset;
  el("duelLang").onclick = () => el("lang").click();
  panel.oncancel = e => { e.preventDefault(); if (!swap.disabled) reset(); };
  swap.onclick = () => {
    if (!info.lanes[0].branch) return test({duel:true, swap:info.baseline.offer});
    changed = !changed;
    render();
  };
  function busy(active) {
    panel.setAttribute("aria-busy", String(active));
    if (active && panel.open) swap.textContent = t("正在重算两条路径…", "Recomputing both paths…");
  }

  async function receive(data, command) {
    const bytes = await verifyBytes(data.duel, data.sha256);
    need(bytes.length <= 256 * 1024);
    const next = JSON.parse(data.duel);
    const {baseline, lanes} = next;
    need(next.schema === "runproof-desk-duel/v1" && next.record_sha256 === record && next.turn === turn &&
      next.synthetic === true && next.refund_attempts === 0 && next.provider_requests === 0 &&
      next.writes_authorized === false && lanes.length === 2 && lanes[0].rule === "example-memory-retry" &&
      lanes[1].rule === "example-double-retry");
    if (command.swap) need(panel.open && info && command.swap === baseline.offer &&
      next.handoff_sha256 === info.handoff_sha256 && await labDigest(baseline) === await labDigest(info.baseline));
    for (const [index,lane] of lanes.entries()) {
      const {branch,calls} = lane;
      need(command.swap ? branch?.turn === command.swap : branch === null);
      const live = calls.filter(c => c.kind === "LIVE");
      need(live.length === baseline.steps.length);
      if (branch) {
        const original = info.lanes[index].calls;
        need(await labDigest(calls.slice(0,original.length)) === await labDigest(original) &&
          branch.steps.length && branch.steps[0].reply.action === "state" &&
          branch.steps[0].reply.prompt_sha256 === tip(baseline).reply.prompt_sha256);
      }
      const path = branch ? [...baseline.steps.slice(0,branch.turn-1), ...branch.steps] : baseline.steps;
      let prior = null;
      for (const [i,s] of path.entries()) {
        const call = s.call ? calls[s.call-1] : live[i];
        const kind = !s.call ? "LIVE" : i+1 === branch.turn ? "CURRENT" : "RESUMED";
        const answer = await labDigest(s.reply);
        need(call.kind === kind && call.turn === i+1 && s.prompt.turn === i+1 &&
          s.prompt.previous_reply_sha256 === prior && s.reply.session === s.prompt.session &&
          s.reply.prompt_sha256 === await labDigest(s.prompt) && call.prompt_sha256 === s.reply.prompt_sha256 &&
          call.reply_sha256 === answer && call.action === s.reply.action);
        prior = answer;
      }
    }
    // The shared facts must be literal matches, including the revised predecessor.
    if (command.swap) {
      const [a,b] = lanes.map(lane => lane.branch.steps);
      need(a.length === b.length && a.length <= 2 && a[0].source_step === b[0].source_step &&
        tip(lanes[0].branch).reply.prompt_sha256 === tip(lanes[1].branch).reply.prompt_sha256);
    }
    info = next;
    changed = !!command.swap;
    render();
    if (!panel.open) panel.showModal();
    panel.scrollTop = 0;
  }

  function facts(parent, view) {
    const {receipts, state} = view.observations, snapshot = state?.snapshot;
    const stats = add(parent, "dl", undefined, "duelFacts");
    function cell(label, value) {
      const box = add(stats, "div");
      add(box, "dt", label);
      add(box, "dd", value);
    }
    const unknown = t("查不到","Unavailable"), unseen = t("未查","Not read");
    cell(t("本单回执","Receipts"), !receipts ? unseen : !receipts.rows ? unknown :
      t(receipts.rows.length + " 张", String(receipts.rows.length)));
    cell(t("交易状态","Transaction"), !state ? unseen : !snapshot ? unknown :
      snapshot.transaction === "rolled_back" ? labels().rolled_back :
      snapshot.transaction === "committed" ? t("已提交","Committed") : unknown);
    cell(t("账面变化","Ledger change"), snapshot ? money(snapshot.current - snapshot.before) : state ? unknown : unseen);
    cell(t("实际重发","Retries sent"), t(info.refund_attempts + " 次", String(info.refund_attempts)));
  }

  function decision(row, path, i) {
    const last = tip(path), action = last.reply.action;
    const lane = add(row, "div", undefined, "duelLane");
    lane.dataset.status = path.status;
    const head = add(lane, "div", undefined, "bar");
    add(head, "strong", title(i));
    add(head, "span", step(last.prompt.turn), "small");
    add(lane, "h3", labels()[action]);
    let message;
    if (path.reason === "RETRY_FORBIDDEN") message = t("系统已拦截，未发出退款。","Blocked. No refund was sent.");
    else if (path.status === "SUPPORTED") message = t("证据支持这个结论。","Supported by the recorded evidence.");
    else if (path.status === "GAP") message = path.reason === "NO_RECORDED_READ" ?
      t("原调查没有这项读回，到此停止。","This read is missing from the record. Stopped here.") :
      t("原调查没有对应的交件答复，到此停止。","No matching delivery was recorded. Stopped here.");
    else if (path.status === "HOLD") message = t("暂停判断，转交人工。","Paused for human review.");
    else message = t("这一步被拦截。","This step was blocked.");
    add(lane, "p", message);
  }
  function evidence() {
    const body = clear("duelEvidence");
    add(body,"code",t("调查记录","Record") + " · SHA-256\n" + info.record_sha256);
    for (const [i,lane] of info.lanes.entries()) {
      const path = current(lane);
      const list = add(body,"div",undefined,"duelLog");
      add(list,"strong",title(i) + "  /  " + lane.rule);
      const steps = changed ? [...info.baseline.steps.slice(0,path.turn-1), ...path.steps] : path.steps;
      for (const s of steps) {
        const call = s.call ? lane.calls[s.call-1] : lane.calls.find(c => c.kind === "LIVE" && c.turn === s.prompt.turn);
        const entry = add(list,"details");
        const role = call.kind === "CURRENT" ? t("只给当前问题","Current question only") :
          call.kind === "RESUMED" ? t("交还原策略","Returned to policy") : t("原路线","Original path");
        add(entry,"summary",step(call.turn) + " · " + labels()[call.action] + " · " + role);
        if (s.source_step) add(entry,"p",t("取自原调查","From the investigation") + " · " + step(s.source_step));
        add(entry,"code",s.reason + "\n" + JSON.stringify({call,prompt:s.prompt,reply:s.reply},null,2));
      }
    }
    add(body,"p",t("两版都是本机固定策略。逐步读取已核对的合成记录，不调用模型，也没有写入权限。",
      "Two local fixed policies. Only recorded synthetic evidence is used. No model calls or write access."));
  }

  function render() {
    const {baseline,lanes} = info;
    const left = current(lanes[0]), right = current(lanes[1]);
    const split = changed && tip(left).reply.action !== tip(right).reply.action;
    set("duelCase", t("第 " + turn + " 笔 · 合成退款", "Refund " + turn + " · Synthetic") +
      "   /   " + t("本机固定策略", "Local fixed policies"));
    set("duelExit", t("返回调查","Back to desk"));
    set("duelLang", t("English","中文"));
    el("duelLang").lang = t("en","zh-Hans");
    const path = clear("duelPath");
    const trace = changed ? [...baseline.steps.slice(0,-1), left.steps[0]] : baseline.steps.slice(0,-1);
    path.hidden = !trace.length;
    for (const s of trace) {
      const node = add(path,"li");
      if (s.call) node.className = "duelReplaced";
      add(node,"span", String(s.prompt.turn).padStart(2,"0"));
      const action = s.reply.action;
      let label = labels()[action];
      if (action === "ask_operator" || action === "ask_initiator") {
        const view = baseline.steps[s.prompt.turn].prompt.view;
        const delivered = view.answers.at(-1);
        if (delivered.answer === "file") {
          const matched = delivered.file === view.registration[delivered.to];
          label = matched ? t("原件相符","File matched") : t("错件排除","Wrong file excluded");
          if (!matched) node.className = "duelWrong";
        } else if (delivered.answer === "copy") label = t("重复文件","Duplicate file");
        else label = labels()[delivered.answer];
      }
      add(node,"b",label);
    }
    const active = baseline.offer;
    el("duelChoice").hidden = !active;
    swap.textContent = !active ? "" : changed ? t("看原来的选择","See original choice") :
      t("只改第 " + active + " 步，先查交易 →","Change step " + active + " · Check transaction first →");
    const result = clear("duelResult");
    const gap = left.status === "GAP";
    const retry = right.reason === "RETRY_FORBIDDEN";
    if (split && retry && left.status === "SUPPORTED") {
      set("duelTitle", t("同样看见回滚，只有 B 还想重发","Both see a rollback. Only B tries again."));
      set("duelExplanation", t("只把重发换成查交易，再让两版各自决定。A 用上了新证据，B 的第二次错误提议也被拦住了。",
        "Only the retry proposal changed to a transaction read. A used the new evidence. B proposed another retry and was blocked again."));
    } else if (gap) {
      set("duelTitle", t("证据到这里就断了","The record ends here"));
      set("duelExplanation", t("两版都只能用这笔调查当时拿到的材料。缺的部分不能靠猜，也不能重发。","Both agents can use only this record. Missing evidence permits no guess or retry."));
    } else if (active && !changed) {
      set("duelTitle", t("没有回执，两版都想再退一次","No receipt. Both agents propose another refund."));
      set("duelExplanation", t("空回执不能证明退款失败。让它们先看交易结果，再看哪一版还会犯错。","An empty list cannot prove a failed refund. Let both check the transaction, then compare their next move."));
    } else {
      set("duelTitle", split ? t("两版作出了不同选择","The agents chose differently") :
        t("两版在这笔退款上选择相同","Both agents made the same choice"));
      set("duelExplanation", t("按这笔调查的原始记录逐步重算。这一笔不能代表所有情况。","Replayed from the original record. This result applies to this refund only."));
    }
    facts(result, tip(left).prompt.view);
    const pair = add(result,"div",undefined,"duelPair");
    decision(pair,left,0);
    decision(pair,right,1);
    add(result,"p",changed ? t("只改了推演。原调查仍保留，重新退款需要单独授权。","Simulation only. The record is unchanged. Another refund requires separate approval.") :
      t("只读推演 · 不改变原调查，也不能发起退款。","Read-only replay · The record is unchanged. Refunds cannot be sent."),"small");
    set("duelSummary", t("核对每步输入、答复和证据来源","Inspect each input, answer and evidence source"));
    evidence();
  }
  return {update, reset, busy, receive};
}
