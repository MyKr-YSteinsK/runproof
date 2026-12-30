import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { I18nProvider } from "../../i18n";
import { AppShell } from "../../components/AppShell";
import { WorkbenchEvidence, WorkbenchPage } from "./WorkbenchPage";
import { embeddedRecordedPayload, validateRecordedPayload } from "./recordedEvidence";

describe("read-only workbench", () => {
  it("identifies one current destination for each workspace, including nested reviews", () => {
    for (const [view, href] of [
      [<AppShell recorded="series">series</AppShell>, "/effectwitness/workbench"],
      [<AppShell lab crossDomain>cross</AppShell>, "/effectwitness/cross-domain"],
      [<AppShell detail comparison statistical>intervals</AppShell>, "/statistical-evaluations"],
      [<AppShell detail>run</AppShell>, "/runs"],
      [<AppShell regression detail>regression</AppShell>, "/regressions"],
    ] as const) {
      const html = renderToStaticMarkup(<I18nProvider>{view}</I18nProvider>);
      expect(html.match(/aria-current="page"/g)).toHaveLength(1);
      expect(html).toContain(`href="${href}" aria-current="page"`);
    }
  });
  it("keeps received files separate from the tracked historical surface", () => {
    for (const search of ["", "?view=series"]) {
      const html = renderToStaticMarkup(<I18nProvider><WorkbenchPage search={search} /></I18nProvider>);
      expect(html).toContain("LOCAL REVIEW");
      expect(html).toContain("NO PROVIDER · NO WRITE");
      expect(html).not.toContain("TRACKED SOURCES");
      expect(html).not.toContain("RPF-47 · RECORDED");
    }
    const recorded = renderToStaticMarkup(<I18nProvider><AppShell recorded>history</AppShell></I18nProvider>);
    expect(recorded).toContain("RECORDED · TRACKED SOURCES");
    expect(recorded).toContain("RPF-47 · RECORDED");
  });
  it("opens an isolated handoff investigation and keeps restricted routes separate", () => {
    const page = (search: string, restrictedRoute = false) =>
      renderToStaticMarkup(<I18nProvider><WorkbenchPage search={search} restrictedRoute={restrictedRoute} /></I18nProvider>);
    const search = "?view=series&domain=ops";
    expect(page("?domain=ops")).toContain("view=series&amp;domain=ops");
    expect(page(search)).toContain("sr-desk");
    expect(page(search)).not.toContain("wb-comparison");
    expect(page(search, true)).not.toContain("sr-desk");
    expect(page(search, true)).toContain("UNAVAILABLE");
  });
  it("opens local configuration evidence without carrying session or file fields into links", () => {
    const page = (search: string) =>
      renderToStaticMarkup(<I18nProvider><WorkbenchPage search={search} /></I18nProvider>);
    for (const complete of ["0", "1"]) {
      vi.stubEnv("VITE_RPF_COMPLETE_DELIVERY", complete);
      try {
        expect(page("?domain=ops")).toContain('href="/effectwitness/workbench?view=config&amp;domain=ops"');
        for (const mode of ["receive", "check", "find", "practice", "unexpected"]) {
          const html = page("?view=config&domain=ops&request=private&recordPin=secret&mode=" + mode);
          expect(html).toContain("wb-config");
          expect(html).toContain(`mode=${mode === "unexpected" ? "receive" : mode}&amp;domain=ops" aria-current="true"`);
          expect(html).toContain('href="/effectwitness/workbench?domain=ops"');
          for (const forbidden of ["wb-comparison", "ca-hero", "request=private", "secret", "TRACKED SOURCES"]) {
            expect(html).not.toContain(forbidden);
          }
        }
      } finally { vi.unstubAllEnvs(); }
    }
  });
  it("gives the isolated save exercise no real selection, external pins or premature result", () => {
    const page = (restrictedRoute: boolean) => renderToStaticMarkup(<I18nProvider>
      <WorkbenchPage search="?view=config&mode=practice&request=other-user&recordPin=private-pin" restrictedRoute={restrictedRoute} />
    </I18nProvider>);
    const html = page(false);
    expect(html).toContain('mode=practice&amp;domain=order" aria-current="true"');
    expect(html).not.toMatch(/private-pin|other-user|NEEDS_REVIEW|type="file"|class="ca-receiver"/);
    expect(page(true)).not.toContain("mode=practice");
    vi.stubEnv("VITE_RPF_RECORDED_DELIVERY", "1");
    try { expect(page(false)).not.toContain("mode=practice"); }
    finally { vi.unstubAllEnvs(); }
  });
  it("keeps local configuration tools off restricted and recorded-only pages", () => {
    const page = (restrictedRoute: boolean) => renderToStaticMarkup(
      <I18nProvider><WorkbenchPage search="?view=config&mode=find" restrictedRoute={restrictedRoute} /></I18nProvider>);
    expect(page(true)).not.toContain("wb-config");
    vi.stubEnv("VITE_RPF_RECORDED_DELIVERY", "1");
    try {
      for (const guarded of [false, true]) {
        const html = page(guarded);
        expect(html).not.toContain("wb-config");
        expect(html).not.toContain("view=config");
        expect(html).toContain("UNAVAILABLE");
      }
    } finally { vi.unstubAllEnvs(); }
  });
  it("keeps the three-step guide and disables live entry links in a recorded bundle", () => {
    vi.stubEnv("VITE_RPF_RECORDED_DELIVERY", "1");
    try {
      const html = renderToStaticMarkup(<I18nProvider><WorkbenchPage search="?domain=ops" /></I18nProvider>);
      for (const anchor of ["#wb-scenario", "#wb-trace", "#wb-witness"]) expect(html).toContain(`href="${anchor}"`);
      expect(html).toContain("UNAVAILABLE");
      expect(html).not.toContain('href="/effectwitness/explorations"');
      expect(html).not.toContain('href="/effectwitness/cross-domain"');
      expect(html).not.toContain('href="/executions"');
      expect(html).not.toContain('href="/effectwitness/live-local"');
      expect(html).toContain("RECORDED · READ ONLY");
      expect(html).toContain("SEPARATE SAMPLE");
    } finally { vi.unstubAllEnvs(); }
  });
  it("limits the complete package to recorded evidence and the available local Agent", () => {
    vi.stubEnv("VITE_RPF_COMPLETE_DELIVERY", "1");
    try {
      const html = renderToStaticMarkup(<I18nProvider><WorkbenchPage search="" /></I18nProvider>);
      expect(html).toContain('href="/effectwitness/agent"');
      expect(html).toContain('href="/effectwitness/recorded"');
      for (const route of ["/effectwitness", "/effectwitness/live-local", "/effectwitness/explorations",
        "/effectwitness/cross-domain", "/executions"]) {
        expect(html).not.toContain('href="' + route + '"');
      }
    } finally { vi.unstubAllEnvs(); }
  });
  it("offers all existing destinations without issuing a request during rendering", () => {
    const fetch = vi.spyOn(globalThis, "fetch");
    const html = renderToStaticMarkup(<I18nProvider><WorkbenchPage search="?domain=ops" /></I18nProvider>);
    for (const path of ["/effectwitness/recorded", "/effectwitness/explorations", "/effectwitness/cross-domain", "/effectwitness"]) expect(html).toContain(`href="${path}"`);
    expect(html).toContain("READ ONLY");
    expect(html).toContain('href="/effectwitness/live-local"');
    expect(html).not.toContain("<form");
    expect(fetch).not.toHaveBeenCalled();
    fetch.mockRestore();
  });
  it("shows verified Order evidence and its event link separately from the Ops sample", async () => {
    const evidence = await validateRecordedPayload();
    const event = evidence.report.feedback_link_events[0];
    const order = renderToStaticMarkup(<I18nProvider><WorkbenchEvidence
      state={{ status: "VERIFIED", evidence }} search={`?domain=order&event=${encodeURIComponent(event.event_id)}`} /></I18nProvider>);
    expect(order).toContain("RECORDED_RPF46_SUMMARY");
    expect(order).toContain("aria-current=\"step\"");
    expect(order).toContain(encodeURIComponent(event.event_id));
    expect(order).toContain("CONTRACT_SATISFIED_IN_RUN");
    expect(order).toContain(evidence.report.selections[1].input_feedback_hash);
    const ops = renderToStaticMarkup(<I18nProvider><WorkbenchEvidence
      state={{ status: "VERIFIED", evidence }} search="?domain=ops" /></I18nProvider>);
    expect(ops).toContain("HISTORICAL_WITNESS_SAMPLE");
    expect(ops).not.toContain(evidence.report.session_id);
    expect(ops).not.toContain("wb-trial");
  });
  it("renders no evidence claims when the embedded source fails validation", async () => {
    await expect(validateRecordedPayload({ ...embeddedRecordedPayload, reportText: "{}" })).rejects.toThrow();
    const html = renderToStaticMarkup(<I18nProvider><WorkbenchEvidence state={{ status: "UNAVAILABLE" }} search="?domain=order" /></I18nProvider>);
    expect(html).toContain('role="alert"');
    expect(html).toContain("UNAVAILABLE");
    expect(html).not.toContain("CONTRACT_SATISFIED");
    expect(html).not.toContain("RECORDED_RPF46_SUMMARY");
    expect(html).not.toContain("from=workbench");
  });
});
