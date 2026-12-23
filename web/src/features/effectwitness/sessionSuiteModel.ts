import { isHash, record } from "./batchReportModel";
import { canonicalJson } from "./canonicalJson";
import { evidenceSha256 } from "./productLocalApi";
import { receiveSessionFolder } from "./sessionFolderModel";
import { changes, maxAnswers, previewAnswer, sessionDecisions, type Answer, type Sheet } from "./sessionRegressionModel";

const maxCases = 16;
const maxBytes = 128 * 1024;
const label = (id: unknown): id is string => typeof id === "string" && /^[a-z0-9][a-z0-9_-]{0,31}$/.test(id)
  && !/^(con|prn|aux|nul|com[1-9]|lpt[1-9])$/.test(id);

type Case = { id: string; before: string; review: string; scope: string };

export async function readSuite(file: Blob, expected: string): Promise<Case[]> {
  if (!isHash(expected) || !file.size || file.size > 8192) throw Error("REGISTRY");
  const bytes = await file.arrayBuffer();
  if (bytes.byteLength !== file.size || await evidenceSha256(bytes) !== expected) throw Error("REGISTRY");
  const text = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(bytes);
  const value: unknown = JSON.parse(text);
  if (!record(value) || value.schema !== "runproof.session-suite/v1" || !Array.isArray(value.cases)
    || !value.cases.length || value.cases.length > maxCases) throw Error("REGISTRY");
  const cases: Case[] = [];
  for (const row of value.cases as unknown[]) {
    if (!record(row) || !label(row.id) || !isHash(row.before) || !isHash(row.review) || !isHash(row.scope)
      || new Set([row.before, row.review, row.scope]).size !== 3
      || cases.some(c => c.id === row.id || (c.before === row.before && c.review === row.review && c.scope === row.scope))) {
      throw Error("REGISTRY");
    }
    cases.push({ id: row.id, before: row.before, review: row.review, scope: row.scope });
  }
  if (text !== canonicalJson({ schema: value.schema, cases }) + "\n") throw Error("REGISTRY");
  return cases;
}

function layout(files: File[], cases: Case[], versions: string[]) {
  const evidence = new Map(cases.map(row => [row.id, [] as File[]]));
  const answers = new Map<string, File>();
  const root = files[0]?.webkitRelativePath?.split("/")[0];
  if (!root || files.length > maxCases * (35 + maxAnswers)) throw Error("LAYOUT");
  for (const file of files) {
    const path = file.webkitRelativePath.split("/");
    const [parent, kind, id, name] = path;
    if (path.length !== 4 || parent !== root || name !== file.name) throw Error("LAYOUT");
    if (kind === "evidence" && evidence.has(id)) {
      evidence.get(id)!.push(file);
    } else if (kind === "answers" && versions.includes(id) && cases.some(c => name === c.id + ".json")) {
      const key = id + "/" + name;
      if (answers.has(key)) throw Error("LAYOUT");
      answers.set(key, file);
    } else throw Error("LAYOUT");
  }
  return { evidence, answers };
}

async function expectedSheet(files: File[], row: Case) {
  if (!files.length || files.length > 35 || files.some(f => f.size > maxBytes)) return;
  try {
    // The parent and case directory were checked above. Reuse the flat-folder preview.
    const flat = files.map(f => new File([f], f.name));
    const pins = "before=" + row.before + " review=" + row.review + " scope=" + row.scope;
    const result = await receiveSessionFolder(flat, pins);
    if (result.ok) return sessionDecisions(result.before.value, result.after.value, result.scope.value);
  } catch { return; }
}

export const statuses = ["MATCH", "DIFFERENCES", "MISSING_ANSWER", "INVALID_ANSWER", "INVALID_EVIDENCE"] as const;
type Status = typeof statuses[number];
type Cell = { status: Status; pin: string | null; answer?: Answer; delta?: ReturnType<typeof changes> };

async function grade(file: File | undefined, sheet: Sheet | undefined, previous?: Answer): Promise<Cell> {
  const invalid = sheet ? "INVALID_ANSWER" : "INVALID_EVIDENCE";
  if (!file) return { status: sheet ? "MISSING_ANSWER" : invalid, pin: null };
  let pin = "UNREADABLE";
  try {
    if (file.size > maxBytes) return { status: invalid, pin };
    const raw = await file.arrayBuffer();
    if (raw.byteLength !== file.size) return { status: invalid, pin };
    pin = await evidenceSha256(raw);
    if (!sheet) return { status: invalid, pin };
    const answer = await previewAnswer(new File([raw], file.name), sheet);
    return { status: answer.issues.length ? "DIFFERENCES" : "MATCH", pin, answer,
      delta: previous && changes(previous, answer) };
  } catch { return { status: invalid, pin }; }
}

