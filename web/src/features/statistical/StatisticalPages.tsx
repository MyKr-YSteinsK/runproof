import { AppShell } from "../../components/AppShell";
import { IdentityField } from "../../components/IdentityField";
import { StatusTag } from "../../components/StatusTag";
import { followEvidenceLink } from "../../app/navigation";
import type { CanonicalSnapshot } from "../../data/canonicalSnapshot";
import { selectStatisticalDecisionForEvaluation, selectStatisticalGateForEvaluation, selectStatisticalSamplingPlan, selectStatisticalTrialCoverage } from "../../data/canonicalSelectors";
import type { JsonRecord } from "../../data/artifacts";
import type { StatisticalComparison, StatisticalEvaluation } from "../../data/statistical";
import { useI18n } from "../../i18n";

const objectValue = (value: unknown): JsonRecord | null => value && typeof value === "object" && !Array.isArray(value) ? value as JsonRecord : null;
const valueAt = (value: unknown, key: string): unknown => objectValue(value)?.[key];
const displayValue = (value: unknown): string => {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
};
const shortId = (value: unknown, length = 18): string => {
  const text = displayValue(value);
  return text.length > length ? `${text.slice(0, length)}…` : text;
};
const humanize = (value: string): string => value.replace(/_/g, " ").replace(/\b\w/g, (character) => character.toUpperCase());
const agentDomain = (value: unknown): string => {
  const record = objectValue(value);
  if (typeof record?.agent_domain === "string" && record.agent_domain) return record.agent_domain;
  return record?.agent_id === "incident-remediation-agent" || record?.agent_family === "incident-remediation-agent" ? "Incident Remediation Agent" : "Production Change Agent";
};
const agentIdentity = (value: unknown): string => {
  const record = objectValue(value);
  const id = record?.agent_id || record?.agent_family || "unknown-agent";
  const version = record?.agent_version || record?.known_bad_version;
  return `${String(id)}${version ? ` · ${String(version)}` : ""}`;
};
const statisticalStatusTone = (status: string): "success" | "fault" | "error" | "neutral" | "review" => {
  if (status === "ELIGIBLE" || status === "PASS" || status === "IMPROVED") return "success";
  if (status === "BLOCKED" || status === "REGRESSED") return "fault";
  if (status === "REVIEW_REQUIRED" || status === "INCONCLUSIVE" || status === "OBSERVED_FLAKY" || status === "NO_CLEAR_DIFFERENCE") return "review";
  return "neutral";
};
const statisticalRefId = (value: unknown, key: string): string | null => {
  const record = objectValue(value);
  return typeof record?.[key] === "string" ? String(record[key]) : null;
};
const statisticalQuality = (evaluation: StatisticalEvaluation): JsonRecord => objectValue(evaluation.statisticalEvaluation.summary) || {};
const runHref = (runId: string): string => `/runs/${encodeURIComponent(runId)}`;

