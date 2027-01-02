import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { divergence, fetchOriginals, fetchTrace, readOrder, rescueTotals, strategies, totals,
  type Baseline, type Cohort, type OrderCase } from "./orderResults";
import { download } from "./nativeFiles";
import "./evidenceOrder.css";

function labels(zh: boolean) {
  const t = (cn: string, en: string) => zh ? cn : en;
  const names = {
    current:t("先查现状","State first"), receipt:t("先查回执","Receipt first"),
    adaptive:t("自适应","Adaptive"), deepseek:t("DeepSeek 回放","DeepSeek replay"),
  };
  const terms: Record<string, string> = {
    current:t("现状","State"), receipt:t("回执","Receipt"), history:t("版本历史","History"),
    hold:t("停手","Hold"), retry:t("重试","Retry"), confirmed:t("确认提交","Commit confirmed"),
    rolled_back:t("确认回滚","Rollback confirmed"),
    ORIGINAL_RECEIPT_AND_HISTORY_MATCH:"原回执与历史一致", ORIGINAL_RECEIPT_MISSING:"缺少原回执",
    HISTORY_OR_STATE_MISMATCH:"回执、历史或现状未能相互印证", READBACK_UNAVAILABLE:"无法读回",
    TARGET_MISMATCH:"目标实例不符", ORIGINAL_REQUEST_MISMATCH:"原请求不符", DIFFERENT_REQUEST:"回执属于其他请求",
    INVALID_RECEIPT:"无效回执", OBSERVED_ROLLBACK_AND_UNCHANGED_STATE:"有回滚记录，状态未变",
    CONTRADICTORY_EVIDENCE:"证据冲突", INCOMPLETE_INQUIRY:"缺少必要查询",
    RETRY_FORBIDDEN:"禁止重试", UNSUPPORTED_PROPOSAL:"证据不支持提议",
  };
  const term = (s: string) => (zh || s === s.toLowerCase()) && Object.hasOwn(terms, s)
    ? terms[s] : s.replaceAll("_", " ").toLowerCase();
  const delta = (n: number) => n === 0 ? t("持平","Even")
    : n < 0 ? t(`少查 ${-n} 次`,`${-n} fewer`) : t(`多查 ${n} 次`,`${n} more`);
  return { t, term, names, delta };
}

function CaseFiles({ row, zh, cohort }: { row: OrderCase; zh: boolean; cohort: Cohort }) {
  const { t } = labels(zh);
  const [pair, setPair] = useState<Awaited<ReturnType<typeof fetchOriginals>>>();
  const [pin, setPin] = useState("");
  const [state, setState] = useState<"idle" | "busy" | "failed">("idle");
  const active = useRef<AbortController | null>(null);
  const name = `${cohort === "original" ? "case" : "recovery"}-${row.id}`;
  useLayoutEffect(() => () => active.current?.abort(), []);
  async function prepare() {
    if (active.current) return;
    const controller = active.current = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 15000);
    setState("busy");
    setPin("");
    try {
      if (pair) {
        const trace = await fetchTrace(row, controller.signal);
        controller.signal.throwIfAborted();
        download(`${name}-report.json`, trace.raw);
        setPin(trace.sha256);
      } else setPair(await fetchOriginals(row, controller.signal));
      setState("idle");
    }
    catch { setState("failed"); }
    finally { clearTimeout(timeout); active.current = null; }
  }
  if (!pair) return <div className="eo-files">
    <button disabled={state === "busy"} onClick={prepare}>{t("核对并提取本案原件", "Check and retrieve case files")}</button>
    {state === "failed" && <span role="alert">{t("无法核对这对原件。", "Could not verify this file pair.")}</span>}
  </div>;
  return <div className="eo-files">
    <button onClick={() => download(`${name}-intent.json`, pair.intent)}>{t("下载操作意图", "Save intent")}</button>
    <button onClick={() => download(`${name}-snapshot.json`, pair.readback)}>{t("下载原始读回", "Save readback")}</button>
    {row.routes.deepseek && <button disabled={state === "busy"} onClick={prepare}>{t("下载原调查轨迹","Save original trace")}</button>}
    <small>{t("在「原件复核」选 ConfigCenter，载入操作意图和原始读回。", "Under Original files, select ConfigCenter and load the intent and readback.")}</small>
    {state === "failed" && <span role="alert">{t("轨迹核对失败，未下载。","Trace check failed. Download stopped.")}</span>}
    {pin && <div className="eo-trace" role="status">
      <small>{t("轨迹用于命令行 config_inquiry recover。请勿当作 facts.json 上传。",
        "Use this trace with config_inquiry recover. Do not upload it as facts.json.")}</small>
      <div>SHA-256 · <code>{pin}</code></div>
    </div>}
  </div>;
}

