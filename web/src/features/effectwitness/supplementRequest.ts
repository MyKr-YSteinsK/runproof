import type { Receipt } from "./configReceipt";
import type { reviewSelection } from "./reviewSelection";

export const requestLimit = 2048;

type Label = (zh: string, en: string) => string;
type Entry = Receipt["missing"][number];

export function roleName(label: Label, item: Pick<Entry, "role" | "slot">) {
  const roles = {
    intent: label("原意图", "Intent"), snapshot: label("原快照", "Original snapshot"),
    record: label("调查记录", "Review record"), handoff: label("交接说明", "Handoff"),
    followUp: label("补件", "Follow-up"),
  };
  return roles[item.role] + (item.slot === undefined ? "" : " #" + item.slot);
}

export function missingFiles(missing: Entry[], label: Label) {
  const groups = new Map<string, string[]>();
  for (const item of missing) {
    const names = groups.get(item.sha256) ?? [];
    names.push(roleName(label, item));
    groups.set(item.sha256, names);
  }
  return Array.from(groups, ([sha256, names]) => ({ sha256, roles: names.join(" · ") }));
}

export type Preview = ReturnType<typeof reviewSelection> & { scope: string };

export function sameMissing(preview: Preview | null | undefined, missing: Entry[]) {
  return preview && preview.state !== "invalid" && preview.missing.length === missing.length
    && preview.missing.every(({ role, slot, sha256 }, i) => role === missing[i].role
      && slot === missing[i].slot && sha256 === missing[i].sha256);
}

export function missingSummary(missing: Entry[], label: Label, preview?: Preview | null) {
  const listed = sameMissing(preview, missing);
  return missingFiles(missing, label).map(({ roles, sha256 }) =>
    listed ? roles : roles + " · " + sha256).join(" / ");
}

export function requestText(missing: Entry[], waiting: boolean, side: "A" | "B", scope: string, label: Label) {
  const groups = missingFiles(missing, label);
  const heading = waiting ? label("请先补交以下材料", "Please send these files first")
    : label("请按指纹各补交一份原件", "Please send one original per digest");
  return groups.length ? [
    `RunProof · ${side} · ${heading} (SHA-256)`,
    ...groups.map(({ roles, sha256 }) => label("待补 ", "Needed ") + roles + " · " + sha256),
    label("调查标识", "Review ID") + " · " + scope,
  ].join("\n") : "";
}

// The scope binds both trusted inputs even when two reviews need the very same file.
// No selection metadata or business fields are part of the text sent to a colleague.
export function supplementRequest(preview: Preview, side: "A" | "B", label: Label) {
  if (preview.state === "invalid") return null;
  const groups = missingFiles(preview.missing, label);
  const waiting = preview.state === "waiting";
  const selected = waiting ? 2 - groups.length : preview.keep.length;
  const total = selected + groups.length;
  const text = requestText(preview.missing, waiting, side, preview.scope, label);
  return { selected, total, count: groups.length, text };
}

export function matchesRequest(old: string, preview: Preview, side: "A" | "B") {
  if (old.length > requestLimit) return false;
  const pasted = old.trim().replace(/\r\n/g, "\n");
  return !!pasted && [true, false].some(zh =>
    supplementRequest(preview, side, (cn, en) => zh ? cn : en)?.text === pasted);
}
