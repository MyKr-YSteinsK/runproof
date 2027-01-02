import { useEffect, useRef, useState } from "react";
import { postChange } from "./changeReviewApi";
import { reviewRequest, type Slots } from "./nativeFiles";

type First = "current" | "receipt";
type Row = Record<First, (First | "history")[]>;
type Preview = { first: First; rows: Row[] };
type Props = { slots: Slots; sha: string; t: (cn: string, en: string) => string };

export async function previewOrder(slots: Slots, sha: string, current: number, receipt: number,
    signal: AbortSignal): Promise<Preview> {
  const prior = { n: 100, current, receipt };
  const request = { order: JSON.parse(reviewRequest("config", slots)), prior, review_sha256: sha };
  const response = JSON.parse(await postChange(JSON.stringify(request), signal));
  const first = receipt > current ? "receipt" : "current";
  const valid = (row: Row, key: First) => {
    const route = row?.[key];
    const order = key === "current" ? ["current", "receipt", "history"] : ["receipt", "current", "history"];
    return Array.isArray(route) && route.length > 0 && route.length <= 3 && route.every((s, i) => s === order[i]);
  };
  if (response?.schema !== "runproof.evidence-order.v1" || response.review_sha256 !== sha ||
      response.first !== first || response.prior?.n !== 100 || response.prior.current !== current ||
      response.prior.receipt !== receipt || !Array.isArray(response.rows) ||
      response.rows.length !== (slots.supplement ? 2 : 1) ||
      !response.rows.every((r: Row) => valid(r, "current") && valid(r, "receipt"))) throw Error("INVALID");
  signal.throwIfAborted();
  return { first, rows: response.rows };
}

export default function OrderPreview({ slots, sha, t }: Props) {
  const [result, setResult] = useState<Preview>();
  const [state, setState] = useState<"idle" | "busy" | "failed">("idle");
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);
  function clear() {
    active.current?.abort();
    active.current = null;
    setResult(undefined);
    setState("idle");
  }
  async function compare(data: FormData) {
    clear();
    const controller = active.current = new AbortController();
    const timer = setTimeout(() => controller.abort(), 15000);
    setState("busy");
    try {
      const rows = await previewOrder(slots, sha, Number(data.get("current")), Number(data.get("receipt")), controller.signal);
      if (active.current === controller) { setResult(rows); setState("idle"); }
    } catch {
      if (active.current === controller) setState("failed");
    } finally {
      clearTimeout(timer);
      if (active.current === controller) active.current = null;
    }
  }

  const labels = { current: t("现状", "State"), receipt: t("回执", "Receipt"), history: t("历史", "History") };
  return <details className="nr-order">
    <summary>{t("换个查询顺序，能少查几次？", "Would a different read order save a step?")}</summary>
    <p>{t("填入同一来源前 100 笔各缺几次，也可试填假设值。先查更常缺的一项，次数相同先查现状。",
      "Enter missing counts per 100 earlier cases, or try an estimate. Check the more frequent gap first. Ties start with state.")}</p>
    <form onInput={clear} onSubmit={event => { event.preventDefault(); void compare(new FormData(event.currentTarget)); }}>
      {(["current", "receipt"] as const).map(k => <label key={k}>
        {t("缺", "Missing ") + labels[k]}<input type="number" name={k} min="0" max="100" required step="1" />
      </label>)}
      <button type="submit" disabled={state === "busy"}>{t("本机复算", "Recalculate locally")}</button>
    </form>
    <p>{t("仅把所选原件发回本机复算，不调用模型，不更改原复核单。", "Reuses selected files locally. No model calls or changes to your review.")}</p>
    {state === "failed" && <p role="alert">{t("未能核对原件或复核单，请重新核对。", "Unable to match the files and review. Verify again.")}</p>}
    {result && <div aria-live="polite">{result.rows.map((row, i) => {
      const first = result.first;
      const other = first === "current" ? "receipt" : "current";
      const delta = row[first].length - row[other].length;
      return <section key={i}>
        <strong>{i ? t("补件后", "After supplement") : t("初次核对", "Initial review")} · {delta === 0
          ? t("两种顺序次数相同", "Equal reads")
          : delta < 0 ? t("按缺失率少查 1 次", "One fewer read") : t("按缺失率多查 1 次", "One extra read")}</strong>
        {([first, other] as const).map((key, j) => <p key={key}>{j ? t("对照", "Alternative") : t("按缺失率", "By frequency")}
          {" · "}{row[key].map(k => labels[k]).join(" → ")}</p>)}
      </section>;
    })}</div>}
  </details>;
}
