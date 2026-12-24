import { useEffect, useMemo, useState } from "react";
import { pinPattern, type Label } from "./inquiryTicket";
import { input, previewFiles, type Mode, type Preview, type Shift, type ShiftInput } from "./shiftFiles";
import { shiftError } from "./shiftWords";
import { download } from "./ShiftEvidence";

type Props = { initial: Mode; data: Shift | null; busy: boolean; l: Label;
  submit: (read: () => Promise<ShiftInput>) => void; clear: () => void };

export function ShiftTransfer({ initial, data, busy, submit, clear, l }: Props) {
  const [mode, choose] = useState<Mode>(initial);
  const [files, select] = useState<File[]>([]);
  const [source, setSource] = useState<File>();
  const [pin, setPin] = useState("");
  const [scope, setScope] = useState("");
  // A render can precede effect cleanup. Never pair old digests with new filenames.
  const selection = useMemo(() => ({ files, mode, data, source, scope }), [files, mode, data, source, scope]);
  const [result, setResult] = useState<{ selection: typeof selection; rows: Preview[]; error?: Error }>();
  const preview = result?.selection === selection ? result : undefined;
  useEffect(() => {
    const { files, mode, data, source, scope } = selection;
    if (!files.length) return;
    let current = true;
    void previewFiles(files, mode, data, source, scope)
      .then(rows => { if (current) setResult({ selection, rows }); })
      .catch(error => { if (current) setResult({ selection, rows: [], error }); });
    return () => { current = false; };
  }, [selection]);
  const opening = mode === "check" || mode === "compare";
  const needsSource = opening || mode === "receive";
  const valid = (!needsSource || (source && pinPattern.test(scope))) && (!opening || pinPattern.test(pin))
    && (opening || mode === "receive" || files.length > 0);

  return <div className="sh-form">
    <label>{l("操作", "Task")}
      <select disabled={busy} value={mode} onChange={e => {
        choose(e.target.value as Mode); select([]); setSource(undefined); setScope(""); setPin(""); clear();
      }}>
        <option value="receive">{l("凭清单收件", "Receive against a register")}</option>
        <option value="check">{l("复核交接包", "Open a batch")}</option>
        <option value="send">{l("从工单新建清单", "Create a register")}</option>
        {data && (data.report.missing.length
          ? <option value="supply">{l("补齐当前缺件", "Supply missing tickets")}</option>
          : <option value="extend">{l("登记新增工单", "Extend the register")}</option>)}
        {data && <option value="compare">{l("与先前交接包比较", "Compare with an earlier batch")}</option>}
      </select>
    </label>
    <p>{l("只选合成 JSON。文件仅交给本机核验器。", "Choose synthetic JSON only. Checks run locally.")}
      {mode === "receive" && l("先选交班人的清单，再选手头的工单。可以先收一部分。", " Choose the sender’s register, then any available tickets. Partial sets are OK.")}
      {mode === "send" && l("依选中顺序编号。请与来源核对工单指纹，另行发送清单指纹。", " Selection order sets the positions. Check each source digest and send the register digest separately.")}
      {mode === "extend" && l("会生成新的清单指纹，需要另行告知接收人。", " This creates a new register digest. Share it separately with the recipient.")}
      {mode === "compare" && l("请选较早的交接包及对应的两枚指纹。", " Use the earlier batch and both of its digests.")}
      {mode === "supply" && l("清单保持不变。请按缺件编号补交已有工单。", " Use files from the same register. The register will stay unchanged.")}
      {mode === "check" && l("请填写另行保存的两枚指纹，确认范围和收到的内容。", " Use the separately saved digests for both scope and content.")}</p>
    <fieldset key={mode} disabled={busy}>
      {needsSource && <>
        <label>{opening ? l("交接包", "Batch file") : l("清单文件", "Register file")}
          <input type="file" accept=".json" name="source" onChange={e => { setSource(e.target.files?.[0]); clear(); }} /></label>
        {opening && <label>{l("交接包 SHA-256", "Batch SHA-256")}
          <input type="text" value={pin} name="pin" spellCheck={false} autoComplete="off"
            onChange={e => { setPin(e.target.value.trim().toLowerCase()); clear(); }} /></label>}
        <label>{l("清单 SHA-256", "Register SHA-256")}
          <input type="text" value={scope} name="scope" spellCheck={false} autoComplete="off"
            onChange={e => { setScope(e.target.value.trim().toLowerCase()); clear(); }} /></label>
      </>}
      {!opening && <label className="sh-file-select">{l("工单文件 · 最多 24 份，共 160 KiB", "Tickets · up to 24, 160 KiB total")}
        <span>{l("选择工单", "Choose tickets")} · {l("已选 ", "Selected ")}{files.length}</span>
        <input type="file" name="tickets" multiple onChange={e => {
          select(Array.from(e.target.files ?? [])); e.target.value = ""; clear();
        }} /></label>}
    </fieldset>
    {files.length > 0 && !preview && <p role="status">{l("正在核对文件指纹…", "Checking file digests…")}</p>}
    {preview?.error && <p role="alert">{shiftError(preview.error, l)}</p>}
    {preview && preview.rows.length > 0 && <div className="sh-picks">
      <p>{l("只预查指纹，尚未核验内容。重新选择将替换列表。", "Digest preview only. Choosing files again replaces this list.")}</p>
      {preview.rows.map((x, i) => <div key={i} className="sh-line">
        <div>
          <strong className={x.unlisted || !x.pin ? "sh-block" : ""}>
            {!x.pin ? l("文件不可读", "Unreadable") : x.unlisted ? l("清单外文件", "Outside register")
              : x.duplicate ? l("重复副本", "Duplicate") : x.position ? l("对应工单 ", "Matches slot ") + x.position : l("待核验", "Unchecked")}
          </strong> · <bdi>{files[i]?.name}</bdi>
          {x.pin && <details><summary>SHA-256 · {x.pin.slice(0, 12)}…</summary><code>{x.pin}</code></details>}
        </div>
        <button type="button" disabled={busy} onClick={() => {
          select(files.filter((_, n) => n !== i)); clear();
        }}>{l("移出列表", "Remove from list")}</button>
      </div>)}
    </div>}
    <button className="sh-primary" type="button" disabled={busy || !valid} data-action="inspect"
      onClick={() => submit(() => input(mode, data, files, source, pin, scope))}>
      {mode === "send" || mode === "extend" ? l("核验并登记", "Verify and register") : l("核对所选材料", "Check selected files")}</button>
  </div>;
}

