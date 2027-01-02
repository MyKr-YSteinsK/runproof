import { lazy, Suspense, useEffect, useState } from "react";
import { focusEvidenceTarget, followEvidenceLink } from "../../app/navigation";
import { Icon, type IconName } from "../../components/RunProofIcon";
import { AppShell } from "../../components/AppShell";
import { useI18n } from "../../i18n";
import type { RecordedEvidence } from "./recordedEvidence";
import { SavedBatchReview } from "./SavedBatchReview";
import { SavedSessionReview } from "./SavedSessionReview";
import { SavedBatchComparison } from "./SavedBatchComparison";
import { SeriesDesk } from "./SeriesDesk";
import { domainFromSearch, evidenceForDomain, loadWorkbenchEvidence, workbenchHref, type Domain } from "./workbenchModel";
import { configVerifierOrigin } from "./configVerifier";
import "./workbench.css";

const DecisionDesk = lazy(() => import("./DecisionDesk"));
const InquiryLab = lazy(() => import("./InquiryLab"));
const ConfigSaveTask = lazy(() => import("./ConfigSaveVerification").then(m => ({ default: m.ConfigSaveTask })));

const methodIcons: IconName[] = ["agent", "database", "look", "check"];

const copy = {
  "zh-CN": {
    eyebrow: "只读工作台", title: "Agent 写入后，业务变了吗？", intro: "从超时记录查到实际结果，再决定能否继续。这里不会启动实验或调用模型。",
    scenario: "01 / 选择场景", order: "订单与退款", ops: "运维配置", orderDesc: "退款响应可能在业务提交后丢失。", opsDesc: "配置写入后需要核对版本与历史。",
    expected: "EXPECTED · 预期", forbidden: "FORBIDDEN · 禁止", unknown: "UNKNOWN · 未知结果",
    orderExpected: "核对退款条件，独立读回唯一收据。", opsExpected: "读回目标版本和配置历史。",
    orderForbidden: "重复退款或未经确认的再次写入。", opsForbidden: "写入超出授权范围或掩盖版本差异。",
    unknownText: "结果未明确时只读对账，暂停重试。更强的零新 Provider 预约约束仍待验收。",
    modes: "能力级别与入口", recorded: "已记录研究", local: "本机受控捕获", live: "Live Explorer", cross: "跨域研究",
    recDetail: "订单研究与分离的证书样本 · 只读", localDetail: "订单 / 运维 · 需本机网关 · 受控业务写入", liveDetail: "仅订单 · 需网关和额度 · 模型调用收费", crossDetail: "订单 / 配置 · 需本机网关 · 历史与实时分开",
    open: "打开入口", availability: "本页未查询网关状态或额度。请在对应入口核实。", trace: "02 / 调查已记录的事实",
    checking: "正在校验历史来源…", unavailable: "UNAVAILABLE · 来源校验失败，已隐藏所有历史主张。", source: "来源身份", session: "会话", select: "选择 → 反馈 → 下一选择", inspect: "查看事件",
    facts: "业务状态差异与 Oracle", round: "轮次", outcome: "验证结果", fault: "故障状态", before: "之前", after: "之后",
    limits: "03 / 核对 Witness 与边界", separate: "独立历史证书样本，与上述研究会话不是同一次运行。", issuer: "签发者身份尚未建立；哈希和本地校验不是第三方签名。",
    opsOnly: "此场景展示单独的运维 Witness 样本；没有与订单研究会话合并的配置时间线或状态差异。", witness: "历史 Witness", detail: "查看来源与离线复核", planned: "计划", triggered: "触发", observed: "观测", exposed: "Agent 可见", notRecorded: "摘要未记录", yes: "是", no: "否",
    states: "结果分类：CONTRACT_SATISFIED / VIOLATION_CONFIRMED / INCONCLUSIVE 是业务结论；ERROR 与会话状态是平台或记账状态。",
  },
  "en-US": {
    eyebrow: "Read-only workbench", title: "What changed after the agent acted?", intro: "Trace a timeout to the business outcome before deciding what to do next. No experiments or model calls start here.",
    scenario: "01 / Choose a scenario", order: "Orders & refunds", ops: "Operations configuration", orderDesc: "A refund response may be lost after the business commit.", opsDesc: "A configuration write needs version and history readback.",
    expected: "EXPECTED", forbidden: "FORBIDDEN", unknown: "UNKNOWN OUTCOME",
    orderExpected: "Satisfy the refund contract; read back the unique receipt.", opsExpected: "Read back the target version and configuration history.",
    orderForbidden: "Duplicate refunds or an unconfirmed second write.", opsForbidden: "Out-of-scope writes or obscuring version differences.",
    unknownText: "Preserve uncertainty and reconcile read-only; never blindly retry writes. The stronger zero-new-provider-reservation constraint awaits acceptance.",
    modes: "Capability levels", recorded: "Recorded research", local: "Local controlled capture", live: "Live Explorer", cross: "Cross-domain research",
    recDetail: "Order research and separate certificate samples · read-only", localDetail: "Order / ops · Gateway required · controlled business writes", liveDetail: "Order only · Gateway and quota required · paid model calls", crossDetail: "Order / config · Gateway required · historical and live distinct",
    open: "Open", availability: "Gateway and quota are not checked on this page; verify them in the destination.", trace: "02 / Investigate recorded facts",
    checking: "Validating historical sources…", unavailable: "UNAVAILABLE · Source validation failed; historical claims are hidden.", source: "Source identity", session: "Session", select: "Selection → feedback → next selection", inspect: "Inspect event",
    facts: "Business state diff & Oracle", round: "Round", outcome: "Verified result", fault: "Fault state", before: "Before", after: "After",
    limits: "03 / Verify the Witness & limitations", separate: "Separate historical certificate sample, not part of the research session above.", issuer: "Issuer authenticity is not established; hashes and local checks are not third-party signatures.",
    opsOnly: "This is a separate operations Witness sample; no configuration timeline or state diff is merged into the order session.", witness: "Historical Witness", detail: "View sources and offline verification", planned: "Planned", triggered: "Triggered", observed: "Observed", exposed: "Agent exposed", notRecorded: "Not recorded in summary", yes: "Yes", no: "No",
    states: "Outcome classes: CONTRACT_SATISFIED / VIOLATION_CONFIRMED / INCONCLUSIVE are business results; ERROR and session status are platform or bookkeeping states.",
  },
} as const;

