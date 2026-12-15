import { useEffect, useRef, useState, type FormEvent } from "react";
import { FollowUpResults } from "./ConfigFollowUps";
import { ConfigReviewDiff } from "./ConfigReviewDiff";
import { configSaveFingerprint as fingerprint } from "./configSaveHandoff";
import { folderCommand, readExtension, readFile, readReceipt, type Receipt } from "./configReceipt";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import { requestLocalProduct } from "./productLocalApi";

type Label = (zh: string, en: string) => string;

type Addition = { file?: File; pin: string };

export function ConfigSaveReceiver({ label, explain }: { label: Label; explain: (reason: string) => string }) {
  const [pins, setPins] = useState({ record: "", handoff: "" });
  const [files, setFiles] = useState<File[]>([]);
  const [result, setResult] = useState<Receipt>();
  const [addition, setAddition] = useState<Addition>();
  const [comparing, setComparing] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);
  const zh = label("zh", "en") === "zh";
  const originalCommand = folderCommand(pins.record, pins.handoff, zh);
  const command = addition ? folderCommand(result?.extension?.file?.sha256 ?? "", pins.handoff, zh) : originalCommand;
  const roles = {
    intent: label("原意图", "Intent"), snapshot: label("原快照", "Original snapshot"),
    record: label("调查记录", "Review record"), handoff: label("交接说明", "Handoff"),
    followUp: label("补件", "Follow-up"),
  };
  const role = (item: Receipt["missing"][number]) =>
    roles[item.role] + (item.slot === undefined ? "" : " #" + item.slot);
  function clear(next?: Addition) {
    active.current?.abort();
    active.current = null;
    setBusy(false);
    setError("");
    setResult(undefined);
    setAddition(next);
  }

  function editFiles(next: File[]) {
    clear();
    if (next.length > 16) return setError(label("最多选 16 份，已保留原选择。", "Choose up to 16 files. Previous selection kept."));
    if (next.some(file => file.size > 32768)) return setError(label(
      "每份文件最多 32 KiB，已保留原选择。", "Each file must be at most 32 KiB. Previous selection kept."));
    setFiles(next);
  }

  async function verify(event: FormEvent) {
    event.preventDefault();
    clear(addition);
    if (!originalCommand || !files.length) return;
    if (addition) {
      if (!addition.file || !fingerprint.test(addition.pin)) return setError(label(
        "请选择新快照并填写独立取得的完整 SHA-256。", "Choose a new snapshot and enter its trusted SHA-256."));
      if (addition.file.size > 32768) return setError(explain("FILE_TOO_LARGE"));
    }
    if (window.location.origin !== "http://127.0.0.1:4187") return setError(explain("VERIFIER_UNAVAILABLE"));
    const controller = new AbortController();
    active.current = controller;
    const { signal } = controller;
    setBusy(true);
    try {
      const inputs = await Promise.all(files.map(readFile));
      const extra = addition?.file && await readFile(addition.file);
      signal.throwIfAborted();
      if (extra && extra.sha256 !== addition?.pin) return setError(explain("FILE_DIGEST_MISMATCH"));
      const body = JSON.stringify({ receive: {
        recordSha256: pins.record, handoffSha256: pins.handoff, files: inputs.map(file => file.encoded),
        append: extra && { bytes: extra.encoded, sha256: addition?.pin },
      } });
      if (body.length > 90_000) return setError(explain("SERIES_TOO_LARGE"));
      const response = await requestLocalProduct("/config-save/verify", {
        method: "POST", headers: { "Content-Type": "application/json" }, body, signal, redirect: "error", credentials: "omit",
      });
      const reply = await response.json();
      signal.throwIfAborted();
      if (addition && reply?.status === "REJECTED") return setError(explain(reply.reason));
      if (reply?.status === "REJECTED") return setError(label(
        "原件与记录未能相互印证。暂停写入，核对说明、记录和对应材料。",
        "Verification rejected. Pause writes and check the handoff, record and original files."));
      const checked = addition && reply?.recordAction !== "INCOMPLETE"
        ? await readExtension(reply, inputs, pins.record, pins.handoff, addition.pin)
        : readReceipt(reply, inputs, pins.record, pins.handoff);
      if (!signal.aborted) setResult(checked);
    } catch {
      if (!signal.aborted) setError(addition ? label(
        "未能复核追加结果，请核对原件和新快照。", "Could not verify the update. Check the originals and the new snapshot.") : label("本机未能完成复核。保留文件，使用下方命令独立核对。",
        "Local verification could not finish. Keep the files and use the command below."));
    } finally {
      if (active.current === controller) {
        active.current = null;
        setBusy(false);
      }
    }
  }

  if (comparing) return <ConfigReviewDiff label={label} explain={explain} pins={pins} originals={files}
    onBack={() => { clear(); setComparing(false); }} />;

  return <form className="ca-config-save-form ca-receiver" onSubmit={verify}>
    <p>{label("先填独立取得的两份指纹，再选择调查记录、交接说明、原意图和全部快照。顺序不限，相同内容只需选一份。",
      "Enter both trusted digests. Choose the record, handoff, intent and snapshots in any order. One copy of each is enough.")}</p>
    <div className="ca-prepared-fields">
      {(["record", "handoff"] as const).map(key => <label key={key}>{roles[key]} SHA-256
        <input type="text" autoComplete="off" spellCheck={false} name={key + "Pin"} value={pins[key]}
          onChange={event => { editFiles([]); setPins({ ...pins, [key]: event.target.value.trim().toLowerCase() }); }} />
      </label>)}
    </div>
    {!originalCommand && pins.record && pins.handoff && <p role="alert">{label("请填两份不同的完整 SHA-256。", "Enter two distinct SHA-256 digests.")}</p>}
    <label>{label("添加文件，可多选或继续补交", "Add files together or in stages")}
      <input type="file" name="receivedFiles" multiple disabled={!originalCommand} onChange={event => {
        const selected = Array.from(event.target.files ?? []);
        event.target.value = "";
        if (selected.length) editFiles([...files, ...selected]);
      }} /></label>
    {files.length > 0 && <ol>{files.map((file, i) => {
      const problem = result?.unexpected.find(item => item.position === i + 1);
      const matched = result?.matched.filter(item => item.position === i + 1);
      return <li key={i}><div><span>{file.name}</span>
        {problem && <strong>{problem.reason === "EXTRA_COPY" ? label("多余副本", "Extra copy") : label("不在清单内或无法读取", "Unlisted or unreadable file")}</strong>}
        {matched?.length ? <span>{matched.map(role).join(" · ")}</span> : null}
        <button type="button" onClick={() => editFiles(files.filter((_, j) => j !== i))}>
          {label("移除", "Remove")} #{i + 1}</button></div></li>;
    })}</ol>}
    {addition && <>
      <p>{label("单独选择后来取得的一份快照。每次都从上面的原件重新核对，另存新记录。",
        "Choose one later snapshot separately. Each check starts from the original files above and produces a separate record.")}</p>
      <div className="ca-prepared-fields">
        <label>{label("新快照", "New snapshot")}
          <input type="file" name="appendSnapshot" onChange={event => clear({
            file: event.target.files?.[0], pin: addition.pin,
          })} /></label>
        <label>{label("新快照的可信 SHA-256", "Trusted SHA-256 for the new snapshot")}
          <input type="text" name="appendPin" autoComplete="off" spellCheck={false} value={addition.pin}
            onChange={event => clear({ ...addition, pin: event.target.value.trim().toLowerCase() })} /></label>
      </div>
      {!result?.extension && <p>{label("新证据尚未核实，暂停写入。", "New evidence unverified. Pause writes.")}</p>}
    </>}
    <div className="ca-actions">
      <button type="submit" disabled={!originalCommand || busy || !files.length}>
        {addition ? label("重算并追加", "Recompute and append") : label("从原件重算", "Recompute from files")}</button>
      {addition && <button type="button" onClick={() => clear()}>{label("取消追加", "Cancel append")}</button>}
      <button type="button" onClick={() => editFiles([])}>{label("清空所选文件", "Clear selected files")}</button>
    </div>
    {error && <p role="alert">{error}</p>}
    <div role="status">
      {busy && label("正在重算。", "Recomputing.")}
      {result && (result.review ? <>
        {result.extension ? <>
          <p><strong>{label("原记录已复核，新快照已追加。", "Original record checked. New snapshot appended.")}</strong></p>
          <p>{label("请下载新记录。另建目录放入新记录、原交接说明、原意图、全部原快照及新快照。旧记录留在原处。",
            "Download the updated record. Put it in a separate folder with the handoff, intent, all previous snapshots and the new snapshot. Keep the old record in its original folder.")}</p>
          <FollowUpResults result={result.extension} previous={result.review} label={label} explain={explain} />
        </> : <>
          <p><strong>{label("原件重算与调查记录一致。", "Original files match the review record.")}</strong></p>
          <button type="button" onClick={() => setComparing(true)}>{label("对照另一份调查", "Compare another review")}</button>
          {result.review.record.rows.length <= 8
            ? <button type="button" onClick={() => clear({ pin: "" })}>{label("追加新快照", "Append a new snapshot")}</button>
            : <p>{label("已达到 8 份补件上限，请保留全部材料。", "Eight follow-ups reached. Keep all the files.")}</p>}
          <FollowUpResults result={result.review} label={label} explain={explain} />
        </>}
      </> : <>
        <p><strong>{label("材料未齐，暂停写入。", "Evidence incomplete. Pause writes.")}</strong>{" "}
          {label("请补齐缺件并移除标出的多余文件，再从原件重算。", "Add missing files, remove extras and recompute.")}</p>
        {result.missing.map(item => <p key={role(item)}>{label("缺少 ", "Missing ")}{role(item)} · <code>{item.sha256}</code></p>)}
      </>)}
    </div>
    {command && <details className="ca-folder-command">
      <summary>{label("在终端核对整个目录", "Check a folder in the terminal")}</summary>
      <p>{label("在源码根目录、离线评审目录或完整包的 app 目录启动 PowerShell。将 $py 设为 CPython 的绝对路径。把这笔请求的材料单独放进一个目录，按提示输入目录路径。",
        "Open PowerShell in the checkout, review folder or full package’s app directory. Set $py to the absolute CPython path. At the prompt, enter the folder containing just this review.")}</p>
      <CopyVerificationCommand key={command} label={label} command={command} previewAfterButton
        copyLabel={label("复制目录复核命令", "Copy folder check")} />
      <p>{label("退出 2 需人工处理，3 表示拒收。补齐后重跑同一条命令。", "Exit 2 requires review, 3 means rejection. Rerun after adding the missing files.")}</p>
    </details>}
  </form>;
}
