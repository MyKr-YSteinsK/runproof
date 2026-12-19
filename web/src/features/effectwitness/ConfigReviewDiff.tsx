import { useEffect, useRef, useState, type FormEvent } from "react";
import { statusNames } from "./ConfigFollowUps";
import { ConfigOccurrences, selectedNames, type LocatedDifference } from "./ConfigOccurrences";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import { readFile, type Receipt } from "./configReceipt";
import { ReviewDownload, ReviewFiles, useReviewFiles, useSelection } from "./ReviewFiles";
import { comparisonArchive, type ReviewArchive } from "./reviewArchive";
import { missingSummary } from "./supplementRequest";
import { requestFileSide } from "./findOriginals";
import { isDifferenceReport } from "./reviewSelection";
import { configSaveFingerprint as fingerprint } from "./configSaveHandoff";
import { downloadEvidence } from "./evidenceDownload";
import { requestLocalProduct } from "./productLocalApi";
import { checkReceivedReport, comparisonCommand, readDifference, readReceivedReport } from "./reviewDifference";

type Labels = { label: (zh: string, en: string) => string; explain: (reason: string) => string };

type Result = LocatedDifference & { matched: boolean; archive: ReviewArchive };

function Results({ checked, label, explain }: Labels & { checked: Result }) {
  const { report, file, title } = checked;
  const status = (value: string) => label(...statusNames.get(value)!);
  const command = comparisonCommand(checked, label("zh", "en") === "zh");
  const sides = [["A", report.before], ["B", report.after]] as const;
  return <section className="ca-config-series ca-review-diff">
    {checked.matched && <div className="ca-report-match">
      <strong>{label("收到的报告与原件重算结果逐字节一致", "Received report matches the recomputed bytes")}</strong>
      <p>{label("已核对报告指纹和两组原件。仍需按下方业务结论处置。",
        "Report digest and both sets checked. Follow the business decision below.")}</p>
    </div>}
    <h3>{label(title[0], title[1])} · <code>{report.requestNumber}</code></h3>
    {report.status === "NEEDS_REVIEW"
      ? <p><strong>{label("保留两套原件，暂停写入，交人工核对。", "Keep both sets. Pause writes for manual review.")}</strong></p>
      : <p>{label("顺序一致不代表授权重试。", "Consistent ordering does not authorize a retry.")}</p>}
    <ConfigOccurrences checked={checked} label={label} />
    <div className="ca-prepared-fields">
      {sides.map(([name, side]) => <div key={name}>
        <strong>{name} · {status(side.status)}</strong>
        <p>{explain(side.reason)}</p>
        {side.issues.length > 0 && <ul>{side.issues.map((issue, i) => <li key={i}>
          #{issue.slot}{issue.against !== undefined && ` ↔ #${issue.against}`} · {explain(issue.reason)}
        </li>)}</ul>}
      </div>)}
    </div>
    {report.firstDifference !== null && <>
      <h4>{label("首次不同", "First difference")} #{report.firstDifference}</h4>
      <p>{label("按原记录的位置对照。插入或缺少一份就可能让后续编号错开。",
        "Positions follow the supplied records. One insertion or omission can shift later positions.")}</p>
    </>}
    {report.differentSlots.map(slot => <div key={slot} className="ca-effect ca-prepared-fields">
      {sides.map(([name, side]) => {
        const row = side.rows[slot];
        return <div key={name}>
          <strong>#{slot} {name} · {row ? status(row.status) : label("无此项", "Absent")}</strong>
          {row && <>
            <p>{explain(row.reason)}</p>
            {row.duplicateOf !== undefined && <p>{label("与本组文件相同", "Identical within this set")} #{row.duplicateOf}</p>}
            <code>{row.snapshotSha256}</code>
          </>}
        </div>;
      })}
    </div>)}
    <div className="ca-handoff-file">
      <button type="button" onClick={() => downloadEvidence(file.bytes, `config-diff-${file.sha256.slice(0, 16)}.json`,
        "application/json")}>{label("下载差异报告", "Download difference report")}</button>
      <p>SHA-256 <code>{file.sha256}</code></p>
    </div>
    <ReviewDownload archive={checked.archive} label={label} />
    <details className="ca-folder-command">
      <summary>{label("离线重算两份调查和报告", "Recheck both reviews and the report offline")}</summary>
      <p>{label("在仓库根目录、评审目录或完整包的 app 目录启动 PowerShell。将 $py 设为 CPython 绝对路径。按提示输入 A、B 两个原件目录和目录外的差异报告路径。请独立核对四串指纹。",
        "Open PowerShell in the checkout, review folder or complete package’s app directory. Set $py to the absolute CPython path. Enter folders A and B, then the report file outside both. Confirm all four digests independently.")}</p>
      <CopyVerificationCommand label={label} command={command} previewAfterButton
        copyLabel={label("复制差异复核命令", "Copy difference check")} />
      <p>{label("MATCHED 表示报告与重算一致。退出 2 仍需人工核对。", "MATCHED confirms the report. Exit 2 still requires manual review.")}</p>
    </details>
  </section>;
}

export function ConfigReviewDiff({ originals, pins, onBack, label, explain }: Labels & {
  originals: File[]; pins: { record: string; handoff: string }; onBack: () => void;
}) {
  const [pin, setPin] = useState("");
  const { files, start, setFiles, append } = useReviewFiles();
  const [received, setReceived] = useState<{ file?: File; pin: string; moved?: boolean }>();
  const [checked, setChecked] = useState<Result>();
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);
  const preview = useSelection(files, { record: pin, handoff: pins.handoff });
  const valid = fingerprint.test(pin) && pin !== pins.handoff;
  const ready = valid && files.length > 0 && preview !== undefined
    && !preview?.items.some(item => item.requestSide) && (!received || (received.file && fingerprint.test(received.pin)));

  function clear() {
    active.current?.abort();
    active.current = null;
    setChecked(undefined);
    setBusy(false);
    setMessage("");
  }

  async function verify(event: FormEvent) {
    event.preventDefault();
    clear();
    if (!ready) return;
    if (window.location.origin !== "http://127.0.0.1:4187") return setMessage(explain("VERIFIER_UNAVAILABLE"));
    const controller = new AbortController();
    active.current = controller;
    const { signal } = controller;
    setBusy(true);
    try {
      const report = received?.file && await readReceivedReport(received.file, received.pin);
      signal.throwIfAborted();
      if (report === "TOO_LARGE") return setMessage(explain("FILE_TOO_LARGE"));
      if (report === "PIN_MISMATCH") return setMessage(label(
        "报告文件与可信指纹不符。请向交接人核对原文件和指纹。",
        "Report digest mismatch. Confirm the original file and digest with the sender."));
      const [before, after] = await Promise.all([originals, files].map(group => Promise.all(group.map(readFile))));
      signal.throwIfAborted();
      if (before.some(requestFileSide) || after.some(requestFileSide)) return setMessage(label(
        "原件中含有补交清单。请重新选择文件，单独核对清单。", "A missing file list is mixed in. Select originals again and check the list separately."));
      if (received && [...before, ...after].some(file => file.sha256 === received.pin)) {
        return setMessage(label("报告与所选原件重复。请把报告从原件中移除，并核对所选文件。",
          "The report duplicates a selected original. Remove the report from the originals and check the selection."));
      }
      if (before.some(isDifferenceReport) || after.some(isDifferenceReport)) return setMessage(label(
        "请将差异报告移到报告栏或从原件中移除。", "Move the difference report to the report field or remove it from the originals."));
      const body = JSON.stringify({ compare: {
        handoffSha256: pins.handoff,
        before: { recordSha256: pins.record, files: before.map(file => file.encoded) },
        after: { recordSha256: pin, files: after.map(file => file.encoded) },
      } });
      if (body.length > 90_000) return setMessage(explain("SERIES_TOO_LARGE"));
      const response = await requestLocalProduct("/config-save/verify", {
        method: "POST", headers: { "Content-Type": "application/json" }, body, signal, redirect: "error", credentials: "omit",
      });
      const reply = await response.json();
      signal.throwIfAborted();
      const side = reply?.side === "before" ? "A" : reply?.side === "after" ? "B" : "";
      if (reply?.status === "INCOMPLETE") {
        const missing = missingSummary(reply.missing, label, side === "B" ? preview : undefined);
        const extra = reply.unexpected.map((item: Receipt["unexpected"][number]) =>
          "#" + item.position + " " + (item.reason === "EXTRA_COPY" ? label("多余副本", "Extra copy")
            : label("不在清单内或无法读取", "Unlisted or unreadable file"))).join(", ");
        return setMessage([side + label(" 组材料不齐。", " files incomplete."),
          missing && label("缺少 ", "Missing ") + missing, extra && label("请检查所选文件 ", "Check selection ") + extra,
          side === "A" && label("请返回接收页重选 A。", "Return to the receiver to reselect A.")].filter(Boolean).join(" "));
      }
      if (reply?.status === "REJECTED") return setMessage(side + " " + label(
        "核验未通过，请检查原件、交接说明和指纹。", "Verification rejected. Check originals, handoff and digests."));
      const result = await readDifference(reply, pins.handoff, pins.record, pin, before, after);
      signal.throwIfAborted();
      if (report) {
        const match = checkReceivedReport(report, result);
        if (match === "REVERSED") return setMessage(label(
          "报告与重算不符，报告中的 A、B 记录指纹顺序相反。请核对两组方向。",
          "Report mismatch. The A and B record digests appear in reverse order. Check the two sets."));
        if (match !== "MATCHED") return setMessage(label(
          "报告指纹吻合，但文件与两组原件的重算结果不同。请核对报告版本和两组材料。",
          "Digest matched, but the report differs from recomputation. Check the report version and both sets."));
      }
      const archive = comparisonArchive(before, after, pins, pin, result.file);
      setChecked({ ...result, archive, matched: Boolean(report), names: {
        before: selectedNames(before, originals), after: selectedNames(after, files),
      } });
    } catch {
      if (!signal.aborted) setMessage(label("无法完成对照，请用两套原件在终端重算。",
        "Comparison unavailable. Recheck both sets in the terminal."));
    } finally {
      if (active.current === controller) {
        active.current = null;
        setBusy(false);
      }
    }
  }

  return <form className="ca-config-save-form ca-receiver" onSubmit={verify}>
    <h3>{label("对照同一笔保存的两份调查", "Compare two reviews of the same save")}</h3>
    <details>
      <summary>{label("已选的 A 组原件", "Selected A files")} · {originals.length}</summary>
      <p>{label("记录", "Record")} SHA-256 <code>{pins.record}</code></p>
      <p>{label("共同交接说明", "Shared handoff")} SHA-256 <code>{pins.handoff}</code></p>
      <ol>{originals.map((file, i) => <li key={i}>{file.name}</li>)}</ol>
    </details>
    <p>{label("A 为刚核对的调查。请另选 B 的记录、同一份交接说明、原意图及全部快照。两组分别从原件重算，顺序由各自的记录决定。",
      "A is the review just checked. Select B’s record, the same handoff, intent and all snapshots. Each set is checked independently in its recorded order.")}</p>
    <div className="ca-report-choice">
      <label><input type="checkbox" name="checkReport" checked={!!received}
        onChange={e => { clear(); setReceived(e.target.checked ? { pin: "" } : undefined); }} />
        {label("核对收到的差异报告", "Check a received difference report")}</label>
      {received && <>
        <p>{label("把报告单独选在这里，勿混入 A 或 B。请从可信渠道另取指纹。报告仅在浏览器内核对。",
          "Select the report here, outside A and B. Obtain its digest independently. The report stays in this browser.")}</p>
        {received.moved && received.file ? <div>
          {label("待核报告", "Report to check")} · <bdi>{received.file.name}</bdi>{" "}
          <button type="button" onClick={() => { clear(); setReceived({ pin: "" }); }}>
            {label("重选报告", "Replace report")}</button>
        </div> : <label>{label("差异报告文件", "Difference report file")}
          <input type="file" name="receivedReport"
            onChange={e => { clear(); setReceived({ ...received, file: e.target.files?.[0] }); }} /></label>}
        <label>{label("差异报告的可信 SHA-256", "Trusted SHA-256 of the difference report")}
          <input type="text" name="receivedReportPin" value={received.pin} autoComplete="off" spellCheck={false}
            autoFocus={received.moved}
            onChange={e => { clear(); setReceived({ ...received, pin: e.target.value.trim().toLowerCase() }); }} /></label>
        {received.pin && !fingerprint.test(received.pin) && <p role="alert">{label(
          "请填写完整的 64 位报告指纹。", "Enter the full 64-character report digest.")}</p>}
      </>}
    </div>
    <label>{label("调查记录 B 的可信 SHA-256", "Trusted SHA-256 of review B")}
      <input type="text" autoComplete="off" spellCheck={false} name="otherRecordPin" value={pin}
        onChange={e => { clear(); setFiles([]); setPin(e.target.value.trim().toLowerCase()); }} /></label>
    {pin && !valid && <p role="alert">{label("请填写完整的记录指纹，勿填交接说明指纹。", "Enter the full record digest, distinct from the handoff.")}</p>}
    <label>{label("添加 B 组文件，可分次选择", "Add B files together or in stages")}
      <input type="file" multiple name="otherFiles" disabled={!valid} onChange={e => {
        const selected = Array.from(e.target.files ?? []);
        e.target.value = "";
        if (!selected.length) return;
        clear();
        const problem = append(selected);
        if (problem === "count") setMessage(label("每组最多 16 份，保留原选择。", "Up to 16 files per set. Previous selection kept."));
        if (problem === "size") setMessage(explain("FILE_TOO_LARGE"));
      }} /></label>
    <ReviewFiles start={start} groupB verified={!!checked} label={label} files={files} preview={preview}
      edit={next => { clear(); setFiles(next); }}
      useReport={received?.file ? undefined : (file, remaining) => {
        clear();
        setFiles(remaining);
        setReceived({ file, pin: received?.pin ?? "", moved: true });
      }} />
    <div className="ca-actions">
      <button type="submit" disabled={busy || !ready}>{received
        ? label("从原件重算并核对报告", "Recompute and check report")
        : label("从两套原件重算", "Recompute both reviews")}</button>
      <button type="button" onClick={onBack}>{label("返回接收页", "Back to receiver")}</button>
    </div>
    {message && <p role="alert">{message} {label("暂停写入。", "Pause writes.")}</p>}
    <div role="status">
      {busy && label("正在核对两套原件。", "Rechecking both sets.")}
      {checked && <Results checked={checked} label={label} explain={explain} />}
    </div>
  </form>;
}
