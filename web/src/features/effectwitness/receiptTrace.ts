import { record } from "./batchReportModel";
import { canonicalJson } from "./canonicalJson";

const fields = {
  order_id: ["订单编号", "order ID"], receipt_id: ["收据编号", "receipt ID"],
  status: ["收据状态", "receipt status"], committed_revision: ["提交版本", "committed revision"],
  amount_minor: ["金额", "amount"], currency: ["币种", "currency"],
};
type Field = keyof typeof fields;
type Row = { number_first: number | null; content_first: number; changed: Field[]; unknown: Field[] };
export type ReceiptTrace = { same_report_as: number | null; available: boolean; rows: Row[] };

function position(n: unknown, max: number): n is number {
  return typeof n === "number" && Number.isInteger(n) && n > 0 && n <= max;
}

function validRow(row: unknown, pos: number): row is Row {
  if (!record(row) || !position(row.content_first, pos)
    || !(row.number_first === null || position(row.number_first, pos))
    || !Array.isArray(row.changed) || !Array.isArray(row.unknown)) return false;
  const keys = [...row.changed, ...row.unknown];
  return new Set(keys).size === keys.length && keys.every(k => typeof k === "string" && Object.hasOwn(fields, k))
    && (row.number_first !== null || row.unknown.includes("receipt_id"));
}

type Source = { receipt_trace?: ReceiptTrace; receipts: string[]; order: string; execution: string; effect: string };
export function validTraces(items: Source[], detailed: boolean) {
  return items.every((item, index) => {
    const trace = item.receipt_trace;
    if (!detailed) return trace === undefined;
    if (!trace || typeof trace.available !== "boolean" || !Array.isArray(trace.rows)
      || trace.rows.length !== item.receipts.length || (!trace.available && (trace.rows.length || item.order !== "?"))) return false;
    if (trace.same_report_as !== null) {
      if (!position(trace.same_report_as, index)) return false;
      const prev = items[trace.same_report_as - 1];
      if (prev.receipt_trace?.same_report_as !== null || prev.receipt_trace.available !== trace.available
        || prev.order !== item.order || prev.execution !== item.execution || prev.effect !== item.effect
        || canonicalJson(prev.receipts) !== canonicalJson(item.receipts)
        || canonicalJson(prev.receipt_trace.rows) !== canonicalJson(trace.rows)) return false;
    }
    return trace.rows.every((row, i, rows) => {
      if (!validRow(row, i + 1)) return false;
      if (row.number_first !== null && rows[row.number_first - 1].number_first !== row.number_first) return false;
      const first = row.content_first - 1;
      return first === i || (item.receipts[first] === item.receipts[i] && canonicalJson(rows[first]) === canonicalJson(row));
    });
  });
}

export function rowDescription(row: Row, pos: number, zh: boolean) {
  const parts = [];
  const { number_first: first, content_first: same } = row;
  if (first === null) parts.push(zh ? "无有效编号" : "No valid ID");
  else if (first === pos) parts.push(zh ? "本份首次出现此编号" : "First occurrence of this ID");
  else if (same === pos) parts.push(zh ? "与 #" + first + " 同号但内容不同" : "Same ID as #" + first + ", different content");
  if (same !== pos) parts.push(zh ? "与 #" + same + " 内容相同" : "Same content as #" + same);
  const names = (keys: Field[]) => keys.map(k => fields[k][zh ? 0 : 1]).join(" / ");
  if (row.changed.length) parts.push(zh ? "与执行时不同" : "Changed since execution", names(row.changed));
  if (row.unknown.length) parts.push(zh ? "无法核对" : "Cannot compare", names(row.unknown));
  return parts.join(" · ");
}
