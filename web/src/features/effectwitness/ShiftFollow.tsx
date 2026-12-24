import { useEffect, useRef, useState } from "react";
import type { Label } from "./inquiryTicket";
import { checkedFollow, followTarget, type FollowResult, type Mode } from "./followModel";
import { pinned, request, type Advice, type Shift } from "./shiftFiles";
import { shiftError, term } from "./shiftWords";
import { download } from "./ShiftEvidence";
import { CopyVerificationCommand } from "./CopyVerificationCommand";

type Props = { advice: Advice; data: Shift; l: Label; inspect: (name: string, finding?: string) => void };

function Difference({ result, data, l, inspect }: Omit<Props, "advice"> & { result: FollowResult }) {
  const { audit, pin, raw } = result;
  const stats = audit.followup;
  const rows = audit.rows.filter(row => row.suggestion);
  return <>
    <div role="status" className="sh-after">
      <strong>{l("补查后依据齐全", "Supported after follow-up")} {stats.complete}/{rows.length}</strong>
      <span>{l("仍有遗漏", "Partial flags")} {stats.partial} · {l("业务待查", "Business holds")} {audit.pending}</span>
      <p>{l("额外读取", "Extra reads")} {stats.reads} · {stats.positions} {l("个字段", "fields")} · {stats.bytes} {l("字节", "bytes")}</p>
      {!!stats.limited && <p className="sh-risk">{stats.limited} {l("笔超出补查上限，保留首轮建议。", "over the limit. First advice retained.")}</p>}
      {!!stats.unsupported && <p className="sh-risk">{l("仍有无依据的引用或疑点", "Still unsupported")} {stats.unsupported}</p>}
    </div>
    <div className="sh-audit-list">{rows.map(row => {
      const after = row.followup, before = row.suggestion!;
      const check = after?.check ?? row.check!;
      const extra = after?.suggestion.findings.filter(f => !before.findings.includes(f)) ?? [];
      const target = followTarget(data, check, extra);
      const plus = after?.suggestion.citations.filter(p => !before.citations.includes(p)) ?? [];
      const removed = after ? before.citations.filter(p => !after.suggestion.citations.includes(p)) : [];
      return <button key={row.case} type="button" data-inspect={row.case} onClick={() => inspect(row.case, target.code)}>
        <b>{row.case}</b> · {!after ? l("此次未补查", "Skipped") : after.limited ? l("超过上限", "Over limit")
          : !check.matched ? l("仍需核对", "Incomplete") : row.check?.matched ? l("原引用已齐", "Already supported") : l("已补齐", "Now supported")}
        {!!extra.length && <span>{l("补到的疑点", "Added findings")} · {extra.map(f => term(f, l)).join(" / ")}</span>}
        {!!plus.length && <code>{l("补引", "Added")} · {plus.join(" · ")}</code>}
        {!!removed.length && <code>{l("移除多余引用", "Removed")} · {removed.join(" · ")}</code>}
        {!!check.errors.length && <span>{check.errors.map(k => term(k, l)).join(" / ")}</span>}
        {!!check.missed?.length && <span>{check.missed.map(k => term(k, l)).join(" / ")}</span>}
        {!!check.uncited?.length && <code>{l("未引用", "Uncited")} · {check.uncited.join(" · ")}</code>}
        {target.shared && <span>{l("需核对另一笔请求。点此查看两边的原始字段。", "Another request is involved. Open both records to check the missing evidence.")}</span>}
      </button>;
    })}</div>
    <details>
      <summary>{l("这次补查看了哪些字段", "What the follow-up saw")}</summary>
      <p>{l("每笔警示最多补读一次。超过 96 个字段或 12,000 字节时不截取片段，保留原建议。", "One extra read per flag. Above 96 fields or 12,000 bytes the first proposal stands. No partial sample is taken.")}</p>
      {rows.map(row => row.followup && <p key={row.case}><strong>{row.case}</strong> · {row.followup.bytes} {l("字节", "bytes")}
        <code>{row.followup.limited ? l("超出上限", "Over limit") : row.followup.positions.join(" · ")}</code>
        <code>SHA-256 · {row.followup.observation_sha256}</code></p>)}
    </details>
    <details className="sh-audit-export">
      <summary>{l("保存两轮结果并用 Python 复核", "Save both passes and verify with Python")}</summary>
      <div className="sh-actions">
        <button type="button" onClick={() => download(data.raw, "batch", data.pin)}>{l("下载本包", "Get this batch")}</button>
        <button type="button" data-action="follow-record" onClick={() => download(raw, "audit", pin)}>{l("下载补查记录", "Get follow-up record")}</button>
      </div>
      <p>{l("补查记录", "Follow-up record")} SHA-256<code data-pin="followup">{pin}</code></p>
      <p>{l("将两份文件按原名放到源码的 .local/received，核对另存的指纹后执行以下命令。record_matches 为 true 表示补查记录一致。退出 2 仍有待办，3 表示核验失败。", "Save both files in .local/received with their original names. Check the independent digests and run this command. A true record_matches means identical bytes. Exit 2 means follow-up, 3 means rejected.")}</p>
      <CopyVerificationCommand label={l} copyLabel={l("复制复核命令", "Copy verification command")} previewAfterButton
        command={"python -E -S -B -X utf8 -m demo.shift audit --batch .local/received/runproof-batch-" + data.pin.slice(0, 10)
          + ".json " + data.pin + " --register-pin " + data.scopePin + " --follow-up " + stats.mode
          + " --verify .local/received/runproof-audit-" + pin.slice(0, 10) + ".json " + pin} />
    </details>
  </>;
}

