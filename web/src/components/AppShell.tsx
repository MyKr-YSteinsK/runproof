import { type ReactNode, useEffect, useRef, useState } from "react";
import { DATA_SOURCE_MODE, isReviewPackage } from "../app/dataSource";
import { followEvidenceLink } from "../app/navigation";
import { useI18n } from "../i18n";
import { Appearance, Icon, Wordmark, type IconName } from "./RunProofIcon";
import { LocaleSwitcher } from "./LocaleSwitcher";

export interface AppShellProps {
  children: ReactNode;
  version?: string;
  surfaceName?: string;
  crossDomain?: boolean;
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
  lab?: boolean | "inquiry";
  providerScope?: boolean;
  recorded?: boolean | "workbench" | "series";
}

export const AppShell = ({ children, version, surfaceName, crossDomain, detail = false, overview = false, agent = false, failure = false, regression = false, evaluation = false, comparison = false, statistical = false, release = false, execution = false, intelligence = false, lab = false, providerScope = false, recorded = false }: AppShellProps) => {
  const { t, locale } = useI18n();
  const offline = import.meta.env.VITE_RPF_RECORDED_DELIVERY === "1";
  const labLabel = locale === "zh-CN" ? "EffectWitness 工作台" : "EffectWitness Workbench";
  const zh = locale === "zh-CN";
  const localReview = recorded === "workbench" || recorded === "series";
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
  const inquiry = lab === "inquiry";
  const rawScope = inquiry ? "LOCAL · ISOLATED EVALUATION" : localReview ? "LOCAL · READ ONLY"
    : recorded ? "RECORDED · TRACKED SOURCES"
    : providerScope ? "LIVE PROVIDER · AUTHORIZATION REQUIRED" : "LOCAL SIMULATION GATEWAY";
  const dataSourceLabel = inquiry ? (zh ? "本机隔离评测" : rawScope)
    : localReview ? (zh ? "本机只读核对" : rawScope)
    : recorded ? (zh ? "已收录的原始材料" : rawScope)
    : providerScope ? (zh ? "模型请求需授权" : "Provider authorization required")
    : lab ? (zh ? "本机模拟网关" : rawScope)
      : DATA_SOURCE_MODE === "api" ? t("common.controlPlaneApi") : t("common.reviewedFixtureCorpus");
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
  const runs = !inEffectWitness && !overview && !agent && !failure && !regression && !evaluation && !comparison &&
    !statistical && !release && !execution && !intelligence;

  function entry(href: string, name: string, icon: IconName, active = false) {
    return <a href={href} aria-current={active ? "page" : undefined} className={active ? "active" : undefined}
      onClick={followEvidenceLink}><Icon name={icon} /><span>{name}</span></a>;
  }

  return (
    <div className="app-frame">
      <aside className="rail" aria-label={t("nav.primary")} onKeyDown={event => {
        if (showLinks && event.key === "Escape" && menu.current?.offsetWidth) {
          setShowLinks(false);
          menu.current.focus();
        }
      }}>
        <a className="brand" href="/overview" onClick={followEvidenceLink}><Wordmark /></a>
        <button type="button" className="review-menu" ref={menu} aria-controls="review-navigation"
          aria-expanded={showLinks} onClick={() => setShowLinks(value => !value)}>
          <Icon name={showLinks ? "close" : "menu"} />{zh ? "菜单" : "Menu"}
        </button>
        <nav id="review-navigation" className="primary-nav" aria-label={t("nav.primary")}>
          <div className="nav-group">
            <span className="nav-title">{zh ? "调查" : "Investigate"}</span>
            {entry("/effectwitness/workbench",labLabel,"tools",!!inEffectWitness && !crossDomain)}
            {!isReviewPackage() && entry("/effectwitness/cross-domain",zh ? "跨域真实 Lab" : "Cross-domain live Lab","branch",crossDomain)}
          </div>
          <div className="nav-group">
            <span className="nav-title">{zh ? "运行记录" : "Operations"}</span>
            {entry("/overview",t("nav.overview"),"overview",overview)}
            {!offline && <>
              {entry("/agents",t("nav.agents"),"agent",agent)}
              {entry("/runs",t("nav.runEvidence"),"list",runs)}
              {!isReviewPackage() && entry("/executions",t("nav.executions"),"play",execution)}
              {entry("/failures",t("nav.failureCases"),"issue",failure)}
              {entry("/failure-intelligence",t("nav.failureIntelligence"),"trace",intelligence)}
            </>}
          </div>
          {!offline && <div className="nav-group">
            <span className="nav-title">{zh ? "评估与决策" : "Evaluate"}</span>
            {entry("/regressions",t("nav.regressions"),"history",regression)}
            {entry("/evaluations",t("nav.evaluations"),"target",evaluation)}
            {entry("/statistical-evaluations",t("nav.statistical"),"stats",statistical)}
            {entry("/comparisons",t("nav.comparisons"),"compare",comparison && !statistical)}
            {entry("/release-decisions",t("nav.releaseDecisions"),"check",release)}
          </div>}
        </nav>
        <details className="rail-note">
          <summary>{t("nav.currentSurface")}</summary>
          <p>{inquiry ? (zh ? "只在本机隔离环境运行。配置调查使用临时数据库，外部记录只核对已提交动作。"
            : "Isolated local evaluation. Configuration probes use a temporary database. External records supply actions only.")
            : recorded ? recordedNote : providerScope ? (zh ? "本机网关。调用外部模型需授权，可能计费。"
            : "Local gateway. Calling a Provider requires authorization and may incur charges.") : lab ? (zh ? "独立本机 Gateway，仅允许虚构订单与配置变更。"
            : "Independent local Gateway for simulated orders and config changes only.") : t("nav.currentSurfaceNote")}</p>
          {zh && inEffectWitness && <div className="rail-scope" lang="en">
            {rawScope}{recorded && <div>NO PROVIDER · NO WRITE</div>}
          </div>}
          <span className="schema-chip">{localReview ? "LOCAL REVIEW" : recorded ? "RPF-47 · RECORDED"
            : lab ? version ?? "Lab v1 · Witness v2" : "v2 evidence · v1 evals · v1 gates"}</span>
        </details>
        <div className="rail-footer"><Icon name="check" />
          {recorded ? (zh ? "无模型调用 · 只读" : "NO PROVIDER · NO WRITE") : lab ? (zh ? "无生产环境权限" : "NO PRODUCTION ACCESS")
            : DATA_SOURCE_MODE === "api" ? t("common.canonicalReadModel") : t("common.fixtureMode")}
        </div>
      </aside>
      <main className="app-main">
        <header className="topbar">
          <div className="topbar-context">
            <span className="topbar-kicker">{localReview ? (zh ? "本机复核" : "Local review") :
              recorded ? (zh ? "历史复核" : "Recorded review") : lab ? (zh ? "本机实验" : "Local lab") : t("nav.top.controlPlane")}</span>
            <Icon name="next" /><strong>{surfaceName ?? topContext}</strong>
          </div>
          <div className="topbar-meta">
            <span className="live-indicator">{dataSourceLabel}</span>
            <Appearance />
            <LocaleSwitcher />
          </div>
        </header>
        <div className="page-content">{children}</div>
      </main>
    </div>
  );
};
