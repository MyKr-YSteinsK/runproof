import { describe, expect, it } from "vitest";
import { canonicalJson } from "./canonicalJson";
import { evidenceSha256 } from "./productLocalApi";
import { compareTrial, practice, strategies } from "./paperTrialModel";
import { receiveTrial, renderTrialFiles, trialFiles } from "./paperTrialFiles";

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

describe("receiving a single comparison", () => {
  it("identifies the exact ordered pair for each of the 200 original files, independent of the basename", async () => {
    const sample = await practice();
    const seen = new Set<string>();
    for (const before of strategies) for (const after of strategies) {
      const files = await trialFiles(compareTrial(sample, before, after));
      for (const kind of ["page", "data"] as const) {
        const { file, pin } = files[kind];
        const renamed = new File([file], kind === "page" ? "副本 1.html" : "副本 2.json");
        expect(await receiveTrial(renamed, pin, sample, before, after)).toEqual({ kind, before, after, status: "match" });
        seen.add(pin);
      }
    }
    expect(seen.size).toBe(200);
  });

  it("reports reverse and unrelated rules without approving either for the selected pair", async () => {
    const sample = await practice(), before = "control-retry-unread-refund", after = "control-retry-unread-shipment";
    const { page, data } = await trialFiles(compareTrial(sample, before, after));
    for (const { name, file, pin } of [page, data]) {
      const source = new File([file], name);
      expect(await receiveTrial(source, pin, sample, after, before)).toMatchObject({ status: "reversed", before, after });
      expect(await receiveTrial(source, pin, sample, "readback", "readback")).toMatchObject({ status: "other", before, after });
    }
  });

  it("refuses switched extensions, edited bytes with matching pins, oversized or incomplete reads", async () => {
    const sample = await practice(), before = "readback", after = "always-hold";
    const { page, data } = await trialFiles(compareTrial(sample, before, after));
    const check = (file: Parameters<typeof receiveTrial>[0], pin: string) => receiveTrial(file, pin, sample, before, after);
    for (const { name, file, pin } of [page, data]) {
      await expect(check(new File([file], name + ".txt"), pin)).rejects.toThrow("TRIAL_SUFFIX");
      await expect(check(new File([file], name), "0".repeat(64))).rejects.toThrow("PIN_MISMATCH");
      await expect(check(new File([file], name), pin.slice(1))).rejects.toThrow("PIN_FORMAT");
      const wrong = name === page.name ? data.name : page.name;
      await expect(check(new File([file], wrong), pin)).rejects.toThrow("TRIAL_DIFFERENT");
      const raw = new Uint8Array(await file.arrayBuffer());
      raw[raw.length - 2] ^= 1;
      for (const variant of [new File([raw], name), new File(["\uFEFF", file], name),
        new File([file, "<script>throw 1</script>"], name)]) {
        await expect(check(variant, await evidenceSha256(await variant.arrayBuffer()))).rejects.toThrow("TRIAL_DIFFERENT");
      }
      for (const size of [0, 65537]) {
        await expect(check({ name, size, arrayBuffer: () => { throw Error("unreachable"); } }, pin)).rejects.toThrow("FILE_SIZE");
      }
      await expect(check({ name, size: file.size - 1, arrayBuffer: () => file.arrayBuffer() }, pin)).rejects.toThrow("FILE_SIZE");
    }
  });
});
