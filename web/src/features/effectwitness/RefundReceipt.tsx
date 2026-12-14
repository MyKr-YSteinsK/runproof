import { useState, type ReactNode } from "react";
import { DecisionInput, errorMessage, useFileCheck, type PinnedFile } from "./DecisionInput";
import type { Label } from "./DecisionExercise";
import { roles } from "./decisionVersions";
import { roleTitle } from "./VersionReview";
import type { RefundInput } from "./refundInboxModel";
import { openReceipt, receiveReplies, type Receipt } from "./refundReceiptModel";

type Selection = Awaited<ReturnType<typeof receiveReplies>>;
type Props = {
  input: RefundInput; l: Label;
  children: (result: NonNullable<Selection["result"]>, versions: boolean) => ReactNode;
};

function problem(code: string, l: Label) {
  switch (code) {
    case "RECEIPT_BATCH": return l("清单和私有索引不属于同一批，请检查两份文件。", "List and private index do not match. Check both files.");
    case "RECEIPT_FORMAT": return l("需要一份退款重试私有清单。", "Choose a private refund retry list.");
    case "RECEIPT_MISMATCH": return l("答卷指纹齐全，但重建的清单不一致。请从原件复核。", "All reply digests are present, but the rebuilt list differs. Check the originals.");
    case "ADVICE_COUNT": return l("最多选三份答卷。请重选。", "Choose up to three replies. Select again.");
    default: return errorMessage(code, l);
  }
}

export function RefundReceipt(props: Props) {
  const { l, input } = props;
  const [value, set] = useState<PinnedFile>({ pin: "" });
  const { outcome, reset, check } = useFileCheck<Receipt>();
  return <>
    <form className="rf-entry rf-receipt" onSubmit={event => {
      event.preventDefault();
      if (value.file && value.pin.trim() && outcome.status !== "busy") void check(() => openReceipt(input, value));
    }}>
      <h3>{l("用清单找齐答卷", "Find replies using a private list")}</h3>
      <p>{l("先核对清单指纹，再按文件内容匹配答卷。请从可信渠道单独取得清单指纹。",
        "Check the list fingerprint first, then match replies by content. Obtain the list digest separately from a trusted source.")}</p>
      <DecisionInput name="rf-receipt" title={l("收到的私有清单", "Received private list")} l={l} value={value}
        change={next => { reset(); set(next); }} />
      <button id="rf-receipt-open" type="submit" disabled={!value.file || !value.pin.trim() || outcome.status === "busy"}>
        {l("查看需要的答卷", "Show required replies")}</button>
      {outcome.status === "error" && <p role="alert">{problem(outcome.code, l)}</p>}
    </form>
    {outcome.status === "ready" && <Collect {...props} receipt={outcome.data} />}
  </>;
}

function Collect({ input, l, children, receipt }: Props & { receipt: Receipt }) {
  const [files, setFiles] = useState<File[]>([]);
  const { outcome, reset, check } = useFileCheck<Selection>();
  const data = outcome.status === "ready" ? outcome.data : null;
  const add = data && !data.result && !data.unexpected.length;
  const distinct = new Set(receipt.pins).size;
  return <>
    <section className="rf-entry rf-receipt" id="rf-collect">
      <h3>{receipt.versions ? l("查改版风险", "Check regressions") : l("横向核对", "Peer review")}</h3>
      <p>{l(`按清单需要 ${distinct} 份不同的文件。顺序不限。相同指纹只选一次，不能证明有多次独立运行。`,
        `Choose ${distinct} distinct files in any order. Select identical content once. Copies do not establish independent runs.`)}</p>
      <ul className="rf-findings">{receipt.pins.map((pin, i) =>
        <li key={i}>
          <strong data-risk={!data?.matched[i]}>
            {receipt.versions ? roleTitle(roles[i], l) : l(`答卷 ${i + 1}`, `Reply ${i + 1}`)} · {data?.matched[i]
              ? l("已匹配", "Matched") : l("待补", "Needed")}
          </strong>
          <code>{pin}</code>
        </li>)}</ul>
      {!data?.result && <label>{add ? l("补交其余答卷", "Add missing replies") : l("选择答卷，可多选", "Choose one or more replies")}
        <input id="rf-collect-files" type="file" accept=".json,application/json" multiple disabled={outcome.status === "busy"}
          onChange={event => {
            const selection = Array.from(event.currentTarget.files ?? []);
            event.currentTarget.value = "";
            if (!selection.length) return;
            const next = add ? files.concat(selection) : selection;
            setFiles(next);
            void check(() => receiveReplies(input, receipt, next));
          }} />
      </label>}
      {!!files.length && <button id="rf-collect-reset" type="button" onClick={() => { reset(); setFiles([]); }}>
        {l("清空并重选答卷", "Clear and reselect replies")}</button>}
      {outcome.status === "busy" && <p role="status">{l("正在比对…", "Checking…")}</p>}
      {outcome.status === "error" && <p role="alert">{problem(outcome.code, l)}</p>}
      {!!data?.unexpected.length && <p role="alert">{l("多余或内容不符的文件序号（按选择顺序）。请重新选齐全部答卷。",
        "Extra or mismatched files in selection order. Reselect all replies.")} {data.unexpected.join(", ")}</p>}
      {data?.result && <p id="rf-collect-match" className="rf-baseline" role="status">
        {l("已按清单顺序核对，重建文件逐字节一致。网页没有检查数据库，也不授权退款。",
          "Replies restored in list order. The rebuilt list matches byte for byte. Databases were not checked here. No refund authorized.")}</p>}
      <details><summary>{l("从原始业务库独立核对", "Verify against original databases")}</summary>
        <p>{l("把 DIR 换为原件目录，LIST 换为清单文件，FILES 换为各份不同的答卷路径，用空格分隔。",
          "Replace DIR with the original folder, LIST with the list file and FILES with the distinct reply paths separated by spaces.")}</p>
        <code id="rf-collect-command">python -E -S -B -m demo.refund_followup DIR {input.index?.manifest_sha256} --receive LIST {receipt.pin} --files FILES</code>
      </details>
    </section>
    {data?.result && children(data.result, receipt.versions)}
  </>;
}
