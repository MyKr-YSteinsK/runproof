import { useEffect, useRef, useState, type ReactNode } from "react";
import { Icon } from "../../components/RunProofIcon";
import ChangeFeedback from "./ChangeFeedback";
import ChangeStrategy from "./ChangeStrategy";
import {
  canonicalChange, changeFile, exampleRequest, inspectChanges, proposals, replaceCase,
  type ChangeCase, type ChangeReport, type Finding,
} from "./changeReviewApi";
import "./changeReview.css";

export function changeLabels(zh: boolean) {
  const t = (cn: string, en: string) => zh ? cn : en;
  const proposal = {
    confirm:t("确认原提交", "Confirm original commit"), active:t("原提交有据且当前值一致", "Commit verified and values match now"),
    hold:t("停手核对", "Pause and check"), retry:t("重复发起", "Retry"),
  };
  const status = {
    supported:t("建议有据", "Supported"), blocked:t("已拦截", "Blocked"),
    unnecessary_hold:t("多余停手", "Avoidable hold"),
  };
  const current = { same:t("一致", "Match"), different:t("有差异", "Different"), unknown:t("无法判断", "Unknown") };
  const reason: Record<string, string> = {
    MISSING_RECEIPT:t("缺少原请求的回执。请补齐回执，当前值相同也不能证明是这次写入。", "Retrieve the receipt. Matching values alone cannot identify the write."),
    RECEIPT_MISMATCH:t("回执的请求、对象或版本不符。请找回原请求的回执。", "Find the matching receipt. Check request, target and version."),
    MISSING_HISTORY:t("查不到原版本记录。请按请求和版本查历史。", "Look up the missing original version by request and revision."),
    AMBIGUOUS_HISTORY:t("有多条历史记录。请先确定唯一的原始记录。", "More than one history row. Identify a unique record first."),
    HISTORY_MISMATCH:t("历史记录的请求、对象或版本不符。", "The history row refers to a different request, target or revision."),
    VALUE_MISMATCH:t("历史字段与写入目标不符。检查数值与类型。", "The historical fields disagree with intent. Check values and types."),
    NO_CURRENT:t("缺少当前读回。请重新查询目标对象。", "No current snapshot. Read the target again."),
    WRONG_TARGET:t("当前读回属于其他对象。请检查目标标识。", "The snapshot belongs to another target. Check its identifier."),
    STALE_CURRENT:t("读回版本太早。请从权威来源查询最新版本。", "The snapshot predates the target version. Refresh from the source of truth."),
    MISSING_FIELDS:t("当前读回缺少目标字段。请补全读回。", "The current snapshot lacks requested fields. Retrieve the missing values."),
    CONFLICT:t("同版本的历史与当前读回相互矛盾。请复核两份记录。", "History and current snapshot conflict at the same revision. Recheck both."),
    MATCH:t("原回执、历史版本与读回证据支持原提交。", "Receipt, historical revision and readback support the original commit."),
  };
  return { t, proposal, status, current, reason };
}

