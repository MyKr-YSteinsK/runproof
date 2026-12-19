import { describe, expect, it } from "vitest";
import { canonicalJson } from "./canonicalJson";
import { evidenceSha256 } from "./productLocalApi";
import { compareTrial, practice, strategies } from "./paperTrialModel";
import { renderTrialFiles, trialFiles } from "./paperTrialFiles";

describe("portable trial comparison", () => {
  it("matches all 100 original Python pages and their exact JSON", async () => {
    const sample = await practice();
    const rules = [...strategies].sort();
    const pages: Blob[] = [];
    for (const before of rules) for (const after of rules) {
      const report = compareTrial(sample, before, after);
      const { page, data } = await trialFiles(report);
      expect(await data.file.text()).toEqual(canonicalJson(report));
      for (const { name, pin, file } of [page, data]) {
        expect(name).toContain(pin.slice(0, 12));
        expect(await evidenceSha256(await file.arrayBuffer())).toBe(pin);
      }
      pages.push(page.file);
    }
    expect(pages.length).toBe(100);
    expect(await evidenceSha256(await new Blob(pages).arrayBuffer())).toBe("576dd6aaa80d38147ff282747467b19124ac0ef3dbdcfe71232d5050a46b5dfe");
  });

  it("normalizes the checkout line endings and rejects edited templates", async () => {
    const template = (await import("../../../../integrations/openjiuwen/paper_changes.html?raw")).default.replaceAll("\r\n", "\n");
    const report = compareTrial(await practice(), "readback", "control-retry-unread");
    const result = await trialFiles(report);
    expect((await renderTrialFiles(report, template.replaceAll("\n", "\r\n"))).page.pin).toBe(result.page.pin);
    for (const unsafe of [template + " ", template.replace("<!--comparison-->", ""), template + "<script></script>"]) {
      await expect(renderTrialFiles(report, unsafe)).rejects.toThrow("TRIAL_TEMPLATE");
    }
  });
});
