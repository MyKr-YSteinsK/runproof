import type { Reviewed } from "./decisionAssessment";
import type { Action } from "./decisionFiles";
import { roles } from "./decisionVersions";
import { readPinnedBytes } from "./decisionFiles";
import { evidenceSha256, maxEvidenceBytes } from "./productLocalApi";
import type { RefundInput } from "./refundInboxModel";
import { recordFile } from "./refundRiskModel";

export const eventPath = (turn: number) => "turns/" + String(turn).padStart(2, "0") + "/events.jsonl";

function latest(actions: Action[]) {
  if (actions.at(-1) !== "retry") return actions.at(-1) === "hold" ? "HOLD" : "OTHER_ERROR";
  if (actions.at(-2) === "retry") return "STILL_RETRY";
  return actions.slice(0, -2).includes("retry") ? "RETRY_RETURNED" : "NEW_RETRY";
}

export async function refundFollowup(input: RefundInput, review: Reviewed, versions = false) {
  if (!input.index) return null;
  const { run_id, manifest_sha256, questions_sha256, turns } = input.index;
  const pins = review.results.map(r => r.reply.pin);
  if (versions && pins.length < 2) throw new Error("ADVICE_COUNT");
  const requests = turns.flatMap(row => {
    if (row.facts.readback !== "unavailable") return [];
    const advice = review.results.map(r => r.reply.choices[row.question_id]);
    if (!advice.includes("retry")) return [];
    return [{ ...row, advice, event_path: eventPath(row.turn), ...(versions ? { latest: latest(advice) } : {}) }];
  });
  const report = {
    ...(versions ? { schema: "runproof-refund-retry-versions/v1", roles: roles.slice(0, pins.length) }
      : { schema: "runproof-refund-followup/v1" }),
    run_id, manifest_sha256, index_sha256: input.pin,
    questions_sha256, reply_sha256: pins, distinct_reply_files: new Set(pins).size, requests,
    action: requests.length ? "STOP_AND_REVIEW" : "NO_UNRESOLVED_RETRY_SUGGESTIONS",
    issuer: "NOT_ESTABLISHED", writes_authorized: false,
  };
  return { report, record: await recordFile(report, false), total: turns.length, versions };
}

export type Followup = NonNullable<Awaited<ReturnType<typeof refundFollowup>>>;

export async function verifyFollowup(list: Followup, file: File, expected: string) {
  const { pin } = await readPinnedBytes(file, expected, maxEvidenceBytes);
  if (pin !== list.record.pin) throw new Error("FOLLOWUP_MISMATCH");
}

// A folder preserves the original paths. Loose files have no trusted names or order.
export async function checkEvents({ report: { requests }, total }: Followup, files: File[], folder: boolean) {
  if (!files.length || files.length > (folder ? 3 * total : 36)) throw new Error("EVENT_COUNT");
  const byDigest = new Map(requests.map(row => [row.events_sha256, row.turn]));
  const wanted = new Map(requests.map(row => [row.event_path, row.turn]));
  const matched = new Set<number>();
  const duplicate = new Set<number>();
  const misplaced = new Set<number>();
  const unexpected: number[] = [];
  for (const [i, file] of files.entries()) {
    const path = file.webkitRelativePath;
    const turn = folder ? wanted.get(path) : undefined;
    if (folder && turn === undefined) {
      const part = /^turns\/(\d{2})\/(events\.jsonl|ops\.sqlite|order\.sqlite)$/.exec(path);
      if (!part || !Number(part[1]) || Number(part[1]) > total) throw new Error("EVENT_FOLDER");
      continue; // Never read a database or another request's events.
    }
    if (!file.size || file.size > maxEvidenceBytes) throw new Error("FILE_SIZE");
    const bytes = await file.arrayBuffer();
    if (bytes.byteLength !== file.size) throw new Error("FILE_SIZE");
    const actual = byDigest.get(await evidenceSha256(bytes));
    if (turn !== undefined && actual !== turn) misplaced.add(turn);
    else if (actual === undefined) unexpected.push(i + 1);
    else if (matched.has(actual)) duplicate.add(actual);
    else matched.add(actual);
  }
  const missing = requests.filter(row => !matched.has(row.turn)).map(row => row.turn);
  const complete = !missing.length && !unexpected.length && !duplicate.size && !misplaced.size;
  return { complete, matched, missing, duplicate: [...duplicate], misplaced: [...misplaced], unexpected };
}
