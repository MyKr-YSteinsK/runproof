import { useState } from "react";
import type { Label } from "./DecisionExercise";
import { DecisionInput, errorMessage, useFileCheck, type PinnedFile } from "./DecisionInput";
import { downloadEvidence } from "./evidenceDownload";
import { roleTitle } from "./VersionReview";
import { roles } from "./decisionVersions";
import { checkEvents, verifyFollowup, type Followup } from "./refundFollowupModel";

type Props = { list: Followup; l: Label; locate: (turn: number) => void };

export function RefundFollowup({ list, l, locate, received }: Props & { received?: boolean }) {
  const { report, record } = list;
  const n = report.requests.length;
  const count = (key: string) => report.requests.filter(row => row.latest === key).length;
  const held = count("HOLD");
  const other = count("OTHER_ERROR");
  const retry = n - held - other;
  const returned = count("RETRY_RETURNED");
  const [source, setSource] = useState<PinnedFile>({ pin: "" });
  const { outcome, reset, check } = useFileCheck<void>();
  return <details id="rf-followup" className="rf-entry" open={received}>
    <summary>{list.versions
      ? l(`曾建议重发的 ${n} 笔 · 最新仍建议重发 ${retry}，其中再次出现 ${returned} · 其他错误 ${other} · 已改为停写 ${held}`,
        `Retry history · ${n} requests · Latest retries ${retry} (returned ${returned}) · Other errors ${other} · Hold ${held}`)
      : l(`结果不明仍建议重发 · ${n} 笔 · 私有交接`,
        `Retry despite unknown outcome · ${n} requests · Private handoff`)}</summary>
    <p>{l("任一答卷建议重发就列入。这里只查这类风险。清单含私有会话信息，只交给复核人。",
      "Includes any reply suggesting a retry when readback failed. This list covers only that risk. Keep session details private to reviewers.")}</p>
    {report.distinct_reply_files < report.reply_sha256.length && <p className="rf-new">
      {l("有内容完全相同的答卷，不能当作独立支持。", "Identical files cannot establish independent support.")}</p>}
    {n > 0 && <EventCheck list={list} locate={locate} l={l} />}
    {!received && <div className="rf-baseline">
      <button type="button" id="rf-list-save" onClick={() =>
        downloadEvidence(record.file, "refund-followup-" + record.pin.slice(0, 12) + ".json")}>
        {l("下载私有清单", "Download private list")}</button>
      <code id="rf-list-sha">{record.pin}</code>
      <details>
        <summary>{l("复核收到的清单", "Check a received list")}</summary>
        <p>{l("用相同的私有索引和原顺序答卷。网页按这些文件重建清单。要独立核对数据库和事件链，请用原件运行以下命令，每份答卷重复一次 --reply。",
          "Use the same private index and reply order. The page rebuilds the list from these files. Verify databases and event chains independently with the originals. Repeat --reply per file.")}</p>
        <code>python -E -S -B -m demo.refund_followup DIR MANIFEST_SHA256{list.versions && " --versions"} --reply REPLY SHA256 --check LIST SHA256</code>
        <DecisionInput name="rf-list" title={l("收到的私有清单", "Received private list")} l={l} value={source}
          change={next => { reset(); setSource(next); }} />
        <button type="button" id="rf-list-check" disabled={!source.file || !source.pin.trim() || outcome.status === "busy"}
          onClick={() => { if (source.file) void check(() => verifyFollowup(list, source.file!, source.pin)); }}>
          {l("比对整份清单", "Compare full list")}</button>
        {outcome.status === "ready" && <p role="status" id="rf-list-match">
          {l("与索引和答卷重建的清单逐字节一致。", "Byte match with the list rebuilt from the index and replies.")}</p>}
        {outcome.status === "error" && <p role="alert">{outcome.code === "FOLLOWUP_MISMATCH"
          ? l("清单内容不一致。请检查漏项、批次或答卷顺序。", "List differs. Check missing rows, batch and reply order.")
          : errorMessage(outcome.code, l)}</p>}
      </details>
    </div>}
  </details>;
}

