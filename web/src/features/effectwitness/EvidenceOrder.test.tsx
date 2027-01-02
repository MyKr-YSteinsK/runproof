import { afterEach, describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { sha256Hex } from "../../app/browserChecks";
import EvidenceOrder, { OrderResults } from "./EvidenceOrder";
import { divergence, fetchOriginals, readOrder, totals, type OrderCase, type Route } from "./orderResults";

function example(id = 1): OrderCase {
  const current: Route = { reads:["current", "receipt", "history"], proposal:"rolled_back", decision:"rolled_back",
    reason:"EVIDENCE_MATCHED", blocked:false, premature:false, wrong:false, requests:0, nano:0 };
  return { id, source:"A", source_sha256:"a".repeat(64), prior:{ n:40, current:19, receipt:4 },
    expected:"rolled_back", reason:"OBSERVED_ROLLBACK_AND_UNCHANGED_STATE",
    routes:{ current, receipt:{ ...current, reads:["receipt","current","history"] }, adaptive:current } };
}

function early(): Route {
  return { reads:["current","receipt"], proposal:"hold", decision:"hold", reason:"AGENT_STOPPED",
    blocked:false, premature:true, wrong:true, requests:3, nano:1500000 };
}

afterEach(() => vi.unstubAllGlobals());

describe("matched read strategies", () => {
  it("checks both downloadable originals against the selected case before offering either file", async () => {
    const bytes = (s: string) => new TextEncoder().encode(s);
    const sample = example();
    sample.source_sha256 = await sha256Hex(bytes('[{"a":1},{"b":2}]'));
    const pair = { intent:'{"a":1}', readback:'{"b":2}' };
    vi.stubGlobal("window", { location:{ hostname:"127.0.0.1" } });
    vi.stubGlobal("fetch", async (_url: string, opts: RequestInit) => {
      if (!opts.method) return Response.json({ schema:"runproof-lab/v1" });
      const pin = await sha256Hex(bytes(String(opts.body)));
      return Response.json(pair, { headers:{ "X-Request-Sha256":pin } });
    });
    const signal = new AbortController().signal;
    await expect(fetchOriginals(sample, signal)).resolves.toEqual(pair);
    pair.intent += "\n";
    await expect(fetchOriginals(sample, signal)).rejects.toThrow("INVALID");
  });

  it("keeps hidden mode idle and does not load a provider during render", () => {
    const fetch = vi.fn();
    vi.stubGlobal("fetch", fetch);
    expect(renderToStaticMarkup(<EvidenceOrder zh active={false} />)).toBe("");
    expect(fetch).not.toHaveBeenCalled();
  });

  it("locates the first divergent action, including a proposal in place of a necessary read", () => {
    const { current, receipt, adaptive } = example().routes;
    expect(divergence(current, receipt)).toBe(0);
    expect(divergence(current, adaptive)).toBe(-1);
    expect(divergence(current, early())).toBe(2);
    expect(divergence(early(), current)).toBe(2);
  });

  it("separates a blocked error from a premature hold and counts only recorded cases", () => {
    const rows = [example(), example(2), example(3)];
    rows[0].routes.deepseek = early();
    rows[1].routes.deepseek = { ...early(), proposal:"retry", premature:false, blocked:true, reason:"RETRY_FORBIDDEN" };
    rows[1].expected = "hold";
    expect(totals(rows, "deepseek", "current")).toEqual({
      n:2, reads:4, delta:-2, wrong:2, blocked:1, premature:1, missed:1, requests:6, nano:3000000,
    });
    const page = renderToStaticMarkup(<OrderResults rows={rows} zh />);
    expect(page).toContain("DeepSeek 仅覆盖 2 案");
    expect(page).not.toContain("¥0.003000");
  });

  it("opens on the first wrong case and explains how checking history changed the outcome", () => {
    const rows = [example(), example(2)];
    rows[0].routes.deepseek = { ...rows[0].routes.current, requests:4, nano:4000000 };
    rows[1].routes.deepseek = early();
    const page = renderToStaticMarkup(<OrderResults rows={rows} zh />);
    expect(page).toContain("#2 · 应当 确认回滚");
    expect(page).toContain("多查一次版本历史");
    expect(page).toContain("第 3 步首次不同");
    expect(page).toContain("¥0.005500");
    expect(renderToStaticMarkup(<OrderResults rows={rows} zh={false} />)).toContain("First difference at step 3");
  });

  it("uses only the local order command and rejects impossible readings and inconsistent counts", async () => {
    const row = example();
    row.routes.deepseek = early();
    const body = '{"order":true}';
    const pin = await sha256Hex(new TextEncoder().encode(body));
    vi.stubGlobal("window", { location:{ hostname:"127.0.0.1" } });
    const fetch = vi.fn(async (url: string, opts: RequestInit) => {
      expect(url).toBe("/api/inquiry-lab");
      if (!opts.method) return Response.json({ schema:"runproof-lab/v1" });
      expect(opts.method).toBe("POST");
      expect(opts.body).toBe(body);
      return Response.json({ schema:"runproof.evidence-order.v1", rows:[row] }, { headers:{ "X-Request-Sha256":pin } });
    });
    vi.stubGlobal("fetch", fetch);
    const signal = new AbortController().signal;
    await expect(readOrder(signal)).resolves.toEqual([row]);
    for (const edit of [{ reads:["receipt","receipt"] }, { requests:4 }, { wrong:false }, { nano:-1 }]) {
      row.routes.deepseek = { ...early(), ...edit } as Route;
      await expect(readOrder(signal)).rejects.toThrow("INVALID");
    }
  });
});