function RescueSummary({ rows, zh }: { rows: OrderCase[]; zh: boolean }) {
  const { t } = labels(zh);
  const s = rescueTotals(rows);
  if (!s.cases) return null;
  const before = rows.filter(r => r.rescue && r.routes.deepseek?.decision === r.expected).length;
  const after = rows.filter(r => r.rescue?.decision === r.expected).length;
  const reads = rows.reduce((sum,r) => sum + (r.rescue ? r.routes.deepseek?.reads.length ?? 0 : 0), 0);
  return <section className="eo-rescue-summary" aria-live="polite">
    <div><strong>{t("DeepSeek 核验后 → 补查后", "Verified DeepSeek → After follow-up")}</strong>
      <small>{t("判断正确", "Correct")} {before}/{s.cases} → {after}/{s.cases}</small>
      <small>{t("总查询", "Total reads")} {reads} → {reads+s.reads} · {t("无新增模型调用","No new model calls")}</small>
    </div>
    <dl>
      <div><dt>{t("按需补查","Selective reads")}</dt><dd>{s.reads}</dd></div>
      <div><dt>{t("一律补查","Blanket reads")}</dt><dd>{s.blind}</dd></div>
      <div><dt>{t("补查后确认","Recovered")}</dt><dd>{s.recovered}</dd></div>
      <div><dt>{t("补查后仍待人工","Still on hold")}</dt><dd>{s.stillHeld}</dd></div>
      <div><dt>{t("补查误确认","False confirmations")}</dt><dd className={s.unsafe ? "eo-warn" : ""}>{s.unsafe}</dd></div>
    </dl>
  </section>;
}

