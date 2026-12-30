import { useState, type ReactNode } from "react";
import { useI18n } from "../../i18n";

interface Props<T> {
  rows: readonly T[];
  outcome: (row: T) => string;
  children: (visible: readonly T[]) => ReactNode;
}

// Use the exact recorded statuses. A page is never a corpus total or a new verification.
export function OutcomeList<T>({ rows, outcome, children }: Props<T>) {
  const { t, statusLabel } = useI18n();
  const [selected, select] = useState<string | null>(null);
  const counts = new Map<string, number>();
  for (const row of rows) {
    const status = outcome(row);
    counts.set(status, (counts.get(status) ?? 0) + 1);
  }
  const active = selected !== null && counts.has(selected) ? selected : null;
  const visible = active === null ? rows : rows.filter(row => outcome(row) === active);

  return <>
    {counts.size > 1 && <div className="outcome-filters" role="group" aria-label={t("canonical.filterPage")}>
      <span>{t("canonical.filterPage")}</span>
      <button type="button" aria-pressed={active === null} onClick={() => select(null)}>
        {t("canonical.all")} <b>{rows.length}</b>
      </button>
      {Array.from(counts, ([status, count]) => (
        <button key={status} type="button" aria-pressed={active === status}
          aria-label={`${statusLabel(status)} · ${count}`} title={statusLabel(status)} onClick={() => select(status)}>
          <span className="mono">{status}</span> <b>{count}</b>
        </button>
      ))}
      <span role="status">{t("canonical.visible", { count: visible.length, total: rows.length })}</span>
    </div>}
    {children(visible)}
  </>;
}
