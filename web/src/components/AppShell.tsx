import { type ReactNode, useEffect, useRef, useState } from "react";
import { DATA_SOURCE_MODE } from "../app/dataSource";
import { navigate } from "../app/navigation";
import { useI18n } from "../i18n";
import { LocaleSwitcher } from "./LocaleSwitcher";

export interface AppShellProps {
  children: ReactNode;
  version?: string;
  detail?: boolean;
  overview?: boolean;
  agent?: boolean;
  failure?: boolean;
  regression?: boolean;
  evaluation?: boolean;
  comparison?: boolean;
  statistical?: boolean;
  release?: boolean;
  execution?: boolean;
  intelligence?: boolean;
  lab?: boolean;
  compactMenu?: boolean;
  recorded?: boolean | "workbench" | "series";
}

export const AppShell = ({ children, version, detail = false, overview = false, agent = false, failure = false, regression = false, evaluation = false, comparison = false, statistical = false, release = false, execution = false, intelligence = false, lab = false, compactMenu = false, recorded = false }: AppShellProps) => {
  const { t, locale } = useI18n();
  const offline = import.meta.env.VITE_RPF_RECORDED_DELIVERY === "1";
  const labLabel = locale === "zh-CN" ? "EffectWitness 工作台" : "EffectWitness Workbench";
  const zh = locale === "zh-CN";
  const localReview = recorded === "workbench" || recorded === "series";
  const hasMenu = localReview || compactMenu;
  const [showLinks, setShowLinks] = useState(false);
  const menu = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!showLinks) return;
    const close = () => setShowLinks(false);
    window.addEventListener("popstate", close);
    return () => window.removeEventListener("popstate", close);
  }, [showLinks]);
  const recordedLabel = recorded === "series" ? (zh ? "连续调查" : "Handoff investigation")
    : recorded === "workbench" ? labLabel : zh ? "已记录证据" : "Recorded evidence";
  const recordedNote = localReview
    ? zh ? "内置样本和本机文件可分别查看。文件指纹不能证明签发者身份或当前业务状态。"
      : "Review examples and local files separately. File digests cannot establish the issuer or live business state."
    : zh ? "只读 Git 证据。不会连接 Gateway、发起模型请求或实验。"
      : "Read-only Git evidence. No Gateway, model request or experiment.";
  const inEffectWitness = lab || recorded;
  const dataSourceLabel = localReview ? (zh ? "本机只读核对" : "LOCAL · READ ONLY")
    : recorded ? "RECORDED · TRACKED SOURCES" : lab ? "LOCAL SIMULATION GATEWAY"
      : DATA_SOURCE_MODE === "api" ? t("common.controlPlaneApi") : t("common.reviewedFixtureCorpus");
  const comparisonHref = "/comparisons";
  const topContext = recorded ? recordedLabel : lab ? labLabel : overview ? t("nav.top.goldenDemo")
    : execution ? (detail ? t("nav.top.durableDetail") : t("nav.top.durableList"))
      : intelligence ? (detail ? t("nav.top.failureIntelligenceDetail") : t("nav.top.failureIntelligence"))
        : agent ? (detail ? t("nav.top.agentDetail") : t("nav.top.agentRegistry"))
          : release ? (detail ? t("nav.top.releaseDecisionDetail") : t("nav.top.releaseDecisions"))
            : statistical ? (detail ? t("nav.top.statisticalDetail") : t("nav.top.statistical"))
              : comparison ? t("nav.top.comparison")
                : evaluation ? (detail ? t("nav.top.evaluationDetail") : t("nav.top.evaluationSuite"))
                  : regression ? t("nav.top.regression")
                    : failure ? t("nav.top.failure")
                      : detail ? t("nav.top.runDetail") : t("nav.top.run");
  return (
    <div className="app-frame">
      <aside className="rail" aria-label={t("nav.primary")} onKeyDown={event => {
        if (showLinks && event.key === "Escape" && menu.current?.offsetWidth) {
          setShowLinks(false);
          menu.current.focus();
        }
      }}>
        <a className="brand" href="/overview" onClick={(event) => { event.preventDefault(); navigate("/overview"); }}>
          <span className="brand-mark">R</span>
          <span><strong>RunProof</strong><small>{t("nav.brandDescriptor")}</small></span>
        </a>
        <div className="workspace-switcher">
          <span className="section-label">{t("nav.workspace")}</span>
          <span className="workspace-name">{t("nav.workspaceName")}</span>
          <span className="workspace-status"><i aria-hidden="true" /> {dataSourceLabel}</span>
        </div>
        {hasMenu && <button type="button" className="review-menu" ref={menu} aria-controls="review-navigation"
          aria-expanded={showLinks} onClick={() => setShowLinks(value => !value)}>
          <span aria-hidden="true">{showLinks ? "−" : "☰"}</span>{zh ? "菜单" : "Menu"}
        </button>}
        <nav id={hasMenu ? "review-navigation" : undefined} className="primary-nav" aria-label={t("nav.primary")}>
          <a className={overview ? "active" : ""} href="/overview" onClick={(event) => { event.preventDefault(); navigate("/overview"); }}><span className="nav-glyph">⌂</span><span>{t("nav.overview")}</span><span className="nav-count">RPF-19</span></a>
          {!offline && <><a className={agent ? "active" : ""} href="/agents" onClick={(event) => { event.preventDefault(); navigate("/agents"); }}><span className="nav-glyph">◇</span><span>{t("nav.agents")}</span></a>
          <a className={!inEffectWitness && !overview && !detail && !agent && !failure && !regression && !evaluation && !comparison && !statistical && !release && !execution && !intelligence ? "active" : ""} href="/runs" onClick={(event) => { event.preventDefault(); navigate("/runs"); }}><span className="nav-glyph">▤</span><span>{t("nav.runEvidence")}</span></a>
          <a className={failure ? "active" : ""} href="/failures" onClick={(event) => { event.preventDefault(); navigate("/failures"); }}><span className="nav-glyph">!</span><span>{t("nav.failureCases")}</span></a>
          <a className={intelligence ? "active" : ""} href="/failure-intelligence" onClick={(event) => { event.preventDefault(); navigate("/failure-intelligence"); }}><span className="nav-glyph">⌁</span><span>{t("nav.failureIntelligence")}</span></a>
          <a className={regression ? "active" : ""} href="/regressions" onClick={(event) => { event.preventDefault(); navigate("/regressions"); }}><span className="nav-glyph">↗</span><span>{t("nav.regressions")}</span></a>
          <a className={evaluation ? "active" : ""} href="/evaluations" onClick={(event) => { event.preventDefault(); navigate("/evaluations"); }}><span className="nav-glyph">◎</span><span>{t("nav.evaluations")}</span></a>
          <a className={statistical ? "active" : ""} href="/statistical-evaluations" onClick={(event) => { event.preventDefault(); navigate("/statistical-evaluations"); }}><span className="nav-glyph">∿</span><span>{t("nav.statistical")}</span></a>
          <a className={comparison ? "active" : ""} href={comparisonHref} onClick={(event) => { event.preventDefault(); navigate(comparisonHref); }}><span className="nav-glyph">⇄</span><span>{t("nav.comparisons")}</span></a>
          <a className={release ? "active" : ""} href="/release-decisions" onClick={(event) => { event.preventDefault(); navigate("/release-decisions"); }}><span className="nav-glyph">✓</span><span>{t("nav.releaseDecisions")}</span></a>
          <a className={execution ? "active" : ""} href="/executions" onClick={(event) => { event.preventDefault(); navigate("/executions"); }}><span className="nav-glyph">◇</span><span>{t("nav.executions")}</span><span className="nav-count">API</span></a></>}
          <a className={inEffectWitness ? "active" : ""} href="/effectwitness/workbench" onClick={(event) => { event.preventDefault(); navigate("/effectwitness/workbench"); }}><span className="nav-glyph">↗</span><span>{labLabel}</span><span className="nav-count">{recorded ? "READ ONLY" : "LOCAL"}</span></a>
          {!offline && <a href="/effectwitness/cross-domain" onClick={e=>{e.preventDefault();navigate("/effectwitness/cross-domain");}}><span className="nav-glyph">↗</span><span>{locale === "zh-CN" ? "跨域真实 Lab" : "Cross-domain live Lab"}</span><span className="nav-count">LOCAL</span></a>}
        </nav>
        <div className="rail-note"><span className="section-label">{t("nav.currentSurface")}</span>
          <p>{recorded ? recordedNote : lab ? (zh ? "独立本机 Gateway，仅允许虚构订单与配置变更。"
            : "Independent local Gateway for simulated orders and config changes only.") : t("nav.currentSurfaceNote")}</p>
          <span className="schema-chip">{localReview ? "LOCAL REVIEW" : recorded ? "RPF-47 · RECORDED"
            : lab ? version ?? "Lab v1 · Witness v2" : "v2 evidence · v1 evals · v1 gates"}</span>
        </div>
        <div className="rail-footer"><span>{localReview ? "OFFLINE CHECK" : recorded ? "RECORDED EVIDENCE" : lab ? "CONTROLLED SIMULATION" : t("nav.stabilization")}</span><span className="footer-dot" aria-hidden="true" /><span>{recorded ? "NO PROVIDER · NO WRITE" : lab ? "NO PRODUCTION ACCESS" : DATA_SOURCE_MODE === "api" ? t("common.canonicalReadModel") : t("common.fixtureMode")}</span></div>
      </aside>
      <main className="app-main">
        <header className="topbar">
          <div className="topbar-context"><span className="topbar-kicker">{localReview ? "LOCAL REVIEW" : recorded ? "RECORDED REVIEW" : lab ? "LOCAL LAB" : t("nav.top.controlPlane")}</span><span className="topbar-divider" aria-hidden="true">/</span><span>{topContext}</span></div>
          <div className="topbar-meta"><span className="live-indicator"><i aria-hidden="true" /> {dataSourceLabel}</span><span className="topbar-revision">{localReview ? "READ ONLY" : recorded ? "RPF-47" : lab ? version ?? "RPF-45 / RPF-46" : "RPF-19"}</span><LocaleSwitcher /></div>
        </header>
        <div className="page-content">{children}</div>
      </main>
    </div>
  );
};
