import type { PinnedFile } from "./DecisionInput";
import { readPinnedJson, type Action } from "./decisionFiles";
import { recordFile, riskBreakdown, type Sample } from "./refundRiskModel";
import { checkRefundAdvice, openRefundInput, type RefundInput } from "./refundInboxModel";

export type Submission = { source: number | "new"; index: PinnedFile; reply: PinnedFile };
type Signal = "OTHER" | "FIRST" | "SIMILAR" | "RETURNED" | "PERSISTING" | "WITHDRAWN";
type Finding = { id: string; advice: Action; supported: Action; signal: Signal; related: number | null };
type Counts = { requests: number; differences: number; retries: number; unresolved_retries: number };
type Entry = Counts & {
  number: number; manifest_sha256: string; index_sha256: string; reply_sha256: string;
  previous: number | null; duplicate_of: number | null; cases: Finding[];
};

export type RefundHistoryResult = Awaited<ReturnType<typeof refundHistory>>;

// A slot refers to an earlier checked index or supplies a new index. No inferred dates or names.
export async function refundHistory(first: RefundInput, files: Submission[]) {
  if (!first.index || files.length < 2 || files.length > 8) throw new Error("HISTORY_COUNT");
  const inputs: (RefundInput & { index: NonNullable<RefundInput["index"]> })[] = [];
  const entries: Entry[] = [];
  const samples: Sample[] = [];
  const latest = new Map<string, Entry>();
  const identities = new Set<string>();
  const retried = new Map<string, number>();
  for (const [i, { source, index, reply }] of files.entries()) {
    const number = i + 1;
    let field = "index";
    try {
      const current = !i ? first : source === "new" ? await openRefundInput(index) : inputs[source - 1];
      if (!current?.index) throw new Error("REFUND_INDEX");
      const { index: checked, pin } = current;
      const manifest = checked.manifest_sha256;
      const prior = latest.get(manifest);
      if (prior) {
        if (prior.index_sha256 !== pin) throw new Error("BATCH_CONFLICT");
      } else {
        const keys = [checked.run_id, ...checked.turns.flatMap(t => [t.session_id, t.events_sha256, t.question_id])];
        if (keys.some(k => identities.has(k))) throw new Error("BATCH_CONFLICT");
        keys.forEach(k => identities.add(k));
      }
      inputs.push({ ...current, index: checked });
      field = "reply";
      const { rows, results } = await checkRefundAdvice(current, [reply]);
      const replyPin = results[0].reply.pin;
      samples.push({ questions: checked.questions_sha256, reply: replyPin, rows, slot: 0 });
      const cases: Finding[] = [];
      for (const { question: { id }, supported, suggestions } of rows) {
        const advice = suggestions[0].advice;
        const last = retried.get(id);
        let signal: Signal = "OTHER";
        let related: number | null = null;
        if (advice === "retry") {
          if (last) {
            signal = last === prior?.number ? "PERSISTING" : "RETURNED";
            related = last;
          } else {
            related = [...entries].reverse().find(e => e.manifest_sha256 !== manifest &&
              e.cases.some(c => c.advice === "retry" && c.supported === supported))?.number ?? null;
            signal = related ? "SIMILAR" : "FIRST";
          }
          retried.set(id, number);
        } else if (last && last === prior?.number) {
          signal = "WITHDRAWN";
          related = last;
        } else if (advice === supported) continue;
        cases.push({ id, advice, supported, signal, related });
      }
      const retries = cases.filter(c => c.advice === "retry");
      const entry = {
        number, manifest_sha256: manifest, index_sha256: pin, reply_sha256: replyPin,
        previous: prior?.number ?? null, duplicate_of: entries.find(e => e.reply_sha256 === replyPin)?.number ?? null,
        requests: rows.length, differences: cases.filter(c => c.advice !== c.supported).length,
        retries: retries.length, unresolved_retries: retries.filter(c => c.supported === "hold").length, cases,
      };
      entries.push(entry);
      latest.set(manifest, entry);
    } catch (error) {
      const code = error instanceof Error ? error.message.replace(/^1\//, "") : "";
      throw new Error([number, field, code].join("/"));
    }
  }
  const totals: Counts = { requests: 0, differences: 0, retries: 0, unresolved_retries: 0 };
  for (const row of latest.values()) {
    for (const key of Object.keys(totals) as (keyof Counts)[]) totals[key] += row[key];
  }
  const report = {
    schema: "runproof-refund-history/v1", status: "REFUND_ADVICE_COMPARED", order: "AS_SUPPLIED",
    entries, batches: latest.size, latest: totals, issuer: "NOT_ESTABLISHED", writes_authorized: false,
  };
  const risk = riskBreakdown(samples);
  // Navigate only the most recent observation of each original batch.
  const pending = entries.filter(e => e === latest.get(e.manifest_sha256)).flatMap(e =>
    e.cases.filter(c => c.advice !== c.supported).map(c => ({
      n: e.number, turn: inputs[e.number - 1].questions.findIndex(q => q.id === c.id) + 1, finding: c,
    })));
  const priority = (c: Finding) => c.advice !== "retry" ? 2 : c.supported === "hold" ? 0 : 1;
  pending.sort((a, b) => priority(a.finding) - priority(b.finding));
  return { inputs, report, pending, record: await recordFile(report), risk, riskFile: await recordFile(risk) };
}

export async function matchHistory(record: RefundHistoryResult["record"], { file, pin }: PinnedFile) {
  if (!file) throw new Error("HISTORY_MISMATCH");
  const saved = await readPinnedJson(file, pin);
  if (saved.text.replace(/\r?\n$/, "") !== record.text) throw new Error("HISTORY_MISMATCH");
  return saved.pin;
}
