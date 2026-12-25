import { useEffect, useRef, useState } from "react";
import { pinPattern, type Label } from "./inquiryTicket";
import { download, Point } from "./ShiftEvidence";
import { CopyVerificationCommand } from "./CopyVerificationCommand";
import { checkedCoverage, coverageInput, exampleInputs, pointAt, type Attachment, type Crosscheck, type Example } from "./coverageModel";
import { request, type Shift, type ShiftInput } from "./shiftFiles";
import { shiftError, term } from "./shiftWords";
import { ShiftCoverageHistory } from "./ShiftCoverageHistory";

const translate = (l: Label, label: readonly [string, string]) => l(...label);

const disposition = {
  PRESENT: ["已收到", "Received"],
  IN_HISTORY: ["保留在早期版本", "In an earlier revision"],
  NOT_REGISTERED: ["这几包未登记，向交班人核对范围", "Absent from these registers. Check the sender’s scope."],
  IN_REGISTER_MISSING: ["已登记未收到，按位置补件", "Registered but missing. Request the indicated file."],
  UNLOCATED: ["有缺件无法归属，补齐后再判断", "Unidentified gaps. Recover the missing files first."],
  OUTSIDE_SCOPE: ["范围外的请求", "Outside the roster"],
  DIFFERENT_SOURCE: ["同号但来源不同", "Different source for this request"],
  UNBOUND: ["没有可核对的上游引用", "No upstream reference"],
} as const;

const choice = {
  saved: ["只收保存包", "Save only"],
  missing: ["已登记但未收到", "Registered, missing"],
  other: ["同版本换单", "Same version, wrong save"],
  rollback: ["两包都收到", "Both received"],
} as const;

function Artifacts({ value, l }: { value: Crosscheck; l: Label }) {
  const { result, body, pin, raw } = value;
  const inputs = [body.raw!, ...body.files!];
  const name = (kind: string, digest: string) => ".local/received/runproof-" + kind + "-" + digest.slice(0, 10) + ".json";
  const parts = result.batches.map(({ batch, register }, i) =>
    (i === 0 ? "--batch " : "--also ") + name("batch", batch) + " " + batch + (i === 0 ? " --register-pin " : " ") + register);
  return <details className="sh-export">
    <summary>{l("保存本次对账并用 Python 复核", "Save files and verify offline")}</summary>
    <p>{l("请核对另行保存的指纹。把下列文件按原名放到源码目录的 .local/received，执行下方命令。record_matches 为 true 表示文件与复算结果完全一致。退出 2 仍有待办，3 表示核验失败。", "Check the separately retained digests. Place all files under .local/received with their original names. Run the command below. A true record_matches means identical bytes. Exit 2 means follow-up, 3 means rejected.")}</p>
    <div className="sh-actions">
      <button type="button" onClick={() => download(body.roster!, "roster", result.roster_sha256)}>{l("上游清单", "Roster")}</button>
      {result.batches.map((r, i) =>
        <button type="button" key={r.batch} onClick={() => download(inputs[i], "batch", r.batch)}>{l("包 ", "Batch ")}{i + 1}</button>)}
      <button type="button" onClick={() => download(raw, "coverage", pin)}>{l("对账结果", "Coverage report")}</button>
    </div>
    <p>SHA-256 · {l("对账结果", "Coverage report")}<br /><code data-pin="coverage">{pin}</code></p>
    <CopyVerificationCommand label={l} copyLabel={l("复制复核命令", "Copy verification command")} previewAfterButton
      command={"python -E -S -B -X utf8 -m demo.shift reconcile --roster " + name("roster", result.roster_sha256)
        + " " + result.roster_sha256 + " " + parts.join(" ") + " --verify " + name("coverage", pin) + " " + pin} />
  </details>;
}

