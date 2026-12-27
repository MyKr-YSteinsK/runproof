// Finance-side example. No RunProof imports, exported tables, SDK or external packages.
import { createHash } from "node:crypto";
import { writeFile } from "node:fs/promises";
import { pathToFileURL } from "node:url";

function requireValue(condition, message) {
  if (!condition) throw new TypeError(message);
}

const token = value => typeof value === "string" && /^[A-Za-z0-9][A-Za-z0-9._-]{0,23}$/.test(value);
const integer = (value, min, max) => Number.isSafeInteger(value) && min <= value && value <= max;

function references(rows, width) {
  requireValue(Array.isArray(rows) && rows.length >= 1 && rows.length <= 16, "Expected 1 to 16 reference rows");
  const checked = Array.from(rows, row => values(row, width));
  requireValue(new Set(checked.map(row => row[0])).size === checked.length, "Duplicate reference");
  return checked;
}

function values(row, width) {
  requireValue(Array.isArray(row) && row.length === width, "Unexpected column count");
  const copy = Array.from(row);
  requireValue(copy.slice(0, -2).every(token) && typeof copy.at(-2) === "string" &&
    /^[A-Z]{3}$/.test(copy.at(-2)) && integer(copy.at(-1), 1, 1e12), "Use aliases, currency and positive minor units");
  return copy;
}

// Each cutoff is captured by the finance application when it takes the snapshot.
// Keep the sequence numbers from that application. Never renumber after filtering.
export async function saveJournal(file, { ledger, window, approval, checkpoints, entries }) {
  requireValue([ledger, window, approval.reference].every(token), "Expected ledger, window and approval aliases");
  requireValue(Array.isArray(entries) && entries.length <= 16, "At most 16 notifications");
  const { previous: old, current: now } = checkpoints;
  requireValue(integer(old.revision, 1, 1e9) && integer(now.revision, old.revision + 1, 1e9) &&
    integer(old.through, 0, entries.length) && now.through === entries.length, "Check revision and cutoffs");
  const snapshot = {
    schema: "refund-notification-journal/v1", ledger, window,
    approval: { reference: approval.reference, orders: references(approval.orders, 3),
      requests: references(approval.requests, 4) },
    checkpoints: { previous: { revision: old.revision, through: old.through },
      current: { revision: now.revision, through: now.through } },
    entries: Array.from(entries, (event, i) => {
      requireValue(Array.isArray(event) && event[0] === i + 1, "Missing or unordered finance sequence");
      return [event[0], ...values(event.slice(1), 5)];
    }),
  };
  const original = Buffer.from(JSON.stringify(snapshot, null, 2) + "\n", "utf8");
  const journal_sha256 = createHash("sha256").update(original).digest("hex");
  await writeFile(file, original, { flag: "wx" });
  return { journal: file, journal_sha256 };
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  const [file, through, cap, ...extra] = process.argv.slice(2);
  if (!file || !["1", "2", "3"].includes(through) || !/^[1-9][0-9]{0,12}$/.test(cap) || extra.length) {
    console.error("Usage: node finance_journal.mjs NEW_FILE PREVIOUS_THROUGH APPROVED_FEN");
    process.exitCode = 3;
  } else {
    try {
      const result = await saveJournal(file, {
        ledger: "SHOP7", window: "DAY1",
        approval: { reference: "APP7", orders: [["ORDER7", "CNY", Number(cap)]],
          requests: [["Q1", "ORDER7", "CNY", 2500], ["Q2", "ORDER7", "CNY", 2500]] },
        checkpoints: { previous: { revision: 1, through: Number(through) }, current: { revision: 2, through: 3 } },
        entries: [[1, "R1", "Q1", "ORDER7", "CNY", 2500], [2, "R2", "Q2", "ORDER7", "CNY", 2500],
          [3, "R1", "Q1", "ORDER7", "CNY", 2500]],
      });
      console.log(JSON.stringify(result));
    } catch {
      console.error("Check the finance values and provide a new file under an existing directory.");
      process.exitCode = 3;
    }
  }
}
