import { describe, expect, it } from "vitest";
import { compareProject, openHostReference } from "./peerAdvice";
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
