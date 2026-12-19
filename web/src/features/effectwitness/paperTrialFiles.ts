import { canonicalJson } from "./canonicalJson";
import { evidenceSha256 } from "./productLocalApi";
import type { Trial } from "./paperTrialModel";

const templatePin = "7c17b20c51acbb2a1aab45878c9db92a08ff18aeeb93b4e0b8b51297df2348b0";
const slot = "<!--comparison-->";
export type TrialFile = { name: string; file: Blob; pin: string; option: "--check-page" | "--check-data" };
export type TrialFiles = { page: TrialFile; data: TrialFile };

async function file(text: string, html: boolean): Promise<TrialFile> {
  const file = new Blob([text], { type: html ? "text/html" : "application/json" });
  if (file.size > 65536) throw new Error("FILE_SIZE");
  const pin = await evidenceSha256(await file.arrayBuffer());
  return {
    file, pin, option: html ? "--check-page" : "--check-data",
    name: (html ? "compare-" : "changes-") + pin.slice(0, 12) + (html ? ".html" : ".json"),
  };
}

export async function renderTrialFiles(report: Trial, raw: string): Promise<TrialFiles> {
  const template = raw.replace(/\r\n?/g, "\n");
  if (await evidenceSha256(new TextEncoder().encode(template).buffer) !== templatePin ||
    template.split(slot).length !== 2) throw new Error("TRIAL_TEMPLATE");
  const json = canonicalJson(report);
  const html = template.replace(slot, () => json.replaceAll("<", "\\u003c"));
  return { page: await file(html, true), data: await file(json, false) };
}

export async function trialFiles(report: Trial) {
  const template = await import("../../../../integrations/openjiuwen/paper_changes.html?raw");
  return renderTrialFiles(report, template.default);
}