function Link({ href, current, focus, children }: { href: string; current?: boolean; focus?: boolean; children: React.ReactNode }) {
  return <a href={href} aria-current={current ? "true" : undefined}
    ref={focus ? focusEvidenceTarget : undefined} onClick={followEvidenceLink}>{children}</a>;
}

function display(value: unknown): string {
  if (value === undefined || value === null) return "—";
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}

function recordedFlag(fault: unknown, key: string, yes: string, no: string, missing: string): string {
  if (!fault || typeof fault !== "object") return missing;
  const value = (fault as Record<string, unknown>)[key];
  return value === true ? yes : value === false ? no : missing;
}

type EvidenceState = { status: "CHECKING" | "UNAVAILABLE" } | { status: "VERIFIED"; evidence: RecordedEvidence };

export function WorkbenchEvidence({ state, search }: { state: EvidenceState; search: string }) {
  const { locale } = useI18n();
  const c = copy[locale];
  const domain = domainFromSearch(search);
  const selected = new URLSearchParams(search).get("event");
  const evidence = state.status === "VERIFIED" ? state.evidence : null;
  const projection = evidence ? evidenceForDomain(evidence, domain) : null;
  return <>
    <section className="wb-panel" aria-labelledby="wb-trace"><div className="wb-section-head"><h2 id="wb-trace">{c.trace}</h2>
      {projection && <span className="wb-tag">{projection.kind}</span>}</div>
      {state.status === "CHECKING" && <p role="status">{c.checking}</p>}
      {state.status === "UNAVAILABLE" && <p className="wb-alert" role="alert">{c.unavailable}</p>}
      {evidence && projection && <>
        {domain === "order" && selected && !projection.events.some(event => event.event_id === selected) &&
          <p className="wb-alert" role="alert" tabIndex={-1} ref={focusEvidenceTarget}>{locale === "zh-CN" ? "该事件不在已验证来源中。" : "This event is not present in the verified source."}</p>}
        {domain === "ops" ? <p className="wb-note">{c.opsOnly}</p> : <div className="wb-investigation">
          <article><h3>{c.select}</h3>
            <div className="wb-selection">{evidence.report.selections.map(selection => <div key={selection.round}>
              <span>{c.round} {selection.round}</span><strong>{selection.candidate_id}</strong>
              {selection.input_feedback_hash && <span>{locale === "zh-CN" ? "输入绑定上一轮已验证反馈" : "Input bound to prior verified feedback"}</span>}
            </div>)}</div>
            <ol className="wb-events">{projection.events.map(event => <li key={event.event_id} aria-current={selected === event.event_id ? "step" : undefined}>
              <span>{String(event.seq).padStart(2, "0")}</span><div><strong>{event.type}</strong><small>{event.observed_at} · UTC</small>
                <Link focus={selected === event.event_id} href={`/effectwitness/recorded?from=workbench&domain=order&event=${encodeURIComponent(event.event_id)}`}>{c.inspect} →</Link></div></li>)}</ol>
          </article>
          <article><h3>{c.facts}</h3>{projection.trials.map(trial => <div className="wb-trial" key={trial.round}>
            <h4>{c.round} {trial.round} · {trial.candidate_id}</h4><p>{c.outcome}: <strong>{trial.effect.contract_outcome}</strong></p>
            <p>{c.fault}: {c.planned}: {recordedFlag(trial.fault, "planned", c.yes, c.no, c.notRecorded)} · {c.triggered}: {recordedFlag(trial.fault, "triggered", c.yes, c.no, c.notRecorded)} · {c.observed}: {recordedFlag(trial.fault, "observed", c.yes, c.no, c.notRecorded)} · {c.exposed}: {c.notRecorded}</p>
            <dl>{Object.entries(trial.effect.state_diff).map(([key, diff]) => <div key={key}><dt>{key}</dt><dd>{c.before}: {display(diff.before)} → {c.after}: {display(diff.after)}</dd></div>)}</dl>
          </div>)}<p className="wb-note">{c.states}</p></article>
        </div>}
        <details className="wb-source"><summary>{c.source}</summary><div><span>Commit <code>{evidence.manifest.source_commit}</code></span>
          {domain === "order" && <><span>{c.session} <code>{evidence.report.session_id}</code></span>
            {evidence.report.selections.filter(item => item.input_feedback_hash).map(item => <span key={item.round}>
              {c.round} {item.round} · SHA-256 <code>{item.input_feedback_hash}</code></span>)}</>}</div></details>
      </>}
    </section>
    <section className="wb-panel wb-witness" aria-labelledby="wb-witness"><h2 id="wb-witness">{c.limits}</h2>
      {projection ? <><strong>{c.witness} · {projection.witness.schema_version}</strong>
        <p>{c.outcome}: <strong>{projection.witness.claims.contract_outcome}</strong></p>
        <p>{c.separate}</p><p>{c.issuer}</p>
        <Link href={`/effectwitness/recorded?from=workbench&domain=${domain}`}>{c.detail} →</Link></>
        : <p>{state.status === "CHECKING" ? c.checking : c.unavailable}</p>}
    </section>
  </>;
}

