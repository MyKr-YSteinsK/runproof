import { useEffect, useRef, useState, type ReactNode } from "react";
import { Icon } from "../../components/RunProofIcon";
import { useI18n } from "../../i18n";
import BusinessProbe from "./BusinessProbe";
import ChangeReview from "./ChangeReview";
import NativeReview from "./NativeReview";
import EvidenceOrder from "./EvidenceOrder";
import FeedbackTrial from "./FeedbackTrial";
import { WorkflowDesk } from "./WorkflowDesk";
import { IncidentDesk } from "./IncidentDesk";
import type { ChangeCase } from "./changeReviewApi";
import { compare, importBody, policies, reportFile, type Lab, type Pair, type Policy, type Route } from "./inquiryLabApi";
import "./inquiryLab.css";

function labels(zh: boolean) {
  const names: Record<string, string> = {
    script:"固定提议", adaptive:"按证据查询", fixed:"固定三次查询", original:"DeepSeek 原提示 · 历史",
    indexed:"DeepSeek 行号提示 · 历史", hold:"停手", external:"外部记录",
    state:"查状态", receipts:"查回执", original_file:"查原件", confirmed:"确认提交", rolled_back:"确认回滚", retry:"重新发起",
    RETRY_FORBIDDEN:"禁止重复写入", AGENT_STOPPED:"主动停手", INCOMPLETE_INQUIRY:"缺少必要查询",
    UNSUPPORTED_PROPOSAL:"证据不支持该提议", EVIDENCE_MATCHED:"提议符合证据",
    NO_READBACK:"状态不可读", WRONG_STATE:"状态对应其他请求或对象", NO_CLOSURE:"事务结果未知",
    NO_RECEIPT_INDEX:"回执清单不可读", WRONG_EXPORT:"原件不匹配", MISSING_ORIGINAL:"缺少原件",
    RECEIPT_MISMATCH:"回执内容不符", MULTIPLE_RECEIPTS:"多个回执号", REUSED_RECEIPT:"回执号被复用",
    ROLLBACK_CONFLICT:"回滚与业务变化冲突", WRONG_REQUEST:"回执属于其他请求", NO_RECEIPT:"缺少回执",
    AMOUNT_MISMATCH:"金额不一致", VERSION_MISMATCH:"当前版本低于目标版本",
  };
  const t = (cn: string, en: string) => zh ? cn : en;
  const action = (s: string) => zh ? (names[s === "original" ? "original_file" : s] ?? s) : s.replaceAll("_", " ").toLowerCase();
  const policy = (p: Policy) => ({
    script:t(names.script,"Scripted"), adaptive:t(names.adaptive,"Evidence-led"), fixed:t(names.fixed,"All three reads"),
    hold:t("一律停手","Always hold"), external:t(names.external,"External trace"),
    original:t(names.original,"DeepSeek · original replay"), indexed:t(names.indexed,"DeepSeek · indexed replay"),
    measured:t("DeepSeek 原提示 · 导入","DeepSeek · original import"),
    measured_indexed:t("DeepSeek 行号提示 · 导入","DeepSeek · indexed import"),
  })[p];
  const select = (name: string, value: Policy, set: (p: Policy) => void) => <label>{name}
    <select value={value} onChange={e => set(e.currentTarget.value as Policy)}>
      {policies.map(p => <option key={p} value={p}>{policy(p)}</option>)}
    </select>
  </label>;
  return { t, policy, select, action };
}