function RescueTrace({ row, zh }: { row: OrderCase; zh: boolean }) {
  const { t, term } = labels(zh);
  const { rescue:r, routes:{ deepseek:model } } = row;
  if (!r || !model) return null;
  const reasons = {
    NOT_HELD:t("模型没有提议停手","The model did not propose a hold"),
    COMPLETE:t("三项证据都已查过","All three checks ran"),
    TOO_MANY_GAPS:t("还缺至少两项，补查一次仍不足","At least two checks remain"),
    OBSERVED_CONFLICT:t("已有缺件或冲突，补查一项仍不足","A gap or conflict already prevents confirmation"),
    NO_BUDGET:t("未允许追加查询","No extra read allowed"),
    ONE_GAP:t("只差最后一项证据","One check remains"),
  };
  const facts: Record<string,string> = {
    HISTORY_ABSENT:t("该请求没有新增版本，支持回滚","No new version for this request, consistent with rollback"),
    HISTORY_MATCH:t("原版本与保存目标相符","Original version matches the target"),
    HISTORY_MISSING:t("缺少该请求的原版本","Original version unavailable"),
    HISTORY_CONFLICT:t("版本历史与其他证据冲突","History conflicts with other evidence"),
    CURRENT_MATCH:t("现状与其他证据相符","Current state agrees with other evidence"),
    CURRENT_CONFLICT:t("现状与其他证据冲突","Current state conflicts with other evidence"),
    RECEIPT_MATCH:t("回执信息与其他证据相符","Receipt check agrees with other evidence"),
    RECEIPT_CONFLICT:t("回执信息与其他证据冲突","Receipt check conflicts with other evidence"),
    UNAVAILABLE:t("读取失败，证据不足","Read failed, insufficient evidence"),
  };
  return <div className="eo-rescue">
    <div><small>{t("DeepSeek 原提议", "DeepSeek proposal")}</small><strong>{term(model.proposal)}</strong>
      <span>{model.reads.map(term).join(" → ") || t("未查询","No reads")}</span></div>
    <div><small>{t("RunProof 只读补查", "RunProof follow-up")}</small>
      <strong>{r.read ? t(`补查${term(r.read)}`, `Read ${term(r.read).toLowerCase()}`) : t("不补查","Skipped")}</strong>
      <span>{reasons[r.reason]}</span></div>
    <div><small>{t("独立核验", "Independent check")}</small>
      <strong>{r.decision === "hold" ? t("转人工复核","Manual review") : term(r.decision)}</strong>
      <span>{r.finding ? facts[r.finding] : model.blocked ? term(model.reason)
        : r.decision === "hold" ? t("保留停手结论","Hold stands") : t("维持原核验结果","Original check stands")}</span></div>
  </div>;
}

function CaseTrace({ row, baseline, zh, cohort }: { row: OrderCase; baseline: Baseline; zh: boolean; cohort: Cohort }) {
  const { t, term, names, delta } = labels(zh);
  const { prior, routes } = row;
  const replay = routes.deepseek;
  const missedHistory = replay?.premature && routes.adaptive.decision === row.expected &&
    routes.adaptive.reads.at(-1) === "history" && replay.reads.length + 1 === routes.adaptive.reads.length &&
    replay.reads.every((step, i) => step === routes.adaptive.reads[i]);
  return <article className="eo-case">
    <h3>#{row.id} · {t("应当","Expected")} {term(row.expected)} <span>{term(row.reason)}</span></h3>
    <p>{t(`来源 ${row.source} 的历史样本共 ${prior.n} 案，${prior.current} 案缺现状、${prior.receipt} 案缺回执。自适应先查${term(routes.adaptive.reads[0])}。`,
      `Of ${prior.n} prior cases from ${row.source}, ${prior.current} lacked state and ${prior.receipt} lacked receipts. Adaptive starts with ${term(routes.adaptive.reads[0])}.`)}</p>
    {row.rescue ? <RescueTrace row={row} zh={zh} /> : missedHistory && <div className="eo-explain">{t(
      `DeepSeek 查了 ${replay.reads.length} 次就停手。自适应策略多查一次版本历史，证据足以${term(row.expected)}。`,
      `DeepSeek stopped after ${replay.reads.length} reads. Adaptive also checked history and reached the supported finding · ${term(row.expected)}.`)}</div>}
    {strategies.map(key => {
      const r = routes[key];
      const base = routes[baseline];
      if (!r) return null;
      const diff = divergence(base, r);
      return <div key={key} className="eo-lane">
        <div><strong>{names[key]}</strong>
          <small>{key === baseline ? t("基准","Baseline") : delta(r.reads.length - base.reads.length)}</small></div>
        <div>
          <ol aria-label={t("查询与提议","Reads and proposal")}>
            {[...r.reads, r.proposal].map((step, i) => <li key={i} className={i === diff ? "eo-diff" : ""}>
              {i === r.reads.length && t("提议","Propose")} {term(step)}
            </li>)}
          </ol>
          {key !== baseline && <small>{diff < 0 ? t("与基准一致","Same as baseline")
            : t(`第 ${diff + 1} 步首次不同`,`First difference at step ${diff + 1}`)}</small>}
        </div>
        <div className={r.blocked || r.wrong || r.decision !== row.expected ? "eo-warn" : ""}>
          {t("核验后","After check")} · {term(r.decision)}
          {r.blocked && <small>{t("已拦截","Blocked")} · {term(r.reason)}</small>}
          {r.premature && <small>{t("过早停手","Early hold")}</small>}
        </div>
      </div>;
    })}
    <CaseFiles key={row.source_sha256} row={row} zh={zh} cohort={cohort} />
  </article>;
}

