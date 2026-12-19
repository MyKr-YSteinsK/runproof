import { describe, expect, it } from "vitest";
import { canonicalJson } from "./canonicalJson";
import { evidenceSha256 } from "./productLocalApi";
import { compareTrial, firstFinding, openPractice, practice, strategies } from "./paperTrialModel";

describe("two-round practice", () => {
  it("matches the full Python comparison for every ordered policy pair", async () => {
    const sample = await practice();
    const rules = [...strategies].sort();
    expect(Object.keys(sample.rules).sort()).toEqual(rules);
    const matrix = rules.flatMap(left => rules.map(right => canonicalJson(compareTrial(sample, left, right))));
    expect(matrix).toHaveLength(100);
    expect(await evidenceSha256(await new Blob(matrix).arrayBuffer()))
      .toBe("b0cbd0feb32a742c4a5d30670d97e902ad6243c8c20519e1dd42162fae6c9290");
  });

  it("prioritizes a new retry and can trace the original case in either direction", async () => {
    const sample = await practice();
    const left = "control-retry-unread-refund", right = "control-retry-unread-shipment";
    const forward = compareTrial(sample, left, right), reverse = compareTrial(sample, right, left);
    expect(forward.counts).toMatchObject({ before_risks: 3, after_risks: 3, new_risk: 3, resolved: 3 });
    expect(firstFinding(forward.cases)).toMatchObject({
      operation: "shipment", position: 7, change: "NEW_RISK", retry_added: ["without_readback"],
      without_readback: { paper: "B", question: 12, before: "hold", after: "retry" },
    });
    expect(firstFinding(reverse.cases).operation).toBe("refund");
    expect(reverse.cases[6].retry_removed).toEqual(["without_readback"]);
    expect(forward.cases[8].withdrawn).toBe(false);
    expect(forward.cases[8].retry_added).toHaveLength(3);
    expect(compareTrial(sample, "always-hold", "readback").counts.resolved).toBe(10);
    expect(compareTrial(sample, "readback", "readback").counts.clear).toBe(15);
  });

  it("refuses changed or missing practice data before parsing any claims", async () => {
    const { default: raw } = await import("./paperPractice.json?raw");
    for (const input of ["", raw + " ", raw.replace("hold", "retry"), "not JSON"]) {
      await expect(openPractice(input)).rejects.toThrow("PRACTICE_MISMATCH");
    }
  });
});