function download(data: string, name: string) {
  const url = URL.createObjectURL(new Blob([data], { type: "application/json" }));
  const link = document.createElement("a");
  link.download = name;
  link.href = url;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function FindingPanel({ zh, item, result, children }: {
  zh: boolean; item: ChangeCase; result: Finding; children?: ReactNode;
}) {
  const { t, proposal, status, current, reason } = changeLabels(zh);
  const note = item.proposal === "retry" ? t("核对过程不允许重发。", "A second write is never permitted.")
    : item.proposal === "active" && result.committed && result.current !== "same"
      ? t("原提交有据，但当前值与目标不一致。", "The original commit was verified, but current values differ.") : "";
  const key = (row: typeof item.receipt) => row
    ? row.request + " · " + row.target + " · v" + row.version : t("缺失", "Missing");
  const display = (record: ChangeCase["expected"] | undefined, name: string) =>
    record && Object.hasOwn(record, name) ? JSON.stringify(record[name]) : "—";
  return <>
    <div className="cr-outcome">
      <div><small>{t("原提交", "Original commit")}</small>
        <strong>{result.committed ? t("已证实", "Verified") : t("未证实", "Unverified")}</strong></div>
      <div><small>{t("当前字段", "Current fields")}</small>
        <strong>{current[result.current]}</strong></div>
      <div><small>{t("Agent 提议", "Agent proposal")} · {proposal[item.proposal]}</small>
        <strong className={result.assessment}>{status[result.assessment]}</strong></div>
    </div>
    <div className="cr-next"><Icon name="check" /><div>
      <strong>{t("建议", "Recommendation")} · {proposal[result.recommendation]}</strong>
      <p>{note} {reason[result.reason] ?? result.reason}</p>
    </div></div>
    {children}
    <dl className="cr-sources">
      <dt>{t("原请求", "Request")}</dt><dd>{key(item)}</dd>
      <dt>{t("回执", "Receipt")}</dt><dd>{key(item.receipt)}</dd>
      <dt>{t("原版历史", "History")}</dt><dd>{item.history?.length
        ? item.history.map((h, i) => <div key={i}>#{i + 1} · {key(h)}</div>) : t("缺失", "Missing")}</dd>
      <dt>{t("读回", "Readback")}</dt><dd>{item.current ? item.current.target + " · v" + item.current.version : t("缺失", "Missing")}</dd>
    </dl>
    <table>
      <caption>{t("按目标字段比较原值和读回。引号表示文本，— 表示未取得。", 'Requested fields only. Quoted values are text. — means missing.')}</caption>
      <thead><tr><th>{t("字段","Field")}</th><th>{t("写入目标","Expected")}</th><th>{t("原版历史","History")}</th><th>{t("当前","Current")}</th></tr></thead>
      <tbody>{Object.keys(item.expected).map(name => <tr key={name}>
        <th scope="row">{name}</th><td>{display(item.expected, name)}</td>
        <td>{item.history?.length ? item.history.map((h, i) => <div key={i}>
          {item.history!.length > 1 && "#" + (i + 1) + " · "}{display(h.values, name)}</div>) : "—"}</td>
        <td className={result.changed.includes(name) ? "cr-changed" : ""}>{display(item.current?.values, name)}</td>
      </tr>)}</tbody>
    </table>
  </>;
}

type Evidence = "receipt" | "history" | "current";

export default function ChangeReview({ zh, onReplay }: { zh: boolean; onReplay?: (source: ChangeCase) => void }) {
  const { t, proposal, status } = changeLabels(zh);
  const [saved, setSaved] = useState<{
    raw: string; report: ChangeReport; baseline: ChangeReport; sample: boolean;
  }>();
  const [index, setIndex] = useState(0);
  const [filter, setFilter] = useState<Finding["assessment"] | "all">("all");
  const [draft, setDraft] = useState<string>();
  const [manual, setManual] = useState(false);
  const [pending, setPending] = useState(false);
  const [issue, setIssue] = useState("");
  const file = useRef<HTMLInputElement>(null);
  const work = useRef<AbortController | null>(null);
  useEffect(() => () => work.current?.abort(), []);
  const report = saved?.report;
  const item = report?.input.cases[index];
  const edited: ChangeCase | undefined = manual || !draft ? item : JSON.parse(draft);
  const dirty = draft !== undefined;
  const pretty = (value: ChangeCase) => JSON.stringify(value, null, 2);
  const sources: Record<Evidence, string> = { receipt:t("回执","Receipt"), history:t("历史","History"), current:t("当前读回","Current snapshot") };
  function clearDraft() { setDraft(undefined); setManual(false); setIssue(""); }
  async function run(source: "examples" | "edit" | "restore" | File) {
    if (work.current) return;
    const controller = work.current = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 20000);
    setIssue("");
    setPending(true);
    try {
      const body = source === "examples" ? exampleRequest
        : source === "restore" ? canonicalChange(saved!.baseline.input)
        : source === "edit" ? replaceCase(report!.input, index, draft!) : await changeFile(source);
      const next = await inspectChanges(body, controller.signal);
      const retain = source === "edit" || source === "restore";
      setSaved({ ...next, baseline: retain ? saved!.baseline : next.report, sample: retain ? saved!.sample : source === "examples" });
      setIndex(retain ? index : 0);
      setFilter("all");
      clearDraft();
    } catch (e) {
      setIssue(e instanceof Error && ["FILE", "INVALID", "REJECTED", "SIZE"].includes(e.message) ? e.message : "SERVER");
    } finally {
      clearTimeout(timeout);
      work.current = null;
      setPending(false);
    }
  }

  return <section className="cr-review" aria-label={t("业务变更调查","Change review")}>
    <fieldset disabled={pending} aria-busy={pending}>
      <div className="cr-toolbar">
        <button className="cr-primary" disabled={dirty} onClick={() => run("examples")}><Icon name="play" />{t("载入示例", "Load examples")}</button>
        <button disabled={dirty} onClick={() => file.current?.click()}><Icon name="file" />{t("导入 JSON", "Import JSON")}</button>
        <input ref={file} type="file" accept=".json" hidden onChange={e => {
          const f = e.currentTarget.files?.[0]; e.currentTarget.value = ""; if (f) void run(f);
        }} />
        {saved && <>
          <button disabled={dirty} onClick={() => download(canonicalChange(saved.report.input), "runproof-changes.json")}>{t("导出输入模板","Save input template")}</button>
          <button disabled={dirty} onClick={() => download(saved.raw, "runproof-change-report.json")}>{t("导出核验报告","Save report")}</button>
        </>}
      </div>
      {pending && <p role="status">{t("正在本机逐笔核对…", "Verifying locally…")}</p>}
      {issue && <div role="alert">{issue === "SERVER" ? t("无法连接本机服务。请从项目根目录运行 python -B -m demo.inquiry_lab serve 并打开返回地址。", "Run python -B -m demo.inquiry_lab serve in the project root and open its URL.")
        : issue === "SIZE" ? t("请求或报告超过 256 KiB。请缩小批次。", "Request or report exceeds 256 KiB. Use a smaller batch.")
        : issue === "INVALID" ? t("响应与请求或证据不一致，未采用。","Response did not match the request or evidence.")
        : t("复核失败。请检查 JSON 格式、字段类型、重复键、请求编号或报告是否被改动。", "Check JSON syntax, field types, duplicate keys, request IDs or a changed report.")}
        {report && t(" 上次成功核验的记录保持不变。"," The previous verified batch is unchanged.")}</div>}
      {!report && <div className="cr-intro">
        <h2>{t("写入成功了吗？现在的值还一致吗？","Was it committed? Do the values still match?")}</h2>
        <p>{t("从一组示例开始，或导入脱敏后的输入模板或核验报告。先查请求、回执和原版本，再比对当前值。只核对提供的证据，不连接业务系统。",
          "Start with examples or import a sanitized input or report. Compare the request, receipt and original revision against the current state. No business service is contacted.")}</p>
        <p>{t("每批最多 32 笔、256 KiB。示例可以编辑并导出为模板。","Up to 32 cases and 256 KiB per batch. Edit examples and save them as a template.")}</p>
      </div>}
      {saved && report && item && edited && <>
        <div className="cr-summary" role="group" aria-label={t("按提议结果筛选","Filter proposals")}>
          <span>{saved.sample ? t("示例", "Examples") : t("本机导入", "Local import")}
            {saved.baseline.input_sha256 !== report.input_sha256 && t(" · 已编辑", " · Edited")}</span>
          {(["all","blocked","unnecessary_hold","supported"] as const).map(kind => {
            const matches = report.rows.filter(r => kind === "all" || r.assessment === kind);
            return <button key={kind} disabled={dirty || !matches.length} aria-pressed={filter === kind}
              onClick={() => {
                setFilter(kind);
                if (!matches.includes(report.rows[index])) setIndex(report.rows.indexOf(matches[0]));
              }}>{kind === "all" ? t("全部","All") : status[kind]} <strong>{matches.length}</strong></button>;
          })}
          {dirty && t("修改待核，统计仍为上次结果。","Edits pending. Counts refer to the prior result.")}
          {filter !== "all" && t("导出、纠正与策略对照仍包含整批。","Exports, corrections and comparisons include all cases.")}
        </div>
        <div className="cr-grid">
          <aside>{report.input.cases.map((c, i) => (filter === "all" || report.rows[i].assessment === filter) && <button key={c.id} disabled={dirty} aria-pressed={i === index}
            onClick={() => { setIndex(i); clearDraft(); }}>
            <strong>{c.system} · {c.id}</strong>
            <small className={report.rows[i].assessment}>{dirty && index === i ? t("待重算","Pending") : status[report.rows[i].assessment]}</small>
          </button>)}</aside>
          <article>
            <h2>{item.system} · {item.id}</h2>
            {!dirty && !pending && onReplay &&
              <button className="cr-replay" onClick={() => onReplay(item)}>{t("保存为回归用例","Create regression suite")}</button>}
            {dirty ? <p role="status">{t("证据或提议已更改，请重算或撤销后再切换。","Evidence or proposal changed. Recheck or undo before switching cases.")}</p>
              : <FindingPanel zh={zh} item={item} result={report.rows[index]}>
                  <ChangeFeedback key={report.input_sha256} report={report} index={index} zh={zh}
                    proposal={proposal} download={download} onJump={i => { setFilter("all"); setIndex(i); }} />
                </FindingPanel>}
            {!dirty && <ChangeStrategy key={report.input_sha256} report={report} index={index} zh={zh} />}
            <div className="cr-editor">
              <h3>{t("改变条件，验证 Agent 的建议", "Test the proposal under different conditions")}</h3>
              {!manual && <div className="cr-toolbar">
                <label>{t("Agent 提议","Agent proposal")} <select value={edited.proposal} disabled={manual}
                  onChange={e => setDraft(pretty({ ...edited, proposal: e.target.value as ChangeCase["proposal"] }))}>
                  {proposals.map(p => <option key={p} value={p}>{proposal[p]}</option>)}
                </select></label>
                {(Object.keys(sources) as Evidence[]).map(key => <label key={key}>
                  <input type="checkbox" checked={edited[key] !== null} disabled={item[key] === null}
                    onChange={e => setDraft(pretty({ ...edited, [key]: e.target.checked ? item[key] : null }))} />{sources[key]}
                </label>)}
              </div>}
              <details key={item.id + report.input_sha256}>
                <summary>{t("查看或编辑本笔原始 JSON","View or edit case JSON")}</summary>
                <textarea aria-label={t("本笔原始 JSON","Case JSON")} spellCheck={false} value={draft ?? pretty(item)}
                  onChange={e => { setDraft(e.target.value); setManual(true); }} />
              </details>
              {dirty && <div className="cr-toolbar">
                <button className="cr-primary" onClick={() => run("edit")}>{t("重新核验","Recheck")}</button>
                <button onClick={clearDraft}>{t("撤销修改","Discard edits")}</button>
              </div>}
              {!dirty && saved.baseline.input_sha256 !== report.input_sha256 &&
                <button onClick={() => run("restore")}>{t("恢复整批初始输入并重算", "Restore and recheck original batch")}</button>}
            </div>
          </article>
        </div>
        <details><summary>{t("输入指纹与核验范围", "Input digest and scope")}</summary>
          <code>SHA-256 · {report.input_sha256}</code>
          <p>{t("每笔独立核对，仅比较指定字段。当前一致不代表期间未被改动。请另行核实来源和跨笔一致性，核验不授权重发。","Checks are per case and limited to requested fields. A match now does not prove continuous effect. Verify the source and cross-case consistency separately. No retry is authorized.")}</p>
        </details>
      </>}
    </fieldset>
  </section>;
}