export function ShiftFollow({ advice, data, l, inspect }: Props) {
  const [result, show] = useState<FollowResult>();
  const [error, warn] = useState("");
  const [busy, wait] = useState<Mode>();
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => { active.current?.abort(); active.current = null; }, []);
  const held = new Set(data.report.cases.filter(c => c.status === "manual_review").map(c => "Q" + c.slots[0]));
  const silent = advice.audit.rows.filter(r => !r.suggestion && held.has(r.case)).map(r => r.case);

  async function run(mode: Mode) {
    active.current?.abort();
    const task = active.current = new AbortController();
    const timer = window.setTimeout(() => task.abort(), 12000);
    wait(mode); warn(""); show(undefined);
    try {
      const body = { op: "shift_follow", ...pinned(data), mode };
      const checked = await checkedFollow(body, await request(body, task.signal), advice, silent);
      if (active.current === task) show(checked);
    } catch (e) {
      if (active.current === task) warn(shiftError(e, l));
    } finally {
      window.clearTimeout(timer);
      if (active.current === task) wait(undefined);
    }
  }

  return <section className="sh-recheck">
    {!!silent.length && <div className="sh-gap">
      <strong>{l("没有警示，仍须核对", "Unflagged but still held")} {silent.length}</strong>
      <div className="sh-actions">{silent.map(id =>
        <button type="button" key={id} data-silent={id} onClick={() => inspect(id)}>{id} →</button>)}</div>
    </div>}
    {advice.audit.abstentions < advice.audit.rows.length && <>
      <h4>{l("补查警示中的引用", "Follow up on the flags")}</h4>
      <p>{l("补读本笔的脱敏记录，看看还漏了哪些疑点。只查多份工单可以少读一些，但可能漏掉单份工单里的差异。原有业务待办全部保留。",
        "Read masked facts for each flagged request. Limiting the check to several active tickets can miss differences within one file. All business holds stay in place.")}</p>
      <div className="sh-actions">{(["related", "all"] as const).map(mode =>
        <button key={mode} data-action={"recheck-" + mode} type="button" disabled={busy === mode}
          aria-pressed={(busy ?? result?.audit.followup.mode) === mode} onClick={() => void run(mode)}>
          {mode === "related" ? l("只补查有多份工单的警示", "Check multi-ticket flags") : l("补查所有警示", "Check all flags")}</button>)}</div>
      {busy && <p role="status">{l("正在按原件核对…", "Checking the original batch…")}</p>}
      {error && <p role="alert">{error}</p>}
      {result && <Difference result={result} data={data} inspect={inspect} l={l} />}
    </>}
  </section>;
}
