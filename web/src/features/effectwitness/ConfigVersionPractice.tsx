import { useEffect, useRef, useState } from "react";
import sample from "./bannerPractice.json";
import { canonicalJson } from "./canonicalJson";
import { readFile } from "./configReceipt";
import { configSaveHandoffText, readConfigSaveVerdict } from "./configSaveHandoff";
import { ConfigSettings } from "./ConfigSettings";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import { configVerifierOrigin, verifyConfigSettings } from "./configVerifier";
import { downloadEvidence } from "./evidenceDownload";
import { evidenceSha256 } from "./productLocalApi";
import { practiceArchive } from "./reviewArchive";

type Label = (zh: string, en: string) => string;
const edits = {
  restore: ["换回原内容", "Restore the original"],
  keep: ["沿用目标内容", "Keep the target"],
  note: ["只改说明", "Edit description"],
  value: ["只换颜色", "Change color"],
} as const;
type Edit = keyof typeof edits;
type Result = Awaited<ReturnType<typeof checkVersion>>;

export async function checkVersion(edit: Edit, receipt: boolean, signal: AbortSignal) {
  signal.throwIfAborted();
  const { intent } = sample;
  // The preset input pairs are ASCII, with the same ordering as ConfigSaveSnapshot.java.
  const encoder = new TextEncoder();
  const settingsSha256 = await evidenceSha256(encoder.encode(canonicalJson(sample.later[edit])).buffer);
  const snapshot = {
    schema: "rpf-config-save-snapshot-v1", target: intent.target, operation: intent.operation,
    historyCount: 2, namespaceRevision: 3, current: { version: 3, settingsSha256 },
    originalHistory: intent.desired, receipt: receipt ? { status: "MATCHING_RECEIPT", result: intent.desired } : null,
  };
  const [first, last] = await Promise.all([
    readFile(new File([canonicalJson(intent)], "intent.json")),
    readFile(new File([canonicalJson(snapshot)], "snapshot.json")),
  ]);
  const requestNumber = intent.operation.number;
  const body = JSON.stringify({ requestNumber, intent: { bytes: first.encoded, sha256: first.sha256 },
    snapshot: { bytes: last.encoded, sha256: last.sha256 } });
  const { reply, settings } = await verifyConfigSettings(body, signal);
  const result = readConfigSaveVerdict(reply, requestNumber);
  if (!result || !settings[0] || result.currentVersion !== "3" || result.beforeVersion !== "1"
      || !(result.status === "CONFIRMED_COMMITTED" && result.originalVersion === "2" && receipt
        || result.status === "NEEDS_REVIEW" && result.reason === "ORIGINAL_RECEIPT_MISSING"
           && !receipt && result.originalVersion === null)) throw new Error("UNEXPECTED_EXERCISE_RESPONSE");
  const text = configSaveHandoffText({ ...result, intentSha256: first.sha256, snapshotSha256: last.sha256 });
  const handoff = await readFile(new File([text + "\n"], "handoff.txt"));
  signal.throwIfAborted();
  return { result, match: settings[0], pin: handoff.sha256, archive: practiceArchive(first.bytes, last.bytes, handoff) };
}

function Banner({ pair: [color, note], title, label }: { pair: string[]; title: string; label: Label }) {
  const value = color === "blue" ? label("蓝色", "Blue") : color === "green" ? label("绿色", "Green") : label("红色", "Red");
  const description = note === "regular" ? label("常规", "Standard") : note === "sale" ? label("促销", "Sale") : label("延期", "Extended");
  return <div><dt>{title}</dt><dd className={color}>{value}<small>{description}</small></dd></div>;
}

