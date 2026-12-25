import { sha, type Label } from "./inquiryTicket";
import { download } from "./ShiftEvidence";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import { envelope, maxBatch, requireMatch, type Batch, type Result, type Shift, type ShiftInput } from "./shiftFiles";
import { term } from "./shiftWords";

type Group = { batch: string; register: string; registered: number; pending: number };
type Split = {
  format: string; request_sha256: string; batches: [Group, Group];
  prior_pending: number; pending: number; waiting: string[]; missing: string[];
  status: "INCOMPLETE" | "REVIEW" | "CHECKED";
  positions: { before: string; after: string | null }[];
  cases: { key: string; status: string; files: string[]; findings: { code: string; at: string[] }[] }[];
  changes: { key: string; before: string; after: string; new: string[]; cleared: string[] }[];
  writes_authorized: false; issuer_verified: false; provider_requests: 0;
};
export type SplitView = { record: Split; raw: string; pin: string; supplement: string; order: string };

export async function checkedSplit(data: Shift, body: ShiftInput, payload: unknown): Promise<SplitView> {
  const reply = await envelope(body, payload) as Result & { record: string; record_pin: string; supplement: string };
  requireMatch(body.op === "shift_split_evidence" && body.order && reply.pin === data.pin && reply.register_pin === data.scopePin
    && typeof reply.record === "string" && await sha(reply.record) === reply.record_pin
    && typeof reply.supplement === "string" && reply.supplement.length <= maxBatch);
  const record = JSON.parse(reply.record) as Split;
  const parsed = JSON.parse(reply.supplement) as Batch;
  const packets = parsed.packets.map(p => JSON.stringify(p));
  const offered = new Set(body.files);
  requireMatch(record.format === "runproof-shift-split-supplement/v1" && record.request_sha256 === body.order_pin
    && record.writes_authorized === false && record.provider_requests === 0 && record.issuer_verified === false
    && record.batches.length === 2 && record.prior_pending === data.report.pending
    && record.batches[0].batch === data.pin && record.batches[0].register === data.scopePin
    && record.batches[0].registered === data.packets.length
    && record.batches[1].batch === await sha(reply.supplement) && record.batches[1].register === await sha(JSON.stringify(parsed.register))
    && parsed.format === "runproof-shift/v1" && parsed.register.tickets.length === offered.size
    && parsed.report.missing.length === 0 && record.missing.length === 0
    && record.batches[1].registered === packets.length && packets.every(p => offered.delete(p)) && offered.size === 0);
  for (const [i, raw] of packets.entries()) requireMatch(await sha(raw) === parsed.register.tickets[i]);

  const order = JSON.parse(body.order) as { cases: { tickets: { slot: number }[] }[] };
  const targets = new Set(order.cases.flatMap(c => c.tickets.map(t => "1." + t.slot)));
  const references = new Set(parsed.packets.map((_, i) => "2." + (i + 1)));
  requireMatch(record.positions.length === targets.size);
  for (const row of record.positions) {
    requireMatch(targets.delete(row.before));
    if (row.after !== null) {
      requireMatch(references.delete(row.after));
      const old = data.packets[Number(row.before.split(".")[1]) - 1]!;
      const newer = parsed.packets[Number(row.after.split(".")[1]) - 1]!;
      requireMatch(newer.entries.length > old.entries.length &&
        JSON.stringify(newer.entries.slice(0, old.entries.length)) === JSON.stringify(old.entries));
    }
  }
  requireMatch(!targets.size && !references.size
    && JSON.stringify(record.waiting) === JSON.stringify(record.positions.filter(p => p.after === null).map(p => p.before))
    && record.pending === record.cases.filter(c => c.status === "manual_review").length
    && record.status === (record.waiting.length ? "INCOMPLETE" : record.pending ? "REVIEW" : "CHECKED"));
  return { record, raw: reply.record, pin: reply.record_pin, supplement: reply.supplement, order: body.order };
}

export function ShiftSplit({ data, value, l }: { data: Shift; value: SplitView; l: Label }) {
  const { record, pin } = value;
  const follow = record.batches[1];
  const name = (kind: string, hash: string) => ".local/received/runproof-" + kind + "-" + hash.slice(0, 10) + ".json";
  const files = [
    ["batch", data.raw, data.pin, l("原交接包", "Original batch")],
    ["request", value.order, record.request_sha256, l("索取单", "Evidence request")],
    ["supplement", value.supplement, follow.batch, l("补件包", "Supplement batch")],
    ["split", value.raw, pin, l("复核记录", "Verification record")],
  ];
  const command = [
    "python -E -S -B -X utf8 -m demo.shift split-evidence",
    "--batch", name("batch", data.pin), data.pin, "--register-pin", data.scopePin,
    "--request", name("request", record.request_sha256), record.request_sha256,
    "--supplement", name("supplement", follow.batch), follow.batch, follow.register,
    "--verify", name("split", pin), pin,
  ].join(" ");
  return <section className="sh-outcome sh-split">
    <div role="status" className="sh-scope-status" data-open={record.status !== "CHECKED"}>
      <strong>{l("两包合计待查", "Holds across both batches")} {record.pending}</strong>
      <span>{l("补件前待查", "Earlier holds")} {record.prior_pending}</span>
      <span>{l("原包", "Original batch")} {data.packets.length} · {l("补件包", "Supplement batch")} {follow.registered}</span>
      <span>{l("索取位置尚未补齐", "Requested positions still missing")} {record.waiting.length}</span>
    </div>
    <ul>{record.positions.map(row => <li key={row.before}>{row.before} → {row.after ?? l("仍缺", "Still missing")}</li>)}</ul>
    {record.changes.map(row => {
      const findings = record.cases.find(c => c.key === row.key)?.findings ?? [];
      return <details key={row.key} open={row.after === "manual_review"}>
        <summary><bdi>{row.key}</bdi> · {term(row.after === "manual_review"
          ? row.before === "manual_review" ? "STILL_HELD" : "NEW_HOLD" : "RESOLVED_LOCALLY", l)}</summary>
        <ul>{findings.map(f => <li key={f.code}>{term(f.code, l)} · {f.at.join(" / ")}</li>)}</ul>
      </details>;
    })}
    <details className="sh-export">
      <summary>{l("下载两包和核对记录", "Download both batches and the record")}</summary>
      <p>{l("保留文件名，放到源码目录的 .local/received。先对照另行保存的指纹，再运行命令。",
        "Keep the file names under .local/received at the source root. Check the separately saved digests, then run the command.")}</p>
      <div className="sh-actions">{files.map(([kind, raw, hash, label]) =>
        <button key={kind} type="button" data-split-file={kind} onClick={() => download(raw, kind, hash)}>{label}</button>)}</div>
      <p>SHA-256 <code data-pin="split">{pin}</code></p>
      <CopyVerificationCommand label={l} copyLabel={l("复制复核命令", "Copy verification command")} previewAfterButton command={command} />
    </details>
  </section>;
}
