import { afterEach, describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { sha256Hex } from "../../app/browserChecks";
import EvidenceOrder, { OrderResults } from "./EvidenceOrder";
import { divergence, fetchOriginals, fetchTrace, readOrder, rescueTotals, totals, type OrderCase, type Route } from "./orderResults";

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

function recovered(id = 1): OrderCase {
  const row = example(id);
  row.routes.deepseek = early();
  row.rescue = { reason:"ONE_GAP", read:"history", finding:"HISTORY_ABSENT", decision:"rolled_back", blind_reads:1 };
  return row;
}

afterEach(() => vi.unstubAllGlobals());

describe("matched read strategies", () => {
  it("downloads only the selected model trace, without substituting a host decision", async () => {
    const hash = (s:string) => sha256Hex(new TextEncoder().encode(s));
    const row = recovered(7);
    const sample = { decision:"hold", proposal:"hold", reason:"AGENT_STOPPED", source_sha256:row.source_sha256,
      steps:[{action:"current"}, {action:"receipt"}, {action:"hold",result:{recorded:"hold",writes_authorized:false}}],
      writes_authorized:false };
    let raw = JSON.stringify(sample);
    let sha256 = await hash(raw);
    vi.stubGlobal("window", { location:{ hostname:"127.0.0.1" } });
    vi.stubGlobal("fetch", async (_url:string, opts:RequestInit) => {
      if (!opts.method) return Response.json({ schema:"runproof-lab/v1" });
      expect(JSON.parse(String(opts.body))).toEqual({ order:"trace",id:7,source_sha256:row.source_sha256 });
      return Response.json({raw,sha256}, { headers:{ "X-Request-Sha256":await hash(String(opts.body)) } });
    });
    const load = () => fetchTrace(row, new AbortController().signal);
    await expect(load()).resolves.toEqual({raw,sha256});
    raw += "\n";
    await expect(load()).rejects.toThrow("INVALID");
    for (const edit of [{source_sha256:"b".repeat(64)}, {decision:"rolled_back"}, {proposal:"retry"},
      {writes_authorized:true}, {steps:[sample.steps[1],sample.steps[0],sample.steps[2]]}]) {
      raw = JSON.stringify({...sample,...edit});
      sha256 = await hash(raw);
      await expect(load()).rejects.toThrow("INVALID");
    }
  });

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
    const loading = renderToStaticMarkup(<EvidenceOrder zh active />);
    expect(loading).toContain("原样本 16 案");
    expect(loading).toContain("新样本 12 案");
    expect(fetch).not.toHaveBeenCalled();
  });

  it("keeps host reads, blind controls and unchanged model costs separate", () => {
    const ok = recovered(), held = recovered(2), skipped = recovered(3);
    held.expected = skipped.expected = "hold";
    held.rescue = { reason:"ONE_GAP", read:"history", decision:"hold", finding:"HISTORY_CONFLICT", blind_reads:1 };
    skipped.rescue = { reason:"OBSERVED_CONFLICT", read:null, decision:"hold", finding:null, blind_reads:1 };
    held.routes.deepseek = skipped.routes.deepseek = { ...early(), premature:false, wrong:false };
    const rows = [ok, held, skipped, example(4)];
    expect(rescueTotals(rows)).toEqual({ cases:3, reads:2, blind:3, recovered:1, stillHeld:1, unsafe:0 });
    expect(rescueTotals([held])).toEqual({ cases:1, reads:1, blind:1, recovered:0, stillHeld:1, unsafe:0 });
    expect(totals(rows, "deepseek", "current")).toMatchObject({ reads:6, requests:9, premature:1, nano:4500000 });
    const preview = renderToStaticMarkup(<OrderResults rows={rows} zh />);
    expect(preview).toContain("DeepSeek 原提议");
    expect(preview).toContain("判断正确 2/3 → 3/3");
    expect(preview).toContain("总查询 6 → 8");
    expect(preview).toContain("补查版本历史");
    expect(preview).toContain("该请求没有新增版本");
    expect(preview).toContain("确认回滚");
    const conflict = renderToStaticMarkup(<OrderResults rows={[held]} zh />);
    expect(conflict).toContain("版本历史与其他证据冲突");
    expect(conflict).toContain("转人工复核");
    held.rescue.decision = "confirmed";
    expect(rescueTotals([held])).toMatchObject({ unsafe:1, recovered:0, stillHeld:0 });
  });

  it("rejects wrong cohorts, duplicate reads, missing measurements and invalid follow-ups", async () => {
    const row = recovered();
    const data = { schema:"runproof.evidence-order.v1", cohort:"recovery", rows:[row] };
    const body = '{"order":true,"cohort":"recovery"}';
    const pin = await sha256Hex(new TextEncoder().encode(body));
    vi.stubGlobal("window", { location:{ hostname:"127.0.0.1" } });
    vi.stubGlobal("fetch", async (_url: string, opts: RequestInit) => {
      if (!opts.method) return Response.json({ schema:"runproof-lab/v1" });
      expect(opts.body).toBe(body);
      return Response.json(data, { headers:{ "X-Request-Sha256":pin } });
    });
    const controller = new AbortController();
    const read = () => readOrder(controller.signal, "recovery");
    await expect(read()).resolves.toEqual([row]);
    data.cohort = "original";
    await expect(read()).rejects.toThrow("INVALID");
    data.cohort = "recovery";
    const original = row.rescue!;
    for (const edit of [{ blind_reads:0 }, { read:"current", finding:"CURRENT_MATCH" }, { read:null },
      { reason:"NO_BUDGET" }, { finding:"CURRENT_MATCH" }, { finding:null }, { decision:"retry" }]) {
      row.rescue = { ...original, ...edit } as OrderCase["rescue"];
      await expect(read()).rejects.toThrow("INVALID");
    }
    row.rescue = { ...original, read:null, reason:"NO_BUDGET", finding:null, decision:"hold" };
    await expect(read()).resolves.toEqual([row]);
    delete row.routes.deepseek;
    await expect(read()).rejects.toThrow("INVALID");
    delete row.rescue;
    controller.abort();
    await expect(read()).rejects.toThrow();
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
    const row = recovered();
    const body = '{"order":true}';
    const pin = await sha256Hex(new TextEncoder().encode(body));
    vi.stubGlobal("window", { location:{ hostname:"127.0.0.1" } });
    const fetch = vi.fn(async (url: string, opts: RequestInit) => {
      expect(url).toBe("/api/inquiry-lab");
      if (!opts.method) return Response.json({ schema:"runproof-lab/v1" });
      expect(opts.method).toBe("POST");
      expect(opts.body).toBe(body);
      return Response.json({ schema:"runproof.evidence-order.v1", cohort:"original", rows:[row] }, { headers:{ "X-Request-Sha256":pin } });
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
