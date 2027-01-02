import { useEffect, useRef, useState } from "react";
import { canonicalChange, maxChangeBytes, postChange, type ChangeReport, type Finding } from "./changeReviewApi";
import "./changeStrategy.css";

type Action = "receipt" | "history" | "current" | "active" | "confirm" | "hold";
type Route = { steps: { action: Action }[]; review: Finding };
type Totals = { reads: number; supported: number };
type Trace = {
  rows: { id: string; baseline: Route; agent: Route }[];
  summary: { baseline: Totals; agent: Totals };
};

export function verifyTrace(raw: string, report: ChangeReport): Trace {
  const t = JSON.parse(raw);
  if (t.schema !== "runproof.change-agent.v1" || t.engine !== "rules" || t.writes_authorized !== false ||
      t.new_provider_requests !== 0 || t.input_sha256 !== report.input_sha256 ||
      !Array.isArray(t.rows) || t.rows.length !== report.rows.length ||
      t.rows.some((r: Trace["rows"][number], i: number) => r.id !== report.rows[i].id ||
        [r.baseline, r.agent].some(s => s.review.id !== r.id || s.steps.length < 2 || s.steps.length > 4))) {
    throw Error("TRACE");
  }
  return t;
}

// The external engine label is a declaration. Only an exact replay of the remaining bytes is accepted.
export function sameSdkTrace(file: string, trace: Trace) {
  return file === canonicalChange({ ...trace, engine: "openjiuwen/rules" });
}

export default function ChangeStrategy({ report, index, zh }: { report: ChangeReport; index: number; zh: boolean }) {
  const [trace, setTrace] = useState<Trace>();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<"error" | "rejected" | "match">();
  const open = useRef<HTMLInputElement>(null);
  const work = useRef<AbortController | null>(null);
  useEffect(() => () => work.current?.abort(), []);
  const t = (cn: string, en: string) => zh ? cn : en;
  const actions = {
    receipt:t("查回执","Receipt"), history:t("查历史","History"), current:t("读现状","Current"),
    active:t("确认提交且现值一致","Confirm and match"), confirm:t("确认原提交","Confirm"), hold:t("停手","Hold"),
  };
  const status = { supported:t("有据","Supported"), blocked:t("已拦截","Blocked"), unnecessary_hold:t("多余停手","Avoidable hold") };
  async function compare(file?: File) {
    if (work.current) return;
    const task = work.current = new AbortController();
    const timeout = setTimeout(() => task.abort(), 20000);
    setBusy(true);
    setMessage(undefined);
    try {
      if (!file) {
        const raw = await postChange(JSON.stringify({ strategies: report.input }), task.signal);
        task.signal.throwIfAborted();
        setTrace(verifyTrace(raw, report));
      } else {
        if (!trace || file.size > maxChangeBytes) throw Error("SIZE");
        const raw = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(await file.arrayBuffer());
        task.signal.throwIfAborted();
        setMessage(sameSdkTrace(raw, trace) ? "match" : "rejected");
      }
    } catch {
      setMessage(file ? "rejected" : "error");
    } finally {
      clearTimeout(timeout);
      work.current = null;
      setBusy(false);
    }
  }
  return <div className="cr-strategy">
    <div className="cr-toolbar">
      <strong>{t("如果 Agent 换一种查法","Compare investigation paths")}</strong>
      {!trace ? <button disabled={busy} onClick={() => compare()}>{t("对照整批策略","Compare batch")}</button> :
        <button disabled={busy} onClick={() => open.current?.click()}>{t("核对 openJiuwen 轨迹","Check openJiuwen trace")}</button>}
      <input type="file" hidden ref={open} accept=".json" onChange={e => {
        const file = e.target.files?.[0]; e.target.value = ""; if (file) void compare(file);
      }} />
    </div>
    {trace && <>
      <p>{t("本机固定策略 · 本笔查询顺序与整批成本","Local rules · case steps and batch cost")}</p>
      {(["baseline", "agent"] as const).map(side => {
        const route = trace.rows[index][side];
        const totals = trace.summary[side];
        return <div className="cr-route" key={side}>
          <div><strong>{side === "agent" ? t("按证据调查","Follow evidence") : t("只看现状","Current only")}</strong>
            <small>{t("整批有据","Supported")} {totals.supported}/{trace.rows.length} · {totals.reads} {t("次查询","reads")}</small></div>
          <ol>{route.steps.map(({action}) => <li key={action}>{actions[action]}</li>)}</ol>
          <strong className={route.review.assessment}>{status[route.review.assessment]}</strong>
        </div>;
      })}
    </>}
    {message === "match" && <p role="status">{t("整批轨迹与本机复算一致。不能据此认证执行者身份。","Batch trace matches replay. Runner identity is unverified.")}</p>}
    {message === "rejected" && <p role="alert">{t("轨迹不符。请选择同一批输入由 openJiuwen 生成的原始 agent.json。","Choose the original openJiuwen agent.json for this batch.")}</p>}
    {message === "error" && <p role="alert">{t("未获得同批策略结果，请检查本机服务。","Check your local service and retry.")}</p>}
  </div>;
}
