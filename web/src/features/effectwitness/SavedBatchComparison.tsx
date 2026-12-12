import { useRef, useState } from "react";
import { useI18n } from "../../i18n";
import { RequestTimeline } from "./RequestTimeline";
import { openBatchComparison, type SavedComparison } from "./batchComparisonModel";
import { CopyVerificationCommand } from "./CopyVerificationCommand";

import { earlierQueue, requestQueue, type QueueFilter, type SavedManualReceipt } from "./batchReceiptModel";
import { SavedBatchReceipt } from "./SavedBatchReceipt";

const copy = {
  "zh-CN": {
    title: "查看补件前后的保存对照", intro: "选择比较 JSON 和可信指纹，查看原请求的两次结论和仍待人工的事项。",
    file: "批次比较 JSON", pin: "比较文件 SHA-256", open: "打开比较", checking: "正在核对比较文件指纹",
    matched: "比较文件指纹已匹配", invalid: "比较文件无法打开，请检查文件与两侧来源。",
    badPin: "请输入可信来源提供的 64 位 SHA-256。", wrong: "比较文件与提供的指纹不符。",
    before: "补件前", after: "补件后", absent: "这批未包含原请求", pending: "待人工",
    filter: "仅显示待人工", none: "这份比较没有人工待办。", anchors: "两侧的索引和报告指纹",
    index: "索引 SHA-256", report: "报告 SHA-256", verify: "在终端重算两批证据",
    copy: "复制对照复核命令", setup: "在 RunProof 根目录或完整 Web 包的 app 目录设置已安装的 $py 路径。命令会提示输入两份原件目录和比较文件。",
    changes: {
      ADDED_TO_SELECTION: "本批新增", REMOVED_FROM_SELECTION: "这批遗漏", ORIGINAL_IDENTITY_UNAVAILABLE: "原请求身份待查",
      ORIGINAL_IDENTITY_MISMATCH: "原请求身份不同", CONTRADICTORY_EVIDENCE: "两次证据矛盾",
      NEEDS_MORE_EVIDENCE: "仍需补证", CONFIRMED_AFTER_REVIEW: "补件后确认", UNCHANGED: "结论一致",
      OBSERVATION_CHANGED: "读回有变化",
    },
    states: { SAVED_EFFECTS_CONFIRMED: "效果已确认", CONFIRMED_COMMITTED: "保存已确认", CONFIRMED_ROLLED_BACK: "回滚已确认" },
  },
  "en-US": {
    title: "Open a saved batch comparison", intro: "Use a comparison JSON file and its trusted fingerprint to see the two readings and requests that still need review.",
    file: "Batch comparison JSON", pin: "Comparison file SHA-256", open: "Open comparison", checking: "Checking the comparison fingerprint",
    matched: "Comparison fingerprint matched", invalid: "The comparison could not be opened. Check the file and its two sources.",
    badPin: "Enter the 64-character SHA-256 from your trusted handoff.", wrong: "The comparison does not match the supplied fingerprint.",
    before: "Before", after: "After", absent: "Original request absent from this batch", pending: "Manual review",
    filter: "Only manual review", none: "This comparison has no cases for manual review.", anchors: "Index and report fingerprints on both sides",
    index: "Index SHA-256", report: "Report SHA-256", verify: "Recompute both batches in the terminal",
    copy: "Copy the comparison verification command", setup: "Set $py to the installed Python path at the RunProof root or in the complete Web package's app folder. The command prompts for both evidence directories and the comparison file.",
    changes: {
      ADDED_TO_SELECTION: "Added to this batch", REMOVED_FROM_SELECTION: "Omitted from this batch",
      ORIGINAL_IDENTITY_UNAVAILABLE: "Original identity unavailable", ORIGINAL_IDENTITY_MISMATCH: "Original identities differ",
      CONTRADICTORY_EVIDENCE: "Evidence conflicts", NEEDS_MORE_EVIDENCE: "More evidence needed",
      CONFIRMED_AFTER_REVIEW: "Confirmed after new evidence", UNCHANGED: "Same conclusion", OBSERVATION_CHANGED: "Readback changed",
    },
    states: { SAVED_EFFECTS_CONFIRMED: "Effect confirmed", CONFIRMED_COMMITTED: "Save confirmed", CONFIRMED_ROLLED_BACK: "Rollback confirmed" },
  },
} as const;

