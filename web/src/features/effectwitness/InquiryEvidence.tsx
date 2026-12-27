import { useState, type ReactNode } from "react";
import { comparison, pending } from "./configInquiry";
import { downloadEvidence } from "./evidenceDownload";
import { formatValue, words, type Entry, type Label, type Verified } from "./inquiryTicket";

export function Sources({ row, label: l, checked = false }: { row: Entry; label: Label; checked?: boolean }) {
  const { source, report, origin } = row;
  const { request, receipts, state, original_sha256 } = source;
  const { authority } = report.assessment;
  const missingReceipt = origin?.kind === "config" && origin.reason === "ORIGINAL_RECEIPT_MISSING";
  const value = (n: number) => formatValue(n, request.kind === "refund");
  return <div className="iq-sources">
    <h4>{l("请求对象", "Requested target")}</h4>
    <p><code>{request.id} / {request.target}</code> · {value(request.value)}</p>
    <h4>{l("业务读回", "State readback")}</h4>
    {state ? <p>{words(state.transaction, l)} · {request.kind === "refund" ? l("累计已退", "Refunded total") : l("原版本", "Before")} {value(state.before)} → {request.kind === "config" ? l("采集时", "Observed") : l("当前", "Now")} {value(state.current)}
      <br /><code>{state.id} / {state.target}</code></p>
      : missingReceipt
        ? <p>{l("有快照，缺原请求回执。请向原库保管人补查。", "Capture available, original receipt missing. Ask the custodian.")}</p>
        : <p>{l("当时没有可用的业务读回。", "No usable state at the time of the decision.")}</p>}
    <h4>{l("回执归属", "Receipt ownership")}</h4>
    {receipts?.length ? <ol>{receipts.map((receipt, i) =>
      <li key={i} className={authority.excluded_rows.includes(i + 1) ? "iq-foreign" : undefined}>
        <strong>{l("第", "Row ")}{i + 1}{l(" 行", "")} · {authority.excluded_rows.includes(i + 1)
          ? l("其他请求，已排除", "Other request, excluded") : l("同一请求号", "Same request ID")}</strong>
        <span>{value(receipt.value)} · <code>{receipt.id} / {receipt.target}</code></span>
        <code>{receipt.ref}</code></li>)}</ol> : <p>{missingReceipt
        ? l("快照没有这笔请求的回执。不能仅凭内容判断是否提交。", "No receipt for this request in the capture. Matching contents cannot prove a commit.")
        : receipts
        ? l("查到了列表，没有回执。", "The receipt list is empty.") : l("无法读取回执列表。", "Receipt list unavailable.")}</p>}
    {authority.repeated_rows > 0 && <p>{l("相同副本已合并计数", "Identical copies counted once")} · {authority.repeated_rows}</p>}
    {original_sha256 && <>
      <h4>{l("登记的原件", "Registered original")} · {words(authority.original, l)}</h4>
      <code>{original_sha256}</code>
      {authority.original === "matched" && <p><code>{source.original?.receipt.id} / {source.original?.receipt.ref}</code></p>}
    </>}
    {origin && <p>{origin.kind === "refund" ? l("原会话笔次 ", "Original turn ") + origin.turn : origin.reason}
      <br />{checked ? l("本次已核对原件", "Originals checked here") : l("上游原件需另行复核", "Recheck the upstream files separately")}</p>}
  </div>;
}

export function Trace({ row, label: l }: { row: Entry; label: Label }) {
  return <div className="iq-trace">
    <h4>{l("调查顺序", "Investigation path")}</h4>
    <p>{l("展开查看每步实际返回的内容。", "Expand a step for the observed result.")}</p>
    {row.report.steps.map((step, i) => <details key={i}>
      <summary><span>{i + 1}</span>{i === row.report.steps.length - 1 && l("提交建议 · ", "Propose · ")}
        {words(step.action, l)}</summary>
      <pre>{JSON.stringify(step.result, null, 2)}</pre>
      <small>{l("当时可见的输入", "Visible input")} · SHA-256</small><br /><code>{step.input_sha256}</code>
    </details>)}
    {row.report.assessment.authority.issues.length > 0 && <p className="iq-codes">
      {row.report.assessment.authority.issues.join(" · ")}</p>}
  </div>;
}

