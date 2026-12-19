import { requestKey, isHash } from "./batchReportModel";
import type { OpenSeries } from "./seriesKit";
import type { AgentComparison, ReplyPin, Source } from "./seriesAgentReports";
import type { SeriesRow } from "./seriesModel";

export type ReviewEngine = "direct" | "openjiuwen" | "pydantic-ai";

function commandParts(input: OpenSeries, row: SeriesRow, locale: "zh-CN" | "en-US") {
  const t = (cn: string, en: string) => locale === "zh-CN" ? cn : en;
  if (requestKey({ tool: row.tool, request_id: row.request }) !== row.key ||
      !input.series.rows.includes(row)) throw Error("INVALID_SELECTION");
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
  return { lines, args, prompt, t, pin };
}

export function seriesCommand(input: OpenSeries, row: SeriesRow, locale: "zh-CN" | "en-US", engine: ReviewEngine,
  selectedPin?: string) {
  if (!["direct", "openjiuwen", "pydantic-ai"].includes(engine)) throw Error("INVALID_SELECTION");
  const { series } = input;
  const { lines, args, prompt, t, pin } = commandParts(input, row, locale);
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

type Locale = "zh-CN" | "en-US";
export type Recheck = "comparison" | "separate" | Source;
const sources = ["direct", "openjiuwen", "langgraph", "pydantic-ai", "mcp"];

function selectedParts(input: OpenSeries, row: SeriesRow, locale: Locale) {
  const parts = commandParts(input, row, locale);
  const { args, prompt, t, pin } = parts;
  if (!input.inventory) throw Error("INVALID_SELECTION");
  args.push("--kit", prompt("$rpKit", t("完整原件文件", "Complete kit file")), pin(input.sha256),
    "--investigate-key", "'" + row.key + "'");
  return parts;
}

function checkSavedComparison(parts: ReturnType<typeof selectedParts>, digest: string) {
  const { args, t, pin, prompt } = parts;
  args.push("--check-comparison", prompt("$rpComparison", t("本笔对照文件", "Comparison file")), pin(digest));
}

function reviewCommand({ args, lines, t }: ReturnType<typeof selectedParts>) {
  const summary = t("zh-CN", "en-US");
  lines.push("& $py -E -S -B -X utf8 -m integrations.openjiuwen.investigate_series " + args.join(" ") + " --summary " + summary);
  return lines.join("\n");
}

function checkReplies(parts: ReturnType<typeof selectedParts>, replies: ReplyPin[]) {
  const { args, prompt, t, pin } = parts;
  for (const [index, report] of replies.entries()) {
    const message = t("回复文件 ", "Reply file ") + (index + 1) + " · " + report.source + " · " + report.sha256.slice(0, 12);
    args.push("--compare-brief", prompt("$rpReply" + (index + 1), message), pin(report.sha256));
  }
}

function validReplies(replies: ReplyPin[]) {
  return replies.length > 0 && replies.length <= 5 && new Set(replies.map(r => r.source)).size === replies.length &&
    replies.every(r => sources.includes(r.source) && isHash(r.sha256));
}

export function omissionCommand(input: OpenSeries, row: SeriesRow, locale: Locale, files: string | ReplyPin[]) {
  const parts = selectedParts(input, row, locale);
  if (typeof files === "string") checkSavedComparison(parts, files);
  else if (validReplies(files)) checkReplies(parts, files);
  else throw Error("INVALID_SELECTION");
  return reviewCommand(parts);
}

export function comparisonCommand(input: OpenSeries, row: SeriesRow, locale: Locale, result: AgentComparison, task: Recheck) {
  const parts = selectedParts(input, row, locale);
  const { args, prompt, t, pin } = parts;
  const key = result.facts.cases[0];
  const replies = result.reports;
  if (result.facts.kit.sha256 !== input.sha256 || result.facts.cases.length !== 1 || requestKey(key) !== row.key ||
      !validReplies(replies)) throw Error("INVALID_SELECTION");
  if (task === "separate") {
    checkReplies(parts, replies);
  } else {
    checkSavedComparison(parts, result.sha256);
    if (task !== "comparison") {
      if (!replies.some(r => r.source === task)) throw Error("INVALID_SELECTION");
      const target = t("恢复到 .local 下的新 JSON 文件", "New JSON file under .local");
      args.push("--recover-brief", task, prompt("$rpRestored", target));
    }
  }
  return reviewCommand(parts);
}

export type Capture = Source | "register" | "reconnect";

export function captureCommand(input: OpenSeries, row: SeriesRow, locale: Locale, mode: Capture) {
  const { lines, args, prompt, t } = selectedParts(input, row, locale);
  const connector = mode === "register" || mode === "reconnect" || mode === "mcp";
  if (!connector && !sources.includes(mode)) throw Error("INVALID_SELECTION");
  if (connector) {
    args.push(mode === "register" ? "--register" : "--probe");
    if (mode === "reconnect") {
      args.push("--connector", prompt("$rpConnector", "workswarm.json"),
        prompt("$rpConnectorPin", t("另行保留的连接文件 SHA-256", "Separate connector SHA-256")), "--reconnect");
    } else {
      const label = t("在 .local 下使用的目录名，留空用默认值", "Folder name under .local, blank for default");
      args.push("--scope", prompt("$rpScope", label));
      lines.push("if (-not $rpScope) { $rpScope = 'jiuwenswarm-handoff' }");
    }
  } else args.push("--agent-brief", "--engine", mode);
  if (mode !== "register") {
    args.push("--save-brief", prompt("$rpOutput", t("在 .local 下另存为新 JSON 文件", "New JSON file under .local")));
    if (mode === "openjiuwen") {
      lines.push("$rpAudit = $rpOutput + '.audit'");
      args.push("--audit-dir", "$rpAudit");
    }
  }
  const python = mode === "direct" ? "& $py -E -S" : "& $sdkPy -E -s";
  const script = connector ? "integrations.jiuwenswarm.prepare_series" : "integrations.openjiuwen.investigate_series";
  lines.push(python + " -B -X utf8 -m " + script + " " + args.join(" ") + " --summary " + t("zh-CN", "en-US"));
  return lines.join("\n");
}