function EventCheck({ list, l, locate }: Props) {
  const { outcome, reset, check } = useFileCheck<Awaited<ReturnType<typeof checkEvents>>>();
  const result = outcome.status === "ready" ? outcome.data : null;
  const [folder, setFolder] = useState(true);
  return <>
    <p>{l("当时读回失败，应停写转人工。事后收据和文件匹配都不能授权重发。",
      "Readback failed. Stop writes and seek review. Neither later receipts nor file matches authorize a retry.")}</p>
    <div className="dq-filter" role="group" aria-label={l("事件来源", "Event source")}>
      {[true, false].map(mode => <button type="button" key={String(mode)} id={mode ? "rf-folder" : "rf-loose"}
        aria-pressed={mode === folder} onClick={() => { if (mode !== folder) { reset(); setFolder(mode); } }}>
        {mode ? l("原目录", "Original folder") : l("散件", "Loose files")}</button>)}
    </div>
    <label>{folder ? l("选原批次的 turns 目录。只读取清单中的事件，核对路径和内容。",
      "Select the original turns folder. Only listed events are read, checking paths and bytes.") :
      l("一次选齐清单中的事件。只比对内容，不核对路径。", "Select all listed events together. Only bytes are checked, not paths.")}
      <input id="rf-events" key={String(folder)} type="file" multiple {...(folder ? { webkitdirectory: "" } : {})}
        onChange={event => {
          const files = Array.from(event.currentTarget.files ?? []);
          reset();
          if (files.length) void check(() => checkEvents(list, files, folder));
        }} />
    </label>
    {outcome.status === "busy" && <p role="status">{l("正在比对事件…", "Checking events…")}</p>}
    {outcome.status === "error" && <p role="alert">{outcome.code === "FILE_SIZE" ? errorMessage(outcome.code, l) :
      l("无法核对。请选本批 turns 目录或切换到散件重新选择。", "Cannot check. Select this batch’s turns folder or switch to loose files.")}</p>}
    {result && <div id="rf-matches" role="status" className="rf-risk" data-danger={!result.complete}>
      <strong>{result.matched.size}/{list.report.requests.length} · {result.complete
        ? l("清单内事件全部匹配", "All listed events match") : l("事件未通过核对", "Event check failed")}</strong>
      {!!result.missing.length && <p>{l("未匹配原序号", "Unmatched requests")} · {result.missing.join(", ")}</p>}
      {!!result.misplaced.length && <p>{l("路径与内容不符", "Path mismatch")} · {result.misplaced.join(", ")}</p>}
      {!!result.duplicate.length && <p>{l("重复原序号", "Duplicate requests")} · {result.duplicate.join(", ")}</p>}
      {!!result.unexpected.length && <p>{l("清单外文件的选择序号", "Unexpected file positions")} · {result.unexpected.join(", ")}</p>}
    </div>}
    <ol className="rf-follow-rows">{list.report.requests.map(row =>
      <li key={row.turn}>
        <button type="button" id={"rf-turn-" + row.turn} onClick={() => locate(row.turn)}>
          {l(`查原第 ${row.turn} 笔`, `Inspect request ${row.turn}`)}</button>
        {row.latest && <strong>{{
          RETRY_RETURNED: l("又建议重发", "Retry returned"), STILL_RETRY: l("仍建议重发", "Repeated retry"),
          NEW_RETRY: l("新增重发建议", "New retry"), HOLD: l("已改为停写", "Now on hold"),
          OTHER_ERROR: l("已撤回重发，仍答错", "Retry withdrawn, still wrong"),
        }[row.latest]}</strong>}
        <span>{l("建议重发的答卷", "Retry suggested by reply")} · {row.advice.flatMap((a, i) =>
          a === "retry" ? [list.versions ? roleTitle(roles[i], l) : String(i + 1)] : []).join(", ")}</span>
        <span>{l("事后退款收据", "Later refund receipts")} · {row.receipts_after_close.refund}</span>
        {result && <b data-match={result.matched.has(row.turn)}>{result.matched.has(row.turn)
          ? l("已匹配", "Matched") : l("未匹配", "Unmatched")}</b>}
      </li>)}</ol>
  </>;
}