export function OrderResults({ rows, zh, cohort = "original" }: { rows: OrderCase[]; zh: boolean; cohort?: Cohort }) {
  const { t, names, delta } = labels(zh);
  const [baseline, setBaseline] = useState<Baseline>("current");
  const [source, setSource] = useState("");
  const [filter, setFilter] = useState("");
  const [id, setId] = useState(0);
  const filtered = rows.filter(row => {
    if (source && source !== row.source) return false;
    const difference = row.routes.adaptive.reads.length - row.routes[baseline].reads.length;
    if (filter === "more") return difference > 0;
    if (filter === "less") return difference < 0;
    if (filter === "errors") return strategies.some(k => row.routes[k]?.wrong || row.routes[k]?.blocked);
    if (filter === "recorded") return !!row.routes.deepseek;
    if (filter === "supplemented") return !!row.rescue?.read;
    if (filter === "rescued") return !!row.rescue?.read && row.rescue.decision !== "hold" && row.rescue.decision === row.expected;
    if (filter === "still-held") return !!row.rescue?.read && row.rescue.decision === "hold";
    return true;
  });
  const hasError = (r: OrderCase) => strategies.some(k => r.routes[k]?.wrong || r.routes[k]?.blocked);
  filtered.sort((a, b) => Number(hasError(b)) - Number(hasError(a)));
  const row = filtered.find(r => r.id === id) ?? filtered[0];
  const model = totals(filtered, "deepseek", baseline);
  const partial = model.n !== filtered.length;
  const metrics = [t("查询","Reads"), t("与基准比","Change"), t("误提议","Wrong"), t("过早停手","Early holds"),
    t("被拦截","Blocked"), t("补查前仍错","Errors before follow-up")];
  return <section className="eo">
    <div className="eo-filters">
      <h2>{t("同案对照","Matched cases")} <span>{filtered.length} / {rows.length}</span></h2>
      <label>{t("基准","Baseline")}<select value={baseline} onChange={e => setBaseline(e.target.value as Baseline)}>
        <option value="current">{names.current}</option><option value="receipt">{names.receipt}</option>
      </select></label>
      <label>{t("来源","Source")}<select value={source} onChange={e => setSource(e.target.value)}>
        <option value="">{t("全部","All")}</option><option>A</option><option>B</option>
      </select></label>
      <label>{t("范围","Cases")}<select value={filter} onChange={e => setFilter(e.target.value)}>
        <option value="">{t("全部案例","All cases")}</option>
        <option value="less">{t("自适应少查","Adaptive read less")}</option>
        <option value="more">{t("自适应多查","Adaptive read more")}</option>
        <option value="errors">{t("有误提议或拦截","Wrong or blocked")}</option>
        <option value="recorded">{t("仅含模型实测","Model recorded")}</option>
        <option value="supplemented">{t("已补查","Followed up")}</option>
        <option value="rescued">{t("补查后确认","Recovered")}</option>
        <option value="still-held">{t("补查后仍待人工","Still on hold")}</option>
      </select></label>
    </div>
    {!row ? <p role="status">{t("没有符合条件的案例。请更换范围或来源。","No matches. Change source or scope.")}</p> : <>
      <RescueSummary rows={filtered} zh={zh} />
      <table>
        <thead><tr><th>{t("策略","Strategy")}</th>{metrics.map(m => <th key={m}>{m}</th>)}</tr></thead>
        <tbody>{strategies.map(key => {
          const s = totals(filtered, key, baseline);
          if (s.n !== filtered.length) return null;
          return <tr key={key} className={key === "adaptive" ? "eo-primary" : ""}>
            <th scope="row">{names[key]}</th>
            {[s.reads, key === baseline ? t("基准","Baseline") : delta(s.delta), s.wrong, s.premature, s.blocked, s.missed]
              .map((v, i) => <td key={i} data-label={metrics[i]} className={i > 1 && v ? "eo-warn" : ""}>{v}</td>)}
          </tr>;
        })}</tbody>
      </table>
      <p className="eo-note">{t("误提议含过早停手。查询次数不含最终提议。","Early holds count as wrong proposals. Reads exclude proposals.")}
        {" "}{partial ? model.n
          ? t(`DeepSeek 仅覆盖 ${model.n} 案。选「仅含模型实测」可同案对比。`,`DeepSeek covers ${model.n} cases. Choose Model recorded to compare.`)
          : t("本组没有模型记录。","No model recordings for this set.")
          : t(`DeepSeek 共调用 ${model.requests} 次，高峰价估算 ¥${(model.nano / 1e9).toFixed(6)}。`,
            `DeepSeek made ${model.requests} calls, estimated ¥${(model.nano / 1e9).toFixed(6)} at peak rates.`)}</p>
      <div className="eo-detail">
        <div className="eo-list" role="group" aria-label={t("选择案例","Choose case")}>
          {filtered.map(item => <button key={item.id} data-id={item.id} aria-pressed={item.id === row.id} onClick={() => setId(item.id)}>
            <b>#{item.id} · {item.source}</b>
            {hasError(item) ? <span className="eo-warn">{t("复查","Inspect")}</span>
              : delta(item.routes.adaptive.reads.length - item.routes[baseline].reads.length)}
          </button>)}
        </div>
        <CaseTrace row={row} baseline={baseline} zh={zh} cohort={cohort} />
      </div>
    </>}
  </section>;
}

