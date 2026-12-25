import { useEffect, useRef, useState } from "react";
import { sha, type Label } from "./inquiryTicket";
import { type Crosscheck } from "./coverageModel";
import { envelope, requestText, request, requireMatch, type Result } from "./shiftFiles";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import { download } from "./ShiftEvidence";
import { shiftError, term } from "./shiftWords";

type History = {
  before_sha256: string; after_sha256: string; status: string;
  pending: number; prior_pending: number; current_pending: number;
  scope: { scope_added: number; scope_removed: number; register_removed: string[]; originals_missing: string[] };
  holds: { key: string; change: string; before: Crosscheck["result"]["cases"][number] | null;
    after: Crosscheck["result"]["cases"][number] | null }[];
  sources: { change: string; before: Crosscheck["result"]["items"][number] | null;
    after: Crosscheck["result"]["items"][number] | null }[];
  writes_authorized: false; issuer_verified: false; provider_requests: 0; format: string;
};

const states = {
  SCOPE_REMOVED: ["本次清单撤掉", "Removed from scope"],
  SCOPE_ADDED: ["本次清单新增", "Added to scope"],
  NOT_TRANSFERRED: ["以前收到，本次缺件", "Previously present, missing now"],
  NOW_PRESENT: ["本次补到", "Now received"],
  STILL_MISSING: ["仍缺", "Still missing"],
  CARRIED_FORWARD: ["旧待办继续保留", "Earlier hold carried forward"],
  RETAINED: ["两次都有", "Present in both"],
} as const;

function describe(code: string, l: Label) {
  const phrase = states[code as keyof typeof states];
  return phrase ? l(phrase[0], phrase[1]) : term(code, l);
}

function filesFor(value: Crosscheck) {
  return [
    ["roster", value.result.roster_sha256, value.body.roster!],
    ["coverage", value.pin, value.raw],
    ...value.result.batches.map((b, i) => ["batch", b.batch, [value.body.raw!, ...value.body.files!][i]]),
  ];
}

function Export({ before, after, record, l }: {
  before: Crosscheck; after: Crosscheck; record?: { raw: string; pin: string }; l: Label;
}) {
  const files = new Map([...filesFor(before), ...filesFor(after), ...(record ? [["history", record.pin, record.raw]] : [])]
    .map(tuple => [tuple[1], tuple]));
  const file = (kind: string, pin: string) => ".local/received/runproof-" + kind + "-" + pin.slice(0, 10) + ".json " + pin;
  const args = ([["before", before], ["after", after]] as const).flatMap(([side, value]) => [
    "--" + side + "-roster " + file("roster", value.result.roster_sha256),
    "--" + side + "-report " + file("coverage", value.pin),
    ...value.result.batches.map(b => "--" + side + "-batch " + file("batch", b.batch) + " " + b.register),
  ]);
  return <details className="sh-export">
    <summary>{l("下载两次材料并用 Python 复核", "Download both sets and verify with Python")}</summary>
    <p>{l("核对另行保存的指纹。保留下载名并放到源码目录的 .local/received。",
      "Check the separately saved digests. Keep the names and place these files in .local/received at the source root.")}</p>
    <div className="sh-actions">{[...files.values()].map(([kind, pin, raw]) =>
      <button type="button" key={pin} onClick={() => download(raw, kind, pin)}>{kind} · {pin.slice(0, 10)}</button>)}</div>
    <CopyVerificationCommand label={l} copyLabel={l("复制复核命令", "Copy verification command")} previewAfterButton
      command={["python -E -S -B -X utf8 -m demo.shift compare-coverage", ...args,
        ...(record ? ["--verify " + file("history", record.pin)] : [])].join(" ")} />
  </details>;
}

