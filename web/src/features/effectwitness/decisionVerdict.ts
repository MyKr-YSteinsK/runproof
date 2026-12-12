import { canonicalJson } from "./canonicalJson";
import { reviewDecisions, type Reviewed } from "./decisionAssessment";
import { openHandout, openReply, readPinnedBytes, practicePin, type Handout, type Reply } from "./decisionFiles";
import type { EvidenceFile } from "./batchReportModel";
import { evidenceSha256, maxEvidenceBytes } from "./productLocalApi";
import { renderPage } from "./decisionPages";
import { practiceTrace, type DecisionTrace } from "./decisionRecord";
import type { VersionComparison } from "./decisionVersions";

export type ReviewKind = "ordinary" | "versions";
export const maxVersionBytes = 320 * 1024;
export const maxReviewBytes = 256 * 1024;
const attachmentTag = "<!--runproof-advice-v1:";
const versionTag = "<!--runproof-version-advice-v1:";

function validCount(ordered: boolean, count: number) {
  return ordered ? count === 2 || count === 3 : count === 1 || count === 2;
}

function report(review: Reviewed | VersionComparison, trace: DecisionTrace) {
  const ordered = "steps" in review;
  const pair = !ordered && review.results.length === 2;
  const cases = review.rows.map(({ question, suggestions, comparison, supported }, i) => {
    const { historical_runs, historical_save } = trace.cases[i];
    return { id: question.id, task: question.task, at_decision: question.facts, supported,
      historical_runs, historical_save, ...(ordered ? { suggestions } : pair ? { comparison, suggestions } : suggestions[0]) };
  });
  const replies = review.results.map(({ reply, matched, differences }, i) => ({
    advice_sha256: reply.pin, matched, differences, ...(ordered ? { role: review.results[i].role } : {}),
  }));
  const detail = ordered ? {
    schema: "runproof-decision-versions/v1", status: "ADVICE_VERSIONS_COMPARED", replies, steps: review.steps,
  } : pair ? {
    schema: "runproof-decision-comparison/v1", status: "ADVICE_COMPARED", replies,
    same_bytes: review.sameBytes, same_choices: review.sameChoices,
    shared_mistakes: review.shared, disagreements: review.disagreements,
  } : { schema: "runproof-decision-review/v1", status: "ADVICE_REVIEWED", ...replies[0] };
  return { ...detail, questions_sha256: practicePin, differences: review.differences, cases,
    writes_authorized: false, issuer: "NOT_ESTABLISHED", provider_requests: 0 };
}

async function base64(file: Blob) {
  let binary = "";
  for (const byte of new Uint8Array(await file.arrayBuffer())) binary += String.fromCharCode(byte);
  return btoa(binary);
}

// Reopen the exact original answers and trace. Neither UI scores nor supplied markup are used.
export async function prepareReview(input: Handout, replies: Reply[], kind: ReviewKind = "ordinary") {
  const ordered = kind === "versions";
  if (input.pin !== practicePin || !validCount(ordered, replies.length)) throw new Error("WRONG_HANDOUT");
  const handout = await openHandout(input.file, input.pin);
  const originals = await Promise.all(replies.map(r => openReply(handout, r.file, r.pin)));
  const trace = await practiceTrace(handout);
  const review = ordered ? (await import("./decisionVersions")).compareVersions(handout, originals)
    : reviewDecisions(handout, originals);
  const facts = { refund: trace.refund, config: trace.config, report: report(review, trace) };
  const attachments = await Promise.all(originals.map(r => base64(r.file)));
  const page = ordered ? await import("../../../../demo/decision_versions.html?raw")
    : await import("../../../../demo/decision_review.html?raw");
  return renderPage(page.default, {
    "<!--assessment-->": canonicalJson(facts).replaceAll("<", "\\u003c"),
    "<!--attachments-->": (ordered ? versionTag : attachmentTag) + attachments.join(",") + "-->",
  }, ordered ? maxVersionBytes : maxReviewBytes);
}

// Never parse a received document as HTML. Only the original attachment bytes may cross this boundary.
export async function openDecisionPage(input: Handout, file: EvidenceFile, expected: string, ordinaryOnly = false) {
  if (input.pin !== practicePin) throw new Error("WRONG_HANDOUT");
  const { bytes, pin } = await readPinnedBytes(file, expected, ordinaryOnly ? maxReviewBytes : maxVersionBytes);
  let text: string;
  try { text = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(bytes); }
  catch { throw new Error("INVALID_ATTACHMENTS"); }
  const ordered = text.includes(versionTag);
  if (!ordered && bytes.byteLength > maxReviewBytes) throw new Error("FILE_SIZE");
  const kind: ReviewKind = ordered ? "versions" : "ordinary";
  let originals: Reply[];
  try {
    if (ordered && (ordinaryOnly || text.includes(attachmentTag))) throw new Error();
    const sections = text.split(ordered ? versionTag : attachmentTag);
    if (sections.length !== 2) throw new Error();
    const stop = sections[1].indexOf("-->");
    if (stop < 0) throw new Error();
    const blocks = sections[1].slice(0, stop).split(",");
    if (!validCount(ordered, blocks.length)) throw new Error();
    originals = await Promise.all(blocks.map(async encoded => {
      if (!encoded || encoded.length > 4 * Math.ceil(maxEvidenceBytes / 3)) throw new Error();
      const binary = atob(encoded);
      if (btoa(binary) !== encoded) throw new Error();
      const attachment = Uint8Array.from(binary, c => c.charCodeAt(0));
      return openReply(input, new Blob([attachment]), await evidenceSha256(attachment.buffer));
    }));
  } catch { throw new Error("INVALID_ATTACHMENTS"); }
  const recomputed = await prepareReview(input, originals, kind);
  const wanted = new Uint8Array(await recomputed.file.arrayBuffer());
  if (wanted.length !== bytes.byteLength || new Uint8Array(bytes).some((byte, i) => byte !== wanted[i])) {
    throw new Error("REVIEW_MISMATCH");
  }
  return { kind, pin, replies: originals };
}

export async function openReview(input: Handout, file: EvidenceFile, expected: string) {
  return (await openDecisionPage(input, file, expected, true)).replies;
}