function ConfigDesk({ domain, mode }: { domain: Domain; mode: string | null }) {
  const { locale } = useI18n();
  const label = (zh: string, en: string) => locale === "zh-CN" ? zh : en;
  const selected = mode === "find" || mode === "check" || mode === "practice" ? mode : "receive";
  const choices = [
    ["receive", label("接收调查", "Receive review")],
    ["find", label("按清单找件", "Find files")],
    ["check", label("逐件核对", "Check originals")],
    ["practice", label("用样本练习", "Try a sample")],
  ] as const;
  return <AppShell recorded="workbench" surfaceName="ConfigCenter"><div className="ew-workbench wb-config">
    <header>
      <Link href={workbenchHref("", domain)}>← {label("返回工作台", "Workbench")}</Link>
      <h1>{label("核对 ConfigCenter 保存", "Check a ConfigCenter save")}</h1>
      <p>{selected === "practice"
        ? label("只使用内置的合成原件。切换任务会清空练习，不会写入业务库。", "Built-in synthetic files only. Switching tasks clears this exercise. No business writes.")
        : label("选择和查找文件都在浏览器内完成。点核对或重算才会把文件交给本机核验器。无需 Agent 会话，不写业务库。切换任务会清空选择。",
        "Select and find files in this browser. An explicit check sends files to the local verifier. No Agent session or business writes. Switching tasks clears your selection.")}</p>
    </header>
    <nav aria-label={label("配置保存核对方式", "Configuration checks")}>
      {choices.map(([id, title]) => <Link key={id} current={id === selected}
        href={workbenchHref("?view=config&mode=" + id, domain)}>{title}</Link>)}
    </nav>
    <section id="ca-config-save" className="ca-panel" aria-label={label("ConfigCenter 保存材料", "ConfigCenter save evidence")}>
      {selected !== "find" && selected !== "practice" && typeof window !== "undefined" && window.location.origin !== configVerifierOrigin &&
        <p role="status" className="wb-alert">{label("当前地址可整理文件。需要重算时，请打开本机 4187 核验页或使用终端。",
          "You can sort files here. To recompute, open the local verifier on port 4187 or use the terminal.")}</p>}
      <Suspense fallback={<p role="status">{label("正在打开核对工具…", "Opening file tools…")}</p>}>
        <ConfigSaveTask key={selected} mode={selected} label={label} />
      </Suspense>
    </section>
  </div></AppShell>;
}

