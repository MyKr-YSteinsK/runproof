import { prepareFollowUps } from "./ConfigFollowUps";
import { parseConfigSaveHandoff } from "./configSaveHandoff";
import { readFile } from "./configReceipt";
import { comparisonBody, verifyConfigBody } from "./configVerifier";
import { comparisonArchive } from "./reviewArchive";
import { readDifference } from "./reviewDifference";
import { loadExercise } from "./seriesPractice";

// Pinned by the independent review_practice exercise. No saved verdict is rendered.
const pins = {
  a: "87955acaa1ffe704b152701cadb035062fb1c6b009d4416aa5bdfb76f1f84c4c",
  b: "8b23f05ec1f094e62701017a262683c71e55734c3cf176a060d7a03d3e7823f9",
  report: "3da42c8948fb79e80af7435fb98509118370b306e9bd7724f559c7fc5b2e3247",
};

export async function loadConfigExercise() {
  const { series, file, inventory } = await loadExercise();
  const row = series.rows.find(item => item.tool === "inspect_config_save" && item.request === "CHECKOUT-71");
  if (!inventory || !row) throw new Error("MISSING_EXERCISE");
  const members: Record<string, string> = JSON.parse(await file.text()).files;
  async function open(name: string, pin: unknown) {
    if (typeof pin !== "string" || !Object.hasOwn(members, pin)) throw new Error("MISSING_MEMBER");
    const bytes = Uint8Array.from(atob(members[pin]), ch => ch.charCodeAt(0));
    const input = await readFile(new File([bytes], name));
    if (input.sha256 !== pin) throw new Error("CHANGED_MEMBER");
    return input;
  }

  // Recombine four originals from the fixed kit. The exercise order is deliberate.
  const [first, middle, last] = row.batches;
  const [handoff, intent, rolled, saved] = await Promise.all([
    open("handoff.txt", middle?.evidence.handoffSha256), open("intent.json", middle?.evidence.intentSha256),
    open("follow-up-1.json", last?.evidence.snapshotSha256), open("follow-up-2.json", first?.evidence.snapshotSha256),
  ]);
  const text = new TextDecoder().decode(handoff.bytes);
  const note = parseConfigSaveHandoff(text);
  if (!note || note.requestNumber !== row.request || note.intentSha256 !== intent.sha256 || note.snapshotSha256) {
    throw new Error("INVALID_EXERCISE");
  }

  const verify = async (signal: AbortSignal) => {
    const group = async (steps: typeof saved[], expected: string) => {
      const body = JSON.stringify({ handoff: text, intent: intent.encoded,
        followUps: steps.map(file => ({ sha256: file.sha256, bytes: file.encoded })) });
      const reply = await verifyConfigBody(body, signal);
      const result = await prepareFollowUps(reply, note, steps.map(file => file.sha256));
      if (result.file?.sha256 !== expected) throw new Error("CHANGED_RECORD");
      const record = await readFile(new File([result.file.bytes], "record.json"));
      return [record, handoff, intent, ...new Map(steps.map(file => [file.sha256, file])).values()];
    };
    const a = await group([rolled, saved], pins.a);
    const b = await group([saved, saved], pins.b);
    const body = comparisonBody(handoff.sha256, pins.a, pins.b, a, b);
    const reply = await verifyConfigBody(body, signal);
    const result = await readDifference(reply, handoff.sha256, pins.a, pins.b, a, b);
    signal.throwIfAborted();
    if (result.file.sha256 !== pins.report) throw new Error("CHANGED_COMPARISON");
    const archive = comparisonArchive(a, b, { handoff: handoff.sha256, record: pins.a }, pins.b, result.file);
    return { ...result, archive, matched: false, names: archive.names };
  };
  return { request: note.requestNumber, latest: saved.sha256, verify };
}

export type ConfigExercise = Awaited<ReturnType<typeof loadConfigExercise>>;