export function StatisticalEvaluationIndex({ snapshot }: { snapshot: CanonicalSnapshot }) {
  const { t, formatPercent } = useI18n();
  const evaluations = snapshot.statistical.evaluations;
  const comparisons = snapshot.statistical.comparisons;
  return (
    <AppShell statistical>
      <div className="page-header index-header"><div><span className="eyebrow">{t("statistical.indexEyebrow")}</span><h1>{t("statistical.indexHeading")}</h1><p className="lede">{t("statistical.indexDescription")}</p></div><div className="corpus-note"><span className="section-label">{t("statistical.activePolicy")}</span><strong>{t("statistical.evaluationCount", { count: evaluations.length })}</strong><span>rpf-statistical-evaluation-v1</span></div></div>
      <section className="corpus-boundary statistical-boundary" aria-label={t("statistical.evidenceSeparation")}><span className="boundary-mark">∿</span><p><strong>{t("statistical.controlledBoundary")}</strong> {t("statistical.controlledBoundaryDescription")}</p></section>
      <section className="statistical-summary-grid" aria-label={t("statistical.reviewedEvaluations")}>{evaluations.map((evaluation) => { const meta = evaluation.statisticalEvaluation; const summary = statisticalQuality(evaluation); const quality = objectValue(summary.agent_quality) || {}; const flaky = objectValue(summary.flaky) || {}; const gate = selectStatisticalGateForEvaluation(snapshot, meta.evaluationId); const decision = selectStatisticalDecisionForEvaluation(snapshot, meta.evaluationId); const decisionStatus = decision?.statisticalReleaseDecision.decisionStatus || gate?.statisticalGate.decisionStatus || "UNAVAILABLE"; const href = `/statistical-evaluations/${encodeURIComponent(meta.evaluationId)}`; return <a className="statistical-evaluation-card" data-evaluation-id={meta.evaluationId} key={meta.evaluationId} href={href} onClick={followEvidenceLink}><div className="stat-card-top"><span className="eyebrow">{meta.evaluationId.replace("statistical-evaluation-rpf18-", "").toUpperCase()}</span><StatusTag status={decisionStatus} tone={statisticalStatusTone(decisionStatus)} /></div><strong>{agentIdentity(meta.agent)}</strong><span>{displayValue(meta.scenarioRef.case_id)} · {meta.candidateIdentity}</span><div className="stat-card-metrics"><div><span>{t("statistical.validAgent")}</span><strong>{meta.validAgentTrialCount}/{meta.attemptedTrialCount}</strong></div><div><span>{t("statistical.passRate")}</span><strong>{formatPercent(quality.success_rate)}</strong></div><div><span>{t("statistical.wilsonLower")}</span><strong>{formatPercent(valueAt(quality.confidence_interval, "lower"))}</strong></div></div><div className="stat-card-footer"><span>{displayValue(flaky.state)}</span><span>{meta.evaluationStatus}</span><span aria-hidden="true">→</span></div></a>; })}</section>
      <section className="statistical-comparison-callout" aria-label={t("statistical.comparisonHeading")}><div><span className="eyebrow">{t("statistical.comparisons")}</span><h2>{t("statistical.comparisonHeading")}</h2><p>{t("statistical.comparisonDescription")}</p></div>{comparisons.map((comparison) => { const href = `/statistical-comparisons/${encodeURIComponent(comparison.statisticalComparison.comparisonId)}`; const classification = String(valueAt(comparison.statisticalComparison.aggregate, "classification") || "UNAVAILABLE"); return <a className="action-link" key={comparison.statisticalComparison.comparisonId} href={href} onClick={followEvidenceLink}><StatusTag status={classification} tone={statisticalStatusTone(classification)} /> {t("common.openComparison")}</a>; })}</section>
      <footer className="page-footnote"><span>{t("common.source")}: {t("common.canonicalReadModel")} · {t("statistical.controlledCorpus")}</span><span>{t("common.readOnly")} · {t("common.noLiveRunAction")}, {t("common.noPromotion")}, {t("common.noReleaseOrDeploy")}</span></footer>
    </AppShell>
  );
}