function Outcome({ value, l }: { value: Crosscheck; l: Label }) {
  const { result, roster, groups } = value;
  const held = result.cases.filter(c => c.status === "manual_review");
  return <div className="sh-outcome">
    <div role="status" className="sh-scope-status" data-open={!result.covered || result.pending > 0}>
      <strong>{result.covered ? l("来源全部对应", "All sources matched") : l("请核对交接范围", "Review the transfer scope")}</strong>
      <span>{l("来源", "Sources")} {result.received}/{result.items.length}</span>
      <span className={result.pending ? "sh-risk" : ""}>{l("合并待查", "Combined holds")} {result.pending}</span>
      <span>{l("合并后新发现", "New across batches")} {result.new_holds}</span>
    </div>
    <p>{result.batches.map((b, i) => l("包 ", "Batch ") + (i + 1) + l(" 单独待查 ", " holds alone ") + b.pending).join(" · ")}</p>
    {held.map(row =>
      <details key={row.key} open={row.new_hold} className="sh-cross">
        <summary>{row.new_hold && l("新冲突 · ", "New conflict · ")}{row.key}</summary>
        {row.findings.map(f =>
          <div key={f.code}><strong>{term(f.code, l)}</strong>
            {f.at.map(at => {
              const where = pointAt(groups, at);
              return <Point key={at} group={where.group} data={where.batch} point={where.point} l={l} />;
            })}</div>)}
        {row.next.map(code => <p key={code}>{term(code, l)}</p>)}
      </details>)}
    {result.other.map(r => <p key={r.where} className="sh-risk">
      {translate(l, disposition[r.reason])} · {r.key} · {r.where}</p>)}
    {!!result.missing.length && <p className="sh-risk">{l("缺少的包号与工单号", "Missing batch.ticket")} · {result.missing.join(", ")}</p>}
    {!!result.copies.length && <p>{l("重复文件只算一次", "Identical files count once")} · {result.copies.map(c => c.copy + " = " + c.first).join(", ")}</p>}
    <details open={!result.covered} className="sh-matches">
      <summary>{l("逐项核对来源", "Match each source")}</summary>
      <p>{l("位置按包号、工单号和版本排列。缺件只有前两项。", "Positions show batch, ticket and revision. Missing files have no revision.")}</p>
      {result.items.map((r, i) => {
        const src = roster.items[i];
        const found = r.match === "PRESENT" || r.match === "IN_HISTORY";
        return <div className="sh-line" key={r.item}>
          <div><strong>{src.turn ? l("退款轮次 ", "Refund turn ") + src.turn
            : src.kind === "intent" ? l("保存意图 ", "Save intent ") + r.item : l("配置快照 ", "Snapshot ") + r.item}</strong>
            <code>{r.key}</code>
            <details><summary>SHA-256 · {src.evidence.slice(0, 12)}…</summary>
              <code>{src.evidence}</code>
              <p>{l("标准工单指纹", "Standard ticket digest")}</p><code>{src.ticket}</code>
            </details></div>
          <strong className={found ? "" : "sh-risk"}>{translate(l, disposition[r.match])} {r.at.join(", ")}</strong>
        </div>;
      })}
    </details>
    <Artifacts value={value} l={l} />
    <p>{l("只对照所选范围和本次收到的文件。核对原始来源需用上游材料重建清单。不能据此重试。", "Results apply to these files only. Rebuild the roster from the originals to check provenance. No retry is authorized.")}</p>
  </div>;
}

type Fields = { tag: string; title: string; value: Attachment; update: (change: Partial<Attachment>) => void; l: Label };

function Pick({ tag, title, value, update, l }: Fields) {
  return <fieldset>
    <label>{title}
      <input type="file" name={tag} accept=".json" onChange={e => update({ file: e.target.files?.[0] })} />
    </label>
    <label>{title} SHA-256
      <input type="text" name={tag + "-pin"} spellCheck={false} autoComplete="off" value={value.pin}
        onChange={e => update({ pin: e.target.value.trim().toLowerCase() })} />
    </label>
    {tag !== "roster" && <label>{l("本包清单 SHA-256", "Register SHA-256")}
      <input type="text" name={tag + "-scope"} spellCheck={false} autoComplete="off" value={value.scope}
        onChange={e => update({ scope: e.target.value.trim().toLowerCase() })} />
    </label>}
  </fieldset>;
}

const blank = { pin: "", scope: "" };

