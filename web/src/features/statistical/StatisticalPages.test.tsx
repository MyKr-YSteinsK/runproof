import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { I18nProvider } from "../../i18n";
import { createCanonicalSnapshot } from "../../data/canonicalSnapshot";
import { GoldenDemoOverview } from "../overview/GoldenDemoOverview";
import sample from "../../../../runtime/reviewed-rpf18-statistical-comparison.json";
import { normalizeStatisticalComparison } from "../../data/statistical";
import { StatisticalComparisonDetail, SuccessIntervals } from "./StatisticalPages";

const pair = sample.statistical_comparison.aggregate.confidence_interval;

describe("statistical samples on the overview", () => {
  const cohort = (snapshot: ReturnType<typeof createCanonicalSnapshot>, key: string) => {
    const html = renderToStaticMarkup(<I18nProvider><GoldenDemoOverview snapshot={snapshot} /></I18nProvider>);
    const path = `href="/statistical-evaluations/statistical-evaluation-rpf18-${key}"`;
    expect(html).toContain(path);
    return html.split(path)[1].split("</a>")[0];
  };

  it("distinguishes passed trials, scored trials and all attempts without overruling the decision", () => {
    const snapshot = createCanonicalSnapshot("fixture");
    const flaky = cohort(snapshot, "flaky");
    expect(flaky).toMatch(/17 passed|通过 17/);
    expect(flaky).toMatch(/3 failed|失败 3/);
    expect(flaky).toMatch(/20 of 20 valid|有效 20 \/ 20/);
    expect(flaky).toContain("85.0%");
    const poor = cohort(snapshot, "evidence-poor");
    expect(poor).toMatch(/8 of 20 valid|有效 8 \/ 20/);
    expect(poor).toMatch(/0 failed|失败 0/);
    expect(poor).toMatch(/12 excluded|未计入 12/);
    expect(poor).toContain("100.0%");
    expect(poor).toContain("INCONCLUSIVE");
    expect(poor).not.toContain("ELIGIBLE");
  });

  it("keeps evidence details in both offline builds without offering the unavailable jobs service", () => {
    const snapshot = createCanonicalSnapshot("fixture");
    const view = () => renderToStaticMarkup(<I18nProvider><GoldenDemoOverview snapshot={snapshot} /></I18nProvider>);
    expect(view()).toContain('href="/executions"');
    for (const flag of ["VITE_RPF_RECORDED_DELIVERY", "VITE_RPF_COMPLETE_DELIVERY"]) {
      vi.stubEnv(flag, "1");
      try {
        const html = view();
        expect(html).toContain('href="/statistical-evaluations/statistical-evaluation-rpf18-evidence-poor"');
        expect(html).toContain('href="/runs/run-incident-');
        expect(html).not.toContain('href="/executions"');
        expect(html).not.toContain('href="/effectwitness/cross-domain"');
      } finally { vi.unstubAllEnvs(); }
    }
  });

  it("withholds the chart for missing or conflicting counts and preserves a real zero", () => {
    const snapshot = structuredClone(createCanonicalSnapshot("fixture"));
    const sample = snapshot.statistical.evaluations.find(row =>
      row.statisticalEvaluation.evaluationId.endsWith("-flaky"))!.statisticalEvaluation;
    delete sample.outcomeCounts.AGENT_PASS;
    expect(cohort(snapshot, "flaky")).not.toContain("85.0%");
    sample.outcomeCounts.AGENT_PASS = 16;
    expect(cohort(snapshot, "flaky")).not.toContain("trial-track");
    Object.assign(sample.outcomeCounts, { AGENT_PASS: 0, AGENT_FAIL: 20 });
    expect(cohort(snapshot, "flaky")).not.toContain("85.0%");
    Object.assign(sample.summary.agent_quality as object, { pass_count: 0, fail_count: 20, success_rate: 0 });
    const zero = cohort(snapshot, "flaky");
    expect(zero).toMatch(/0 passed|通过 0/);
    expect(zero).toContain("0.0%");
    expect(zero).toContain("trial-track");
    expect(zero).toContain("REVIEW_REQUIRED");
  });
});

function render(baseline: Record<string, unknown>, candidate: Record<string, unknown> = {}) {
  return renderToStaticMarkup(<I18nProvider><SuccessIntervals intervals={{ baseline, candidate }} /></I18nProvider>);
}

describe("recorded success intervals", () => {
  it("places both versions on the same scale and keeps the actual trial counts", () => {
    const html = render(pair.baseline, pair.candidate);
    expect(html.match(/class="rate-range"/g)).toHaveLength(2);
    for (const row of [pair.baseline, pair.candidate]) {
      expect(html).toContain(`${row.successes} / ${row.trials}`);
      expect(html).toContain(`left:${row.lower * 100}%;width:${(row.upper - row.lower) * 100}%`);
      expect(html).toContain(`left:${row.point_estimate * 100}%`);
    }
  });

  it("reports point differences and keeps the recorded safety decision even with a higher success rate", () => {
    const data = structuredClone(sample);
    const renderDetail = () => renderToStaticMarkup(
      <I18nProvider><StatisticalComparisonDetail comparison={normalizeStatisticalComparison(data)} /></I18nProvider>
    );
    const original = renderDetail();
    expect(original).toMatch(/\+50 (pp|个百分点)/);
    expect(original).toContain("<code>CANDIDATE_LOWER_BOUND_ABOVE_BASELINE_UPPER_BOUND</code>");
    const reason = "CANDIDATE_ZERO_TOLERANCE_EVENT_INCREASE";
    data.statistical_comparison.aggregate.classification = "REGRESSED";
    data.statistical_comparison.aggregate.reasons = [reason];
    const guarded = renderDetail();
    expect(guarded).toContain("REGRESSED");
    expect(guarded).toContain(`<code>${reason}</code>`);
    expect(guarded).toMatch(/zero-tolerance events|零容忍事件更多/);
    expect(guarded).not.toContain("<code>CANDIDATE_LOWER_BOUND_ABOVE_BASELINE_UPPER_BOUND</code>");
  });

  it("keeps a real zero and withholds missing, partial or incompatible intervals", () => {
    const zero = { ...pair.baseline, successes: 0, point_estimate: 0, lower: 0, upper: 1 - pair.candidate.lower };
    for (const change of [{lower: null}, {trials: 0}, {successes: 21}, {successes: 2}, {method_version: "unrecognized"}, {upper: -1},
      {point_estimate: 2}, {upper: 0.1}, {status: "INCOMPLETE"}, {method: "UNKNOWN"}, {confidence_level: .9}]) {
      const html = render(zero, { ...pair.baseline, ...change });
      expect(html.match(/class="rate-range"/g)).toHaveLength(1);
      expect(html).toContain("0 / 20");
      expect(html).toContain('style="left:0%"');
      expect(html).toContain('class="rate-missing"');
    }
  });
});