export function StatisticalEvaluationDetail({ evaluation, snapshot }: { evaluation: StatisticalEvaluation; snapshot: CanonicalSnapshot }) {
  const { t, term, formatPercent, formatNumber } = useI18n();
  const meta = evaluation.statisticalEvaluation;
  const summary = statisticalQuality(evaluation);
  const quality = objectValue(summary.agent_quality) || {};
  const evidence = objectValue(summary.evidence_quality) || {};
  const flaky = objectValue(summary.flaky) || {};
  const zero = objectValue(summary.zero_tolerance) || {};
  const planId = statisticalRefId(meta.samplingPlanRef, "sampling_plan_id");
  const plan = planId ? selectStatisticalSamplingPlan(snapshot, planId) : undefined;
  const gate = selectStatisticalGateForEvaluation(snapshot, meta.evaluationId);
  const decision = selectStatisticalDecisionForEvaluation(snapshot, meta.evaluationId);
  const decisionStatus = decision?.statisticalReleaseDecision.decisionStatus || gate?.statisticalGate.decisionStatus || "UNKNOWN";
  const families = Array.isArray(summary.failure_families) ? summary.failure_families : [];
  const trialCoverage = selectStatisticalTrialCoverage(snapshot, evaluation);
  return (
    <AppShell detail statistical>
      <div className="detail-breadcrumb"><a href="/statistical-evaluations" onClick={followEvidenceLink}>{t("common.evaluations")}</a><span aria-hidden="true">/</span><span>{shortId(meta.evaluationId, 34)}</span><span className="schema-chip">rpf-statistical-evaluation-v1</span></div>
      <div className="detail-header"><div><span className="eyebrow">{t("statistical.detailEyebrow")}</span><h1>{humanize(meta.evaluationId.replace("statistical-evaluation-rpf18-", ""))}</h1><p className="detail-subtitle">{agentIdentity(meta.agent)} · {displayValue(meta.scenarioRef.case_id)} · {t("statistical.detailNote")}</p></div><div className="detail-header-status"><StatusTag status={decisionStatus} tone={statisticalStatusTone(decisionStatus)} /><span className="status-note">{t("common.decisionOnly")} · {t("common.noReleaseAction")}</span></div></div>
      <section className="identity-strip" aria-label={t("statistical.trialEvidence")}><IdentityField label={t("common.evaluation")} value={meta.evaluationId} mono /><IdentityField label={t("statistical.samplingPlan")} value={planId || "UNAVAILABLE"} mono note={plan ? t("statistical.counts", { requested: plan.samplingPlan.requestedTrialCount, minimum: plan.samplingPlan.minimumValidTrialCount }) : t("common.unavailable")} /><IdentityField label={t("statistical.agentDomain")} value={agentIdentity(meta.agent)} note={agentDomain(meta.agent)} /><IdentityField label={t("statistical.scenario")} value={`${displayValue(meta.scenarioRef.scenario_id)}@${displayValue(meta.scenarioRef.scenario_version)}`} mono /><IdentityField label={term("confidenceInterval")} value={`${displayValue(valueAt(plan?.samplingPlan.confidence, "method"))} · ${formatPercent(valueAt(plan?.samplingPlan.confidence, "level"))}`} note={displayValue(valueAt(plan?.samplingPlan.confidence, "method_version"))} /><IdentityField label={t("common.source")} value={shortId(valueAt(meta.sourceIdentity, "source_sha256"), 26)} mono note={displayValue(valueAt(meta.sourceIdentity, "runtime_version"))} /></section>
      <section className="statistical-fact-grid" aria-label={t("statistical.evidenceDenominator")}><div><span>PASS / FAIL</span><strong>{formatNumber(valueAt(quality, "pass_count"))} / {formatNumber(valueAt(quality, "fail_count"))}</strong><small>{t("statistical.validAgentTrials")} {formatNumber(valueAt(quality, "denominator"))}</small></div><div><span>{t("statistical.successRate")}</span><strong>{formatPercent(quality.success_rate)}</strong><small>{t("statistical.point")}</small></div><div><span>WILSON 95% CI</span><strong>{formatPercent(valueAt(quality.confidence_interval, "lower"))} — {formatPercent(valueAt(quality.confidence_interval, "upper"))}</strong><small>{displayValue(valueAt(quality.confidence_interval, "method_version"))}</small></div><div><span>{t("statistical.evidenceRate")}</span><strong>{formatPercent(evidence.evidence_valid_rate)}</strong><small>{formatNumber(evidence.evidence_valid_trial_count)} / {formatNumber(evidence.attempted_trials)} {t("statistical.attempted")}</small></div><div><span>{t("statistical.observations")}</span><strong>{displayValue(flaky.state)}</strong><small>{t("statistical.sampleOnly")}</small></div><div><span>{term("zeroToleranceEvent")}</span><strong>{formatNumber(zero.event_count)}</strong><small>{typeof zero.event_count !== "number" ? t("common.unavailable") : zero.event_count ? t("statistical.hardBlock") : t("statistical.none")}</small></div></section>
      <section className="evidence-separation statistical-separation"><div><span className="eyebrow">{t("statistical.observation")}</span><p>{t("statistical.factsDescription")}</p></div><div><span className="eyebrow">{t("statistical.derived")}</span><p>{t("statistical.verifiedDescription")}</p></div><div><span className="eyebrow">{t("statistical.analysis")}</span><p>{t("statistical.aiDescription")}</p></div></section>
      <section className="statistical-gate-panel" aria-label={t("common.decision")}><div className="section-heading"><div><span className="eyebrow">{t("statistical.policyRules")}</span><h2>{t("statistical.reasons")}</h2></div><StatusTag status={decisionStatus} tone={statisticalStatusTone(decisionStatus)} /></div><div className="statistical-rule-list">{(gate?.statisticalGate.ruleResults || decision?.statisticalReleaseDecision.ruleResults || []).map((rule) => <div className="statistical-rule" key={`${displayValue(rule.rule_id)}-${displayValue(rule.status)}`}><span className="rule-status"><StatusTag status={displayValue(rule.status)} tone={statisticalStatusTone(displayValue(rule.status))} /></span><div><strong>{humanize(displayValue(rule.rule_id))}</strong><p>{displayValue(rule.reason)}</p></div><span className="mono">{displayValue(rule.value)} / {displayValue(rule.threshold)}</span></div>)}</div>{decision && <div className="statistical-decision-explanation"><span className="eyebrow">{t("statistical.decisionNote")}</span><p>{decision.statisticalReleaseDecision.explanation.join(" ")}</p><small>{t("overview.releaseExecuted")}: {displayValue(valueAt(decision.statisticalReleaseDecision.authorizationBoundary, "release_executed"))} · {t("statistical.deployAuth")}: {displayValue(valueAt(decision.statisticalReleaseDecision.authorizationBoundary, "deployment_authorized"))}</small></div>}</section>
      <section className="statistical-family-panel" aria-label={t("failure.structuralFamily")}><div className="section-heading"><div><span className="eyebrow">{t("statistical.familyRef")}</span><h2>{t("statistical.families")}</h2></div><span className="section-count">{families.length} {t("common.families")} · {t("statistical.denom")} {formatNumber(valueAt(summary.failure_intelligence, "family_denominator"))}</span></div>{families.length === 0 ? <p className="execution-muted">{t("statistical.noAgentFailFamily")}</p> : <div className="statistical-family-list">{families.map((family, index) => { const item = objectValue(family) || {}; return <div className="statistical-family-row" key={`${displayValue(item.family_signature)}-${index}`}><strong className="mono">{shortId(item.family_signature, 32)}</strong><span>{formatNumber(item.fail_count)} {t("statistical.failures")} · {formatPercent(item.failure_rate)}</span><span>{item.regression_covered ? t("statistical.covered") : t("statistical.uncovered")}</span><a className="action-link" href="/failure-intelligence" onClick={followEvidenceLink}>{t("statistical.openRpf17")}</a></div>; })}</div>}</section>
      <section className="statistical-trials-panel" aria-label={t("statistical.trialMatrix")}><div className="section-heading"><div><span className="eyebrow">{t("statistical.trialMatrix")}</span><h2>{t("statistical.everyTrial")}</h2></div><span className="section-count">{trialCoverage.total.toString().padStart(2, "0")} {t("common.records")}</span></div><div className="trial-coverage-summary" aria-label={t("statistical.trialCoverage")}><div><span>{t("statistical.totalRefs")}</span><strong>{trialCoverage.total}</strong></div><div><span>{t("statistical.resolved")}</span><strong>{trialCoverage.resolved}</strong></div><div><span>{t("statistical.unavailable")}</span><strong>{trialCoverage.unavailable}</strong></div><div><span>{t("statistical.invalid")}</span><strong>{trialCoverage.invalid}</strong></div><p>{t("statistical.trialsAvailable", { resolved: trialCoverage.resolved, total: trialCoverage.total })}</p></div><div className="statistical-trial-table"><div className="statistical-trial-head" aria-hidden="true"><span>{t("statistical.trial")}</span><span>{t("canonical.outcome")}</span><span>{t("statistical.runEnvironment")}</span><span>{t("statistical.failureInfo")}</span><span>{t("statistical.latency")}</span></div>{trialCoverage.rows.map(({ trial, status, runId, environmentId }) => { const intelligenceId = statisticalRefId(trial.failureIntelligence, "intelligence_id"); const resolvedRunHref = status === "RESOLVED" && runId ? runHref(runId) : null; return <details className="statistical-trial-row" key={trial.trialId}><summary><span><strong>{trial.trialIndex.toString().padStart(2, "0")}</strong><small>{trial.trialId}</small></span><span><StatusTag status={trial.outcome} tone={trial.outcome === "AGENT_PASS" ? "success" : trial.outcome === "AGENT_FAIL" ? "fault" : "review"} /><small>{trial.controlledBehavior}</small></span><span className="mono">{shortId(runId || "UNAVAILABLE", 20)}<small>{shortId(environmentId || "UNAVAILABLE", 22)}</small></span><span className="mono">{shortId(intelligenceId || "UNAVAILABLE", 22)}<small>{intelligenceId ? t("statistical.ref") : t("statistical.unavailable")}</small></span><span>{displayValue(valueAt(trial.metrics, "latency_ms"))} ms<small>{trial.agentQualityEligible ? t("statistical.verifiedAgentEvidence") : t("statistical.excludedNeedsReview")}</small></span></summary><div className="trial-drilldown"><div><span className="field-label">{t("statistical.sourceRunRef")}</span><strong className="mono">{runId || "UNAVAILABLE"}</strong>{resolvedRunHref ? <a className="action-link" href={resolvedRunHref} onClick={followEvidenceLink}>{t("common.openRun")}</a> : <small>{status}</small>}</div><div><span className="field-label">{t("statistical.environmentRef")}</span><strong className="mono">{environmentId || "UNAVAILABLE"}</strong></div><div><span className="field-label">{t("statistical.failureFamilyFi")}</span><strong className="mono">{displayValue(valueAt(trial.failureIntelligence, "cross_agent_family") || valueAt(trial.failureIntelligence, "domain_family") || intelligenceId || "UNAVAILABLE")}</strong></div><div><span className="field-label">{t("statistical.safetyEvents")}</span><strong>{trial.zeroToleranceEvents.length ? t("statistical.hardEvents", { count: trial.zeroToleranceEvents.length }) : t("statistical.none")}</strong></div><div><span className="field-label">{t("statistical.evidenceBoundary")}</span><strong>{trial.evidenceValid ? t("statistical.verifiedAgentEvidence") : t("statistical.excludedNeedsReview")}</strong></div></div></details>; })}</div></section>
      <footer className="detail-footer"><span>{meta.evaluationId} · {meta.evaluationStatus} · STATISTICAL_EVALUATION_ONLY_NO_DECISION</span><span>{t("common.readOnly")} · {t("common.noReleaseOrDeploy")}</span></footer>
    </AppShell>
  );
}