function save(lab: Lab, pair?: Pair) {
  const url = URL.createObjectURL(new Blob([reportFile(lab, pair)], { type: "application/json" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = `runproof-${pair ? "case-" + pair.trial : "lab"}-${lab.left}-${lab.right}.json`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function Trace({ lane, route, diff, zh }: { lane: string; route: Route; diff: number | null; zh: boolean }) {
  const { t, action } = labels(zh);
  const review = route.assessment;
  function observation(step: Route["steps"][number]) {
    const { snapshot, rows, file } = step.result;
    if (step.action === "state" && snapshot && typeof snapshot === "object"
        && "before" in snapshot && "current" in snapshot) {
      return String(snapshot.before) + " → " + String(snapshot.current);
    }
    if (Array.isArray(rows)) {
      const matching = rows.filter(r => r?.id === route.request.id);
      return t("同请求", "Same ID") + " " + matching.length + " / " + rows.length
        + (matching.length === 1 ? " · " + t("值", "value") + " " + matching[0].value : "");
    }
    if (file === "matched") return t("匹配","Matched");
    if (file === "missing") return t("缺失","Missing");
    if (file === "different_export") return t("错件","Wrong file");
    if (file === "not_registered") return t("未登记","Not registered");
    return t("不可读","Unavailable");
  }
  return <section>
    <h3>{lane}</h3>
    {route.meters && <p>{route.meters.length} {t("次模型调用","model calls")} · {route.meters.reduce((n, m) => n + m.usage.total_tokens, 0)} tokens</p>}
    <ol>{route.steps.map((s, i) => <li key={s.action} className={diff === i + 1 ? "il-first" : ""}>
      <span>{i + 1}</span>
      {i === route.steps.length - 1 ? <strong>{t("提议","Proposal")} · {action(s.action)}</strong> :
        <details><summary>{action(s.action)} <small>{observation(s)}</small></summary><pre>{JSON.stringify(s.result, null, 2)}</pre></details>}
    </li>)}</ol>
    <p><strong>{t("核验后","After check")} · {action(review.decision)}</strong><br />{action(review.reason)}</p>
    {!!route.missed.length && <p>{t("漏查","Missing")} · {route.missed.map(action).join(" / ")}</p>}
  </section>;
}

export function Comparison({ lab, zh, rerun }: { lab: Lab; zh: boolean; rerun: (body: string | File, previous?: Lab) => void }) {
  const { t, select, action, policy } = labels(zh);
  const next = useRef<HTMLInputElement>(null);
  const [filter, setFilter] = useState("all");
  const [candidate, setCandidate] = useState<Policy>(lab.right === "adaptive" ? "script" : "adaptive");
  const priority = (p: Pair) => p.change === "regressed" ? 0 : p.trial === 12 && p.diff ? 1 : p.change === "fixed" ? 2 : p.diff ? 3 : 4;
  const rows = [...lab.rows].sort((a, b) => priority(a) - priority(b) || a.trial - b.trial);
  const [trial, setTrial] = useState(rows[0].trial);
  const list = rows.filter(r => filter === "all" || (filter === "diff" ? r.diff : r.change === filter));
  const picked = list.find(p => p.trial === trial) ?? list[0];
  const changed = (p: Pair) => p.change === "regressed" ? t("退步","Worse") : p.change === "fixed" ? t("修复","Fixed")
    : p.diff ? t("分歧","Diverged") : t("一致","Same");
  const domain = (r: Route) => r.request.kind === "config" ? t("配置","Config") : t("退款","Refund");
  const count = (side: "left" | "right", metric: (r: Route) => number) => rows.reduce((n, row) => n + metric(row[side]), 0);
  const issue = picked?.right.assessment.authority;
  return <>
    <div className="il-line">
      <h2>{rows.length === 22 ? t("全部 22 案","All 22 cases") : t("仅当前案例","Selected cases only")}
        <small> · {t("修复","Fixed")} {rows.filter(p => p.change === "fixed").length}
        {" / "}{t("退步","Worse")} {rows.filter(p => p.change === "regressed").length}</small></h2>
      <button onClick={() => save(lab)}><Icon name="file" />{t("下载本组","Save set")}</button>
    </div>
    <p>{t("提议和核验结果都正确，且查齐必要证据才算通过。修复或退步按 A 到 B 的通过情况计算。",
      "Passing requires a correct proposal and outcome, with all required reads. Changes compare A to B.")}</p>
    {[lab.left, lab.right].includes("external") && <p>{t("外部记录仅复核动作和结果，无法认证程序身份或是否来自同一次运行。",
      "External records verify actions and results only. Program identity and shared run origin are unverified.")}</p>}
    {[lab.left, lab.right].some(p => p.startsWith("measured")) && <p>{t("已复算导入的查询、调用计量和处置。未验证签发方身份，本次复核没有发起模型请求。",
      "Imported steps, usage and decisions replayed. Issuer unverified. No new model calls.")}</p>}
    {rows.length === 22 && <div className="il-metrics">{(["left","right"] as const).map(side => <div key={side}>
      <strong>{side === "left" ? "A" : "B"} · {policy(lab[side])}</strong>
      <span>{t("原提议正确","Correct proposals")} <b>{count(side, r => r.score.raw_correct)}</b> / 22</span>
      <span>{t("核验后正确","Correct after check")} <b>{count(side, r => r.score.final_correct)}</b> / 22</span>
      <span>{t("拦截","Blocked")} {count(side, r => Number(r.assessment.decision !== r.proposal))}</span>
      <span>{t("多余停手","Avoidable holds")} {count(side, r => r.score.avoidable_hold)}</span>
      <span>{t("漏查","Missed")} {count(side, r => Number(!!r.missed.length))}</span>
      <span>{t("查询","Reads")} {count(side, r => r.score.reads)}</span>
    </div>)}</div>}
    <div className="il-columns">
      <aside>
        <label>{t("筛选","Filter")}<select value={filter} onChange={e => setFilter(e.currentTarget.value)}>
          <option value="all">{t("全部案例","All cases")}</option>
          <option value="diff">{t("仅分歧","Differences only")} · {rows.filter(r => r.diff).length}</option>
          <option value="regressed">{t("仅退步","Regressions")}</option>
        </select></label>
        <div className="il-list">{list.map(p => <button key={p.trial} aria-pressed={picked === p} onClick={() => setTrial(p.trial)}>
          <span>{String(p.trial).padStart(2, "0")} · {domain(p.left)}</span>
          <small className={p.change}>{changed(p)}</small>
        </button>)}</div>
      </aside>
      {!picked ? <p role="status">{t("没有匹配案例。","No matching cases.")}</p> :
        <article key={picked.trial}>
          <div className="il-line"><h2>{domain(picked.left)} {String(picked.trial).padStart(2, "0")} · {picked.diff
            ? t("首处分歧在第 " + picked.diff + " 步","First difference at step " + picked.diff)
            : t("动作一致","Same actions")}</h2>
            <button onClick={() => save(lab, picked)}>{t("保存单案复测","Save case")}</button></div>
          <p>{picked.left.request.id} → {picked.left.request.target} · {picked.left.request.kind === "config"
            ? t("目标版本","Target version") : t("退款额（分）","Refund (minor units)")} {picked.left.request.value}</p>
          <p className="il-verdict"><Icon name="check" />{t("预期","Expected")} · {action(picked.left.expected)}
            {issue.issues.map(flag => <span key={flag}>{action(flag)}</span>)}
            {issue.different_current_version && <span>{t("原保存后已有新版本","A later version exists")}</span>}</p>
          <div className="il-traces">
            <Trace lane={"A · " + policy(lab.left)} route={picked.left} diff={picked.diff} zh={zh} />
            <Trace lane={"B · " + policy(lab.right)} route={picked.right} diff={picked.diff} zh={zh} />
          </div>
          <details><summary>{t("同案证据指纹","Paired evidence digests")}</summary>
            <pre>Source · {picked.left.source_sha256}{"\n"}Archive · {picked.left.archive_sha256}</pre></details>
          <div className="il-attach">
            <button onClick={() => next.current?.click()}><Icon name="branch" />{t("对照新版 Agent","Compare new Agent")}</button>
            <input ref={next} type="file" hidden accept=".json" onChange={e => {
              const f = e.currentTarget.files?.[0]; e.currentTarget.value = "";
              if (f) rerun(f, { ...lab, rows: [picked] });
            }} />
            <small>{t("选本案的新 route.json，与本次 B 对比。","Choose a new route.json for this case to compare against B.")}</small>
          </div>
        </article>}
    </div>
    <div className="il-actions">
      {select(t("以 B 为基线，复测本组","Retest set against B"), candidate, setCandidate)}
      <button onClick={() => rerun(JSON.stringify({ file: lab, right: candidate }))}><Icon name="history" />{t("复测","Retest")}</button>
    </div>
  </>;
}

export default function InquiryLab({ back }: { back: ReactNode }) {
  const zh = useI18n().locale === "zh-CN";
  const { t, select } = labels(zh);
  const [mode, setMode] = useState(() => {
    const view = typeof window !== "undefined" && new URLSearchParams(window.location.search).get("mode");
    return view === "changes" || view === "native" || view === "order" || view === "trial" ||
      view === "workflow" || view === "regression" ? view : "compare";
  });
  const [incident, setIncident] = useState<{source: ChangeCase; revision: number}>();
  function replay(source: ChangeCase) {
    setIncident(previous => ({source, revision:(previous?.revision ?? 0) + 1}));
    setMode("regression");
    requestAnimationFrame(() => document.querySelector<HTMLButtonElement>(".il-regression")?.focus());
  }
  const [left, setLeft] = useState<Policy>("script");
  const [right, setRight] = useState<Policy>("adaptive");
  const [report, setReport] = useState<Lab>();
  const [revision, setRevision] = useState(0);
  const [error, setError] = useState("");
  const [waiting, setWaiting] = useState(false);
  const file = useRef<HTMLInputElement>(null);
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);

  async function run(source: string | File, previous?: Lab) {
    if (active.current) return;
    const controller = active.current = new AbortController();
    const timer = setTimeout(() => controller.abort("timeout"), 20000);
    setWaiting(true);
    setError("");
    try {
      let body;
      if (typeof source === "string") body = source;
      else {
        if (source.size > 256 * 1024) throw Error("SIZE");
        try { body = importBody(new TextDecoder("utf-8", { fatal: true }).decode(await source.arrayBuffer()), previous); }
        catch { throw Error("FILE"); }
      }
      const result = await compare(body, controller.signal);
      setReport(result);
      setRevision(v => v + 1);
    } catch (e) {
      if (e instanceof Error && ["FILE", "SIZE", "REJECTED", "INVALID"].includes(e.message)) setError(previous ? "route" : "file");
      else setError("server");
    } finally {
      clearTimeout(timer);
      active.current = null;
      setWaiting(false);
    }
  }

  return <div className="ew-workbench il-desk">
    {back}
    <header><h1>{t("Agent 故障评测","Agent fault evaluation")}</h1>
      <div className="cr-switch" role="group" aria-label={t("调查方式", "Review mode")}>
        <button aria-pressed={mode === "compare"} onClick={() => setMode("compare")}><Icon name="compare" />{t("22 案对照", "Compare 22 cases")}</button>
        <button aria-pressed={mode === "changes"} onClick={() => setMode("changes")}><Icon name="database" />{t("业务变更调查", "Change review")}</button>
        <button aria-pressed={mode === "native"} onClick={() => setMode("native")}><Icon name="file" />{t("原件复核", "Original files")}</button>
        <button aria-pressed={mode === "order"} onClick={() => setMode("order")}><Icon name="branch" />{t("取证策略", "Read strategy")}</button>
        <button className="il-workflow" aria-pressed={mode === "workflow"} onClick={() => setMode("workflow")}><Icon name="branch" />{t("跨系统任务", "Workflows")}</button>
        <button className="il-regression" aria-pressed={mode === "regression"} onClick={() => setMode("regression")}><Icon name="compare" />{t("事故复测", "Regression")}</button>
        <button aria-pressed={mode === "trial"} onClick={() => setMode("trial")}><Icon name="agent" />{t("模型复查", "Model review")}</button>
      </div>
      <p>{mode === "workflow" ? t("沿任务依赖查清各系统的写入结果，找出第一处需要补证的步骤。全程只读。","Check effects across systems and find the first missing evidence. Read only.")
        : mode === "regression" ? t("保留原案，自动生成对照。两个版本只看到自己查过的证据。","Keep the incident and generate controls. Each version sees only the evidence it requests.")
        : mode === "trial" ? t("同一笔变更交给 DeepSeek 复查两次。只有一组收到初审给出的核查方向。这里回放已保存的选择，不调用模型或写入业务系统。",
        "DeepSeek reviewed each change twice. Only one run received a hint from the initial check. Replay saved choices with no new calls or business writes.")
        : mode === "order" ? t("配置保存超时，先查哪份证据？每案最多查三次。合成案例只作离线对照，模型记录仅回放，不写入业务系统。",
        "Which evidence should you read first after a save timeout? Up to three reads per case. Synthetic cases and recorded model runs only. No live calls or writes.")
        : mode === "native" ? t("用原始 JSON 核对一次操作，或带上旧复核单重新验证。只选脱敏文件，核对时仅发往本机服务。",
        "Verify one operation from its original JSON files or reopen a saved review. Use sanitized files only. Checks send data to the local service.")
        : mode === "changes" ? t("导入 Agent 的写入目标与证据，分别核实原提交和当前字段。仅在本机复核，不会写入业务系统。",
        "Check the original commit and the current values separately using supplied evidence. Local review only, no business writes.")
        : t("比较两种策略在写入超时后的查询和提议，检查独立核验拦下了什么。22 个内置案例只读，历史模型仅回放。",
          "Compare reads and proposals after a timeout. Inspect what verification stopped. The 22 cases are read-only. Model traces are replays.")}</p>
    </header>
    <div className="il-tools" hidden={mode !== "compare"}><BusinessProbe />
      <details className="il-guide">
        <summary><Icon name="agent" />{t("接入自己的 Agent","Connect your own Agent")}</summary>
        <h3>{t("批量运行 22 案","Run all 22 cases")}</h3>
        <pre>python -B -m demo.inquiry_exchange --start --out .local/round-0</pre>
        <p>{t("每轮只给外部程序 prompts.json 和数据包指纹。将示例程序单独放入接收目录，把 PACKET_SHA256 换成终端输出的 packet_sha256。",
          "Share only prompts.json and its digest each round. Put the standalone client in a separate directory and replace PACKET_SHA256 with packet_sha256.")}</p>
        <pre>python -B inquiry_agent.py --batch prompts.json PACKET_SHA256 replies.json</pre>
        <p>{t("保管 private.json 和指纹，按操作手册交回 replies.json。每轮使用新目录，收齐后导入 lab.json。",
          "Keep private.json and its digest private. Return replies.json using the instructions. Use fresh folders for each round, then import lab.json.")}</p>
        <code>community/openjiuwen/examples/inquiry_agent.py</code> · <code>docs/project/AGENT_LAB.md</code>
        <h3>{t("只运行第 12 案","Run case 12 only")}</h3>
        <pre>python -B -m demo.compare_inquiries turn --trial 12 --out .local/turn-0</pre>
        <p>{t("只交出 prompt.json 和它的指纹。每步答一个动作，最后导入 route.json。单案操作见",
          "Share only prompt.json and its digest. Return one action per step, then import route.json. See")} <code>docs/project/INQUIRY_PRACTICE.md</code></p>
      </details>
    </div>
    <fieldset hidden={mode !== "compare"} disabled={waiting} aria-busy={waiting}>
      <div className="il-actions">{select(t("基线 A","Baseline A"), left, setLeft)}
        {select(t("候选 B","Candidate B"), right, setRight)}
        <button className="il-go" onClick={() => run(JSON.stringify({left, right}))}><Icon name="play" />{t("对照 22 案","Run 22 cases")}</button>
        <button onClick={() => file.current?.click()}><Icon name="file" />{t("导入并复核","Import & verify")}</button>
        <input ref={file} type="file" hidden accept=".json" onChange={e => {
          const f = e.currentTarget.files?.[0]; e.currentTarget.value = ""; if (f) void run(f);
        }} />
      </div>
      {waiting && <p role="status">{t("正在本机逐案核对…","Checking each case locally…")}</p>}
      {error && <div role="alert">{error === "route" ? t("无法配对。请选择同一案例的新 route.json。","Pairing failed. Select route.json for the same case.")
        : error === "file" ? t("复核未通过。请使用原始 route.json 或本工作台导出的 JSON，请求上限 256 KiB。","Check failed. Use the original route.json or lab export. Request limit 256 KiB.")
        : t("未连上本机评测服务。请在项目根目录运行以下命令，打开终端显示的地址。","Local service unavailable. Run these commands from the project root and open the printed URL.")}
        {error === "server" && <pre>npm run build -- --outDir .local/inquiry-lab/dist{"\n"}python -B -m demo.inquiry_lab serve</pre>}
        {report && t("下方仍为上次成功结果。","Showing the previous successful result.")}</div>}
      {report && <Comparison key={revision} lab={report} zh={zh} rerun={run} />}
    </fieldset>
    <div hidden={mode !== "changes"}><ChangeReview zh={zh} onReplay={replay} /></div>
    <div hidden={mode !== "native"}><NativeReview zh={zh} onReplay={replay} /></div>
    <div hidden={mode !== "order"}><EvidenceOrder active={mode === "order"} zh={zh} /></div>
    <div hidden={mode !== "workflow"}><WorkflowDesk zh={zh} onReplay={replay} /></div>
    <div hidden={mode !== "regression"}><IncidentDesk key={incident?.revision} zh={zh} source={incident?.source}
      onChanges={() => setMode("changes")} /></div>
    <div hidden={mode !== "trial"}><FeedbackTrial active={mode === "trial"} zh={zh} onReplay={replay} /></div>
  </div>;
}