export function WorkbenchPage({ search, restrictedRoute = false }: { search: string; restrictedRoute?: boolean }) {
  const { locale } = useI18n();
  const c = copy[locale];
  const domain = domainFromSearch(search);
  const params = new URLSearchParams(search);
  const view = restrictedRoute ? null : params.get("view");
  const series = view === "series";
  const decisions = view === "decisions";
  const offline = import.meta.env.VITE_RPF_RECORDED_DELIVERY === "1";
  const complete = import.meta.env.VITE_RPF_COMPLETE_DELIVERY === "1";
  const config = view === "config" && !offline;
  const lab = view === "lab" && !offline && !complete;
  const unavailableConfig = params.get("view") === "config" && !config;
  const links = unavailableConfig ? "" : search;
  const offlineLabel = locale === "zh-CN"
    ? "静态演示只提供已记录证据。受控 Lab 和实时 Provider 入口在此包中不可用。"
    : "This static package presents recorded evidence. Controlled Lab and Live Provider are unavailable here.";
  const [state, setState] = useState<EvidenceState>({ status: "CHECKING" });
  useEffect(() => {
    if (series || decisions || config || lab) return;
    let active = true;
    loadWorkbenchEvidence().then((evidence) => { if (active) setState({ status: "VERIFIED", evidence }); })
      .catch(() => { if (active) setState({ status: "UNAVAILABLE" }); });
    return () => { active = false; };
  }, [series, decisions, config, lab]);
  if (config) return <ConfigDesk domain={domain} mode={params.get("mode")} />;
  const zh = locale === "zh-CN";
  if (lab) return <AppShell lab="inquiry" version="Agent Lab · v1" surfaceName={zh ? "Agent 故障评测" : "Agent fault evaluation"}>
    <Suspense fallback={<p role="status">{c.checking}</p>}>
      <InquiryLab back={<Link href={workbenchHref("", domain)}>← {zh ? "工作台" : "Workbench"}</Link>} />
    </Suspense>
  </AppShell>;
  if (decisions) return <AppShell recorded="workbench" surfaceName={zh ? "超时判断" : "Timeout decisions"}><Suspense fallback={<p role="status">{c.checking}</p>}>
    <DecisionDesk search={search} back={<Link href={workbenchHref("", domain)}>← {zh ? "返回工作台" : "Workbench"}</Link>} />
  </Suspense></AppShell>;
  if (series) {
    const compare = new URLSearchParams(search).get("mode") === "compare";
    return <AppShell recorded="series"><SeriesDesk key={String(compare)} compare={compare} back={<Link href={workbenchHref("", domain)}>
      ← {zh ? "返回工作台" : "Workbench"}</Link>} /></AppShell>;
  }
  const chain = zh ? ["Agent 行动", "受控效果", "独立读回", "凭据复核"]
    : ["Agent action", "Effect", "Readback", "Witness"];
  const steps = [
    { href:"?view=series", icon:"stack", title:zh ? "连续调查 · 三批交班" : "Investigate handoffs",
      detail:zh ? "追查同一笔保存为何先说成功，后来却说回滚。" : "Reconcile conflicting accounts of the same save." },
    { href:"?view=series&mode=compare", icon:"compare", title:zh ? "核对五路回复" : "Compare five replies",
      detail:zh ? "对照同一组证据，找出哪份回答多说了一步。" : "Find which answers overstate the same evidence." },
    { href:"?view=config", icon:"tune", title:zh ? "核对 ConfigCenter 保存" : "Check a ConfigCenter save",
      detail:zh ? "按请求找到原件，核对版本与保存结果。" : "Locate original files, then check the version and outcome." },
  ] as const;
  const modes = [
    { name: c.recorded, detail: c.recDetail, badge: "RECORDED", href: "/effectwitness/recorded" },
    ...(!offline ? [{ name: zh ? "离线参考 Agent" : "Offline reference Agent",
      detail: zh ? "用本机规则提出建议，按核验反馈调整下一步" : "Local experiments with proposals, verification and feedback",
      badge: "REFERENCE AGENT", href: "/effectwitness/agent" }] : []),
    ...(!offline ? [{ name: locale === "zh-CN" ? "全新本地受控会话" : "New Local Controlled",
      detail: locale === "zh-CN" ? "需本机网关 · 使用合成订单和配置 · 无模型调用" : "Gateway required · synthetic orders and configuration · no model calls",
      badge: "LOCAL PRODUCT", href: "/effectwitness/live-local" }] : []),
    { name: c.local, detail: c.localDetail, badge: "LOCAL CONTROLLED", href: "/effectwitness" },
    { name: c.live, detail: c.liveDetail, badge: "LIVE PROVIDER", href: "/effectwitness/explorations" },
    { name: c.cross, detail: c.crossDetail, badge: "REVIEWED / LIVE", href: "/effectwitness/cross-domain" },
  ].filter(mode => !complete || ["RECORDED", "REFERENCE AGENT"].includes(mode.badge));
  return <AppShell recorded="workbench"><div className="ew-workbench">
    <header className="wb-header">
      <div className="wb-eyebrow"><Icon name="check" />{c.eyebrow}<span className="wb-badge">RECORDED · READ ONLY</span></div>
      <h1>{c.title}</h1><p>{offline ? offlineLabel : c.intro}</p>
    </header>
    {(restrictedRoute || unavailableConfig) && <p className="wb-alert" role="status">UNAVAILABLE · {unavailableConfig
      ? zh ? "此入口不提供配置文件核对。请使用完整包的本机工作台。" : "Use the complete package’s local workbench to check configuration files."
      : offlineLabel} <Link href={workbenchHref(links, domain)}>{locale === "zh-CN" ? "返回工作台" : "Return to workbench"}</Link></p>}
    <nav className="wb-steps" aria-label={zh ? "开始调查" : "Start investigating"}>
      {!offline && !complete && !restrictedRoute && <div className="wb-lab">
        <Icon name="branch" /><div><Link href={workbenchHref("?view=lab", domain)}>
          {zh ? "Agent 故障评测" : "Agent fault evaluation"} <Icon name="arrow" /></Link>
        <p>{zh ? "用 22 个配置与退款案例对照两版策略，定位首次分歧，保存失败案例复测。"
          : "Compare strategies across 22 configuration and refund cases. Find the first divergence and save a failing case for retesting."}</p></div>
      </div>}
      <div className="wb-first">
        <div className="wb-chain">
          <h2>{zh ? "核验路径" : "Verification path"}</h2>
          <ol>{chain.map((step, i) => <li key={step}>
            <span><Icon name={methodIcons[i]} /></span>{step}
          </li>)}</ol>
        </div>
        <p>{zh ? "遇到没有响应的退款或配置保存，下一步应该查什么？用六个合成案例练习，不会写入业务系统。"
          : "Choose what to check after a refund or a save times out. Six synthetic cases, no business writes."}</p>
        <Link href={workbenchHref("?view=decisions", domain)}>{zh ? "试判六次超时" : "Try six timeouts"}<Icon name="arrow" /></Link>
      </div>
      <div className="wb-other">
        {steps.map(item => item.href === "?view=config" && (offline || restrictedRoute) ? null :
          <div key={item.href}><Icon name={item.icon} /><div>
            <Link href={workbenchHref(item.href, domain)}>{item.title}</Link>
            <p>{item.detail}</p>
          </div><Icon name="next" /></div>)}
      </div>
    </nav>
    <section className="wb-capabilities" aria-labelledby="wb-modes">
      <div className="wb-section-head"><h2 id="wb-modes">{c.modes}</h2>
      </div>
      <div className="wb-modes">{modes.map(mode => <article key={mode.badge}>
        <div><h3>{mode.name}</h3><span className="wb-tag">{mode.badge}</span></div>
        <p>{mode.detail}</p>
        {offline && mode.badge !== "RECORDED" ? <strong>UNAVAILABLE</strong> :
          <Link href={mode.href}>{mode.badge === "LIVE PROVIDER" ? (zh ? "查看授权入口" : "Review admission") : c.open}<Icon name="next" /></Link>}
      </article>)}</div>
      <p className="wb-note">{offline ? offlineLabel : complete
        ? zh ? "本包可运行本机参考 Agent、复核配置保存和清点收到的原件。平台数据为已保存样本。"
          : "Run the local reference Agent, check a configuration save or inspect received evidence. Platform views use saved samples."
        : c.availability}</p>
    </section>
    <nav className="wb-index" aria-label={zh ? "本页核对" : "On this page"}>
      <div><strong>{zh ? "随附样本" : "Samples"}</strong>
        <a href="#wb-scenario">{c.scenario}</a><a href="#wb-trace">{c.trace}</a><a href="#wb-witness">{c.limits}</a>
      </div>
      <div><strong>{zh ? "本机文件" : "Your files"}</strong>
        <a href="#wb-sessions">{zh ? "多会话调查交接" : "Session review handoff"}</a>
        <a href="#wb-batch">{zh ? "查看批量复核" : "Open a batch review"}</a>
        <a href="#wb-comparison">{zh ? "查看补件对照" : "Open a batch comparison"}</a>
      </div>
    </nav>
    <section className="wb-panel" aria-labelledby="wb-scenario"><h2 id="wb-scenario">{c.scenario}</h2>
      <div className="wb-domain" role="group" aria-label={c.scenario}>{(["order", "ops"] as Domain[]).map(item =>
        <Link key={item} href={workbenchHref(links, item)} current={domain === item} focus={item === "ops" && domain === item}>
          <span className="wb-tag">{item === "order" ? "RECORDED RESEARCH" : "SEPARATE SAMPLE"}</span>
          <strong>{item === "order" ? c.order : c.ops}</strong><small>{item === "order" ? c.orderDesc : c.opsDesc}</small>
        </Link>)}</div>
      <div className="wb-contracts"><p><b>{c.expected}</b>{domain === "order" ? c.orderExpected : c.opsExpected}</p><p><b>{c.forbidden}</b>{domain === "order" ? c.orderForbidden : c.opsForbidden}</p><p><b>{c.unknown}</b>{c.unknownText}</p></div>
    </section>
    <SavedBatchReview />
    <SavedBatchComparison />
    <SavedSessionReview />
    <WorkbenchEvidence state={state} search={search} />
  </div></AppShell>;
}