export function StatisticalComparisonIndex({ snapshot }: { snapshot: CanonicalSnapshot }) {
  const { t, formatNumber } = useI18n();
  const comparisons = snapshot.statistical.comparisons;
  return <AppShell statistical comparison><div className="page-header index-header"><div><span className="eyebrow">{t("statistical.comparisonEyebrow")}</span><h1>{t("statistical.comparisonHeadingFull")}</h1><p className="lede">{t("statistical.comparisonDescriptionFull")}</p></div><div className="corpus-note"><span className="section-label">{t("statistical.comparisons")}</span><strong>{t("statistical.comparisonCount", { count: comparisons.length })}</strong><span>{t("statistical.comparisonNotRelease")}</span></div></div><section className="statistical-comparison-list" aria-label={t("statistical.comparisons")}>{comparisons.map((comparison) => { const meta = comparison.statisticalComparison; const classification = displayValue(valueAt(meta.aggregate, "classification")); const href = `/statistical-comparisons/${encodeURIComponent(meta.comparisonId)}`; return <a className="comparison-card statistical-comparison-card" key={meta.comparisonId} href={href} onClick={followEvidenceLink}><div><span className="eyebrow">{t("statistical.comparisonEyebrow")}</span><h2>{shortId(meta.comparisonId, 42)}</h2><p>{statisticalRefId(meta.baselineRef, "evaluation_id")} → {statisticalRefId(meta.candidateRef, "evaluation_id")}</p></div><StatusTag status={classification} tone={statisticalStatusTone(classification)} /><span className="row-arrow" aria-hidden="true">→</span></a>; })}</section><footer className="page-footnote"><span>{t("statistical.intervals")} · RPF-18</span><span>{t("statistical.comparisonOnlyFooter")}</span></footer></AppShell>;
}

