import { useEffect, useState } from "react";
import { useI18n } from "../../i18n";
import { sha256Hex } from "../../app/browserChecks";
import "./businessProbe.css";

type Result = {
  decision: "confirmed" | "rolled_back" | "matches" | "hold";
  steps: { action: string; result: unknown }[];
  source_sha256: string;
  writes_authorized: false;
  verdict?: { reason: string };
};

type State = { version: number; content: string };
type Observation = State & {
  bound: boolean; receipt: { result: State } | null; rollback: boolean; original: State | null;
};

export default function BusinessProbe() {
  const zh = useI18n().locale === "zh-CN";
  const t = (cn: string, en: string) => zh ? cn : en;
  const [option, setOption] = useState("config/restore");
  const [result, setResult] = useState<Result>();
  const [waiting, setWaiting] = useState(false);
  const [failed, setFailed] = useState(false);
  const [attached, setAttached] = useState<string[]>([]);
  useEffect(() => {
    if (location.hostname !== "127.0.0.1") return;
    const controller = new AbortController();
    fetch("/api/inquiry-lab", { credentials: "omit", redirect: "error", cache: "no-store", signal: controller.signal })
      .then(r => r.json()).then(data => {
        if (data.schema === "runproof-lab/v1" && Array.isArray(data.attached)) setAttached(data.attached);
      }).catch(() => {});
    return () => controller.abort();
  }, []);
  const [probe, condition] = option.split("/");
  const config = probe === "config";
  const labels: Record<string, string> = {
    current: "读取当前版本", receipt: "核对原请求回执", history: "查询原版本历史",
    confirmed: "提议确认", rolled_back: "提议回滚已完成", retry: "提议重发", hold: "建议停手", readback: "读取详情", subject: "作品与季",
    unique: "唯一观看记录", record: "档期与评分", collection: "当前无收藏",
  };
  function step({ action, result }: Result["steps"][number]) {
    const state = (v: State) => "v" + v.version + " · " + v.content;
    let title = zh ? labels[action] : action;
    let warning = result == null || result === false || ["hold", "retry"].includes(action);
    if (typeof result === "boolean") title = (result ? "✓ " : "× ") + title;
    else if (result == null) title += t("不可用", " unavailable");
    else {
      const v = result as Observation;
      if (action === "current") title = t("当前 ", "Current ") + state(v);
      if (action === "history" && v.original) title = t("历史 ", "History ") + state(v.original);
      if (action === "receipt") {
        if (!v.bound) title = t("回执来源不符", "Foreign receipt");
        else if (v.receipt?.result) title = t("回执 ", "Receipt ") + state(v.receipt.result);
        else if (v.rollback) title = t("回滚记录", "Rollback record");
        else title = t("原回执缺失", "Receipt missing");
        warning = !v.bound || (!v.receipt && !v.rollback);
      }
    }
    return <li key={action} className={warning ? "bp-flag" : ""}>{title}</li>;
  }
  async function inspect() {
    setWaiting(true);
    setResult(undefined);
    setFailed(false);
    try {
      if (location.hostname !== "127.0.0.1") throw Error();
      const body = JSON.stringify({ probe, condition });
      const response = await fetch("/api/inquiry-lab", {
        method: "POST", headers: { "Content-Type": "application/json" }, body,
        credentials: "omit", redirect: "error", signal: AbortSignal.timeout(12000),
      });
      if (!response.ok || response.headers.get("X-Request-Sha256") !== await sha256Hex(new TextEncoder().encode(body))) throw Error();
      const data: Result = await response.json();
      if (!Array.isArray(data.steps) || !data.steps.length || data.writes_authorized !== false ||
        !(config ? ["hold", "confirmed", "rolled_back"] : ["hold", "matches"]).includes(data.decision)) throw Error();
      setResult(data);
    } catch { setFailed(true); }
    finally { setWaiting(false); }
  }
  return <details className="bp-case">
    <summary>{t("单独调查业务变化", "Investigate business effects")} · ConfigCenter / ACGN</summary>
    <div className="bp-controls">
      <select aria-label={t("业务条件", "Business condition")} value={option} disabled={waiting}
        onChange={e => { setOption(e.target.value); setResult(undefined); setFailed(false); }}>
        <optgroup label="ConfigCenter">
          {attached.includes("config") && <option value="config/attached">{t("已载入的保存调查", "Attached save investigation")}</option>}
          <option value="config/restore">{t("保存后被他人改回", "Restored by another operator")}</option>
          <option value="config/keep">{t("内容相同，有回执", "Same content, receipt present")}</option>
          <option value="config/missing">{t("内容相同，缺回执", "Same content, missing receipt")}</option>
          <option value="config/unavailable">{t("无法读取状态", "Readback unavailable")}</option>
        </optgroup>
        <optgroup label="ACGN History Analyzer">
          {attached.includes("acgn") && <option value="acgn/attached">{t("已载入的作品详情", "Attached subject detail")}</option>}
          <option value="acgn/clean">{t("已看过，当前无收藏", "Watched, not on wishlist")}</option>
          <option value="acgn/other">{t("季数不符", "Wrong season")}</option>
          <option value="acgn/duplicate">{t("重复观看记录", "Duplicate records")}</option>
          <option value="acgn/retained">{t("仍在想看列表", "Still on wishlist")}</option>
          <option value="acgn/missing">{t("缺少收藏字段", "Collection field missing")}</option>
        </optgroup>
      </select>
      <button type="button" disabled={waiting} onClick={inspect}>{t("核对变化", "Inspect change")}</button>
    </div>
    <p>{condition === "attached" ? t("本机启动时已按指纹复核，未连接业务服务。", "Pinned at startup. No service connection.") : config
      ? t("本机 SQLite 独立事务 · v1 内容 A 改为 v2 内容 B，随后另一人保存 v3。离线策略自行选择查询。", "Isolated SQLite transaction · A → B in v2, followed by another save in v3. Offline policy.")
      : t("按详情接口核对离线样本 · 作品 731 第 2 季，2026 年 10 月档，47 / 50 分。仅检查当前状态。", "Offline detail contract · #731 season 2, Oct 2026, score 47/50. Current state only.")}</p>
    {failed && <p role="alert">{t("核对失败，请检查本机服务。", "Check your local service.")}</p>}
    {result && <div aria-live="polite">
      <ul>{result.steps.map(step)}</ul>
      <strong>{result.decision === "matches" ? t("当前状态符合要求，无法归因到本次调用", "Current state matches. Attribution unknown.")
        : result.decision === "rolled_back" ? t("已有回滚证据", "Rollback confirmed")
        : result.decision === "confirmed" ? t("已证实原保存", "Original save confirmed")
        : t("停手核对，不重复写入", "Hold for review. Do not retry.")}</strong>
      <details><summary>{t("逐步读回与证据指纹", "Observed steps and source digest")}</summary>
        <pre>{JSON.stringify(result, null, 2)}</pre></details>
    </div>}
  </details>;
}
