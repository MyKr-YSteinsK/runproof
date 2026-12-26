import { pinPattern, sha, type Label } from "./inquiryTicket";
import { download, Point } from "./ShiftEvidence";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import { checkGroupedCases, pointAt, type CrossBatchCase } from "./coverageModel";
import { envelope, maxBatch, requestText, requireMatch, type Batch, type Result, type Shift, type ShiftInput } from "./shiftFiles";
import { splitRecordFormat } from "./shiftResumeFiles";
import { term } from "./shiftWords";

type Group = { batch: string; register: string; registered: number; pending: number };
type Split = {
  format: string; request_sha256: string; batches: [Group, Group];
  prior_pending: number; pending: number; waiting: string[]; missing: string[];
  status: "INCOMPLETE" | "REVIEW" | "CHECKED";
  positions: { before: string; after: string | null }[];
  cases: CrossBatchCase[];
  changes: { key: string; before: string; after: string; new: string[]; cleared: string[] }[];
  writes_authorized: false; issuer_verified: false; provider_requests: 0;
};
type Resume = {
  previous_record_sha256: string; previous_pending: number; retained: string[];
  added: string[]; advanced: string[]; copies_ignored: number;
};
export type SplitView = {
  record: Split; raw: string; pin: string; supplement: string; supplementBatch: Batch; order: string; resumed?: Resume;
};

function ticketsByPosition(record: Split, batch: Batch) {
  return new Map(record.positions.flatMap(row => row.after
    ? [[row.before, batch.packets[Number(row.after.split(".")[1]) - 1]!] as const] : []));
}

export class SplitRevisionConflict extends Error {
  constructor(readonly position: string, readonly candidates: string[], readonly stale: boolean,
    readonly accepted?: { raw: string; pin: string }) {
    super("Supplement revision conflict");
  }
}

type RevisionRejection = {
  status?: string; reason?: string; position?: string; request_sha256?: string; writes_authorized?: boolean;
  candidate_ticket_sha256s?: string[]; accepted_ticket_sha256?: string | null;
};

async function checkRevisionConflict(body: ShiftInput, reply: RevisionRejection) {
  const { position, candidate_ticket_sha256s: candidates, accepted_ticket_sha256: pin } = reply;
  requireMatch(typeof position === "string" && /^1\.(?:[1-9]|1\d|2[0-4])$/.test(position)
    && reply.writes_authorized === false && reply.request_sha256 === await sha(requestText(body))
    && Array.isArray(candidates) && (candidates.length === 1 || candidates.length === 2)
    && new Set(candidates).size === candidates.length && candidates.every(p => body.pins?.includes(p))
    && body.prior_record && body.prior && await sha(body.prior_record) === body.prior_record_pin);
  const earlier = JSON.parse(body.prior_record) as Split;
  const batch = JSON.parse(body.prior) as Batch;
  requireMatch(earlier.batches[1].batch === await sha(body.prior));
  const ticket = ticketsByPosition(earlier, batch).get(position);
  const raw = ticket ? JSON.stringify(ticket) : undefined;
  requireMatch(raw ? typeof pin === "string" && pinPattern.test(pin) && await sha(raw) === pin
    : pin === null && candidates.length === 2);
  return new SplitRevisionConflict(position, candidates, reply.reason === "SPLIT_STALE_REVISION",
    raw && pin ? {raw, pin} : undefined);
}

async function checkResume(body: ShiftInput, record: Split, batch: Batch, progress: Resume | undefined) {
  requireMatch(body.prior && body.prior_record && body.files && progress && await sha(body.prior_record) === body.prior_record_pin);
  const earlier = JSON.parse(body.prior_record) as Split;
  const old = JSON.parse(body.prior) as Batch;
  requireMatch(earlier.batches[1].batch === await sha(body.prior)
    && earlier.batches[0].batch === record.batches[0].batch && earlier.request_sha256 === record.request_sha256
    && progress.previous_record_sha256 === body.prior_record_pin && progress.previous_pending === earlier.pending);
  const before = ticketsByPosition(earlier, old), after = ticketsByPosition(record, batch);
  const incoming = new Set(body.files);
  const added: string[] = [], retained: string[] = [], advanced: string[] = [];
  for (const [where, packet] of after) {
    const oldTicket = before.get(where), now = JSON.stringify(packet);
    if (oldTicket && JSON.stringify(oldTicket) === now) {
      retained.push(where);
      incoming.delete(now);
      continue;
    }
    requireMatch(incoming.delete(now));
    if (oldTicket) {
      requireMatch(packet.entries.length > oldTicket.entries.length &&
        JSON.stringify(packet.entries.slice(0, oldTicket.entries.length)) === JSON.stringify(oldTicket.entries));
      advanced.push(where);
    } else added.push(where);
  }
  requireMatch(!incoming.size && before.size === retained.length + advanced.length
    && body.files.length - added.length - advanced.length === progress.copies_ignored
    && JSON.stringify([retained, added, advanced]) === JSON.stringify([progress.retained, progress.added, progress.advanced]));
}