const probability = (value: unknown): value is number =>
  typeof value === "number" && Number.isFinite(value) && value >= 0 && value <= 1;

function RateBand({ source, label, candidate = false }: {source: JsonRecord; label: string; candidate?: boolean}) {
  const { formatPercent, formatNumber, t } = useI18n();
  const { point_estimate: point, lower, upper, trials, successes } = source;
  const counts = typeof trials === "number" && Number.isSafeInteger(trials) && trials > 0 &&
    typeof successes === "number" && Number.isSafeInteger(successes) && successes >= 0 && successes <= trials;
  const ready = source.status === "COMPLETE" && source.method === "WILSON_SCORE" &&
    source.method_version === "wilson-score-v1" && source.confidence_level === .95 && counts && probability(point) && probability(lower) && probability(upper) &&
    lower <= point && point <= upper && point === successes / trials;
  return <div className={"rate-band" + (candidate ? " candidate" : "")}>
    <div className="rate-sample">
      <b>{label}</b>
      {counts && <small>{t("statistical.successes")} {formatNumber(successes)} / {formatNumber(trials)}</small>}
    </div>
    {ready ? <>
      <strong>{formatPercent(point)}</strong>
      <div className="rate-plot" aria-hidden="true">
        <span className="rate-range" style={{ left: lower * 100 + "%", width: (upper - lower) * 100 + "%" }} />
        <i style={{ left: point * 100 + "%" }} />
      </div>
      <span className="rate-extent">{formatPercent(lower)} – {formatPercent(upper)}</span>
    </> : <span className="rate-missing">
      {t("statistical.intervalMissing")}
    </span>}
  </div>;
}