function Score({ data, label: l }: { data: Verified; label: Label }) {
  const study = data.study;
  if (!study) return null;
  const live = Object.values(study.scores).find(row => row.model_calls > 0);
  return <details className="iq-score">
    <summary>{l("同组对照成绩", "Same-group results")} · {l("22 笔合成请求", "22 synthetic requests")}</summary>
    <p>{l("同一组材料，每笔最多查询 3 次。原始建议和核验后的处置分开统计。", "Same sources, up to three reads per case. Proposals and checked decisions are scored separately.")}</p>
    <table><thead><tr>
      <th>{l("方法", "Method")}</th><th>{l("建议正确", "Proposal")}</th>
      <th>{l("处置正确", "Decision")}</th><th>{l("查询", "Reads")}</th></tr></thead>
      <tbody>{Object.entries(study.scores).map(([name, stats]) => <tr key={name}>
        <th scope="row">{name === "fixed-order" ? l("查齐三项", "All reads")
          : name === "short-circuit" ? l("按需规则", "Adaptive") : name.includes("row-index") ? "DeepSeek +" : "DeepSeek"}</th>
        <td>{stats.raw_correct}/{stats.completed}</td><td>{stats.final_correct}/{stats.completed}</td>
        <td>{stats.reads}</td></tr>)}</tbody></table>
    {live && <>
      <p>{l("模型建议中，无依据确认", "Unsupported model proposals · effect ")} {live.unsafe_continue}
        {l(" 笔，无依据回滚", " · rollback ")} {live.unsupported_closure}{l(" 笔。核验后误放行", ". After checking · false clearances ")} {live.false_clearance}
        {l(" 笔，额外转人工", " · avoidable holds ")} {live.avoidable_hold}{l(" 笔。", ".")}</p>
      <p>{l("本组模型调用", "Model calls in this arm")} {live.model_calls}
        {l(" 次。一次建议可能用多次调用。规则和模型共用证据核验逻辑。", ". Each proposal can take several calls. Rules and model share the same verifier.")}</p>
    </>}
    {study.paired && <p>{l("同题组同时调整了提示和回执索引，不能把差异只归给索引。", "The matched study changed both the prompt and row index. Their effects cannot be separated.")}</p>}
    <small>{l("本笔原测耗时", "Original duration")} {study.measured_ms} ms · {l("编号", "Trial")} {study.trial}</small>
  </details>;
}