function versionNames(order: string) {
  const versions = order.trim().split(/\s+/);
  if (!versions.every(label) || versions.length > maxAnswers || new Set(versions).size !== versions.length) {
    throw Error("VERSIONS");
  }
  return versions;
}

export async function examInputs(registry: Blob, digest: string, order: string, files: File[]) {
  const pin = digest.trim().toLowerCase();
  const cases = await readSuite(registry, pin);
  const versions = files.length || order.trim() ? versionNames(order) : [];
  if (files.length !== versions.length) throw Error("REPLIES");
  const replies = [];
  for (const version of versions) {
    const file = files.find(f => f.name === version + ".json");
    if (!file || !file.size || file.size > 512 * 1024) throw Error("REPLIES");
    const bytes = await file.arrayBuffer();
    if (bytes.byteLength !== file.size) throw Error("REPLIES");
    replies.push({ version, hash: await evidenceSha256(bytes) });
  }
  return { pin, count: cases.length, replies };
}

export type Exam = Awaited<ReturnType<typeof examInputs>>;

export function examCommand({ pin, replies }: Exam, zh: boolean, refundAudit = false, reportPin?: string) {
  if (!isHash(pin) || replies.length > maxAnswers || replies.some(r => !label(r.version) || !isHash(r.hash))) return;
  const grade = replies.length > 0;
  if (refundAudit && !grade) return;
  if (reportPin !== undefined && (!refundAudit || !isHash(reportPin))) return;
  const action = refundAudit ? "session_readback audit --include-config --holds" : grade ? "session_exam grade" : "session_exam prepare";
  const paths = [
    ["suite", zh ? "登记文件" : "Registry file"],
    ["evidence", zh ? "原件目录 evidence" : "Evidence folder"],
    ...replies.map((r, i) => ["reply" + i, r.version + ".json"]),
    ["output", reportPin ? (zh ? "收到的私有报告 JSON 路径" : "Received private JSON report") : grade ? (zh ? ".local 下的新报告 JSON 路径" : "New JSON report under .local")
      : (zh ? ".local 下的新发题目录" : "New exam directory under .local")],
  ];
  return promptPaths(paths, "& $py -E -S -B -X utf8 -m integrations.openjiuwen." + action
      + " $suite '" + pin + "' $evidence"
      + replies.map((r, i) => " --reply " + r.version + " $reply" + i + " '" + r.hash + "'").join("")
      + (reportPin ? " --verify $output '" + reportPin + "'" : " --output $output")
      + (grade ? " --summary " + (zh ? "zh-CN" : "en-US") : ""));
}

function promptPaths(paths: string[][], command: string) {
  return [
    ...paths.map(([name, prompt]) => "$" + name + " = Read-Host '" + prompt + "'"),
    "if (" + paths.map(([name]) => "[string]::IsNullOrWhiteSpace($" + name + ")").join(" -or ") + ") { throw 'Paths required' }",
    command,
  ].join("\n");
}

export function feedbackCommand({ pin, replies }: Exam, zh: boolean, digest = "") {
  const [first, revision] = replies;
  const feedback = digest.trim().toLowerCase();
  if (!isHash(pin) || !first || replies.length > 2 || replies.some(r => !label(r.version) || !isHash(r.hash))
    || (revision && (!isHash(feedback) || revision.version === first.version))) return;
  const paths = [
    ["suite", zh ? "登记文件" : "Registry file"],
    ["evidence", zh ? "原件目录 evidence" : "Evidence folder"],
    ["first", (zh ? "首卷 " : "First reply ") + first.version + ".json"],
  ];
  if (revision) paths.push(["feedback", zh ? "原反馈文件" : "Original feedback"],
    ["revision", (zh ? "修订卷 " : "Revised reply ") + revision.version + ".json"]);
  paths.push(["output", revision ? (zh ? ".local 下的新私有报告 JSON" : "New private report JSON under .local")
    : (zh ? ".local 下的新反馈 JSON" : "New feedback JSON under .local")]);
  return promptPaths(paths, "& $py -E -S -B -X utf8 -m integrations.openjiuwen.session_feedback "
    + (revision ? "retest" : "issue") + " $suite '" + pin + "' $evidence --first $first '" + first.hash + "'"
    + (revision ? " --feedback $feedback '" + feedback + "' --revision $revision '" + revision.hash
      + "' --summary " + (zh ? "zh-CN" : "en-US") : "") + " --output $output");
}

