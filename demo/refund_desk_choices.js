"use strict";

async function showChoices(root) {
  const data = JSON.parse(document.getElementById("trace").textContent);
  const {report, report_sha256: pin, words, answers, details, limit} = data;
  const {forecast, received, practice} = report;
  const {options, priority, calls, suggested} = forecast;
  if (await labDigest(data) !== choicesDigest || await labDigest(report) !== pin ||
      await labDigest(forecast) !== report.forecast_sha256 || report.schema !== "runproof-desk-choices/v1" ||
      !report.synthetic || report.writes_authorized || report.pickup_authorized || report.provider_requests ||
      report.holder_access_verified || report.customer_settlement_verified || report.refund_attempts) throw Error("Choices");

  // Waiting is a reference state. It never goes to the worker as a fifth reply.
  const kinds = ["MATCH","MISMATCH","DECLINED","UNAVAILABLE","WAITING"];
  const actual = received?.comparison;
  const html = document.documentElement;
  html.toggleAttribute("data-dark", matchMedia("(prefers-color-scheme:dark)").matches);
  let en = location.hash === "#en", kind = actual?.kind || "MATCH", revealed = false;
  let index = actual?.index ?? options.findIndex(row => row.question?.slots.includes(suggested));
  if (index < 0) index = Math.max(0, options.findIndex(row => row.question));
  const t = (zh, english) => en ? english : zh;
  const word = key => words[key][+en];
  const answer = key => key === "WAITING" ? t("暂不交件","No reply") : answers[key][+en];
  const pad = n => String(n).padStart(2,"0");
  const slots = picks => picks.map(n => "#" + pad(n)).join(" · ");
  const step = n => t("第 " + n + " 步","Step " + n);
  const name = g => g.turn ? t("申请 ","Request ") + pad(g.turn) : t("登记 ","Intake ") + slots(g.slots.slice(0,1));
  const left = row => calls[row.plan].input[row.question.owner === "operator" ? "events" : "ticket"];
  const action = row => kind === "WAITING" ? "unchanged" : calls[row.plan].proposal[kind];
  const next = row => kind === "WAITING" ? t("原问仍未答","Still unanswered") : word(action(row));
  const tone = code => code === "hold" ? "limit" : code === "state" ? "read" : "wait";
  const missing = q => q.missing.map(word).join(t("、"," + "));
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
    add(bar,"span","sh-name",t("退款调查 / 交件前后","Refunds / Next action"));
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

  function intro(page) {
    const lead = add(page,"div","ch-lead");
    add(lead,"span","ch-kicker",practice ? t("合成练习  /  一次答复","Synthetic exercise  /  One reply") :
      received ? t("合成交接  /  已收到调查","Synthetic shift  /  Handoff received") :
        t("合成交接  /  尚未交件","Synthetic shift  /  No new handoff"));
    add(lead,"h1","",practice ? t("三笔退款，都差一份事件文件","Three refunds, one file short each") :
      received ? t("来件答复了原问题吗？","Did the handoff answer the original question?") :
        t("交件后，下一步能查什么？","What can the next reply establish?"));
    const info = add(lead,"p","");
    add(info,"b","",(received ? t("交件前，","Before delivery · ") : "") + word(priority.proposal));
    add(info,"span","",practice ?
      t("。切到「交件不符」，看看哪笔已经不能再问。交对文件后，仍要查交易和回执才能判断结果。",
        ". Choose Wrong file to see which request must stop. A match still needs a transaction and receipt check.") :
      t("。每次只看一份答复。能开始查账，仍须等交易和回执给出结果。",
        ". One reply at a time. A check can start before we know what the ledger will show."));
    if (report.interrupted) add(lead,"p","ch-warning",t("原调查曾中断，先核对原清单。","An earlier step was interrupted. Check the original shift."));
    if (received) {
      const {arrival} = received;
      const group = arrival.queue.find(g => g.slots.includes(arrival.slot));
      const banner = add(page,"section","ch-arrival");
      add(banner,"strong","",t("来件","Received") + " · " + word(arrival.relation) + " · " + name(group));
      add(banner,"span","",actual ? step(actual.step) + " · " + answer(actual.kind) :
        t("没有答复这次可比较的原问。","No eligible question was answered."));
      if (actual) control(banner,"locate",t("看原问与来件","Compare reply"),() => {
        index = actual.index;
        kind = actual.kind;
        draw("observed");
        document.getElementById("observed").scrollIntoView({block:"nearest"});
      });
      else add(banner,"span","",word(group.merchant));
      for (const task of group.tasks) add(banner,"span","ch-task",word(task.code));
    }
  }

  function controls(parent) {
    const picker = add(parent,"div","ch-picker");
    picker.setAttribute("role","group");
    picker.setAttribute("aria-label",t("选择假设的答复","Choose a hypothetical reply"));
    for (const code of kinds) {
      control(picker,"reply-" + code,answer(code),() => {
        if (kind !== code) revealed = false;
        kind = code;
        draw("reply-" + code);
      },kind === code);
    }
    picker.onkeydown = e => {
      if (!["ArrowLeft","ArrowRight"].includes(e.key)) return;
      e.preventDefault();
      const cursor = kinds.indexOf(e.target.id.slice(6));
      picker.children[(cursor + (e.key === "ArrowLeft" ? -1 : 1) + kinds.length) % kinds.length].click();
    };
  }

  function rows(parent) {
    const section = add(parent,"section","ch-matrix");
    const head = add(section,"div","ch-heading");
    add(head,"h2","",calls.length ? t("如果收到这类答复","If this reply arrives") :
      t("先核对已有记录","Review the records first"));
    if (calls.length) {
      const steps = options.filter(row => row.question).map(action);
      const reads = steps.filter(value => value === "state").length;
      const stops = steps.filter(value => value === "hold").length;
      const waiting = steps.length - reads - stops;
      const summary = [];
      if (reads) summary.push(t(reads + " 笔能开始查账",reads + " ready for a ledger check"));
      if (waiting) summary.push(t(waiting + " 笔仍缺原件",waiting + " still missing originals"));
      if (stops) summary.push(t(stops + " 笔停止追问",stops + " must stop"));
      const status = add(head,"span","ch-count",kind === "WAITING" ?
        t(steps.length + " 笔保持原状",steps.length + " unchanged") : summary.join(" · "));
      status.setAttribute("role","status");
      controls(section);
    }
    const labels = add(section,"div","ch-column");
    for (const s of [t("申请与交接编号","Request / Files"),t("所缺原件","Missing"),t("本轮询问","Ask"),t("紧接着的一步","Next step")]) add(labels,"span","",s);
    for (const [i,row] of options.entries()) {
      const {group,question:q} = row;
      const target = control(section,"choose-" + i,"",() => {
        if (index !== i) revealed = false;
        index = i;
        draw("choose-" + i);
      },i === index);
      target.className = "ch-option";
      const label = add(target,"span","");
      add(label,"b","",name(group));
      add(label,"small","",slots(q?.slots || group.slots));
      if (options.some(({group:g}) => g.turn === group.turn && g.case_sha256 !== group.case_sha256))
        add(label,"small","",group.case_sha256.slice(0,10));
      if (q) {
        add(target,"span","ch-missing",missing(q));
        const budget = add(target,"span","ch-budget");
        add(budget,"span","ch-compact",t("询问 ","Ask "));
        budget.append((limit-left(row)+1) + " / " + limit);
        add(target,"span","ch-" + tone(action(row)),next(row));
      } else add(target,"span","ch-skip",word(row.reason));
    }
    const notes = add(section,"div","ch-caption");
    if (suggested) add(notes,"b","",t("原建议 ","Original suggestion ") + slots([suggested]) + " · ");
    notes.append(t("按申请归组。# 指交接文件编号。没收到答复时，原问题保持未答。",
      "Grouped by request. # identifies a handoff file. Without a reply the question stays open."));
  }

  function result(panel, entry) {
    const block = add(panel,"div","ch-record");
    block.id = "observed";
    block.tabIndex = -1;
    add(block,"strong","",practice ? t("模拟调查","Simulated path") : t("交来的实际记录","From the received record"));
    add(block,"p",entry.agrees ? "ch-read" : "ch-limit",
      (entry.agrees ? t("第一步相符","First action agrees") : t("第一步不同","First action differs")) + " · " + word(entry.actual));
    if (entry.later_deliveries)
      add(block,"p","ch-warning",t("此后又收到 " + entry.later_deliveries + " 次答复。下方保留了先前的经过。",
        entry.later_deliveries + " more replies followed. The earlier steps remain."));
    const trail = add(block,"ol","ch-events");
    for (const [i,evt] of entry.trail.entries()) {
      const item = add(trail,"li","");
      add(item,"span","",pad(evt.step));
      add(item,"span","",details[entry.record_sha256][i][+en]);
    }
    add(block,"p","ch-verdict",word(entry.merchant));
  }

  function reason(row) {
    if (kind === "WAITING") return t("没有答复就不增加询问次数，也不记为拒交。先保留原问题。",
      "No reply adds no new question and records no refusal. Keep the original question open.");
    if (kind === "MATCH") return action(row) === "state" ?
      t("两件都齐了。先读交易，读不到就停。","Both originals match. Read the transaction first. Stop if unavailable.") :
      t("交对一件，仍缺另一件原件。","One original would still be missing.");
    if (kind === "MISMATCH") return left(row) === 1 ?
      t("本次已是最后一问。重复交来的错件也不能补齐原件。","This is the last ask. A duplicate wrong file is still a mismatch.") :
      t("这份不能用。原调查还留有一次核对机会。","This file cannot be used. One question would remain.");
    return kind === "DECLINED" ? t("保留拒交记录，停止联系。","Keep the refusal. Do not request the file again.") :
      t("由人工核对原件去向。","Trace the missing original with a person.");
  }

  function detail(parent) {
    const row = options[index], {group,question:q} = row;
    const panel = add(parent,"section","ch-detail");
    panel.setAttribute("aria-label",t("所选申请","Selected request"));
    const title = add(panel,"div","ch-heading");
    add(title,"h2","",name(group) + (q ? " · " + step(q.step) : ""));
    if (q) add(title,"span","ch-sub",word(q.owner));
    add(panel,"code","ch-id",group.request || group.case_sha256.slice(0,16));
    if (q) {
      const path = add(panel,"div","ch-path");
      add(path,"div","",t("若","If") + " · " + answer(kind));
      add(path,"b","ch-" + tone(action(row)),next(row));
      const explains = add(panel,"p","");
      add(explains,"b","",t("本次提问前，该保管方已答 " + (limit-left(row)) + " 次。","Earlier replies from this holder · " + (limit-left(row)) + ". "));
      explains.append(reason(row));
    } else {
      add(panel,"p","",word(row.reason));
      add(panel,"b","",word(group.merchant));
    }
    for (const task of group.tasks) if (task.code !== "WAITING") add(panel,"p","ch-warning",word(task.code));
    if (kind === "WAITING" && q) {
      add(panel,"p","ch-unseen",t("这是交件前的对照，不会改变已保存的记录。","This reference view leaves the saved record unchanged."));
    } else if (practice && !revealed) {
      control(panel,"reveal",t("查看这条模拟调查","Reveal simulated path"),() => {
        revealed = true;
        draw("observed");
      });
    } else if (practice) {
      result(panel,practice[index][kind]);
      control(panel,"hide",t("收起模拟记录","Hide simulated path"),() => {
        revealed = false;
        draw("reveal");
      });
    } else if (actual?.index === index && actual.kind === kind) result(panel,actual);
    else if (q) add(panel,"p","ch-unseen",t("本页没有这项假设对应的来件。","No received record supports this combination."));
    if (q) {
      const probe = add(panel,"details","ch-probe");
      probe.id = "probe-" + index;
      add(probe,"summary","",t("查看 Agent 的输入与依据","Inspect Agent inputs"));
      const call = calls[row.plan];
      add(probe,"p","",t("ticket 是工单，events 是事件文件。数字表示还可问几次，含本次。0 表示该件已齐。选件工具只收到缺一件和缺两件的笔数。",
        "Questions left for each original, including this ask. Zero means that file is present. The priority tool separately received only counts of one- and two-file gaps."));
      for (const item of [call,priority]) {
        add(probe,"code","",item.name);
        add(probe,"pre","",JSON.stringify(item.input));
      }
      add(probe,"p","",t("同种输入共用一次判断。保管方、位置和原问由主程序对应，未发给推演工具。",
        "Identical inputs share a decision. The host binds holders, slots and questions locally."));
      add(probe,"code","",t("原问 ","Question ") + q.prompt_sha256);
    }
  }

  function verify(page) {
    const box = add(page,"details","ch-evidence");
    box.id = "evidence";
    add(box,"summary","",t("复核这份交接","Verify this handoff"));
    add(box,"p","",t("网页只核对内嵌内容。请用同版可信源码和独立保存的报告指纹复算整份目录。",
      "The page checks embedded content only. Use trusted code of this version and the independent report digest to verify the directory."));
    const list = add(box,"dl","");
    for (const [key,value] of [[t("原清单","Shift"),report.before_sha256],[t("条件判断","Forecast"),report.forecast_sha256],
      [t("报告","Report"),pin]]) {
      add(list,"dt","",key);
      add(list,"dd","",value);
    }
    if (location.protocol !== "file:" || location.hostname) return;
    const path = decodeURIComponent(location.pathname).split("/");
    const start = path.lastIndexOf(".local");
    const names = path.slice(start,-1);
    if (start < 0 || names.length < 2 || path.at(-1) !== "index.html" ||
        names.some(s => !/^[- A-Za-z0-9._\u3400-\u9fff]+$/.test(s) || /^\.{1,2}$/.test(s))) return;
    const command = "python -E -S -B -X utf8 -m demo.refund_walk desk-shift --check '" +
      names.join("/") + "' " + pin + (en ? " --en" : "");
    const block = add(box,"div","ch-command");
    const value = add(block,"code","",command);
    control(block,"copy",t("复制复核命令","Copy check"),async event => {
      const button = event.currentTarget;
      try {
        await navigator.clipboard.writeText(command);
        button.textContent = t("已复制","Copied");
      } catch {
        const range = document.createRange();
        range.selectNodeContents(value);
        const selection = window.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
        button.textContent = t("请手动复制","Copy manually");
      }
    });
  }

  function draw(focus) {
    const opened = Array.from(root.querySelectorAll("details[open]"), d => d.id);
    html.lang = en ? "en" : "zh-CN";
    document.title = "RunProof · " + t("交件前后","Next action");
    root.replaceChildren();
    const page = add(root,"div","sh-page");
    header(page);
    intro(page);
    const main = add(page,"main","ch-main");
    rows(main);
    detail(main);
    verify(page);
    const foot = add(page,"div","ch-foot");
    add(foot,"a","",t("核对原接班清单","Open original shift")).href = "before/index.html" + (en ? "#en" : "");
    add(foot,"span","",t("仅作合成调查。不能证明顾客到账，不授权取件或重发。",
      "Synthetic only. No proof of customer settlement or authority to collect or retry."));
    for (const id of opened) {
      const el = document.getElementById(id);
      if (el) el.open = true;
    }
    if (focus) document.getElementById(focus)?.focus({preventScroll:true});
    if (focus === "observed") document.getElementById(focus).scrollIntoView({block:"nearest"});
  }
  draw();
}
const choicesRoot = document.getElementById("choices");
showChoices(choicesRoot).catch(() => {
  choicesRoot.textContent = location.hash === "#en" ?
    "Cannot verify this page. Check the folder and independent digest with desk-shift --check." :
    "本页未能通过核对。请用完整目录和独立指纹执行 desk-shift --check。";
});
