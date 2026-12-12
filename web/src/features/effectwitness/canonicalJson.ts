import { record } from "./batchReportModel";

// Same ASCII JSON encoding as the Python producer. Field names are fixed ASCII names.
export function canonicalJson(value: unknown) {
  const text = JSON.stringify(value, (_, item: unknown) => record(item)
    ? Object.fromEntries(Object.keys(item).sort().map(key => [key, item[key]])) : item);
  return text.replace(/[\u007f-\uffff]/g, ch => "\\u" + ch.charCodeAt(0).toString(16).padStart(4, "0"));
}
