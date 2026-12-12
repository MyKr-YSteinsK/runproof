import { adviceSchema, openHandout, type Handout } from "./decisionFiles";
import { evidenceSha256, maxEvidenceBytes } from "./productLocalApi";

export type OfflinePage = { file: Blob; pin: string };
const lf = (raw: string) => raw.replace(/\r\n?/g, "\n");

export async function renderPage(template: string, fields: Record<string, string>, maxBytes: number): Promise<OfflinePage> {
  const language = await import("../../../../integrations/openjiuwen/decision_language.js?raw");
  const parts = lf(language.default).split("/* standalone */");
  if (parts.length !== 3) throw new Error("INVALID_TEMPLATE");
  let html = lf(template);
  for (const [key, value] of Object.entries({ ...fields, "/* wording */": parts[1].trim() })) {
    if (html.split(key).length !== 2) throw new Error("INVALID_TEMPLATE");
    html = html.replace(key, () => value);
  }
  const file = new Blob([html], { type: "text/html" });
  if (file.size > maxBytes) throw new Error("FILE_SIZE");
  return { file, pin: await evidenceSha256(await file.arrayBuffer()) };
}

export async function prepareSheet(input: Handout) {
  const checked = await openHandout(input.file, input.pin);
  const template = await import("../../../../integrations/openjiuwen/decision_sheet.html?raw");
  return renderPage(template.default, {
    "<!--handout-->": (await checked.file.text()).replaceAll("<", "\\u003c"),
    "<!--fingerprint-->": checked.pin, "<!--format-->": adviceSchema,
  }, maxEvidenceBytes);
}