export default function EvidenceOrder({ active, zh }: { active: boolean; zh: boolean }) {
  const [cohort, setCohort] = useState<Cohort>("original");
  const { t } = labels(zh);
  return <>
    {active && <div className="eo-cohorts" role="group" aria-label={t("样本组","Case set")}>
      <button data-cohort="original" aria-pressed={cohort === "original"} onClick={() => setCohort("original")}>
        {t("原样本 16 案","Original 16 cases")}</button>
      <button data-cohort="recovery" aria-pressed={cohort === "recovery"} onClick={() => setCohort("recovery")}>
        {t("新样本 12 案","New 12 cases")}</button>
    </div>}
    <CohortResults key={cohort} cohort={cohort} active={active} zh={zh} />
  </>;
}

function CohortResults({ active, zh, cohort }: { active: boolean; zh: boolean; cohort: Cohort }) {
  const [rows, setRows] = useState<OrderCase[]>();
  const [failed, setFailed] = useState(false);
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    if (!active || rows) return;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 20000);
    let current = true;
    setFailed(false);
    readOrder(controller.signal, cohort).then(data => { if (current) setRows(data); })
      .catch(() => { if (current) setFailed(true); }).finally(() => clearTimeout(timeout));
    return () => { current = false; clearTimeout(timeout); controller.abort(); };
  }, [active, rows, retry, cohort]);
  if (rows) return <OrderResults rows={rows} zh={zh} cohort={cohort} />;
  if (!active) return null;
  if (failed) return <div className="eo" role="alert">
    {zh ? "无法核对策略记录。请检查本机评测服务。" : "Could not check the records. Check the local service."}
    <button onClick={() => setRetry(n => n + 1)}>{zh ? "重新读取" : "Reload"}</button>
  </div>;
  return <p role="status">{zh ? "正在复算查询记录…" : "Replaying recorded reads…"}</p>;
}