export function SavedBatchComparison() {
  const { locale } = useI18n();
  const c = copy[locale];
  const label = (zh: string, en: string) => locale === "zh-CN" ? zh : en;
  const [file, setFile] = useState<File | null>(null);
  const [pin, setPin] = useState("");
  const [comparison, setComparison] = useState<SavedComparison | null>(null);
  const [error, setError] = useState("");
  const [waiting, setWaiting] = useState(false);
  const [manualOnly, setManualOnly] = useState(false);
  const [receipt, setReceipt] = useState<SavedManualReceipt | null>(null);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState<QueueFilter>("all");
  const revision = useRef(0);

  function invalidate() {
    revision.current++;
    setComparison(null);
    setError("");
    setWaiting(false);
    setManualOnly(false);
    setReceipt(null);
    setFilter("all");
    setSearch("");
  }

  async function open() {
    if (!file) return;
    invalidate();
    const active = revision.current;
    setWaiting(true);
    try {
      const checked = await openBatchComparison(file, pin);
      if (active === revision.current) setComparison(checked);
    } catch (problem) {
      if (active === revision.current) {
        setError(problem instanceof Error ? problem.message : "INVALID_BATCH_COMPARISON");
      }
    } finally {
      if (active === revision.current) setWaiting(false);
    }
  }

  const groups = {
    all: label("全部", "All"), confirmed: label("补件后确认", "Newly confirmed"),
    recorded: label("已接手仍待核", "Recorded, still pending"), unlisted: label("回执未列的原待办", "Earlier holds unlisted"),
    new: label("新增待办", "New holds"), unchecked: label("待核回执", "Receipt unchecked"),
  };
  const records = {
    none: label("前批无此待办", "Not previously pending"), unchecked: label("前批回执未核对", "Earlier receipt unchecked"),
    recorded: label("本回执已记录", "In this receipt"), unlisted: label("本回执未列出", "Absent from this receipt"),
  };
  const { items, counts: queue } = requestQueue(comparison?.rows ?? [], receipt);
  const rows = items.filter(({ row, group }) => (!manualOnly || row.manual) && (filter === "all" || group === filter)
    && row.request.includes(search.trim()));
  const state = (reading: { status: string; manual: boolean } | null) => !reading ? c.absent
    : reading.manual ? c.pending : c.states[reading.status as keyof typeof c.states] ?? reading.status;
  const notice = error === "INVALID_BATCH_COMPARISON_SHA256" ? c.badPin
    : error === "BATCH_COMPARISON_DIGEST_MISMATCH" ? c.wrong : c.invalid;
  const prior = comparison && earlierQueue(comparison);
  const command = comparison ? [
            `$runProofBefore = (Read-Host '${c.before}').Trim().Trim('"')`,
            `$runProofAfter = (Read-Host '${c.after}').Trim().Trim('"')`,
            `$runProofComparison = (Read-Host '${c.file}').Trim().Trim('"')`,
            "& $py -E -S -B -X utf8 -m integrations.openjiuwen.compare_saved_batches " +
              `--before-handoff $runProofBefore '${comparison.before.indexSha256}' ` +
              `--after-handoff $runProofAfter '${comparison.after.indexSha256}' ` +
              `--verify-comparison $runProofComparison --comparison-sha256 '${comparison.sha256}'`,
          ].join("\n") : "";
  function withReceipt(pin: string) {
    const prompt = label("前批回执", "Earlier receipt");
    return `$runProofReceipt = (Read-Host '${prompt}').Trim().Trim('"')\n${command} --before-receipt $runProofReceipt '${pin}'`;
  }
  const investigation = receipt ? withReceipt(receipt.sha256) : command;
  return <section className="wb-panel wb-comparison" aria-labelledby="wb-comparison">
    <h2 id="wb-comparison">{c.title}</h2>
    <p className="wb-note">{c.intro}</p>
    <div className="wb-batch-inputs">
      <label htmlFor="wb-comparison-file">{c.file}
        <input id="wb-comparison-file" type="file" accept=".json,application/json" onChange={event => {
          invalidate();
          setFile(event.currentTarget.files?.[0] ?? null);
        }} />
      </label>
      <label htmlFor="wb-comparison-pin">{c.pin}
        <input id="wb-comparison-pin" value={pin} autoComplete="off" spellCheck={false} onChange={event => {
          invalidate();
          setPin(event.currentTarget.value);
        }} />
      </label>
      <button type="button" disabled={!file || waiting} onClick={() => void open()}>{c.open}</button>
    </div>
    {waiting && <p role="status">{c.checking}</p>}
    {error && <p className="wb-alert" role="alert">{notice}</p>}
    {comparison && <div className="wb-batch-result">
      <p role="status">{c.matched} · {c.pending} {comparison.manualCount}</p>
      {prior && prior.manualCount > 0 && <SavedBatchReceipt key={comparison.sha256} batch={prior}
        onReceipt={result => { setReceipt(result); setFilter("all"); }} progress={accepted =>
          <div className="wb-progress">
            <p><strong>{label("仍待人工且本回执未列出", "Pending and absent from this receipt")} · {queue.unlisted + queue.new}</strong></p>
            <p>{label("接手只表示有人跟进。未列出也可能由其他人接手。", "A receipt records follow-up. Another receipt may cover omitted cases.")}</p>
            <CopyVerificationCommand label={label} copyLabel={label("复制联合核验命令", "Copy joint verification command")}
              command={withReceipt(accepted.sha256)} />
          </div>} />}
      <div className="wb-queue" role="group" aria-label={label("按处置筛选", "Filter by disposition")}>
        {(["all", "confirmed", "recorded", "unlisted", "unchecked", "new"] as const).map(kind =>
          (kind === "all" || queue[kind] > 0) && <button type="button" key={kind} data-group={kind}
            aria-pressed={filter === kind} onClick={() => { setFilter(kind); setManualOnly(false); }}>
            {groups[kind]} <strong>{queue[kind]}</strong>
          </button>)}
      </div>
      <label><input type="checkbox" checked={manualOnly} onChange={event => {
        setFilter("all"); setManualOnly(event.currentTarget.checked);
      }} /> {c.filter}</label>
      <label className="wb-find">{label("查找原请求号", "Find original request")}
        <input type="search" id="wb-history-query" autoComplete="off" value={search}
          onChange={event => setSearch(event.target.value)} />
      </label>
      <p className="wb-note" aria-live="polite">{label("当前显示", "Showing")} {rows.length} / {comparison.rows.length}</p>
      {rows.length === 0 && <p>{manualOnly && !comparison.manualCount ? c.none : label("没有匹配的请求。", "No matching requests.")}</p>}
      <ul className="wb-batch-rows">
        {rows.map(({ row, record }) => <li key={row.key} data-request={row.request} data-tool={row.tool}>
          <div><strong>{row.tool === "inspect_config_save" ? "ConfigCenter" : "Reference Agent"}</strong> <code>{row.request}</code></div>
          <p>{c.changes[row.change]}{row.manual ? ` · ${c.pending}` : ""} · {records[record]}</p>
          <dl className="wb-comparison-pair">
            <div><dt>{c.before}</dt><dd>{state(row.before)}</dd></div>
            <div><dt>{c.after}</dt><dd>{state(row.after)}</dd></div>
          </dl>
          {row.before?.versions && row.after?.versions && <p>
            {label("两次快照中的当前版本", "Current version in each snapshot")} · {row.before.versions[2]} → {row.after.versions[2]}
          </p>}
          <RequestTimeline row={row}>
            <details className="wb-batch-handoff wb-request-command">
              <summary>{label("用原件复核此请求", "Recheck this request from originals")}</summary>
              <p>{c.setup} {receipt && label("另需已匹配的前批回执。", "Also supply the matching earlier receipt.")}</p>
              <CopyVerificationCommand key={locale + (receipt?.sha256 ?? "")} label={label}
                copyLabel={label("复制单笔调查命令", "Copy request investigation command")} previewAfterButton
                command={`${investigation} --investigate-key '${row.key}' --summary ${locale}`} />
            </details>
          </RequestTimeline>
        </li>)}
      </ul>
      <details className="wb-source">
        <summary>{c.anchors}</summary>
        <div className="wb-comparison-pair">
          {([["before", c.before], ["after", c.after]] as const).map(([side, title]) => <div key={side}>
            <strong>{title}</strong>
            <p>{c.index} <code>{comparison[side].indexSha256}</code></p>
            <p>{c.report} <code>{comparison[side].reportSha256}</code></p>
          </div>)}
        </div>
      </details>
      <details className="wb-batch-command">
        <summary>{c.verify}</summary>
        <p>{c.setup}</p>
        <CopyVerificationCommand key={locale + comparison.sha256} label={label} copyLabel={c.copy}
          command={command} />
      </details>
    </div>}
  </section>;
}
