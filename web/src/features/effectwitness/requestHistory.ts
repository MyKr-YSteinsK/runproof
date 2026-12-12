import type { SavedComparison } from "./batchComparisonModel";
import { isHash, record, type FollowUp } from "./batchReportModel";

export type RequestRow = SavedComparison["rows"][number];
export type ReadingStage = {
  side: "before" | "after";
  kind: "ORIGINAL" | "SUPPLEMENT" | "UNMATCHED_SUPPLEMENT" | "ABSENT";
  status?: string;
  reason?: string;
  versions?: string[];
  effects?: string[];
  entry?: string;
  files?: Record<string, string>;
  conflict: boolean;
};

const text = (value: unknown) => typeof value === "string" && /^[A-Z_]{2,100}$/.test(value) ? value : undefined;
const version = (value: unknown) => typeof value === "string" && /^[1-9][0-9]{0,18}$/.test(value) ? value : "—";

type Observation = Omit<ReadingStage, "side" | "conflict">;

export function observationsFor(tool: RequestRow["tool"], reading: RequestRow["before"]): Observation[] {
  if (!reading) return [{ kind: "ABSENT" }];
  const { evidence: item, files: originals, entrySha256, effects } = reading;
  function stage(sample: Record<string, unknown>, kind: ReadingStage["kind"]): Observation {
    const files: Record<string, string> = {};
    if (kind === "ORIGINAL") {
      for (const [name, pin] of Object.entries(originals)) {
        if (name !== "additional-snapshot.json") files[name] = pin;
      }
    } else if (kind === "SUPPLEMENT" && isHash(sample.snapshotSha256)) {
      files["additional-snapshot.json"] = sample.snapshotSha256;
    }
    return { kind, status: text(sample.status), reason: text(sample.reason),
      entry: entrySha256, files, effects,
      versions: tool === "inspect_config_save" && kind !== "UNMATCHED_SUPPLEMENT"
        ? [sample.beforeVersion, sample.originalVersion, sample.currentVersion].map(version) : undefined };
  }
  const readings = [stage(record(item.original) ? item.original : item, "ORIGINAL")];
  if (record(item.additional)) {
    readings.push(stage(item.additional, item.comparable === true ? "SUPPLEMENT" : "UNMATCHED_SUPPLEMENT"));
  }
  return readings;
}

function stages(row: RequestRow, side: ReadingStage["side"]): ReadingStage[] {
  return observationsFor(row.tool, row[side]).map(item => ({ ...item, side, conflict: false }));
}

export function requestHistory(row: RequestRow) {
  const before = stages(row, "before");
  const after = stages(row, "after");
  const timeline = [...before, ...after];
  for (const group of row.change === "CONTRADICTORY_EVIDENCE" ? [timeline] : [before, after]) {
    const valid = group.filter(step => step.kind !== "UNMATCHED_SUPPLEMENT");
    const terminal = valid.filter(step => step.status === "CONFIRMED_COMMITTED" || step.status === "CONFIRMED_ROLLED_BACK");
    const opposed = new Set(terminal.map(step => step.status)).size > 1;
    for (const step of valid) {
      step.conflict = step.reason === "CONTRADICTORY_EVIDENCE" || (opposed && terminal.includes(step));
    }
  }
  let needed: FollowUp | "identity" | null = null;
  if (row.manual) {
    if (row.change.startsWith("ORIGINAL_IDENTITY_")) needed = "identity";
    else if (row.change === "CONTRADICTORY_EVIDENCE" || timeline.some(step => step.conflict)) needed = "conflict";
    else needed = (row.after ?? row.before)?.followUp ?? "review";
  }
  return { timeline, needed };
}
