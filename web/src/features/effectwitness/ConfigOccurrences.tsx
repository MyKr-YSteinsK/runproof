import { useState } from "react";
import type { PinnedFile } from "./configReceipt";
import type { Difference } from "./reviewDifference";

type Label = (zh: string, en: string) => string;
type Names = Map<string, string[]>;
export type LocatedDifference = Difference & { names: { before: Names; after: Names } };

// Keep local filenames out of the verification request, canonical report and command.
export function selectedNames(inputs: PinnedFile[], files: File[]): Names {
  const names: Names = new Map();
  inputs.forEach(({ sha256 }, i) => names.set(sha256, [...(names.get(sha256) ?? []), files[i].name]));
  return names;
}

function decisionReason({ before, after, relation }: Difference["report"], label: Label) {
  const a = before.status === "NEEDS_REVIEW", b = after.status === "NEEDS_REVIEW";
  if (a && b) return label("A、B 两组都仍有疑点，请核对下方各组的回执。", "Both reviews remain unresolved. Check the receipts below.");
  if (a) return label("A 组仍有疑点，B 的结论不能替代 A。", "A remains unresolved even though B has a verdict.");
  if (b) return label("B 组仍有疑点，A 的结论不能替代 B。", "B remains unresolved even though A has a verdict.");
  if (relation !== "APPENDED" && relation !== "SAME") return label(
    "两组各自已有结论，但 B 没有完整保留 A 的补件顺序。", "Both reviews have verdicts, but B does not preserve A as its opening sequence.");
  return label("两组的判断均已核对。", "Both verdicts have been checked.");
}

export function ConfigOccurrences({ checked, label }: { checked: LocatedDifference; label: Label }) {
  const { occurrences, report, names } = checked;
  const { groups, slots, fewer, more } = occurrences;
  const [query, setQuery] = useState("");
  const term = query.trim().toLowerCase();
  const onlyA = groups.filter(group => !group.after.length).length;
  const onlyB = groups.filter(group => !group.before.length).length;
  const repeated = groups.some(group => group.before.length > 1 || group.after.length > 1);
  // Put count changes first, then shifts, then unchanged positions. Keep ties in record order.
  const rank = ({ before, after }: typeof groups[number]) => before.length !== after.length ? 0
    : before.some((slot, i) => after[i] !== slot) ? 1 : 2;
  const visible = groups.filter(({ sha256, before, after }) => [
    sha256, ...(before.length ? names.before.get(sha256) ?? [] : []), ...(after.length ? names.after.get(sha256) ?? [] : []),
  ].some(value => value.toLowerCase().includes(term))).sort((a, b) => rank(a) - rank(b));
  const positions = (values: number[]) => values.map(slot => "#" + slot).join(label("、", ", ")) || "—";
  const sides = [["A", "before"], ["B", "after"]] as const;
  return <section className="ca-occurrences" aria-label={label("按指纹核对补件", "Follow-ups by fingerprint")}>
    <p>{decisionReason(report, label)}</p>
    <div className="ca-occurrence-counts">
      <strong>{label(`${slots.length} 个位置不同`, `${slots.length} differing positions`)}</strong>
      <strong>{label(`B 比 A 少 ${fewer} 次，多 ${more} 次`, `B vs A · ${fewer} fewer, ${more} more`)}</strong>
    </div>
    <p>{label("按文件指纹统计引用次数，不含原交接 #0。", "Counts use full fingerprints and exclude the handoff at #0.")}</p>
    <p>{onlyA || onlyB
      ? label(`仅 A 有的指纹 ${onlyA} 个，仅 B 有的指纹 ${onlyB} 个。`,
        `Distinct fingerprints only in A: ${onlyA}, only in B: ${onlyB}.`)
      : label("两组用到的补件原件相同。", "Both sets use the same distinct files.")}
      {" "}{repeated && label("相同副本无法逐一配对。", "Identical copies cannot be uniquely paired.")}</p>
    <label>{label("按文件名或指纹查位置", "Find positions by filename or digest")}
      <input type="text" name="findSnapshot" value={query} autoComplete="off" spellCheck={false}
        onChange={event => setQuery(event.target.value)}
        onKeyDown={event => { if (event.key === "Enter") event.preventDefault(); }} />
    </label>
    {query && <button type="button" onClick={() => setQuery("")}>{label("显示全部补件", "Show all follow-ups")}</button>}
    {!visible.length && <p>{label("没有匹配的补件。两组调查和报告保持不变。", "No matching follow-ups. Both reviews and the report are unchanged.")}</p>}
    {visible.map(group => {
      const { before, after, sha256 } = group;
      const delta = after.length - before.length;
      const changed = rank(group) === 1;
      const change = delta > 0 ? label(`多 ${delta} 次`, `${delta} more`)
        : delta < 0 ? label(`少 ${-delta} 次`, `${-delta} fewer`)
        : changed ? label("仅位置变化", "Positions only") : label("位置相同", "Same positions");
      return <details key={sha256} className="ca-fingerprint">
        <summary>
          <strong>{change}</strong> · <code>{sha256.slice(0, 12)}…</code>
          <span>A ({before.length}) {positions(before)}　 B ({after.length}) {positions(after)}</span>
        </summary>
        <p>SHA-256 <code>{sha256}</code></p>
        {sides.map(([name, side]) => <p key={side}>
          <strong>{name} · </strong>
          {group[side].length
            ? names[side].get(sha256)?.map((filename, i) => <bdi key={i}>{i > 0 && " · "}{filename}</bdi>)
            : label("本组没有引用这份补件", "No follow-up here uses this file")}
        </p>)}
      </details>;
    })}
  </section>;
}