export function transferCommand(exam: Exam, zh: boolean, later: string, answer: string, feedback: string) {
  const [first, revision] = exam.replies;
  if (!first || !feedbackCommand(exam, zh, feedback)) return;
  const [registry, submitted, notice] = [later, answer, feedback].map(v => v.trim().toLowerCase());
  if (!isHash(registry) || !isHash(submitted)) return;
  const paths = [
    ["suite", zh ? "前卷登记文件" : "Original registry"],
    ["evidence", zh ? "前卷原件目录 evidence" : "Original evidence folder"],
    ["first", (zh ? "首卷 " : "First reply ") + first.version + ".json"],
  ];
  if (revision) paths.push(["feedback", zh ? "原反馈文件" : "Original feedback"],
    ["revision", (zh ? "修订卷 " : "Revision ") + revision.version + ".json"]);
  paths.push(["later", zh ? "后卷登记文件" : "Later registry"],
    ["sources", zh ? "后卷原件目录 evidence" : "Later evidence folder"],
    ["answer", zh ? "后卷答卷" : "Later reply"],
    ["output", zh ? ".local 下的新私有报告 JSON" : "New private JSON report under .local"]);
  return promptPaths(paths, "& $py -E -S -B -X utf8 -m integrations.openjiuwen.session_transfer compare"
    + " --base $suite '" + exam.pin + "' $evidence --first $first '" + first.hash + "'"
    + (revision ? " --feedback $feedback '" + notice + "' --revision $revision '" + revision.hash + "'" : "")
    + " --later $later '" + registry + "' $sources --answer $answer '" + submitted + "'"
    + " --output $output --summary " + (zh ? "zh-CN" : "en-US"));
}

export async function previewSuite(file: Blob, digest: string, order: string, files: File[]) {
  const pin = digest.trim().toLowerCase();
  const cases = await readSuite(file, pin);
  const versions = versionNames(order);
  const { evidence, answers } = layout(files, cases, versions);
  const rows: { id: string; hold: boolean | undefined; cells: Cell[] }[] = [];
  const inventory = [];
  for (const row of cases) {
    const sheet = await expectedSheet(evidence.get(row.id)!, row);
    const cells: Cell[] = [];
    for (const version of versions) {
      const cell = await grade(answers.get(version + "/" + row.id + ".json"), sheet, cells.at(-1)?.answer);
      cells.push(cell);
      inventory.push([row.id, version, cell.pin]);
    }
    rows.push({ id: row.id, hold: sheet?.group.manual, cells });
  }
  const totals = versions.map((name, index) => {
    const cells = rows.map(row => row.cells[index]);
    const counts = statuses.map(status => cells.filter(cell => cell.status === status).length);
    const deltas = cells.flatMap(cell => cell.delta ? [cell.delta] : []);
    return { name, counts, compared: deltas.length, introduced: deltas.flatMap(d => d.introduced).length,
      resolved: deltas.flatMap(d => d.resolved).length };
  });
  return { rows, totals, pin, inventory: await evidenceSha256(new TextEncoder().encode(canonicalJson(inventory)).buffer) };
}

export type Suite = Awaited<ReturnType<typeof previewSuite>>;

export function suiteCommand(suite: Suite, zh: boolean) {
  const versions = suite.totals.map(t => t.name);
  if (!isHash(suite.pin) || !isHash(suite.inventory) || !versions.every(label)) return;
  return [
    "$suite = Read-Host '" + (zh ? "测试集登记文件" : "Suite registry file") + "'",
    "$folder = Read-Host '" + (zh ? "包含 evidence 和 answers 的目录" : "Folder containing evidence and answers") + "'",
    "if ([string]::IsNullOrWhiteSpace($suite) -or [string]::IsNullOrWhiteSpace($folder)) { throw 'Paths required' }",
    "& $py -E -S -B -X utf8 -m integrations.openjiuwen.session_suite run $suite '" + suite.pin + "' $folder --versions "
      + versions.join(" ") + " --inventory '" + suite.inventory + "' --summary " + (zh ? "zh-CN" : "en-US"),
  ].join("\n");
}