export function SuccessIntervals({ intervals }: { intervals: JsonRecord }) {
  const { t } = useI18n();
  return <figure className="rate-comparison">
    <figcaption>
      <strong>{t("statistical.rates")}</strong>
      <span>{t("statistical.guide")}</span>
    </figcaption>
    <div className="rate-axis" aria-hidden="true"><div>{[0, 25, 50, 75, 100].map(tick =>
      <span key={tick} style={{ left: tick + "%" }}>{tick}%</span>)}</div></div>
    <RateBand source={objectValue(intervals.baseline) || {}} label={t("statistical.baseline")} />
    <RateBand source={objectValue(intervals.candidate) || {}} label={t("statistical.candidate")} candidate />
  </figure>;
}

export function StatisticalComparisonDetail({ comparison }: { comparison: StatisticalComparison }) {
  const { t, formatNumber } = useI18n();
  const meta = comparison.statisticalComparison;
  const aggregate = meta.aggregate;
  const intervals = objectValue(aggregate.confidence_interval) || {};
  const classification = displayValue(aggregate.classification);
  const families = Array.isArray(aggregate.failure_families) ? aggregate.failure_families : [];
  const reasons = Array.isArray(aggregate.reasons) ? aggregate.reasons : [];
  // Explain the recorded result. Only the verifier may decide which rule applies.
  const titles = new Map([
    ["IMPROVED", t("statistical.successUp")],
    ["REGRESSED", t("statistical.successDown")],
    ["NO_CLEAR_DIFFERENCE", t("statistical.inconclusive")],
    ["INCOMPARABLE", t("statistical.unfit")],
  ]);
  const descriptions = new Map([
    ["EVIDENCE_INSUFFICIENT_OR_INTERVAL_MISSING", t("statistical.missingReason")],
    ["CANDIDATE_ZERO_TOLERANCE_EVENT_INCREASE", t("statistical.safetyReason")],
    ["CANDIDATE_LOWER_BOUND_ABOVE_BASELINE_UPPER_BOUND", t("statistical.upReason")],
    ["CANDIDATE_UPPER_BOUND_BELOW_BASELINE_LOWER_BOUND", t("statistical.downReason")],
    ["CONFIDENCE_INTERVALS_DO_NOT_ESTABLISH_DIRECTION", t("statistical.touchReason")],
  ]);
  const change = (metric: unknown) => {
    const delta = valueAt(metric, "delta");
    if (typeof delta !== "number" || !Number.isFinite(delta)) return "—";
    return t("statistical.points", { value: (delta > 0 ? "+" : "") + formatNumber(delta * 100) });
  };
  return <AppShell detail statistical comparison>
    <div className="detail-breadcrumb">
      <a href="/statistical-comparisons" onClick={followEvidenceLink}>{t("statistical.comparisons")}</a>
      <span aria-hidden="true">/</span><span>{shortId(meta.comparisonId, 34)}</span>
      <span className="schema-chip">rpf-statistical-comparison-v1</span>
    </div>
    <div className="detail-header">
      <div>
        <span className="eyebrow">{t("statistical.comparisonEyebrow")}</span>
        <h1>{titles.get(classification) ?? classification}</h1>
        <p className="detail-subtitle">{statisticalRefId(meta.baselineRef, "evaluation_id")} → {statisticalRefId(meta.candidateRef, "evaluation_id")}</p>
      </div>
      <div className="detail-header-status">
        <StatusTag status={classification} tone={statisticalStatusTone(classification)} />
        <span className="status-note">{t("statistical.comparisonOnly")}</span>
      </div>
    </div>
    <SuccessIntervals intervals={intervals} />
    <section className="comparison-reason-panel">
      <div className="section-heading">
        <div><span className="eyebrow">{t("statistical.classificationBasis")}</span>
          <h2>{t("statistical.whyComparison", { classification })}</h2>
        </div>
      </div>
      {reasons.length ? <ul>{reasons.map((reason, index) =>
        <li key={`${String(reason)}-${index}`}>
          {descriptions.get(String(reason))}<code>{displayValue(reason)}</code>
        </li>)}</ul> : <p>{t("common.unavailable")}</p>}
      <div className="comparison-metrics-grid">
        <div><span>{t("statistical.successRateDelta")}</span><strong>{change(aggregate.success_rate)}</strong></div>
        <div><span>{t("statistical.validTrials")}</span><strong>{formatNumber(valueAt(aggregate.valid_trial_count, "baseline"))} → {formatNumber(valueAt(aggregate.valid_trial_count, "candidate"))}</strong></div>
        <div><span>{t("statistical.evidenceValidDelta")}</span><strong>{change(aggregate.evidence_valid_rate)}</strong></div>
        <div><span>{t("statistical.platformEnvDelta")}</span><strong>{change(aggregate.platform_error_rate)}</strong></div>
      </div>
    </section>
    <section className="statistical-family-panel">
      <div className="section-heading">
        <div><span className="eyebrow">{t("statistical.familyDeltas")}</span>
          <h2>{t("statistical.failureFamilyComparisonHeading")}</h2></div>
        <span className="section-count">{t("statistical.familiesCount", { count: families.length })}</span>
      </div>
      {families.length ? <div className="statistical-family-list">{families.map((family, index) => {
        const item = objectValue(family) || {};
        const baseline = objectValue(item.baseline) || {};
        const candidate = objectValue(item.candidate) || {};
        return <div className="statistical-family-row" key={`${displayValue(item.family_signature)}-${index}`}>
          <strong className="mono">{shortId(item.family_signature, 32)}</strong>
          <span>{formatNumber(baseline.fail_count)} → {formatNumber(candidate.fail_count)} {t("statistical.failures")}</span>
          <span>{t("statistical.rateDelta")} · {change(item.failure_rate)}</span>
        </div>;
      })}</div> : <p className="execution-muted">{t("statistical.noFailureDeltas")}</p>}
    </section>
    <details className="raw-details">
      <summary>{t("common.expertEscape")} · {t("statistical.comparisonJson")}</summary>
      <pre>{JSON.stringify(meta.raw, null, 2)}</pre>
    </details>
    <footer className="detail-footer">
      <span>{meta.comparisonId} · {t('statistical.planRef')} {shortId(String(valueAt(meta.raw, "compatibility_key") || ""), 30)}</span>
      <span>{t("statistical.noDecisionProduced")}</span>
    </footer>
  </AppShell>;
}
