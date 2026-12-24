import type { Position } from "./refundAuditModel";
import type { Originals } from "./refundOriginals";

type Location = { slot: string; question: string; config: boolean; omitted: boolean; witness: boolean };
type FileRef = { pin: string; sites: Location[]; available: boolean | undefined };

export function indexHandover(rows: Position[], inventory?: Originals) {
  const byPin = new Map<string, FileRef>();
  const references: [string, string, string[], string[]][] = [];
  const unlisted: string[] = [];
  for (const row of rows) {
    const { before, review } = row.witnesses ?? {};
    const lists = { before: new Set<string>(), review: new Set<string>() };
    if (before) lists.before.add(before);
    if (review) lists.review.add(review);
    for (const file of row.observations) {
      for (const side of file.selections) lists[side].add(file.sha256);
    }
    const referenced = new Set([...lists.before, ...lists.review]);
    if (!referenced.size || !row.witnesses) unlisted.push(row.id);
    for (const pin of referenced) {
      const item: FileRef = byPin.get(pin) ?? { pin, sites: [], available: inventory?.files.has(pin) };
      item.sites.push({ slot: row.id, question: row.case, config: row.operation.endsWith("-ops"),
        omitted: lists.before.has(pin) && !lists.review.has(pin), witness: pin === before || pin === review });
      byPin.set(pin, item);
    }
    references.push([row.id, "unknown", [...lists.before].sort(), [...lists.review].sort()]);
  }
  const files = [...byPin.values()].sort((a, b) => a.pin < b.pin ? -1 : a.pin === b.pin ? 0 : 1);
  const available = files.filter(item => item.available).map(item => item.pin);
  const omitted = files.filter(item => item.sites.some(site => site.omitted));
  const missing = files.filter(item => item.available === false);
  const scoped = files.filter(item => item.available === false || item.sites.some(site => site.omitted));
  const expected = JSON.stringify({ references });
  const observed = JSON.stringify({ available });
  const exportable = inventory && references.length && !unlisted.length && files.length <= 1024
    && new TextEncoder().encode(expected).length + observed.length <= 256 * 1024;
  return { scoped, missing, omitted, unlisted, tables: exportable ? { expected, observed } : null };
}
