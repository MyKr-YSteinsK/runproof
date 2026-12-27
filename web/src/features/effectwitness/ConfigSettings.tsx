import type { SettingsMatch } from "./configVerifier";

type Label = (zh: string, en: string) => string;

const details = {
  TARGET: ["与保存目标一致", "Matches the save target"],
  BOTH: ["与目标和保存前都一致", "Matches both the target and the starting state"],
  BEFORE: ["与保存前一致，与目标不同", "Matches the starting state, differs from the target"],
  NEITHER: ["与保存前和目标都不同", "Differs from both the starting state and the target"],
} as const;

export function ConfigSettings({ match, result, label }: {
  match?: SettingsMatch;
  result: { originalVersion?: string | null; currentVersion?: string | null; reason: string };
  label: Label;
}) {
  if (!match) return null;
  const [zh, en] = details[match];
  const later = result.originalVersion && result.currentVersion !== result.originalVersion;
  return <div className="ca-settings">
    <p>{label("采集时的配置值和说明", "Value and description at capture")}</p>
    <strong>{label(zh, en)}</strong>
    {match === "NEITHER" && <p>{label("两项合在一起核对，可能只改了说明。", "The two fields are checked together. Only the description might have changed.")}</p>}
    {match === "BEFORE" && result.originalVersion && <p>{label("与旧内容相同，不能据此判定原请求回滚。", "Matching earlier contents alone cannot prove a rollback.")}</p>}
    {match === "BOTH" && <p>{label("只看内容分不出是否保存。", "Contents alone cannot prove a save.")}</p>}
    {later && <p>{label("版本已更高。要查中间发生了什么，请核对版本历史。", "The version is higher. Check history for intervening changes.")}</p>}
    {result.reason === "ORIGINAL_RECEIPT_MISSING" && <p>{label("缺原回执，仍不能确认保存。", "Without the original receipt the save remains unconfirmed.")}</p>}
  </div>;
}
