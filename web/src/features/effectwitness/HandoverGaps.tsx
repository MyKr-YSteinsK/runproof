import { downloadEvidence } from "./evidenceDownload";
import { indexHandover } from "./handoverIndex";
import type { Position } from "./refundAuditModel";
import type { Originals } from "./refundOriginals";

export type OriginalTarget = { slot: string; pin: string; witness: boolean };

export function HandoverGaps({ rows, inventory, open, l }: {
  rows: Position[]; inventory?: Originals; open: (file: OriginalTarget) => void; l: (a: string, b: string) => string;
}) {
  const { omitted, missing, scoped, unlisted, tables } = indexHandover(rows, inventory);
  return <section className="wb-handover-index">
    <h4>{l("交接清单 · 按原件计", "Handover by distinct original")}</h4>
    <strong>{l("复查漏列 ", "Omitted on review ")}{omitted.length} · {inventory
      ? l("已选文件中缺 ", "Missing from selection ") + missing.length
      : l("尚未核对手头文件", "Inventory not checked")}</strong>
    <p>{l("同一份原件只补一次。找到文件仍需核对漏列原因，业务待办单独处理。",
      "Request each original once. Finding it does not repair a list or resolve a business hold.")}</p>
    {!!unlisted.length && <p role="alert">{l("以下题位没有完整的引用信息，无法检查缺件。", "Incomplete references for ")}
      {unlisted.join(", ")}</p>}
    {!!scoped.length && <details>
      <summary>{l("定位原件与题目", "Locate files and questions")} · {scoped.length}</summary>
      <p>{l("点题位会展开记录，并退出“只看需人工的操作”筛选。", "Opening a position also clears the held-operations filter.")}</p>
      <ul>{scoped.map(item => <li key={item.pin}>
        <strong>{item.available === undefined ? l("库存未核对", "Inventory unchecked") :
          item.available ? l("已在手，无需补件", "On hand") : l("待补一份", "Request once")}</strong>
        <p><code>{item.pin}</code></p>
        {item.sites.map(site => <button type="button" key={site.slot} data-open-position={site.slot}
          onClick={() => open({ slot: site.slot, pin: item.pin, witness: site.witness })}>
          {site.question} · {site.config ? l("配置", "Config") : l("退款", "Refund")} · {site.slot}
          {site.witness ? l(" · 原凭证", " · Witness") : l(" · 调查", " · Report")}
          {site.omitted && l(" · 复查漏列", " · Omitted")}
        </button>)}
      </li>)}</ul>
    </details>}
    {tables && <details><summary>{l("交给独立插件复查", "Check in the standalone plugin")}</summary>
      <p>{l("请同时保存两张表。只含题位、指纹与持有情况。可用 joint_check.py handover 联检，不带原件或本机路径。",
        "Save both tables for joint_check.py handover. Only positions, digests and availability are included.")}</p>
      <button type="button" onClick={() => downloadEvidence(new Blob([tables.expected]), "references.json")}>
        {l("下载引用表", "Download references")}</button>
      <button type="button" onClick={() => downloadEvidence(new Blob([tables.observed]), "available.json")}>
        {l("下载持有表", "Download inventory")}</button>
    </details>}
  </section>;
}
