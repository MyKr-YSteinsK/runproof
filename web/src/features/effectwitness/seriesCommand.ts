import { requestKey, isHash } from "./batchReportModel";
import type { OpenSeries } from "./seriesKit";
import type { SeriesRow } from "./seriesModel";

export type ReviewEngine = "direct" | "openjiuwen" | "pydantic-ai";

export function seriesCommand(input: OpenSeries, row: SeriesRow, locale: "zh-CN" | "en-US", engine: ReviewEngine,
  selectedPin?: string) {
  const { series } = input;
  const t = (cn: string, en: string) => locale === "zh-CN" ? cn : en;
  if (requestKey({ tool: row.tool, request_id: row.request }) !== row.key ||
      !series.rows.includes(row) || !["direct", "openjiuwen", "pydantic-ai"].includes(engine)) throw Error("INVALID_SELECTION");
  const pin = (digest: string) => {
    if (!isHash(digest)) throw Error("INVALID_DIGEST");
    return "'" + digest + "'";
  };
  const lines: string[] = [];
  const args: string[] = [];
  function prompt(name: string, message: string) {
    lines.push(name + " = (Read-Host '" + message + "').Trim().Trim('\"')");
    return name;
  }
  if (input.inventory) {
    args.push("--kit", prompt("$rpKit", t("完整原件文件", "Complete kit file")), pin(input.sha256));
  } else {
    for (const [i, source] of series.sources.entries()) {
      const batch = i + 1;
      args.push("--handoff", prompt("$rpBatch" + batch, t("第 " + batch + " 批原件目录", "Originals for batch " + batch)),
        pin(source.indexSha256));
    }
    for (const [i, receipt] of series.receipts.entries()) {
      const label = t("第 " + receipt.batch + " 批人工回执", "Receipt for batch " + receipt.batch);
      args.push("--receipt", prompt("$rpReceipt" + (i + 1), label + " " + receipt.sha256.slice(0, 12)), pin(receipt.sha256));
    }
  }
  if (selectedPin !== undefined || series.one) args.push("--investigate-key", "'" + row.key + "'");
  if (selectedPin !== undefined || !input.inventory) {
    const title = selectedPin !== undefined || series.one ? t("单笔调查档案", "Selected request dossier") :
      t("整组调查档案", "Full dossier");
    args.push("--verify-dossier", prompt("$rpFile", title), "--dossier-sha256", pin(selectedPin ?? input.sha256));
  }
  if (engine !== "direct") args.push("--engine", engine);
  if (engine === "openjiuwen") {
    lines.push("$rpAudit = Join-Path '.local' ('series-' + [guid]::NewGuid().ToString('N'))");
    args.push("--audit-dir", "$rpAudit");
  }
  const python = engine === "direct" ? "& $py -E -S" : "& $sdkPy -E -s";
  const summary = locale === "zh-CN" ? "zh-CN" : "en-US";
  lines.push(python + " -B -X utf8 -m integrations.openjiuwen.investigate_series " + args.join(" ") + " --summary " + summary);
  return lines.join("\n");
}