export function ConfigVersionPractice({ label }: { label: Label }) {
  const [edit, choose] = useState<Edit>("restore");
  const [receipt, include] = useState(true);
  const [answer, show] = useState<Result | "busy" | "failed">();
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);
  function reset() {
    active.current?.abort();
    active.current = null;
    show(undefined);
  }
  async function check() {
    if (active.current) return;
    const controller = new AbortController();
    active.current = controller;
    show("busy");
    try {
      const checked = await checkVersion(edit, receipt, controller.signal);
      if (!controller.signal.aborted) show(checked);
    } catch {
      if (!controller.signal.aborted) show("failed");
    } finally {
      if (active.current === controller) active.current = null;
    }
  }
  const result = typeof answer === "object" ? answer : null;
  const local = window.location.origin === configVerifierOrigin;
  const saved = result?.result.status === "CONFIRMED_COMMITTED";
  return <div className="cp-exercise cp-banner">
    <div>
      <div className="cp-tag">{label("合成练习 · 只核对文件", "Synthetic exercise · File check only")}</div>
      <h2>{label("保存时没收到回复，第 3 版能说明什么？", "The save timed out. What does version 3 tell you?")}</h2>
      <p>{label("你想把横幅改成绿色。另一位同事随后保存了第 3 版。试着只改一项，再查原请求。", "You wanted a green banner. A colleague later saved version 3. Change one input and recheck your request.")}</p>
    </div>
    <dl className="cp-banner-state">
      <Banner title={label("第 1 版", "Version 1")} pair={["blue", "regular"]} label={label} />
      <Banner title={label("第 2 版目标", "Version 2 goal")} pair={["green", "sale"]} label={label} />
      <Banner title={label("第 3 版", "Version 3")} pair={sample.later[edit]} label={label} />
    </dl>
    <fieldset>
      <legend>{label("同事保存了什么？", "What did your colleague save?")}</legend>
      <div className="cp-choices">
        {(Object.keys(edits) as Edit[]).map(key => <label key={key}>
          <input type="radio" name="later" value={key} checked={edit === key} onChange={() => { reset(); choose(key); }} />
          {label(edits[key][0], edits[key][1])}
        </label>)}
      </div>
    </fieldset>
    <div className="cp-choices"><label>
      <input type="checkbox" name="receipt" checked={receipt} onChange={e => { reset(); include(e.target.checked); }} />
      {label("交给核验器的快照含原请求回执", "Include the original receipt in the snapshot")}
    </label></div>
    <div className="cp-check">
      <button type="button" disabled={!local || answer === "busy"} onClick={check}>
        {answer === "busy" ? label("正在核对…", "Checking…") : label("核对原请求", "Check original request")}</button>
      <span>{local ? label("本机核验器只收到合成原件。上方颜色和说明是练习输入。", "Only the synthetic files go to the local verifier. Colors and descriptions above are exercise inputs.")
        : label("请在本机 4187 端口打开工作台。", "Open the workbench on local port 4187.")}</span>
    </div>
    <div aria-live="polite">
      {answer === "failed" && <p role="alert">{label("未能核对本次输入。请检查本机核验器后再试。", "This check did not finish. Check the local verifier and try again.")}</p>}
      {result && <section className="cp-banner-result">
        <h3 className={saved ? "" : "cp-stop"}>{saved ? label("已确认原请求保存了第 2 版", "Original save confirmed at version 2")
          : label("缺原回执，请暂停写入", "Missing original receipt. Pause writes.")}</h3>
        <p>{saved ? label("原回执和对应历史相符。不要重发。", "The receipt and history agree. Do not resend.")
          : label("单凭配置历史不能确认这笔请求。请按原请求号补查。", "History alone cannot verify this save. Request the receipt by its original number.")}</p>
        <ConfigSettings match={result.match} result={result.result} label={label} />
        <button type="button" onClick={() => downloadEvidence(result.archive.zip, result.archive.name, "application/zip")}>
          {label("下载意图、快照和交接说明", "Download intent, snapshot and handoff")}</button>
        <p>{label("单独保留交接说明的 SHA-256。解压后，在「逐件核对」载入 handoff.txt，再选 intent.json 和 snapshot.json。",
          "Keep the handoff SHA-256 separately. Unzip, open Check originals and load handoff.txt, then select intent.json and snapshot.json.")}</p>
        <CopyVerificationCommand key={result.pin} command={result.pin} label={label}
          copyLabel={label("复制交接说明指纹", "Copy handoff SHA-256")}
          copiedLabel={label("已复制交接说明指纹。", "Handoff SHA-256 copied.")}
          unavailableLabel={label("剪贴板不可用，请选中上方指纹手动复制。", "Clipboard unavailable. Select and copy the digest above.")} />
      </section>}
    </div>
  </div>;
}
