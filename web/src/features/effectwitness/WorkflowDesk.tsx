import { useEffect, useRef, useState } from "react";
import { Icon } from "../../components/RunProofIcon";
import { changeLabels, FindingPanel } from "./ChangeReview";
import { WorkflowComparison } from "./WorkflowComparison";
import { WorkflowProbe } from "./WorkflowProbe";
import { canonicalChange, type ChangeCase } from "./changeReviewApi";
import { appendEvidence, csvKeys, defaultColumns, gaps, inspectWorkflow, workflowExample, workflowFile, workflowTemplate, type Workflow } from "./workflowApi";
import "./workflowDesk.css";

type Context = { zh: boolean; onReplay: (source: ChangeCase) => void };
type Translator = (cn: string, en: string) => string;

function save(data: string, filename: string) {
  const type = filename.endsWith(".csv") ? "text/csv;charset=utf-8" : "application/json";
  const link = document.createElement("a");
  const url = URL.createObjectURL(new Blob([data], {type}));
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function explain(code: string, t: Translator) {
  switch (code) {
    case "INVALID": case "REPORT_MISMATCH":
      return t("报告与输入、步骤或重算结果不一致。请取回原件。", "Report, input or steps disagree. Retrieve the original files.");
    case "WORKFLOW_ID": case "IDENTIFIER":
      return t("编号限 1–64 个英文字母、数字及 _ . : -。", "Use 1–64 letters, digits or _ . : - in identifiers.");
    case "SUPPLEMENT":
      return t("未采纳补件。请用所选步骤的原始模板，只填缺失项，保留已有材料并核对请求、对象和版本。", "Supplement rejected. Use the selected step template. Fill only empty slots and check the request, target and revision.");
    case "SIZE": case "INPUT_SIZE": case "REPORT_SIZE": case "STEP_COUNT":
      return t("每个任务 1–32 步。输入和报告各不超过 256 KiB。", "Use 1–32 steps. Input and report must each fit 256 KiB.");
    case "CSV_COLUMNS": case "CSV_ROW":
      return t("请逐列核对 11 个表头、列名映射和每行的列数。", "Check all 11 headers, mappings and row lengths.");
    case "CSV_VERSION": case "CSV_JSON":
      return t("版本应为正整数。预期、回执、历史、当前和依赖需填合法 JSON。", "Use positive integer versions and JSON for expected, receipt, history, current and after.");
    case "DUPLICATE_CASE":
      return t("步骤编号不能重复。同一系统的请求号也应唯一。", "Use unique step IDs and distinct requests within each system.");
    case "DEPENDENCY_CYCLE": case "DEPENDENCY":
      return t("请检查依赖是否成环、缺失、重复或指向自身。", "Check dependencies for cycles, unknown steps, duplicates or self-references.");
    case "OFFLINE":
      return t("请在项目根目录运行 python -B -m demo.inquiry_lab serve 并打开返回地址。", "Run python -B -m demo.inquiry_lab serve in the project root and open its URL.");
    default:
      return t("无法读取任务。请按模板检查文件编码、字段、重复键和证据类型。", "Check encoding, fields, duplicate keys and evidence types against the template.");
  }
}

function CsvImport({ t, submit }: { t: Translator; submit: (file: File, mapping: {id: string; columns: typeof defaultColumns}) => void }) {
  const [id, setId] = useState("");
  const [columns, setColumns] = useState(defaultColumns);
  const csv = useRef<HTMLInputElement>(null);
  const labels = ["步骤","系统","请求","对象","版本","提议","预期","回执","历史","当前","依赖"];
  return <details className="wf-csv">
    <summary>{t("从 CSV 接入 · 自定义列名","Connect CSV · map column names")}</summary>
    <p>{t("用脱敏的 UTF-8 表格，一行一步。填任务编号，将下方列名改成表中对应的标题。预期、回执、历史、当前和依赖填 JSON。无依赖填 []，找不到回执填 null。",
      "Use a sanitized UTF-8 file, one step per row. Enter a workflow ID and match names to your headers. Use JSON for expected, receipt, history, current and after. Use [] for no dependencies and null for missing receipts.")}</p>
    <div className="wf-fields">
      <label>{t("任务编号","Workflow ID")}<input placeholder="ORDER-431" value={id} onChange={e => setId(e.target.value)} /></label>
      {csvKeys.map((key, i) => <label key={key}>{t(labels[i] + " · " + key, key)}
        <input value={columns[key]} onChange={e => setColumns({...columns, [key]:e.target.value})} />
      </label>)}
    </div>
    <div className="cr-toolbar">
      <button disabled={!id.trim()} onClick={() => csv.current?.click()}>{t("选择 CSV 并核对","Select CSV & check")}</button>
      <input ref={csv} type="file" hidden accept=".csv" onChange={e => {
        const file = e.target.files?.[0]; e.target.value = "";
        if (file) submit(file, {id, columns});
      }} />
      <button className="wf-csv-template" onClick={() => save(workflowTemplate(), "runproof-workflow.csv")}>{t("下载 CSV 模板","Download CSV template")}</button>
      <button onClick={() => setColumns(defaultColumns)}>{t("重置列名","Reset headers")}</button>
    </div>
  </details>;
}

export function WorkflowResult({ zh, report, onReplay, baseline, supplement }: Context & {
  report: Workflow; baseline?: Workflow; supplement?: (file: File, index: number) => void;
}) {
  const t = (cn: string, en: string) => zh ? cn : en;
  const {rows, input, priority, summary} = report;
  const [selected, setSelected] = useState(priority[0] ?? rows[0].id);
  const index = rows.findIndex(r => r.id === selected);
  const row = rows[index];
  const {case:item, after} = input.steps[index];
  const file = useRef<HTMLInputElement>(null);
  const missing = gaps(item);
  const {proposal, status} = changeLabels(zh);
  const downstream = input.steps.filter(step => step.after.includes(selected)).map(step => step.case.id);
  const state = {
    verified:t("已证实","Verified"), blocked:t("上游未清","Upstream open"), unknown:t("证据不足","Unconfirmed"),
    conflict:t("证据冲突","Conflict"), duplicate:t("重复风险","Duplicate risk"),
  };
  const title = {
    verified:t("各步原提交均有据","All original commits verified"),
    partial:t("部分步骤已证实","Partly verified"), hold:t("整单暂缓","Workflow on hold"),
  };
  const next = {
    receipt:t("按请求号找回对应回执。不能仅凭当前状态确认提交。","Retrieve the matching receipt. Current state alone cannot prove the commit."),
    history:t("核对请求号和版本，取得唯一且内容相符的历史记录。","Locate one matching history record for this request and version."),
    current:t("请从权威来源重新读取对象的最新版本。","Read the latest revision from the authoritative source."),
    reconcile:t("同版本出现矛盾，请先核对关联步骤的原件。","Resolve conflicting records for the same revision before proceeding."),
    deduplicate:t("请核对请求和回执是否被重复使用，逐笔确认实际效果。","Check request and receipt reuse. Verify each effect separately."),
    upstream:t("先查清前置步骤，再评估这一步的影响。","Resolve upstream steps before evaluating this effect."),
    none:t("当前材料支持该步骤的原提交。请另查目前是否仍生效。","The original commit is supported. Check current effect separately."),
  };
  const actions = { receipt:t("查回执","Receipt"), history:t("查历史","History"), current:t("读现状","Current"),
    hold:t("停手","Hold"), confirm:t("确认原提交","Confirm commit") };
  const links = (name: string, ids: string[]) => ids.length > 0 && <div className="wf-links">
    <span>{name}</span>{ids.map(id => <button key={id} disabled={selected === id} onClick={() => setSelected(id)}>{id}</button>)}
  </div>;
  return <>
    <header className="wf-summary">
      <div><small>{t("任务","Workflow")} · {input.id}</small><h2>{title[report.status]}</h2></div>
      <div><b>{summary.verified} / {rows.length}</b> {t("步骤已证实","steps verified")}</div>
      <div><b>{summary.reads}</b> {t("次只读查询","read-only checks")}</div>
    </header>
    <div className="wf-route">
      {links(t("补查顺序","Check in order"), priority)}
      {t("请勿整单重试。核验结果不授权写入。","Do not retry the workflow. Checks never authorize writes.")}
    </div>
    {baseline && <div className="wf-diff">
      <strong>{t("补件后与最初报告对照","Compared with initial review")}</strong>
      {rows.map((r, i) => {
        const prev = baseline.rows[i];
        return (r.status !== prev.status || canonicalChange(input.steps[i]) !== canonicalChange(baseline.input.steps[i])) &&
          <span key={r.id}>{r.id} · {state[prev.status]} → {state[r.status]}</span>;
      })}
      <small>{t("重新核对的是补件后的输入。补件来源需另行确认。", "Rechecked with supplements. Verify their provenance separately.")}</small>
    </div>}
    <div className="wf-grid">
      <div aria-label={t("调查步骤","Investigation steps")} role="group" className="wf-steps">
        {rows.map((result, i) => <button key={result.id} aria-pressed={selected === result.id} onClick={() => setSelected(result.id)}>
          <span>{String(i+1).padStart(2,"0")}</span>
          <div><strong>{input.steps[i].case.system}</strong><small>{result.id}</small></div>
          <em className={result.status}>{state[result.status]}</em>
        </button>)}
      </div>
      <article key={selected}>
        <div className="wf-head">
          <h2>{item.system} · {selected}</h2>
          <button className="wf-replay" onClick={() => onReplay(item)}><Icon name="compare" />{t("复测这一步","Retest step")}</button>
        </div>
        <p className="wf-target">{item.request} · {item.target} · v{item.version}</p>
        <p>{t("原提议","Original proposal")} · {proposal[item.proposal]} · <strong>{status[row.review.assessment]}</strong></p>
        <section className={"wf-next " + row.status}>
          <strong>{state[row.status]}</strong> {next[row.next]}
          {links(t("阻塞来自","Blocked by"), row.blocked_by)}
          {links(t("冲突记录","Conflicting records"), row.conflicts)}
          {links(t("重叠记录","Overlapping records"), row.duplicates)}
        </section>
        {links(t("依赖步骤","Depends on"), after)}
        {links(t("直接下游","Direct dependants"), downstream)}
        {supplement && !!missing.length && <details className="wf-supplement">
          <summary>{t("补入缺失证据","Supply missing evidence")} · {missing.map(k=>actions[k]).join(" / ")}</summary>
          <p>{t("下载这一步的 JSON，只补入上方列出的缺失项。回执和历史须对应原请求、对象与版本，当前快照须属于同一对象且版本不早于原提交。请使用脱敏材料并另行核实来源。",
            "Download this step and fill only the missing fields above. Match receipt and history to the request, target and revision. Supply a snapshot for the same target at or after that revision. Verify and sanitize the source first.")}</p>
          <div className="cr-toolbar">
            <button className="wf-step-template" onClick={() => save(canonicalChange(item), "runproof-step.json")}>{t("下载单步模板","Save step template")}</button>
            <button className="wf-attach" onClick={() => file.current?.click()}>{t("选择补件并重算整单","Attach & recheck workflow")}</button>
            <input type="file" accept=".json" hidden ref={file} onChange={e => {
              const selectedFile = e.target.files?.[0]; e.target.value = ""; if (selectedFile) supplement(selectedFile, index);
            }} />
          </div>
        </details>}
        <h3><Icon name="agent" />{t("本机 Agent 取证路径","Local Agent trace")}</h3>
        <ol className="wf-path">{row.agent.steps.map((step, i) => <li key={step.action}>
          {i > 0 && <Icon name="arrow" />}<span>{actions[step.action]}</span>
        </li>)}</ol>
        <p>{t("规则只查看这一步的材料。复测沿用原提议和单步证据，跨步骤冲突与依赖需回到此处核实。",
          "Rules inspect this step alone. Retests use its original proposal and evidence. Review dependencies and conflicts here.")}</p>
        <details className="wf-evidence">
          <summary>{t("原提议与单步证据","Original proposal and step evidence")}</summary>
          <FindingPanel zh={zh} item={item} result={row.review} />
        </details>
        <details><summary>{t("查看 Agent 每次取证的返回值","Inspect read results")}</summary>
          <pre>{JSON.stringify(row.agent.steps, null, 2)}</pre>
        </details>
      </article>
    </div>
    <details><summary>{t("任务输入指纹与范围","Workflow input digest and scope")}</summary>
      <code>SHA-256 · {report.input_sha256}</code>
      <p>{t("仅核对提供的材料。指纹对应规范化任务，不证明原始文件的签发方或上传者身份。",
        "Only supplied records are checked. This digest covers the normalized workflow. It does not authenticate the issuer or uploader.")}</p>
    </details>
  </>;
}

export function WorkflowDesk({ zh, onReplay }: Context) {
  const t = (cn: string, en: string) => zh ? cn : en;
  type Result = {raw: string; report: Workflow; example: boolean};
  const [saved, setSaved] = useState<Result & {baseline?: Result}>();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const json = useRef<HTMLInputElement>(null);
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);
  async function run(file?: File, mapping?: {id: string; columns: typeof defaultColumns}, index?: number) {
    if (active.current) return;
    const controller = active.current = new AbortController();
    const timer = setTimeout(() => controller.abort(), 20000);
    setPending(true);
    setError("");
    try {
      const body = !file ? workflowExample : index === undefined ? await workflowFile(file, mapping) :
        await appendEvidence(saved!.report.input, index, file);
      const result = await inspectWorkflow(body, controller.signal);
      setSaved(index === undefined ? {...result, example:!file} :
        {...result, example:saved!.example, baseline:saved!.baseline ?? saved});
    } catch (err) {
      setError(err instanceof Error && /^[A-Z_]+$/.test(err.message) ? err.message : "OFFLINE");
    } finally {
      clearTimeout(timer);
      active.current = null;
      setPending(false);
    }
  }
  return <section className="wf-desk cr-review" aria-label={t("跨系统调查","Cross-system review")}>
    <fieldset disabled={pending} aria-busy={pending}>
      <WorkflowComparison zh={zh} current={saved?.report} supplemented={!!saved?.baseline} save={save}>
      <WorkflowProbe key={saved?.report.input_sha256} zh={zh} current={saved?.report.input} supplemented={!!saved?.baseline} save={save}>
      <div className="cr-toolbar">
        <button className="cr-primary wf-example" onClick={() => run()}><Icon name="play" />{t("核对订单示例","Check sample order")}</button>
        <button onClick={() => json.current?.click()}><Icon name="file" />{t("导入任务或报告","Import workflow or report")}</button>
        <input hidden className="wf-json" type="file" ref={json} accept=".json" onChange={e => {
          const file = e.currentTarget.files?.[0]; e.currentTarget.value = ""; if (file) void run(file);
        }} />
        {saved && <>
          <button className="wf-template" onClick={() => save(canonicalChange(saved.report.input), "runproof-workflow.json")}>{t("导出任务 JSON","Save workflow JSON")}</button>
          <button className="wf-save" onClick={() => save(saved.raw, "runproof-workflow-report.json")}>{t("导出调查报告","Save report")}</button>
          <small>{saved.example ? t("示例订单","Sample order") : t("本机导入","Local import")}{saved.baseline && t(" · 已补件"," · Supplemented")}</small>
          {saved.baseline && <>
            <button className="wf-original" onClick={() => save(saved.baseline!.raw, "runproof-initial-workflow-report.json")}>{t("下载最初报告","Save initial report")}</button>
            <button className="wf-restore" onClick={() => { setSaved(saved.baseline); setError(""); }}>{t("恢复最初报告","Restore initial report")}</button>
          </>}
        </>}
      </div>
      <CsvImport t={t} submit={run} />
      {pending && <p role="status">{t("正在核对步骤和依赖…","Checking steps and dependencies…")}</p>}
      {error && <div role="alert">{explain(error, t)} {saved && t("下方仍为上次核对结果。","The last checked report is still shown.")}</div>}
      {saved ? <WorkflowResult key={saved.report.input_sha256} zh={zh} report={saved.report} onReplay={onReplay}
        baseline={saved.baseline?.report} supplement={(file, index) => run(file, undefined, index)} /> :
        <div className="cr-intro">
          <h2>{t("库存已更新，物流请求却超时，哪些步骤还需要查？","Inventory updated, shipping timed out. What needs checking?")}</h2>
          <p>{t("从一笔订单看配置、库存、物流和通知如何相互影响，定位第一处证据缺口。也可导入脱敏的 JSON 或 CSV，每个任务 1–32 步，输入与报告各限 256 KiB。",
            "Track configuration, inventory, shipping and notifications to the first evidence gap. Import sanitized JSON or CSV with 1–32 steps. Input and report must each fit 256 KiB.")}</p>
        </div>}
      </WorkflowProbe>
      </WorkflowComparison>
    </fieldset>
  </section>;
}
