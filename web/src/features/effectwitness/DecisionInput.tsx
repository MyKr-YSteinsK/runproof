import { useEffect, useRef, useState } from "react";
import type { Label } from "./DecisionExercise";
import "./decisionInput.css";

export type PinnedFile = { file?: File; pin: string };
type Outcome<T> = { status: "idle" | "busy" } | { status: "error"; code: string; cause?: unknown } | { status: "ready"; data: T };

// Invalidate on every selection change, including while a previous file is being read.
export function useFileCheck<T>() {
  const [outcome, set] = useState<Outcome<T>>({ status: "idle" });
  const token = useRef(0);
  useEffect(() => () => { ++token.current; }, []);
  const reset = () => { ++token.current; set({ status: "idle" }); };
  const check = async (read: () => Promise<T>) => {
    const current = ++token.current;
    set({ status: "busy" });
    try {
      const data = await read();
      if (token.current === current) set({ status: "ready", data });
    } catch (error) {
      if (token.current === current) set({ status: "error", cause: error instanceof Error ? error.cause : undefined, code: error instanceof Error ? error.message : "" });
    }
  };
  return { outcome, reset, check };
}

export function errorMessage(code: string, l: Label, page = false) {
  switch (code) {
    case "PIN_FORMAT": return l("请输入对方单独提供的 64 位 SHA-256。", "Enter the 64-character SHA-256 supplied separately.");
    case "PIN_MISMATCH": return l("文件与指纹不符。请向来源方核对原件。", "File and fingerprint differ. Confirm the original with its sender.");
    case "INVALID_ATTACHMENTS": return l("附件不完整或不属于这套题，未取回任何答卷。", "Missing, invalid or unrelated attachments. No replies recovered.");
    case "REVIEW_MISMATCH": return l("整页内容与重建结果不同，未取回任何答卷。", "The page differs from the reconstruction. No replies recovered.");
    case "FILE_SIZE": return page ? l("请选择非空文件。单份和双份复核页上限 256 KiB，三份对照和改版报告上限 320 KiB。", "Use a nonempty file. Single and pair reviews allow 256 KiB. Peer and version reports allow 320 KiB.") : l("需要非空且不超过 64 KiB 的文件。", "Use a nonempty file up to 64 KiB.");
    case "WRONG_HANDOUT": return l("答卷属于另一套题。请核对原题面的指纹。", "This reply belongs to a different handout. Check the original handout fingerprint.");
    case "INVALID_REPLY": return l("需每题恰好作答一次，不得夹带额外声明。", "Answer each case exactly once. Extra claims are not allowed.");
    case "HOST_REFERENCE": return l("参考文件需含 1～128 个有效编号。参考动作只接受 continue、hold 或 close。", "Use 1–128 valid IDs. Reference actions must be continue, hold or close.");
    case "TOTAL_SIZE": return l("答卷合并为 JSON 数组后超过 64 KiB。请减少无用空白并重新取得指纹。", "Combined replies exceed 64 KiB as a JSON array. Remove extra whitespace and obtain new digests.");
    case "INVALID_HANDOUT": return l("这里需要原版六道匿名题。连续退款的文件请切换到「连续退款」。", "Use the original six-question handout here. For a refund file, switch to Refund batches.");
    case "REFUND_INPUT": return l("请选择完整的连续退款题面或私有索引。六题练习请用「换题面」。", "Select a refund handout or a private index. For six practice cases, use Switch handout.");
    case "REFUND_INDEX": return l("索引内容或批次关联不符。请用原件重新核对索引。", "Invalid index or batch binding. Recheck the index against the originals.");
    case "REQUEST_MISMATCH": return l("编号与本批不符。请检查是否拿错批次、漏题或多答。", "IDs do not match. Check for another batch, missing or extra answers.");
    case "INVALID_JSON": return l("请提供有效的 UTF-8 JSON 文件。", "Choose a valid UTF-8 JSON file.");
    default: return l("读取失败，请重新选择原件。", "Read failed. Select the original again.");
  }
}

type FieldProps = {
  name: string; title: string; l: Label; page?: boolean | "either";
  value: PinnedFile; change: (updated: PinnedFile) => void;
};

export function DecisionInput({ name, title, l, value, change, page }: FieldProps) {
  const chooser = page === "either" ? l("选择 HTML 或 JSON 文件", "Choose an HTML or JSON file")
    : page ? l("选择 HTML 文件", "Choose HTML file") : l("选择 JSON 文件", "Choose JSON file");
  const accept = page === "either" ? ".html,.json,text/html,application/json"
    : page ? ".html,text/html" : ".json,application/json";
  return <fieldset className="dq-input">
    <legend>{title}</legend>
    <label>{chooser}
      <input type="file" id={name} accept={accept} onChange={event => {
        change({ file: event.currentTarget.files?.[0], pin: "" });
      }} /></label>
    <label>{l("单独取得的 SHA-256", "Separately received SHA-256")}
      <input id={name + "-pin"} autoComplete="off" autoCapitalize="off" spellCheck={false}
        value={value.pin} onChange={e => change({ ...value, pin: e.currentTarget.value })}
        placeholder={l("粘贴 64 位指纹", "Paste the 64-character digest")} /></label>
  </fieldset>;
}
