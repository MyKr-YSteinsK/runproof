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

export async function prepareSheet(input: Handout, refunds = false) {
  let checked: Handout, format = adviceSchema;
  if (refunds) {
    const { openRefundInput, refundSchema } = await import("./refundInboxModel");
    const batch = await openRefundInput(input);
    if (batch.index) throw new Error("PUBLIC_ONLY");
    checked = batch;
    format = refundSchema;
  } else {
    checked = await openHandout(input.file, input.pin);
  }
  const template = await import("../../../../integrations/openjiuwen/decision_sheet.html?raw");
  // Select the same lines as answer_questions._render_sheet before inserting data.
  const mode = refunds ? "batch" : "six";
  const html = lf(template.default).split("\n").flatMap(line => {
    const marker = line.match(/^\/\*([a-z,]+)\*\//);
    if (!marker) return [line];
    return marker[1].split(",").includes(mode) ? [line.slice(marker[0].length)] : [];
  }).join("\n");
  return renderPage(html, {
    "<!--handout-->": (await checked.file.text()).replaceAll("<", "\\u003c"),
    "<!--fingerprint-->": checked.pin, "<!--format-->": format,
  }, maxEvidenceBytes);
}
