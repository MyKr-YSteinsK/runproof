import { describe, expect, it } from "vitest";
import { openHandout, practicePin } from "./decisionFiles";
import { prepareSheet, renderPage } from "./decisionPages";
import { evidenceSha256 } from "./productLocalApi";

describe("portable decisions", () => {
  it("matches the standalone Python worksheet exactly without a key, record or dependencies", async () => {
    const input = await openHandout();
    const sheet = await prepareSheet(input);
    expect(sheet.pin).toBe("90a8b8b45d847e9210ec6b3fbdb7e4847ec0931b866307427ee413064bc7f673");
    expect(sheet.file.size).toBe(15881);
    const text = await sheet.file.text();
    expect(text).toContain(await input.file.text());
    expect(text).toContain(practicePin);
    expect(text).not.toMatch(/historical_runs|receipts_after_close|controller_verdict|SHARED_MATCH|<script src=/);
  });

  it("rechecks the selected bytes before exporting and fails closed if placeholders change", async () => {
    const input = await openHandout();
    await expect(prepareSheet({ ...input, pin: "1".repeat(64) })).rejects.toThrow("PIN_MISMATCH");
    const file = new Blob([(await input.file.text()).replace("After", "<script>")]);
    await expect(prepareSheet({ ...input, file, pin: await evidenceSha256(await file.arrayBuffer()) }))
      .rejects.toThrow("INVALID_HANDOUT");
    for (const text of ["", "/* wording *//* wording */"]) await expect(renderPage(text, {}, 20000)).rejects.toThrow("INVALID_TEMPLATE");
  });
});