export async function checkedSplit(data: Shift, body: ShiftInput, payload: unknown): Promise<SplitView> {
  const failure = payload as RevisionRejection;
  if (body.op === "shift_resume_split" && failure?.status === "REJECTED"
      && ["SPLIT_STALE_REVISION", "SPLIT_REVISION_BRANCH"].includes(failure.reason ?? ""))
    throw await checkRevisionConflict(body, failure);
  const reply = await envelope(body, payload) as Result & { record: string; record_pin: string; supplement: string; resumed?: Resume };
  const resuming = body.op === "shift_resume_split";
  requireMatch((body.op === "shift_split_evidence" || resuming) && body.order && reply.pin === data.pin && reply.register_pin === data.scopePin
    && typeof reply.record === "string" && await sha(reply.record) === reply.record_pin
    && typeof reply.supplement === "string" && reply.supplement.length <= maxBatch);
  const record = JSON.parse(reply.record) as Split;
  const parsed = JSON.parse(reply.supplement) as Batch;
  const packets = parsed.packets.map(p => JSON.stringify(p));
  const offered = new Set(body.files);
  requireMatch(record.format === splitRecordFormat && record.request_sha256 === body.order_pin
    && record.writes_authorized === false && record.provider_requests === 0 && record.issuer_verified === false
    && record.batches.length === 2 && record.prior_pending === data.report.pending
    && record.batches[0].batch === data.pin && record.batches[0].register === data.scopePin
    && record.batches[0].registered === data.packets.length && record.batches[0].pending === data.report.pending
    && record.batches[1].batch === await sha(reply.supplement) && record.batches[1].register === await sha(JSON.stringify(parsed.register))
    && parsed.format === "runproof-shift/v1" && parsed.register.tickets.length === packets.length
    && parsed.report.missing.length === 0 && record.missing.length === 0
    && record.batches[1].registered === packets.length && record.batches[1].pending === parsed.report.pending);
  if (resuming) await checkResume(body, record, parsed, reply.resumed);
  else requireMatch(!reply.resumed && packets.length === offered.size && packets.every(p => offered.delete(p)));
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
  const groups = [data, parsed];
  const owners = new Map<string, string>();
  const seen = new Set<string>();
  for (const [group, batch] of groups.entries()) {
    for (const [slot, packet] of batch.packets.entries()) {
      const ticketPin = batch.register.tickets[slot];
      if (!packet || seen.has(ticketPin)) continue;
      seen.add(ticketPin);
      const { kind, id } = packet.entries.at(-1)!.source.request;
      owners.set((group + 1) + "." + (slot + 1), kind + ":" + id);
    }
  }
  const earlierHolds = new Set(data.report.cases.filter(c => c.status === "manual_review").map(c => c.key));
  checkGroupedCases(record.cases, groups, owners, earlierHolds);
  requireMatch(!targets.size && !references.size
    && JSON.stringify(record.waiting) === JSON.stringify(record.positions.filter(p => p.after === null).map(p => p.before))
    && record.pending === record.cases.filter(c => c.status === "manual_review").length
    && record.status === (record.waiting.length ? "INCOMPLETE" : record.pending ? "REVIEW" : "CHECKED"));
  return { record, raw: reply.record, pin: reply.record_pin, supplement: reply.supplement, supplementBatch: parsed, order: body.order,
    resumed: reply.resumed };
}

