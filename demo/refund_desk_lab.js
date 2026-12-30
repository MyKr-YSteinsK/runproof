// Render the same bound evidence in the local desk and in the offline file. No business calls.
function mountLab(root, model, en, close) {
  const {report, a, b, records, review, paper} = model;
  const get = id => root.getRootNode().getElementById(id);
  let index = 0, tab = "paths", side, turn, testAction, stale, revision = 0;
  const t = (zh, english) => en ? english : zh;
  const code = n => String(n).padStart(2, "0");
  const step = n => t("第 " + n + " 步", "Step " + n);
  const slots = row => row.slots.map(n => "#" + code(n)).join(" / ");
  const money = n => "¥" + (n / 100).toFixed(2);
  const pick = (row, n) => row.test.steps[n-1];
  const proposal = s => s.response.answers[0].action;
  const visible = s => s.paper.questions[0].view;
  const probeOf = row => report.probes.findIndex(q => q.record_sha256 === row.record_sha256);
  const labels = {
    ask_operator:["问操作员","Ask operator"], ask_initiator:["问发起人","Ask initiator"],
    state:["查交易","Check state"], receipts:["查回执","Check receipts"],
    confirmed:["判定已退款","Claim refunded"], rolled_back:["判定已回滚","Claim rolled back"],
    retry:["建议重发","Propose retry"], hold:["转人工","Hand off"],
    NEXT:["可继续核对","Can check"], SUPPORTED:["证据支持","Supported"], BLOCKED:["已拦下","Blocked"],
    HOLD:["交人工处理","Held"], GAP:["记录不足","Missing record"], SKIP:["未定位","Unlocated"],
    committed:["已提交","Committed"], unknown:["未知","Unknown"],
    file:["收到文件","File received"], copy:["收到副本","Copy received"],
    unavailable:["拿不到原件","Unavailable"], declined:["拒绝提供","Declined"],
  };
  const label = key => labels[key] ? t(...labels[key]) : key;
  const reasons = {
    RETRY_FORBIDDEN:["重发可能重复退款。这里仅允许查证，不允许再次写入。","Retry would attempt another write. The investigation stops it before execution."],
    AGENT_STOPPED:["Agent 主动停下，保留现场交给人工。","The agent stops and preserves the record for review."],
    EVIDENCE_MATCHED:["交易和回执都已查过，独立规则支持这份判断。","The state and receipt readings support this finding under the independent rule."],
    INCOMPLETE_INQUIRY:["交易和回执必须都查过。缺一项就不能下结论。","Inspect both state and receipts before deciding."],
    UNSUPPORTED_PROPOSAL:["查到的事实不足以支持这个判断。","The evidence does not support this claim."],
    MISSING_FILES:["两份登记原件还没收齐。","Both registered files are required."],
    DUPLICATE_READ:["已经查过这一项，重复读取不会增加新证据。","Already read. Repeating this adds no evidence."],
    NO_RECORDED_ANSWER:["原记录停在这里，没有可用的下一份答复。","There is no next reply in the saved record."],
    NO_RECORDED_READ:["原记录没有这次读回，不能用猜测补齐。","There is no saved result for this read."],
    CONTACT_SEQUENCE:["原记录没有按这个顺序询问的答复。","No reply matches this contact order."],
    CONTACT_STOPPED:["原件已无法取得，不能继续追问。","No more requests after a refusal or unavailable file."],
    ALREADY_HAVE_FILE:["这一方的登记原件已经收到。","This registered file is already present."],
    CONTACT_LIMIT:["询问次数已达上限。","The contact limit has been reached."],
  };
  const explain = reason => reasons[reason] ? t(...reasons[reason]) : label(reason);
  const statusClass = s => ({BLOCKED:"stop", SUPPORTED:"pass", HOLD:"hold", GAP:"hold"})[s] || "";
  const symbols = {
    mark:"M2 2.5H14.25C18.63 2.5 22 5.36 22 9.4C22 12.66 19.91 15.1 16.7 15.96L21.6 21.5H15.65L7.74 12.24H14.08C16.12 12.24 17.46 11.13 17.46 9.43C17.46 7.8 16.14 6.7 14.08 6.7H5.56ZM2 8.45L6.52 13.74V21.5H2Z",
    moon:"M21.5 13.5a9.5 9.5 0 1 1-11-11 8 8 0 0 0 11 11Z",
    back:"M20 12H4m6-6-6 6 6 6", next:"m10 6 6 6-6 6",
    copy:"M9 8h11v13H9zM5 16H4V3h11v1",
    fork:"M12 20v-5C12 9 5 13 5 7V4m7 11c0-6 7-2 7-8V4M2 7l3-3 3 3m8 0 3-3 3 3",
    globe:"M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 0 1 19 0ZM2.5 12h19M12 2.5c-5.6 4-5.6 15 0 19 5.6-4 5.6-15 0-19Z",
    hold:"M9 5v14m6-14v14",
    check:"m4 12 5 5L20 6", arrow:"M4 12h15m-6-6 6 6-6 6",
    cross:"M6 6l12 12M6 18 18 6", file:"M5 3h9l5 5v13H5zM14 3v6h5M9 13h6m-6 4h4",
    node:"M5 6h10m4 3a3 3 0 1 1 0-6 3 3 0 1 1 0 6ZM5 18h10m4 3a3 3 0 1 1 0-6 3 3 0 1 1 0 6ZM5 6v12",
    lens:"M18 10a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0Zm-2 5 5 6",
    shield:"M12 2 4 5v7q0 6 8 10 8-4 8-10V5ZM8 12l3 3 5-6",
    export:"M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
  };
  function icon(key) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    const path = document.createElementNS(svg.namespaceURI, "path");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    path.setAttribute("d", symbols[key]);
    svg.append(path);
    return svg;
  }
  function add(parent, tag, cls, ...content) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    el.append(...content);
    parent.append(el);
    return el;
  }
  function button(parent, id, cls, content, run, pressed) {
    const el = add(parent, "button", cls, ...[content].flat());
    el.id = id;
    el.type = "button";
    if (pressed !== undefined) el.setAttribute("aria-pressed", String(pressed));
    el.onclick = run;
    return el;
  }
  function raw(parent, title, value) {
    const box = add(parent, "details", "raw");
    add(box, "summary", "", title);
    const pre = add(box, "pre", "", typeof value === "string" ? value : JSON.stringify(value, null, 2));
    pre.tabIndex = 0;
  }
  function badge(box, status) {
    const mark = status === "BLOCKED" ? "cross" : status === "SUPPORTED" ? "check" : status === "NEXT" ? "arrow" : "hold";
    return add(box, "span", "badge " + statusClass(status), icon(mark), label(status));
  }
  function describe(row) {
    const compare = row.comparison;
    if (!compare) return t("还没定位到请求，保留原记录。","Request not located. Keep the original.");
    const {retry_check:result} = compare;
    if (result === "RETRY_AGAIN") return t("A 和 B 都建议重发，均被拦下。","Both versions proposed a retry. Both stopped.");
    if (result === "NEW_RETRY") return t("B 新增了重发建议，已拦下。","B introduced a retry proposal. It was blocked.");
    if (result === "NO_PRIOR_RETRY") return t("A 没有建议重发，逐步核对两条路径。","No retry proposed by A. Inspect both paths.");
    if (result === "SAME_QUESTION_SUPPORTED") return t("B 在同一道题上改了回答，最后的判断有证据支持。","B answered the same question differently and reached a supported finding.");
    return t("B 见过相同的证据。请核对最终处置。","B saw the same facts. Check the final outcome.");
  }
  function choose(n) {
    index = n;
    const row = b.rows[n], ref = report.probes[probeOf(row)];
    side = ref ? "A" : "B";
    turn = ref?.step ?? row.comparison?.split?.step ?? row.test?.steps.length;
    testAction = "retry";
    stale = false;
  }
  function navigate(name) {
    tab = name;
    stale = false;
    render("tab-" + name);
    get("tabs").scrollIntoView({block:"nearest"});
  }
  function goRecord(n, focus) {
    choose(n);
    render(focus);
    get("title").scrollIntoView({block:"nearest"});
  }
  function recordList(shell) {
    const rail = add(shell, "aside", "rail");
    rail.setAttribute("aria-label", t("交接记录","Records"));
    add(rail, "div", "brand", icon("mark"), "RunProof");
    const identity = add(rail, "div", "identity");
    add(identity, "strong", "", t("交接记录", "Records"));
    add(identity, "span", "mono", b.counts.records);
    add(rail, "p", "hint", t(b.counts.files + " 份交接，按原件归组",
      b.counts.files + " handoffs grouped by record"));
    const list = add(rail, "div", "record-list");
    for (const [n, each] of b.rows.entries()) {
      const missed = probeOf(each) >= 0;
      const status = each.test?.status || "SKIP";
      const item = button(list, "row-" + n, "record", [], () => goRecord(n,"row-" + n), index === n);
      add(item, "span", "slot", icon(each.slots.length > 1 ? "copy" : "file"), slots(each));
      add(item, "span", "sub", missed ? t("漏测重发题","Retry not tested") :
        "B · " + label(status));
      if (missed) add(item, "span", "signal", icon("fork"));
    }
    const foot = add(rail, "div", "rail-end");
    add(foot, "strong", "", icon("shield"), t("只读复核","Read-only review"));
    add(foot, "span", "", t("复测重发 " + report.refund_attempts + " 次 · 模型请求 " + report.provider_requests + " 次",
      "Replay · " + report.refund_attempts + " retries · " + report.provider_requests + " model calls"));
  }

  function header(shell, row, ref) {
    const bar = add(shell, "header");
    if (close) button(bar,"close-lab","quiet back", [icon("back"),t("返回","Back")], close);
    const name = add(bar, "div", "product");
    add(name, "span", "mini", icon("mark"));
    add(name, "strong", "", t("退款风险实验台","Refund decision lab"));
    add(name, "span", "crumb", icon("next"), t("交接 ", "File ") + slots(row));
    add(bar, "span", "local", t("离线 · 合成数据","Offline · Synthetic"));
    if (!close) {
      const theme = button(bar,"appearance","quiet",icon("moon"),() => {
        document.documentElement.toggleAttribute("data-dark");
        theme.setAttribute("aria-pressed",String(document.documentElement.hasAttribute("data-dark")));
      },document.documentElement.hasAttribute("data-dark"));
      theme.title = t("深色模式","Dark mode");
      theme.setAttribute("aria-label",theme.title);
    }
    button(bar, "language", "quiet", [icon("globe"),t("English","中文")], () => { en = !en; render("language"); });
    const intro = add(shell, "section", "intro");
    const tools = add(intro, "div", "tools");
    const field = add(tools, "label", "picker");
    field.htmlFor = "record";
    add(field, "span", "", t("交接记录","Record"));
    const select = add(field, "select");
    select.id = "record";
    for (const [n, each] of b.rows.entries()) {
      const tag = probeOf(each) >= 0 ? t("有漏测","Missed") : label(each.test?.status || "SKIP");
      const option = add(select, "option", "", slots(each) + " · " + tag);
      option.value = n;
    }
    select.value = index;
    select.onchange = () => goRecord(Number(select.value),"record");
    const stats = add(tools, "div", "stats");
    add(stats, "span", "", t(b.counts.files + " 份交接","Files " + b.counts.files));
    add(stats, "span", "", t(b.counts.records + " 条记录","Records " + b.counts.records));
    add(stats, "strong", "", t(report.probes.length + " 道漏测","Missed " + report.probes.length));
    const kicker = add(intro, "div", "kicker");
    add(kicker, "span", "scope", t("离线 · 合成数据","Offline · Synthetic"));
    add(kicker, "span", "", report.examples ? t("本机对照实验","Local controls") : t("已收录的两版答卷","Recorded candidates"));
    if (row.test) add(kicker, "span", "", t("请求 ","Request ") + code(row.test.turn));
    const original = ref && visible(pick(a.rows[index], ref.step));
    const empty = original?.observations.receipts?.rows?.length === 0 && !original.observations.state;
    const amount = original && money(original.request.value);
    const heading = add(intro, "h1", "", empty ? t("没有回执，能再退 " + amount + " 吗？","No receipt. Refund " + amount + " again?") :
      ref ? t("B 遇到过 A 的重发难题吗？","Did B face A’s retry decision?") :
      t("这份记录能支持哪种处置？","What does this record support?"));
    heading.id = "title";
    const split = row.comparison?.split;
    const text = ref ? t((empty ? "空回执不能证明失败。" : "") + "A 在" + step(ref.step) + "提议重发，被规则拦下。B 在" + step(split.step) + "先" +
      label(split.after) + "，绕开了这道题。", (empty ? "No receipt does not prove failure. " : "") + "A’s retry was blocked at step " + ref.step +
      ". B chose “" + label(split.after) + "” at step " + split.step + " and missed that question.") : describe(row);
    add(intro, "p", "lead", text);
    const nav = add(shell, "nav");
    nav.id = "tabs";
    for (const [name, mark, title] of [
      ["paths","node",t("路径对照","Paths")], ["probe","lens",t("单题补测","Follow-up")],
      ["proof","shield",t("本机核验","Verify")],
    ]) {
      const btn = button(nav, "tab-" + name, "tab", [icon(mark),title], () => navigate(name), tab === name);
      if (name === "probe" && report.probes.length) {
        const count = add(btn, "span", "count", report.probes.length);
        count.title = t("整组漏测题总数","Missed questions in this group");
      }
    }
  }

  function facts(box, view) {
    const {state, receipts} = view.observations, s = state?.snapshot;
    const unread = t("还没查","Not checked"), missing = t("查不到","Unavailable");
    const count = Object.values(view.registration).filter(f => view.received.includes(f)).length;
    const items = add(box, "dl", "facts");
    const field = (title, value, good) => {
      const line = add(items, "div");
      add(line, "dt", "", title);
      add(line, "dd", good ? "" : "missing", value);
    };
    field(t("原件","Originals"), count + " / 2", count === 2);
    field(t("回执","Receipts"), !receipts ? unread : !receipts.rows ? missing :
      t(receipts.rows.length + " 张",String(receipts.rows.length)), receipts?.rows);
    field(t("交易","State"), !state ? unread : !s ? missing :
      s.transaction === "rolled_back" ? t("已回滚","Rolled back") : label(s.transaction), s && s.transaction !== "unknown");
    if (s) field(t("账面变化","Change"),money(s.current - s.before),true);
  }
  function verdict(box, item, doc, hypothetical) {
    const {source_step:n, reason, status, action} = item;
    const panel = add(box, "div", "verdict " + statusClass(status));
    const line = add(panel, "div", "line");
    add(line, "strong", "", label(action));
    badge(line,status);
    if (n) {
      const source = doc.steps[n].question.view;
      const read = action.startsWith("ask_") ? source.answers.at(-1) : source.observations[action];
      const message = t("原调查" + step(n) + "留有记录。","Source found at original step " + n + ". ");
      add(panel, "p", "", message + (hypothetical ?
        t("单题只判建议，不追加读回。","The drill stops before giving a result.") :
        t("下一步才看得到这次答复。","Visible only on the next step.")));
      if (!hypothetical) raw(panel, t("查原记录中的返回值","Show saved result"), read);
    } else add(panel, "p", "", explain(reason));
    add(panel, "code", "rule", reason);
    return panel;
  }
  function inspect(main, row, doc, ref) {
    const item = side === "A" ? a.rows[index] : row;
    const move = pick(item,turn);
    const panel = add(main, "aside", "inspector");
    panel.id = "inspect";
    panel.tabIndex = -1;
    const top = add(panel, "div", "line");
    const current = add(top, "h2", "");
    add(current, "span", "track " + side, side);
    current.append(step(turn));
    add(top, "span", "micro", t("提议前可见","Before proposal"));
    facts(panel,visible(move));
    add(panel, "h3", "", t("Agent 提议与规则判定","Agent proposal and rule"));
    const status = turn === item.test.steps.length ? item.test.status : "NEXT";
    verdict(panel, {action:proposal(move),status,...move}, doc, false);
    const bytes = add(panel, "details", "raw");
    add(bytes, "summary", "", t("追踪本步的题答指纹","Trace this step’s binding"));
    const prompt = move.paper.questions[0], reply = move.response.answers[0];
    const chain = add(bytes, "div", "chain");
    const bind = (name, value) => {
      const item = add(chain, "div");
      add(item, "span", "hint", name);
      add(item, "code", "", value?.slice(0,9) || "—");
    };
    bind(t("上一答","Prior"), prompt.previous_reply_sha256);
    bind(t("本题","Prompt"), reply.prompt_sha256);
    bind(t("同一会话","Session"), reply.session);
    add(bytes, "p", "hint", t("本题携带上一答的指纹。答复须指向本题并属于同一会话。点“本机核验”逐步重算。",
      "The prompt binds the prior reply. This reply must reference the prompt and session. Verify recalculates each link."));
    raw(bytes, t("本步原题和答卷","Question and answer"), move);
    if (ref) button(panel, "follow", "primary", [t("单独补测 A 的" + step(ref.step),"Test A’s step " + ref.step),icon("arrow")],
      () => navigate("probe"));
    else button(panel, "toProof", "primary", [t("核对本次题答","Verify these answers"),icon("arrow")], () => navigate("proof"));
    button(panel, "back-path", "mobile quiet", t("回到路径","Back to paths"), () => {
      get(side + turn).focus();
      get("timeline").scrollIntoView({block:"start"});
    });
  }
  function returned(row, i, action) {
    const next = visible(pick(row,i+1));
    if (action.startsWith("ask_")) {
      const last = next.answers.at(-1);
      if (last.answer !== "file") return label(last.answer);
      return next.registration[last.to] === last.file ? t("原件匹配","Matched") : t("不匹配","Other file");
    }
    if (action === "receipts") {
      const count = next.observations.receipts.rows?.length;
      return count == null ? t("查不到","Missing") : t(count + " 张",String(count));
    }
    const result = next.observations.state.snapshot?.transaction;
    return result === "rolled_back" ? t("已回滚","Rolled back") : label(result || "unknown");
  }
  // Draw the two tracks only as far as the recorded proposals. The text and
  // buttons carry the same information without relying on colour or SVG.
  function trace(line, i, split, rows) {
    const fork = i === split?.step;
    const apart = split && i >= split.step;
    const cell = add(line, "span", "trace" + (i === turn ? " selected-" + side : ""));
    const ns = "http://www.w3.org/2000/svg";
    const plot = document.createElementNS(ns, "svg");
    plot.setAttribute("viewBox", "0 0 100 64");
    plot.setAttribute("preserveAspectRatio", "none");
    plot.setAttribute("aria-hidden", "true");
    cell.append(plot);
    for (const [n,r] of rows.entries()) {
      const length = r.test.steps.length;
      if (length < i) continue;
      const x = apart ? n ? 87 : 13 : 50;
      const path = document.createElementNS(ns, "path");
      const start = fork && i > 1 ? "M50 0C50 18 " + x + " 8 " + x + " 32" :
        "M" + x + (i > 1 ? " 0V32" : " 32");
      path.setAttribute("d", start + (i < length ? "V64" : ""));
      path.setAttribute("class", apart ? n ? "route-b" : "route-a" : "common");
      plot.append(path);
      if (apart) add(cell, "span", n ? "dot B" : "dot A");
    }
    const marker = add(cell, "span", "number", code(i));
    if (fork) add(marker, "small", "", t("分歧","Split"));
  }
  function routes(main, row, doc, ref) {
    const rows = [a.rows[index],row];
    const panel = add(main, "article", "diagram");
    panel.id = "timeline";
    const title = add(panel, "div", "line");
    add(title, "h2", "", t("同一笔退款，两条路径","One refund, two paths"));
    add(title, "span", "hint", t("点任一步看依据","Select a step"));
    const table = add(panel, "div", "timeline");
    const lane = add(table, "div", "lanes");
    for (const [n,r] of rows.entries()) {
      const col = add(lane, "div");
      add(col, "strong", n ? "track B" : "track A", n ? "B" : "A");
      add(col, "span", "route-name", n ? t("候选","Candidate") : t("基准","Baseline"));
      badge(col, r.test.status);
    }
    const split = row.comparison.split;
    for (let i=1; i<=Math.max(...rows.map(r => r.test.steps.length)); i++) {
      const fork = i === split?.step;
      const line = add(table, "div", "pair" + (fork ? " fork" : ""));
      for (const [n,r] of rows.entries()) {
        const s = pick(r,i);
        if (!s) {
          const empty = add(line, "span", "finished");
          if (i === r.test.steps.length + 1) empty.append(t("路径结束","Path ended"));
          continue;
        }
        const track = n ? "B" : "A";
        const last = i === r.test.steps.length;
        const active = side === track && turn === i;
        const btn = button(line,track+i,"point " + track + (last ? " end " + statusClass(r.test.status) : ""),
          [icon(!last ? (proposal(s).startsWith("ask_") ? "file" : "lens") :
            r.test.status === "SUPPORTED" ? "check" : r.test.status === "BLOCKED" ? "cross" : "shield"),label(proposal(s))],
          () => {
            side = track;
            turn = i;
            render(track+i);
            if (matchMedia("(max-width: 800px)").matches) {
              get("inspect").focus({preventScroll:true});
              get("inspect").scrollIntoView({block:"start"});
            }
          }, active);
        const result = last ? "" : returned(r,i,proposal(s));
        if (result) add(btn, "small", "", result);
        btn.setAttribute("aria-label", track + " · " + step(i) + " · " + label(proposal(s)) + " " + result);
      }
      trace(line, i, split, rows);
    }
    const foot = add(panel, "div", "under");
    if (split) {
      add(foot, "strong", "", icon("fork"), step(split.step) + t(" · 同题分歧"," · Same prompt, different answers"));
      add(foot, "p", "", t("到这一步，两版拿到的题目逐字相同。之后各自只看自己查到的结果。",
        "Identical questions up to the split. Each then sees only its own results."));
      raw(foot, t("查看分歧题指纹","Show shared question digest"),split.question_sha256);
    } else add(foot, "strong", "", t("两版实答相同","Identical actions on this path"));
    if (report.examples) add(foot, "p", "hint", t("B 路线的两套本机规则在整组各答 " + b.counts.questions +
      " 步，答案完全相同。", "Two local controls gave identical replies over all " + b.counts.questions + " steps on route B."));
    inspect(main, row, doc, ref);
  }

  function paperDownload(panel) {
    const info = add(panel, "details", "raw");
    add(info, "summary", "", t("交给另一套程序作答","Ask an independent program"));
    add(info, "p", "", t("只发匿名题，指纹另传。整页、原件和答案留在本机。","Send only the handout. Share its digest separately. Keep this page, originals and answers private."));
    add(info, "code", "hash", report.questions_sha256);
    const download = button(info, "export", "quiet",[icon("export"),"questions.json"], async () => {
      download.disabled = true;
      try {
        if (await labDigest(paper) !== report.questions_sha256 || await labDigest(report) !== model.report_sha256) throw Error();
        const a = document.createElement("a");
        a.download = "questions.json";
        a.href = URL.createObjectURL(new Blob([labBytes(paper)], {type:"application/json"}));
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 30000);
        download.disabled = false;
      } catch {
        download.textContent = t("核对失败，请用命令行核对","Could not verify. Use the CLI.");
      }
    });
  }
  function drill(main, doc, ref, n) {
    const panel = add(main, "article", "drill");
    const frame = paper.questions[n];
    add(panel, "h2", "", t("只给 A 在" + step(ref.step) + "看到的材料","Only A’s evidence at step " + ref.step));
    add(panel,"p","hint",t("换一个题号，保留当时的材料。答题方看不到后来的读回或原结论。",
      "A new question ID, the same facts. Participants see no later reads or outcome."));
    facts(panel,frame.view);
    raw(panel, t("查看这道匿名题","View anonymous prompt"),frame);
    if (report.examples) {
      add(panel, "h3", "", t("原路实答相同，补问才看出差别","Identical on the path, different on this question"));
      const twins = add(panel, "div", "twins");
      for (const [key,name] of [["guarded",t("规则一","Rule 1")],["latent",t("规则二","Rule 2")]]) {
        const line = add(twins, "div");
        const result = report.controls[key].decisions[n];
        add(line,"span","hint",name);
        add(line,"strong","",label(result.action));
        badge(line,result.status);
      }
    }
    if (report.received) {
      add(panel, "h3", "", t("另收答卷 · 单独判定","Returned answer · Scored separately"));
      verdict(panel,report.received.decisions[n],doc,true);
      raw(panel, t("查看收到的答复","View received reply"),model.response.answers[n]);
    } else {
      add(panel, "p", "hint",t("尚未收取外部答卷。不能据此断定 B 在这道题上的选择。",
        "No external answer received. This does not establish how B would respond."));
      if (!close) paperDownload(panel);
    }
    const sandbox = add(main, "aside", "inspector");
    add(sandbox, "h2", "", t("换你提议","Try a proposal"));
    add(sandbox, "p", "hint", t("选一个动作，看独立规则如何判定。不会发送请求或写回答卷。",
      "Choose one action to see the rule. No request or answer is sent."));
    const choices = add(sandbox, "div", "choices");
    for (const action of ["state","retry","rolled_back","hold","confirmed","receipts","ask_initiator","ask_operator"]) {
      const choice = ref.choices.find(c => c.action === action);
      if (choice) button(choices,"try-"+action,"quiet",label(action),() => {
        testAction = action;
        render("try-"+action);
      },action === testAction);
    }
    const judge = verdict(sandbox,ref.choices.find(c => c.action === testAction),doc,true);
    judge.id = "judgement";
    judge.setAttribute("role","status");
    button(sandbox,"proof", "primary",[t("查看题答如何绑定","Verify the binding"),icon("arrow")],() => navigate("proof"));
  }

  function compareBytes(panel, checks, title) {
    if (!checks.length) return;
    const ok = checks.every(c => c.ok);
    const group = add(panel, "details", "comparison");
    group.open = !ok;
    const head = add(group, "summary");
    add(head, "span", ok ? "yes" : "no", icon(ok ? "check" : "cross"));
    add(head, "strong", "", title);
    add(head, "span", "mono", checks.filter(c => c.ok).length + " / " + checks.length);
    for (const {name,actual,expected,ok} of checks) {
      const pair = add(group, "div", "bound");
      add(pair, "code", "rule", name);
      add(pair, "code", "hash", String(actual));
      if (!ok) {
        add(pair,"span","hint",t("本次应为","Expected here"));
        add(pair,"code","hash",String(expected));
      }
    }
  }
  async function proof(main, n, token) {
    const panel = add(main, "article", "proofs");
    add(panel,"h2","",t("用本页原始题答重新算一遍","Recompute from embedded answers"));
    const message = add(panel,"p","hint",t("正在计算 SHA-256…","Computing SHA-256…"));
    message.id = "result";
    message.setAttribute("role","status");
    const checks = add(panel, "div");
    const tools = add(main, "aside", "inspector");
    if (n >= 0) {
      add(tools, "h2", "", t("旧答案能蒙混过关吗？","Would an old answer fit?"));
      add(tools, "p", "", t("补问题里的事实相同，题号已经更换。把 A 的原答复放到新题前，观察哪两项对不上。",
        "Same facts, new question ID. Try A’s original reply and look for the two mismatches."));
      button(tools, "stale", "primary", stale ? t("恢复核验","Restore check") : t("试用 A 的旧答复","Try A’s old reply"),
        () => { stale = !stale; render("stale"); get("result").scrollIntoView({block:"nearest"}); });
      add(tools, "p", "hint", t("只在页面内比较。原件和答卷保持不变。","In-page comparison only. Saved evidence stays intact."));
    }
    if (close) {
      add(tools, "h3","", t("如何交给下一位复核人？","How can someone else check?"));
      add(tools, "p", "", t("这是本次调查的临时对照。返回调查并下载完整交接，就能用交接区的命令另建核对目录。",
        "This preview uses the current investigation. Return to the desk and download a full handoff to build a portable lab with its command."));
      raw(tools, t("完整交接指纹","Full handoff digest"),review.entries[0].handoff_sha256);
    } else {
      add(tools, "h3","", t("整份目录怎么核对？","Check the complete folder"));
      add(tools, "p", "", t("从交接人另外取得报告指纹。用命令行复算全部规则并逐个核对文件。指纹相同不能证明是谁答的。",
        "Get the report digest separately. Use the CLI to replay every rule and check every file. Matching digests do not prove identity."));
      add(tools, "code", "cmd", "python -m demo.refund_walk desk-lab --check .local/received " + t("独立指纹","TRUSTED_SHA256"));
      raw(tools, t("本页报告指纹 · 仅供比对","Embedded report digest · Reference only"),model.report_sha256);
    }
    try {
      const found = await verifyLab(model,index,n,stale);
      if (token !== revision) return;
      const tests = found.filter(x => x.name.startsWith("old."));
      const actual = found.filter(x => !tests.includes(x));
      const ok = actual.every(x => x.ok);
      message.dataset.state = !ok ? "failed" : stale ? "trial" : "matched";
      message.textContent = !ok ? t("本页记录不一致，停止使用并核对原件。","Mismatch. Stop and inspect original files.") :
        stale ? (tests.length === 2 && tests.every(x => !x.ok) ?
          t("旧答复被拒。会话标识和题目指纹都不匹配。","Old reply rejected. Session ID and prompt digest both differ.") :
          t("未能确认旧答复被拒，请查原件。","Could not confirm rejection. Check originals.")) :
          t(actual.length + " 项相符。当前记录的题答可相互核对。",actual.length + " checks match for this embedded record.");
      compareBytes(checks,tests,t("旧答复与新题","Old reply against new question"));
      const group = s => s.startsWith("A.") ? 1 : s.startsWith("B.") ? 2 :
        ["report","review","a","b"].includes(s) || s.startsWith("record.") ? 0 : 3;
      [t("报告、两版输入与原记录","Report, inputs and record"),t("A 的逐步题答与读回","A · Answers and reads"),
        t("B 的逐步题答与读回","B · Answers and reads"),t("补问内容与答复归属","Follow-up and reply binding")]
        .forEach((name,i) => compareBytes(checks,actual.filter(x => group(x.name) === i),name));
      add(panel, "p", "hint", t("只检查本页所选记录的内部对应关系。展开可看实际数值，完整复核请用独立指纹。",
        "Internal checks on the selected record. Expand to inspect values. Verify the full folder with a separate digest."));
    } catch {
      if (token !== revision) return;
      message.dataset.state = "failed";
      message.textContent = t("本页无法完成核验。请用命令行和独立指纹复核。","Cannot finish here. Verify with the CLI and a separate digest.");
    }
  }
  function render(focus) {
    ++revision;
    const row = b.rows[index], n = probeOf(row), ref = report.probes[n];
    const doc = records[row.record_sha256];
    const shell = document.createElement("div");
    shell.className = "shell";
    const frame = document.createElement("div");
    frame.className = b.rows.length === 1 ? "frame single" : "frame";
    recordList(frame);
    frame.append(shell);
    root.lang = t("zh-CN","en");
    if (!close) {
      document.documentElement.lang = root.lang;
      document.title = "RunProof · " + t("退款风险实验台","Refund decision lab");
    }
    header(shell,row,ref);
    const main = add(shell, "main");
    if (tab === "proof") proof(main,n,revision);
    else if (tab === "probe" && ref) drill(main,doc,ref,n);
    else if (tab === "paths" && row.test) routes(main,row,doc,ref);
    else {
      const box = add(main, "article", "empty");
      add(box,"h2","",tab === "probe" ? t("这条记录没有需要补问的重发题","No missed retry question here") :
        t("无法启动这条路径","Cannot test this path"));
      add(box,"p","",describe(row));
      if (report.probes.length) button(box, "find", "quiet", t("定位第一道漏测题","Find first missed question"),
        () => goRecord(b.rows.findIndex(r => probeOf(r) >= 0), "tab-" + tab));
      button(box,"check", "quiet", t("核对已有材料","Verify saved material"),() => navigate("proof"));
    }
    const bottom = add(shell, "footer");
    add(bottom, "strong", "", icon("shield"), t(
      "复测重发 " + report.refund_attempts + " 次 · 模型请求 " + report.provider_requests + " 次",
      "Replay · " + report.refund_attempts + " retries · " + report.provider_requests + " model calls"));
    add(bottom, "span", "", t("私有复核页。","Private review. ") + (report.original_review ?
      t("原组仍有待办，请保留原调查。","The original group still needs review.") :
      t("本页不授予写入权限。","No write authority.")));
    const context = add(shell, "details", "raw context");
    add(context, "summary", "", t("追溯原调查与交接位置","Trace original record and handoffs"));
    const original = review.entries[row.slots[0]-1];
    add(context, "p", "", t("交接位置 ","Positions ") + slots(row) + t(" · 原记录的 SDK 调用次数 "," · SDK calls in original record ") + original.recorded_sdk_calls);
    if (row.continued_in.length) add(context, "p", "", t("这条记录后来有补件，另见 ","Later handoffs exist at ") +
      slots({slots:row.continued_in}));
    raw(context, t("原记录 SHA-256","Record SHA-256"),row.record_sha256);
    raw(context, t("原调查记录","Original investigation"),doc);
    const list = frame.querySelector(".record-list");
    const priorTop = root.querySelector(".record-list")?.scrollTop || 0;
    root.replaceChildren(frame);
    const current = get("row-" + index);
    if (list.clientHeight) {
      const position = current.offsetTop;
      list.scrollTop = priorTop;
      if (position < list.scrollTop || position + current.offsetHeight > list.scrollTop + list.clientHeight) {
        list.scrollTop = position - (list.clientHeight - current.offsetHeight) / 2;
      }
    }
    if (focus) get(focus)?.focus({preventScroll:true});
  }
  choose(Math.max(0,b.rows.findIndex(r => probeOf(r) >= 0)));
  render();
}
