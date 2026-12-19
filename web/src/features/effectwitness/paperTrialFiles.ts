import { canonicalJson } from "./canonicalJson";
import { readPinnedBytes } from "./decisionFiles";
import { evidenceSha256, maxEvidenceBytes } from "./productLocalApi";
import { compareTrial, strategies, type Practice, type Strategy, type Trial } from "./paperTrialModel";

const templatePin = "7c17b20c51acbb2a1aab45878c9db92a08ff18aeeb93b4e0b8b51297df2348b0";
const slot = "<!--comparison-->";
export type TrialFile = { name: string; file: Blob; pin: string; option: "--check-page" | "--check-data" };
export type TrialFiles = { page: TrialFile; data: TrialFile };

async function file(text: string, html: boolean): Promise<TrialFile> {
  const file = new Blob([text], { type: html ? "text/html" : "application/json" });
  if (file.size > maxEvidenceBytes) throw new Error("FILE_SIZE");
  const pin = await evidenceSha256(await file.arrayBuffer());
  return {
    file, pin, option: html ? "--check-page" : "--check-data",
    name: (html ? "compare-" : "changes-") + pin.slice(0, 12) + (html ? ".html" : ".json"),
  };
}

async function checkedTemplate(raw: string) {
  const template = raw.replace(/\r\n?/g, "\n");
  const pin = await evidenceSha256(new TextEncoder().encode(template).buffer);
  if (pin !== templatePin || template.split(slot).length !== 2) throw new Error("TRIAL_TEMPLATE");
  return template;
}

function contents(report: Trial, template: string) {
  const data = canonicalJson(report);
  return { data, page: template.replace(slot, () => data.replaceAll("<", "\\u003c")) };
}

async function rawTemplate() {
  return (await import("../../../../integrations/openjiuwen/paper_changes.html?raw")).default;
}

export async function renderTrialFiles(report: Trial, raw: string): Promise<TrialFiles> {
  const { page, data } = contents(report, await checkedTemplate(raw));
  return { page: await file(page, true), data: await file(data, false) };
}

export async function trialFiles(report: Trial) {
  return renderTrialFiles(report, await rawTemplate());
}

export type TrialReceipt = {
  status: "match" | "reversed" | "other";
  kind: keyof TrialFiles; before: Strategy; after: Strategy;
};

export async function receiveTrial(
  input: Pick<File, "size" | "name" | "arrayBuffer">, expected: string,
  sample: Practice, before: Strategy, after: Strategy,
): Promise<TrialReceipt> {
  const kind = input.name.endsWith(".html") ? "page" : input.name.endsWith(".json") ? "data" : null;
  if (!kind) throw new Error("TRIAL_SUFFIX");
  const { bytes } = await readPinnedBytes(input, expected, maxEvidenceBytes);
  const actual = new Uint8Array(bytes);
  const template = await checkedTemplate(await rawTemplate());
  const encoder = new TextEncoder();
  // Only encode our own fixed sample. Never parse, render, or navigate to a received file.
  const matches = (left: Strategy, right: Strategy) => {
    const original = encoder.encode(contents(compareTrial(sample, left, right), template)[kind]);
    return actual.length === original.length && original.every((value, i) => value === actual[i]);
  };
  if (matches(before, after)) return { status: "match", kind, before, after };
  if (before !== after && matches(after, before)) return { status: "reversed", kind, before: after, after: before };
  for (const left of strategies) for (const right of strategies) {
    if ((left === before && right === after) || (left === after && right === before)) continue;
    if (matches(left, right)) return { status: "other", kind, before: left, after: right };
  }
  throw new Error("TRIAL_DIFFERENT");
}
