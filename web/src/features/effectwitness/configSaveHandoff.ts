export const configSaveRequestNumber = /^[A-Za-z0-9._-]{1,128}$/;
export const configSaveFingerprint = /^[a-f0-9]{64}$/;
export const configSaveHandoffLimit = 2048;

export type ConfigSaveVerdict = {
  status: "CONFIRMED_COMMITTED" | "CONFIRMED_ROLLED_BACK" | "NEEDS_REVIEW";
  reason: string;
  requestNumber: string;
  beforeVersion: string;
  originalVersion: string | null;
  currentVersion: string | null;
};

export type ConfigSaveHandoff = ConfigSaveVerdict & {
  intentSha256: string;
  snapshotSha256: string | null;
};

const header = "RunProof ConfigCenter save handoff v1";
const fields = ["requestNumber", "intentSha256", "snapshotSha256", "status", "reason",
  "beforeVersion", "originalVersion", "currentVersion"] as const;

export function readConfigSaveVerdict(value: Partial<Record<keyof ConfigSaveVerdict, unknown>>, number: string): ConfigSaveVerdict | null {
  const { status, reason, requestNumber, beforeVersion, originalVersion, currentVersion } = value;
  const version = (part: unknown): part is string => typeof part === "string" && /^[1-9][0-9]{0,18}$/.test(part);
  if ((status === "CONFIRMED_COMMITTED" || status === "CONFIRMED_ROLLED_BACK" || status === "NEEDS_REVIEW")
      && typeof reason === "string" && /^[A-Z_]{1,64}$/.test(reason)
      && requestNumber === number && version(beforeVersion) && (originalVersion === null || version(originalVersion))
      && (currentVersion === null || version(currentVersion))) {
    return { status, reason, requestNumber, beforeVersion, originalVersion, currentVersion };
  }
  return null;
}

export function configSaveHandoffText(handoff: ConfigSaveHandoff): string {
  return [header, ...fields.map(key => `${key}=${handoff[key] ?? "-"}`)].join("\n");
}

export function parseConfigSaveHandoff(text: string): ConfigSaveHandoff | null {
  if (text.length > configSaveHandoffLimit) return null;
  const [title, ...lines] = text.trim().split(/\r?\n/);
  if (title !== header || lines.length !== fields.length) return null;
  const values = new Map<string, string>();
  for (const line of lines) {
    const [key, value, extra] = line.split("=");
    if (!fields.some(field => field === key) || !value || extra !== undefined || values.has(key)) return null;
    values.set(key, value);
  }

  const requestNumber = values.get("requestNumber") ?? "";
  const intentSha256 = values.get("intentSha256") ?? "";
  const snapshot = values.get("snapshotSha256") ?? "";
  if (!configSaveRequestNumber.test(requestNumber) || !configSaveFingerprint.test(intentSha256)
      || (snapshot !== "-" && !configSaveFingerprint.test(snapshot))) return null;
  const version = (key: string) => values.get(key) === "-" ? null : values.get(key);
  const result = readConfigSaveVerdict({
    requestNumber, status: values.get("status"),
    reason: values.get("reason"), beforeVersion: values.get("beforeVersion"),
    originalVersion: version("originalVersion"), currentVersion: version("currentVersion"),
  }, requestNumber);
  return result ? { ...result, intentSha256, snapshotSha256: snapshot === "-" ? null : snapshot } : null;
}
