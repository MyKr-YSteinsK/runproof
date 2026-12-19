import { requestLocalProduct } from "./productLocalApi";

export const configVerifierOrigin = "http://127.0.0.1:4187";

export function comparisonBody(handoff: string, a: string, b: string,
  before: { encoded: string }[], after: { encoded: string }[]) {
  return JSON.stringify({ compare: {
    handoffSha256: handoff,
    before: { recordSha256: a, files: before.map(file => file.encoded) },
    after: { recordSha256: b, files: after.map(file => file.encoded) },
  } });
}

export async function verifyConfigBody(body: string, signal: AbortSignal) {
  if (window.location.origin !== configVerifierOrigin) throw new Error("VERIFIER_UNAVAILABLE");
  signal.throwIfAborted();
  const response = await requestLocalProduct("/config-save/verify", {
    method: "POST", headers: { "Content-Type": "application/json" }, body, signal, redirect: "error", credentials: "omit",
  });
  const reply = await response.json();
  signal.throwIfAborted();
  return reply;
}