export function ShiftCoverage({ data, l, earlier, remember }: {
  data: Shift; l: Label; earlier: Crosscheck | undefined; remember: (value?: Crosscheck) => void;
}) {
  const [extra, setExtra] = useState<Attachment[]>([]);
  const [scope, setScope] = useState<Attachment>(blank);
  const [mode, setMode] = useState<Example | null>(null);
  const [result, show] = useState<Crosscheck>();
  const [error, warn] = useState("");
  const [busy, wait] = useState(false);
  const controller = useRef<AbortController | null>(null);
  const examples = useRef<Awaited<ReturnType<typeof exampleInputs>> | null>(null);
  useEffect(() => () => { controller.current?.abort(); controller.current = null; }, []);

  function reset() {
    controller.current?.abort(); controller.current = null;
    wait(false); show(undefined); warn("");
  }
  async function run(key: Example | null) {
    reset(); setMode(key); wait(true);
    const task = controller.current = new AbortController();
    const timer = window.setTimeout(() => task.abort(), 12000);
    try {
      let body: ShiftInput;
      if (key) {
        const example = examples.current ?? await exampleInputs(await request({ op: "shift_roster_example" }, task.signal));
        if (controller.current !== task) return;
        examples.current = example;
        body = await example(key);
      } else {
        body = await coverageInput(data, scope.file!, scope.pin, extra);
      }
      if (controller.current !== task) return;
      const checked = await checkedCoverage(body, await request(body, task.signal));
      if (controller.current === task) show(checked);
    } catch (e) {
      if (controller.current === task) warn(shiftError(e, l));
    } finally {
      window.clearTimeout(timer);
      if (controller.current === task) wait(false);
    }
  }

  const ready = scope.file && pinPattern.test(scope.pin) && extra.every(x => x.file && pinPattern.test(x.pin) && pinPattern.test(x.scope));
  return <details className="sh-transfer sh-coverage">
    <summary>{l("对照上游清单，检查漏单和跨包冲突", "Check upstream coverage and conflicts across batches")}</summary>
    <div className="sh-actions">
      <button type="button" aria-pressed={!mode} onClick={() => { reset(); setMode(null); }}>{l("核对当前包", "Current batch")}</button>
      <button type="button" aria-pressed={!!mode} data-action="scope-example" onClick={() => void run("saved")}>
        {l("试试分包样例", "Try a split example")}</button>
    </div>
    {mode && <>
      <p>{l("独立合成样例，不影响当前包。同一次配置保存有两份快照。先收到保存成功的证据，第二份呢？",
        "Separate synthetic example. The current batch is unchanged. Two snapshots are expected for one save. The first shows success. What about the other?")}</p>
      <div className="sh-actions">
        {(Object.keys(choice) as Example[]).map(key => <button type="button" key={key} data-variant={key}
          aria-pressed={mode === key} onClick={() => void run(key)}>{translate(l, choice[key])}</button>)}
      </div>
    </>}
    <div hidden={!!mode}>
      <p>{l("包 1 取当前核验结果。请提供从退款会话或保存原件独立生成的 roster.json 和另行保存的指纹。可以再加 3 包。仅限合成文件。", "Batch 1 uses the current result. Supply roster.json derived from original refund or save evidence and its independent digest. Add up to three batches. Synthetic files only.")}</p>
      <code>{data.pin}</code>
      <div className="sh-scope-form">
        <Pick tag="roster" title={l("上游清单", "Upstream roster")} value={scope} l={l}
          update={change => { reset(); setScope({ ...scope, ...change }); }} />
        {extra.map((x, i) => <Pick key={i} title={l("交接包 ", "Batch ") + (i + 2)} l={l} value={x} tag={"extra-" + i}
          update={change => { reset(); setExtra(extra.map((row, j) => j === i ? { ...row, ...change } : row)); }} />)}
        <div className="sh-actions">
          {extra.length < 3 && <button type="button" data-action="add-extra" onClick={() => { reset(); setExtra([...extra, blank]); }}>{l("再加一包", "Add another batch")}</button>}
          {!!extra.length && <button type="button" onClick={() => { reset(); setExtra(extra.slice(0, -1)); }}>{l("移除最后一包", "Remove last batch")}</button>}
          <button type="button" className="sh-primary" data-action="check-scope" disabled={!ready || busy}
            onClick={() => void run(null)}>{l("核对上游范围", "Check coverage")}</button>
        </div>
      </div>
    </div>
    {busy && <p role="status">{l("正在逐包复算…", "Rechecking batches…")}</p>}
    {error && <p role="alert">{error}</p>}
    {earlier && <div className="sh-gap">
      <strong>{l("已留存上一班对账", "Earlier check retained")} · {l("待查", "Holds")} {earlier.result.pending}</strong>
      <code>{earlier.pin}</code>
      <button type="button" onClick={() => remember()}>{l("清除上一班对账", "Clear earlier check")}</button>
    </div>}
    {result && <Outcome key={result.pin} value={result} l={l} />}
    {result && earlier?.pin !== result.pin && <button data-action="remember-coverage" type="button"
      onClick={() => remember(result)}>{earlier ? l("用本次替换上一班对账", "Replace earlier check with this one")
        : l("保留为上一班对账", "Retain as earlier check")}</button>}
    {earlier && result && earlier.pin !== result.pin &&
      <ShiftCoverageHistory key={earlier.pin + result.pin} before={earlier} after={result} l={l} />}
  </details>;
}