export function ShiftDownloads({ data, l }: { data: Shift; l: Label }) {
  return <details className="sh-transfer">
    <summary>{l("保存清单和交接包", "Save register and batch")}</summary>
    <p>{l("清单只列应收的工单。交接包包含已收原件和核验结果。请把两枚指纹另行保存，转交时使用独立渠道。", "The register lists expected files. The batch contains received tickets and findings. Keep both digests separately and share them through an independent channel.")}</p>
    {([["register", l("下载清单", "Download register"), data.scopePin, JSON.stringify(data.register)],
       ["batch", l("下载交接包", "Download batch"), data.pin, data.raw]]).map(([kind, label, pin, raw]) =>
      <div className="sh-dl" key={kind}>
        <button type="button" data-action={kind} onClick={() => download(raw, kind, pin)}>{label}</button>
        <div><small>{kind === "register" ? l("清单", "Register") : l("交接包", "Batch")} SHA-256</small><code>{pin}</code></div>
      </div>)}
    <details><summary>{l("在另一份源码里用 Python 离线核对", "Recompute offline in a separate source directory")}</summary>
      <p>{l("在源码根目录执行，替换下载文件的路径。退出 2 表示有待办，3 表示材料未通过核验。", "Run at the repository root with the downloaded file path. Exit 2 means follow-up. Exit 3 means rejected input.")}</p>
      <pre>python -E -S -B -X utf8 -m demo.shift check --batch "runproof-batch-{data.pin.slice(0, 10)}.json" {data.pin} --register-pin {data.scopePin}</pre>
    </details>
  </details>;
}
