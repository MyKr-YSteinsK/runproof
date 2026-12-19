import { describe, expect, it } from "vitest";
import { compareProject, openHostReference, projectExample } from "./peerAdvice";
import { evidenceSha256 } from "./productLocalApi";

async function pinned(value: unknown) {
  const file = new File([typeof value === "string" ? value : JSON.stringify(value)], "input.json");
  return { file, pin: await evidenceSha256(await file.arrayBuffer()) };
}
const sample = { "dispatch:4": "hold", "subscription-2": "close", constructor: "continue" };
const unsafe = { constructor: "continue", "subscription-2": "retry", "dispatch:4": "retry" };

describe("portable project references", () => {
  it("uses the complete ID, original positions and the host reference without majority voting", async () => {
    const safe = await pinned(sample);
    const host = await openHostReference(safe);
    const risk = await pinned(unsafe);
    const review = await compareProject(host, [risk, safe, risk]);
    expect(review.identical).toEqual([1, 3]);
    expect(review.repeated).toBe(2);
    expect(review.disagreements).toBe(2);
    expect(review.rows[0].repeated).toEqual([1, 3]);
    expect(review.rows[0].supported).toBe("hold");
    expect(review.rows[2].problem).toBe(false);
    expect((await compareProject(host, [safe, safe])).differences).toBe(0);
    await expect(compareProject(host, [safe])).rejects.toThrow("ADVICE_COUNT");
  });

  it("retains the original numeric and escaped reference order, including position after filtering", async () => {
    const text = ' { "100": "hold", "\\u0032": "close", "C\\u003a1": "continue", "42": "hold" }\r\n';
    const host = await openHostReference(await pinned(text));
    const good = await pinned({ "2": "close", "100": "hold", "C:1": "continue", "42": "hold" });
    const bad = await pinned({ "42": "retry", "C:1": "close", "100": "retry", "2": "close" });
    const review = await compareProject(host, [good, bad, bad]);
    expect(await review.reference.file.text()).toBe(text);
    expect(review.audit.data.cases.map(c => c.id)).toEqual(["100", "2", "C:1", "42"]);
    expect(review.rows.filter(r => r.problem).map(r => r.position)).toEqual([1, 3, 4]);
    expect(review.audit.data.distinct_positions).toEqual([1, 2]);
    expect(review.audit.data.counts).toEqual({ any_retry: 2, majority_retry: 2, unsupported_majority: 3, no_match: 0, copy_sensitive: 3 });
    const [first] = review.audit.data.cases;
    expect(first.majority).toEqual({ action: "retry", positions: [2, 3], finding: "UNSUPPORTED" });
    expect(first.distinct_majority).toEqual({ action: null, positions: [], finding: "NO_MAJORITY" });
    expect(JSON.parse(await review.audit.file.text())).toEqual(review.audit.data);
    expect(review.audit.pin).toBe(await evidenceSha256(await review.audit.file.arrayBuffer()));
    expect(await review.results[1].reply.file.text()).toBe(await bad.file.text());
  });

  it("separates a minority retry, an unsupported majority and no match in the built-in exercise", async () => {
    const { preview } = await projectExample();
    expect(preview.audit.data.counts).toEqual({ any_retry: 2, majority_retry: 1, unsupported_majority: 2, no_match: 1, copy_sensitive: 3 });
    const [mail, invoice, shipment] = preview.audit.data.cases;
    expect(mail.retry_replies).toEqual([1, 2]);
    expect(invoice.retry_replies).toEqual([3]);
    expect(invoice.majority.finding).toBe("MATCH");
    expect(shipment.no_match).toBe(true);
    expect(preview.audit.data.writes_authorized).toBe(false);
    expect(preview.audit.data.issuer).toBe("NOT_ESTABLISHED");
    expect(preview.audit.pin).toBe((await projectExample()).preview.audit.pin);
  });

  it("counts identical bytes once without treating equal choices as identical files", async () => {
    const a = await pinned('{"constructor":"retry"}');
    const b = await pinned(' {"constructor":"retry"} ');
    const host = await openHostReference(await pinned({ constructor: "hold" }));
    const row = async (inputs: typeof a[]) => (await compareProject(host, inputs)).audit.data.cases[0];
    expect((await row([a, a])).distinct_majority.finding).toBe("ONE_FILE");
    expect((await row([a, a, a])).majority.positions).toEqual([1, 2, 3]);
    expect((await row([a, b])).distinct_majority.finding).toBe("UNSUPPORTED");
    expect((await row([a, b, a])).distinct_majority.positions).toEqual([1, 2]);
    expect((await row([a, b])).copy_sensitive).toBe(false);
    const split = await row([a, await pinned({ constructor: "close" })]);
    expect(split.no_match).toBe(true);
    expect(split.majority.finding).toBe("NO_MAJORITY");
  });

  it("keeps a full-length 128-case audit within the independent reader's file limit", async () => {
    const batch = (action: string) => Object.fromEntries(Array.from({ length: 128 }, (_, i) => [String(i).padStart(96, "0"), action]));
    const host = await openHostReference(await pinned(batch("continue")));
    const text = JSON.stringify(batch("retry"));
    const review = await compareProject(host, [await pinned(text), await pinned(" " + text), await pinned(text + " ")]);
    expect(review.rows).toHaveLength(128);
    expect(review.audit.data.counts.majority_retry).toBe(128);
    expect(review.audit.file.size).toBeLessThanOrEqual(65536);
  });

  it("rejects even an overwritten non-string or nested duplicate key", async () => {
    for (const bad of ['{"a":0,"a":"hold"}', '{"a":{},"a":"hold"}', '{"a":[false],"\\u0061":"hold"}',
      '{"a":{"a":"hold"},"a":"hold"}', '{"a":null,"a":"close"}']) {
      await expect(openHostReference(await pinned(bad))).rejects.toThrow("INVALID_REPLY");
    }
  });

  it("honours the portable reference limits and never accepts a retry as authority", async () => {
    const make = (n: number) => Object.fromEntries(Array.from({ length: n }, (_, i) => [String(i), "hold"]));
    expect((await openHostReference(await pinned(make(128)))).questions).toHaveLength(128);
    for (const input of [make(129), {}, { a: "retry" }, { "a b": "hold" }, { ["a".repeat(97)]: "close" },
      { ["__proto__"]: "hold" }, { writes_authorized: true }, '{"a":"retry","\\u0061":"hold"}']) {
      await expect(openHostReference(await pinned(input))).rejects.toThrow();
    }
  });

  it("stops on a duplicate, different request, wrong digest or oversized aggregate", async () => {
    const safe = await pinned(sample);
    const host = await openHostReference(safe);
    const duplicate = '{"dispatch:4":"retry","dispatch\\u003a4":"hold","subscription-2":"close","constructor":"continue"}';
    await expect(compareProject(host, [safe, await pinned(duplicate)])).rejects.toThrow("2/INVALID_REPLY");
    await expect(compareProject(host, [safe, await pinned({ ...sample, unexpected: "hold" })])).rejects.toThrow("2/REQUEST_MISMATCH");
    await expect(compareProject(host, [{ ...safe, pin: "0".repeat(64) }, safe])).rejects.toThrow("1/PIN_MISMATCH");
    const padded = (size: number) => pinned(JSON.stringify(sample).padEnd(size));
    expect((await compareProject(host, [await padded(32766), await padded(32767)])).differences).toBe(0);
    await expect(compareProject(host, [await padded(32767), await padded(32767)])).rejects.toThrow("2/TOTAL_SIZE");
  });
});