export function ShiftCoverageHistory({ before, after, l }: { before: Crosscheck; after: Crosscheck; l: Label }) {
  const [value, show] = useState<{ raw: string; pin: string; record: History }>();
  const [busy, wait] = useState(false);
  const [error, warn] = useState("");
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => { active.current?.abort(); active.current = null; }, []);
  async function compare() {
    active.current?.abort();
    const task = active.current = new AbortController();
    const timer = window.setTimeout(() => task.abort(), 12000);
    show(undefined); warn(""); wait(true);
    try {
      const prior = requestText(before.body), current = requestText(after.body);
      const body = { op: "shift_coverage_history", prior, prior_pin: await sha(prior), current,
        current_pin: await sha(current), reports: [before.raw, after.raw] };
      if (active.current !== task) return;
      const response = await envelope(body, await request(body, task.signal)) as Result & { record: string; record_pin: string };
      const raw = response.record;
      requireMatch(response.pin === after.body.pin && response.register_pin === after.body.register_pin
        && typeof raw === "string" && await sha(raw) === response.record_pin);
      const record = JSON.parse(raw) as History;
      requireMatch(record.format === "runproof-shift-coverage-history/v1" && record.before_sha256 === before.pin
        && record.after_sha256 === after.pin && record.writes_authorized === false && record.issuer_verified === false
        && record.provider_requests === 0 && record.prior_pending === before.result.pending
        && record.current_pending === after.result.pending && record.pending >= record.current_pending
        && record.pending === record.holds.filter(row => row.change !== "RESOLVED_LOCALLY").length);
      if (active.current === task) show({ raw, record, pin: response.record_pin });
    } catch (e) {
      if (active.current === task) warn(e instanceof Error && ["REQUEST_TOO_LARGE", "RESPONSE_TOO_LARGE"].includes(e.message)
        ? l("两次材料超过网页核验上限。请下载材料，用下方命令复算。", "Both sets exceed the browser limit. Download the files and run the command below.")
        : shiftError(e, l));
    } finally {
      window.clearTimeout(timer);
      if (active.current === task) wait(false);
    }
  }
  const r = value?.record;
  return <section className="sh-outcome">
    <button type="button" data-action="compare-coverage" disabled={busy} onClick={() => void compare()}>
      {l("和上一班对照", "Compare with the earlier shift")}</button>
    {busy && <p role="status">{l("正在复算两次对账…", "Rechecking both sets…")}</p>}
    {error && <p role="alert">{error}</p>}
    {r && value && <>
      <div className="sh-scope-status" role="status" data-open={r.status !== "CHECKED"}>
        <strong>{l("旧待查", "Earlier holds")} {r.prior_pending} · {l("本次单看", "Current alone")} {r.current_pending}
          {" · "}{l("接班后仍需核对", "Holds to follow up")} {r.pending}</strong>
        <span>{l("范围撤下", "Removed from scope")} {r.scope.scope_removed} · {l("范围新增", "Added to scope")} {r.scope.scope_added}</span>
        <span>{l("旧登记未保留", "Earlier registrations absent")} {r.scope.register_removed.length}
          {" · "}{l("旧原件未收到", "Earlier files absent")} {r.scope.originals_missing.length}</span>
        <p>SHA-256 <code data-pin="coverage-history">{value.pin}</code></p>
      </div>
      {r.holds.map(row => <details key={row.key} open={row.change === "CARRIED_FORWARD"}>
        <summary>{describe(row.change, l)} · <bdi>{row.key}</bdi></summary>
        {([["上一班", "Earlier", row.before], ["本次", "Current", row.after]] as const).map(([zh, en, side]) =>
          <div key={en}><strong>{l(zh, en)}</strong>
            {side?.findings.length ? <ul>{side.findings.map(f => <li key={f.code}>{term(f.code, l)} · {f.at.join(" / ")}</li>)}</ul>
              : <p>{l("这份对账未列出疑点", "No finding in this set")}</p>}</div>)}
      </details>)}
      <details><summary>{l("逐项看来源变化", "Inspect source changes")}</summary>
        <ul>{r.sources.map((row, i) => <li key={i}>{describe(row.change, l)} · {row.before
          ? l("上一班第 ", "Earlier item ") + row.before.item : ""}{row.before && row.after ? " / " : ""}{row.after
          ? l("本次第 ", "Current item ") + row.after.item : ""}</li>)}</ul>
      </details>
    </>}
    <Export before={before} after={after} record={value} l={l} />
  </section>;
}