export function InquiryEvidence({ data, label: l, children, onSelect }: {
  data: Verified; label: Label; children?: ReactNode; onSelect?: () => void;
}) {
  const latest = data.entries.length - 1;
  const [selected, select] = useState(latest);
  const row = data.entries[selected];
  const { request } = row.source;
  const { report, handoff } = row;
  const { assessment } = report;
  const awaiting = pending(data);
  const name = "runproof-" + request.id + "-" + data.pin.slice(0, 10) + ".json";
  const cmd = comparison(data, name);
  const model = report.engine.startsWith("openjiuwen/deepseek");
  const index = data.study?.row_index;
  const method = model ? (data.study ? l("openJiuwen × DeepSeek 实测记录", "Recorded openJiuwen × DeepSeek")
    : l("工单标注为 DeepSeek · 未验证调用来源", "Recorded as DeepSeek · provider unverified"))
    : report.engine === "openjiuwen/scripted" ? l("openJiuwen 离线脚本", "Scripted openJiuwen")
    : l("离线规则", "Offline rules");
  return <article className="iq-result">
    {latest > 0 && <nav aria-label={l("调查历史", "Inquiry history")}>
      {data.entries.map((item, i) => <button type="button" key={i} aria-pressed={selected === i} onClick={() => {
        onSelect?.();
        select(i);
      }}>
        {i === latest ? l("当前", "Current") : l("历史", "Previous")} · {i + 1} · {i === latest && awaiting
          ? l("待核原件", "Awaiting originals") : words(item.handoff.status, l)}</button>)}
    </nav>}
    <div tabIndex={-1} className={"iq-disposition " + (assessment.review || awaiting ? "iq-stop" : "iq-clear")}>
      <div>
        {data.study && <small className="iq-trial">{l("实验 ", "Trial ")}{data.study.trial}
          {" · "}{data.study.paired ? l("同题实验", "Matched study") : l("首轮实验", "First study")}
          {l(" · 同组沿用请求号，分别改变证据", " · Shared ID, different evidence per example")}</small>}
        <span>{selected !== latest && l("历史判断 · ", "Historical · ")}{request.kind === "refund" ? l("退款", "Refund") : l("配置保存", "Save")}
          {" "}{formatValue(request.value, request.kind === "refund")} · <code>{request.id}</code></span>
        {awaiting && selected === latest ? <>
          <h3>{l("先停写，核对原快照", "Pause writes and check the captures")}</h3>
          <p>{l("工单只保留了各次摘要，无法比较配置内容。", "The ticket only holds summaries. Their settings cannot be compared here.")}</p>
          <small>{l("当时记录", "Recorded then")} · {words(handoff.status, l)}</small>
        </> : <>
          <h3>{words(handoff.status, l)}</h3>
          {row.origin?.kind === "config" && row.origin.reason === "ORIGINAL_RECEIPT_MISSING"
            ? <p>{l("已有快照。请原库保管人按原请求号补查回执和历史版本，别再点保存。",
              "A capture exists. Ask the custodian for this request’s receipt and version history. Do not save again.")}</p>
            : handoff.next.map(task => <p key={task}>{words(task, l)}</p>)}
        </>}
        {row.changed.length > 0 && <small>{l("证据变动", "Evidence change")} · {row.changed.map(k => words(k, l)).join(" / ")}</small>}
      </div>
      <div className="iq-advice">
        <small>{method}{report.engine.endsWith("row-index") && l(" · 归属索引", " · Row index")}</small>
        <strong>{l("建议", "Proposed")} · {words(report.proposal, l)}</strong>
        <span>{awaiting ? l("当时核验", "Prior check") : l("核验", "Check")} · {words(assessment.reason, l)}</span>
      </div>
    </div>
    <p className="iq-scope">{l("工单复算通过", "Ticket rechecked")} · {l("出具者身份未独立确认", "Issuer unverified")} · {l("未授予写入权限", "No write authority")}</p>
    {selected === latest && children}
    <div className="iq-grid"><Sources label={l} row={row} checked={!!data.observations} />
      <Trace label={l} row={row} key={selected} /></div>
    {index && <details className="iq-index">
      <summary>{l("看模型提议时收到的归属索引", "Row index at proposal time")}</summary>
      <p>{l("只对已经查到的行按请求号、对象、数值归类。未查询的材料不会补进来。",
        "Only rows already read are grouped by request ID, target and value.")}</p>
      {index.exact_refs && <p>{l("匹配的回执号", "Matching references")} · {index.exact_refs.length}
        {" / "}{l("其他请求所在行", "Other request rows")} · {index.other_rows?.join(", ") || "—"}</p>}
      <pre>{JSON.stringify(index, null, 2)}</pre>
    </details>}
    <Score data={data} label={l} />
    <div className="iq-file">
      <button type="button" onClick={() => downloadEvidence(new Blob([data.ticket]), name)}>
        {l("下载完整工单", "Download complete ticket")}</button>
      <div>{l("整份工单的 SHA-256，请另行保存", "Keep this whole-ticket SHA-256 separately")}
        <br /><code>{data.pin}</code></div>
    </div>
    <details className="iq-check"><summary>{l("用普通 Python 独立复核", "Recheck with standard Python")}</summary>
      <p>{l("在项目根目录执行。将文件名换成下载文件的路径。退出 2 表示仍需人工，3 表示核验失败。", "Run from the project root with the downloaded file path. Exit 2 means human review, 3 means invalid evidence.")}</p>
      {cmd && <>
        <p>{l("将意图和各次快照的路径填入下方命令。数字是工单中的调查次序。", "Replace the intent and snapshot paths. Numbers denote ticket revisions.")}</p>
        <pre className="iq-config-command">{cmd}</pre>
        <p>{l("以下命令只看工单。要比较多次快照，仍需上面的原件。", "The next command checks ticket records only. Comparing captures requires the originals.")}</p>
      </>}
      <pre>python -E -S -B -X utf8 -m demo.investigate check --ticket "{name}" {data.pin}</pre>
      {data.study && <>
        <p>{l("也可从仓库的实测记录重建这笔工单。两套实验的编号会重复，命令会先核对工单指纹。输出目录须为新目录。",
          "Rebuild this ticket from the recorded study. Trial numbers repeat across studies. The command checks the ticket digest before creating a new folder.")}</p>
        <pre className="iq-rebuild">python -E -S -B -X utf8 -m demo.compare_inquiries {data.study.paired && "--paired "}export --trial {data.study.trial} --expect-ticket-sha256 {data.pin} --out .local/trial-{data.pin.slice(0, 12)}</pre>
      </>}
    </details>
  </article>;
}
