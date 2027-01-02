import { afterEach, describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { sha256Hex } from "../../app/browserChecks";
import NativeReview, { Finding } from "./NativeReview";
import { previewOrder } from "./OrderPreview";
import {
  original, ready, reviewRequest, sampleFiles, selected, selectFile, validateReview, type Review, type Slots,
} from "./nativeFiles";

const file = (raw: string, name = "clipboard-private.json") => new File([raw], name);
const bytes = (text: string) => new TextEncoder().encode(text);
const t = (cn: string) => cn;
afterEach(() => { vi.unstubAllGlobals(); });

function held(): Review {
  return {
    attributed:false, decision:"hold", reason:"ORIGINAL_RECEIPT_MISSING",
    proposal:"confirmed", actions:["current", "receipt", "confirmed"],
    versions:{ desired:"9007199254740993", current:"9007199254740994", receipt:null, history:null },
    checks:[{ name:"receipt", ok:null }], current:"different",
  };
}

function report(slots: Slots, reviews: Review[], native = "config") {
  const files = Object.fromEntries(Object.keys(slots).filter(k => k !== "report").map(k => {
    const { bytes, sha256 } = selected(slots[k as keyof Slots])!;
    return [k, { bytes, sha256 }];
  }));
  return { schema:"runproof.native-review.v1", native, files, reviews, writes_authorized:false, issuer_verified:false };
}

describe("native source files", () => {
  it("binds a read-order preview to the visible review, input bytes, prior and number of captures", async () => {
    const intent = await original(file('{"key":1}'));
    const readback = await original(file('{"key":2}\r\n'));
    const sha = "e".repeat(64);
    const route = { current:["current", "receipt"], receipt:["receipt"] };
    const result = { schema:"runproof.evidence-order.v1", first:"receipt", review_sha256:sha, rows:[route],
      prior:{ n:100, current:2, receipt:9 } };
    vi.stubGlobal("window", { location:{ hostname:"127.0.0.1" } });
    vi.stubGlobal("fetch", async (url: string, opts: RequestInit) => {
      expect(url).toBe("/api/inquiry-lab");
      if (!opts.method) return Response.json({ schema:"runproof-lab/v1" });
      const body = String(opts.body);
      expect(JSON.parse(body).order.files.readback).toBe(readback.raw);
      expect(body).not.toContain("clipboard-private");
      return Response.json(result, { headers:{ "X-Request-Sha256":await sha256Hex(bytes(body)) } });
    });
    const preview = () => previewOrder({ intent, readback }, sha, 2, 9, new AbortController().signal);
    await expect(preview()).resolves.toEqual({ first:"receipt", rows:[route] });
    result.rows.push(route);
    await expect(preview()).rejects.toThrow("INVALID");
    result.rows.pop();
    result.prior.receipt++;
    await expect(preview()).rejects.toThrow("INVALID");
    result.prior.receipt--;
    result.review_sha256 = "0".repeat(64);
    await expect(preview()).rejects.toThrow("INVALID");
  });

  it("renders no disclosures or requests before an explicit check", () => {
    const fetch = vi.fn();
    vi.stubGlobal("fetch", fetch);
    const page = renderToStaticMarkup(<NativeReview zh />);
    expect(page).toContain("原始读回");
    expect(page).toContain("旧复核单");
    expect(page).toContain("facts.json");
    expect(page).not.toContain("下载复核单");
    expect(page).not.toContain("<pre>");
    expect(fetch).not.toHaveBeenCalled();
  });

  it("preserves duplicate keys, Unicode, CRLF, whitespace and 64-bit values without sending any filename", async () => {
    const raw = '{\r\n "id": 9223372036854775807,"id":"原文" }\n';
    const intent = await original(file(raw));
    expect(intent.sha256).toBe(await sha256Hex(bytes(raw)));
    expect(intent.bytes).toBe(bytes(raw).length);
    const body = reviewRequest("config", { intent });
    expect(JSON.parse(body)).toEqual({ native:"config", files:{ intent:raw } });
    expect(body).not.toContain(intent.name);
    expect(ready("acgn", { intent })).toBe(false);
    expect(ready("config", { intent, supplement:intent })).toBe(false);
    expect(ready("acgn", { intent, readback:intent, trace:intent })).toBe(false);
  });

  it("rejects empty, oversized, non-UTF-8 and BOM files and counts bytes after JSON wrapping", async () => {
    for (const f of [file(""), file("中".repeat(11000))]) await expect(original(f)).rejects.toThrow("FILE_SIZE");
    for (const f of [file("\uFEFF{}"), new File([new Uint8Array([0xff])], "bad.json")])
      await expect(original(f)).rejects.toThrow("UTF8");
    const large = await original(file("\x01".repeat(32768)));
    expect(() => reviewRequest("config", { intent:large, readback:large })).toThrow("SIZE");
  });

  it("does not let a slow read overwrite a newer choice or restore a cleared or failed file", async () => {
    let slots: Slots = {};
    const update = (apply: (s: Slots) => Slots) => { slots = apply(slots); };
    async function race(mode: "replace" | "remove" | "invalid") {
      const slow = file("{}", "old.json");
      let finish!: (result: ArrayBuffer) => void;
      vi.spyOn(slow, "arrayBuffer").mockReturnValue(new Promise(resolve => { finish = resolve; }));
      const pending = selectFile("intent", slow, update);
      expect(ready("config", slots)).toBe(false);
      await selectFile("readback", file("[]"), update);
      if (mode === "remove") slots = { ...slots, intent:undefined };
      else await selectFile("intent", file(mode === "invalid" ? "" : "[]", "new.json"), update);
      finish(bytes("{}").buffer);
      await pending;
      expect(ready("config", slots)).toBe(mode === "replace");
      expect(selected(slots.intent)?.name).toBe(mode === "replace" ? "new.json" : undefined);
      expect(selected(slots.readback)?.raw).toBe("[]");
    }
    await race("replace");
    await race("remove");
    await race("invalid");
  });

  it("loads the receipt separately and binds each stage, trace and report to the original bytes", async () => {
    const { slots, supplement } = await sampleFiles("config", JSON.stringify({
      intent:'{"action":"save"}', readback:'{"receipt":null}', supplement:'{"receipt":true}',
    }));
    expect(JSON.parse(reviewRequest("config", slots)).files).not.toHaveProperty("supplement");
    const all = { ...slots, supplement, trace:await original(file("{}")) };
    const checked: Review = { ...held(), attributed:true, decision:"confirmed", reason:"ORIGINAL_RECEIPT_AND_HISTORY_MATCH" };
    const data = { ...report(all, [held(), checked]), agent_engine:"openjiuwen/rules" };
    const raw = JSON.stringify(data);
    const reopened = await validateReview("config", { ...all, report:await original(file(raw)) }, raw);
    expect(reopened).toMatchObject({ raw, reopened:true, engine:"openjiuwen/rules", sha256:await sha256Hex(bytes(raw)) });
    await expect(validateReview("config", all, JSON.stringify({ ...data, reviews:[checked] }))).rejects.toThrow();
    await expect(validateReview("config", all, JSON.stringify({ ...data, agent_engine:undefined }))).rejects.toThrow();
    await expect(validateReview("config", { ...all, trace:await original(file("{} ")) }, raw)).rejects.toThrow();
    await expect(validateReview("config", { ...all, report:await original(file(raw + "\n")) }, raw)).rejects.toThrow("REPORT_MISMATCH");
    const panel = renderToStaticMarkup(<Finding t={t} review={held()} title="初次核对" />);
    expect(panel).toContain("停手核对");
    expect(panel).toContain("确认提交");
    expect(panel).toContain("v9007199254740993");
    expect(panel).not.toContain("原提交已证实");
  });

  it("never attributes a matching ACGN snapshot to a particular operation", async () => {
    const item: Review = { decision:"matches", proposal:null, attributed:false, actions:[], reason:"SUBJECT_MATCH",
      checks:[{ name:"collection", ok:true }], current:"same", versions:null };
    const slots = { intent:await original(file("{}")), readback:await original(file("[]")) };
    const data = report(slots, [item], "acgn");
    await expect(validateReview("acgn", slots, JSON.stringify(data))).resolves.toMatchObject({ reopened:false });
    const panel = renderToStaticMarkup(<Finding t={t} review={item} title="初次核对" />);
    expect(panel).toContain("无法证明");
    for (const edit of [{ issuer_verified:true }, { writes_authorized:true }, { reviews:[{ ...item, attributed:true }] }])
      await expect(validateReview("acgn", slots, JSON.stringify({ ...data, ...edit }))).rejects.toThrow();
  });
});