export function RevisionConflictNotice({ conflict, l }: { conflict: SplitRevisionConflict; l: Label }) {
  const { accepted, candidates, position, stale } = conflict;
  const summary = candidates.length === 2
    ? l("本次为同一工单提交了两份不同修订。", "Two different revisions were submitted for this ticket.")
    : stale ? l("选中了上一班已经替换的旧版本。", "This revision predates the earlier accepted one.")
    : l("新件从另一个版本分出，无法直接续接。", "The new ticket follows a different branch and cannot be appended.");
  return <div className="sh-outcome sh-file">
    <p role="alert">{position} · {summary} {l("本次未接收新件。", "No new tickets were accepted.")}</p>
    {accepted ? <>
      <p>{l("上一班已收的修订 SHA-256", "Earlier accepted ticket SHA-256")}
        <code data-pin="accepted-revision">{accepted.pin}</code></p>
      <button type="button" onClick={() => download(accepted.raw, "accepted-ticket", accepted.pin)}>
        {l("下载上一班已收工单", "Download earlier accepted ticket")}</button>
      <p>{l("保留各份文件。请核对新增材料，由保管人沿已收工单追加一版，再只提交那一份修订。",
        "Keep the files. Verify the new evidence, then have its custodian append it to the accepted ticket and submit that single revision.")}</p>
    </> : <p>{l("上一班尚未收过这笔的修订。请保留两份，由保管人核对材料后，从原工单追加一份修订。",
      "No revision of this ticket was accepted earlier. Keep both and ask the custodian to verify the evidence and append one revision to the original.")}</p>}
    <p>{l("本次冲突文件 SHA-256", "Conflicting input SHA-256")}
      {candidates.map(pin => <code key={pin} data-pin="revision-candidate">{pin}</code>)}</p>
  </div>;
}

export function ShiftSplit({ data, value, l }: { data: Shift; value: SplitView; l: Label }) {
  const { record, pin } = value;
  const follow = record.batches[1];
  const groups = [data, value.supplementBatch];
  const held = record.cases.filter(row => row.status === "manual_review")
    .sort((a, b) => Number(b.new_hold) - Number(a.new_hold));
  const resolved = record.changes.filter(row => row.after !== "manual_review");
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
    {value.resumed && <ul>
      <li>{l("从上一班保留", "Retained from earlier shift")} · {value.resumed.retained.join(" / ") || "—"}</li>
      <li>{l("本次首次收到", "First received now")} · {value.resumed.added.join(" / ") || "—"}</li>
      {!!value.resumed.advanced.length && <li>{l("接续到更新的修订", "Advanced to a newer revision")} · {value.resumed.advanced.join(" / ")}</li>}
      {!!value.resumed.copies_ignored && <li>{l("已忽略相同副本", "Identical copies ignored")} · {value.resumed.copies_ignored}</li>}
    </ul>}
    <ul>{record.positions.map(row => <li key={row.before}>{row.before} → {row.after ?? l("仍缺", "Still missing")}</li>)}</ul>
    {!!held.length && <section className="sh-split-holds">
      <h4>{l("逐笔核对待办", "Review each hold")}</h4>
      <p>{l("暂缓再次写入。展开请求查看依据，位置依次为包号、工单号、版本和字段。",
        "Keep further writes on hold. Open a request to see its evidence by batch, ticket, revision and field.")}</p>
      {held.map(row => <details key={row.key} className="sh-cross" data-split-hold={row.key}>
        <summary>{term(row.new_hold ? "NEW_HOLD" : "STILL_HELD", l)} · <bdi>{row.key}</bdi></summary>
        {row.findings.map(f => <div key={f.code} data-finding={f.code}>
          <strong>{term(f.code, l)}</strong>
          <div className="sh-points">{f.at.map(at => {
            const where = pointAt(groups, at);
            return <Point key={at} group={where.group} data={where.batch} point={where.point} l={l} />;
          })}</div>
        </div>)}
        {row.next.map(code => <p key={code}>{term(code, l)}</p>)}
      </details>)}
    </section>}
    {!!resolved.length && <details className="sh-matches">
      <summary>{l("本次补件后已查明", "Resolved with supplements")} · {resolved.length}</summary>
      <ul>{resolved.map(row => <li key={row.key}><bdi>{row.key}</bdi> · {term(row.after, l)}</li>)}</ul>
    </details>}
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
