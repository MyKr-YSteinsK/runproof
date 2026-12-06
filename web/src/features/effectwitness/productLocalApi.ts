const base = "/effectwitness-product-api";
export const mode = "CONTROLLED_LOCAL_PRODUCT";
export const investigationSourceMismatch = "INVESTIGATION_SOURCE_MISMATCH";
export const investigationSessionUnconfirmed = "SESSION_READBACK_UNCONFIRMED";
export const maxEvidenceBytes = 65_536;
const notAdmittedReply = '{"error":"SESSION_NOT_ADMITTED"}';

export class SessionNotAdmitted extends Error {
  constructor() {
    super("SESSION_NOT_ADMITTED");
  }
}

export async function evidenceSha256(bytes: ArrayBuffer) {
  return [...new Uint8Array(await crypto.subtle.digest("SHA-256", bytes))]
    .map(byte => byte.toString(16).padStart(2, "0")).join("");
}

export type Capability = { mode: string; remaining: number; blocked: boolean; provider_reservations: number; latest: string | null };
type Event = { seq: number; kind: string; domain: string | null };
type Round = {
  domain: "order" | "ops"; contract_sha256: string; tool_status: string; authority: string;
  before: { receipts: unknown[] }; after: { receipts: unknown[] };
  fault: Record<"planned" | "triggered" | "observed" | "agent_exposed", boolean>;
  outcome: { contract_outcome: string; verifier_id: string; state_diff: unknown };
  feedback: unknown; feedback_sha256: string;
};
export type Session = {
  session_id: string; status: string; provider_reservations: number;
  candidates: { candidate: string; sha256: string }[]; rounds: Round[]; events: Event[];
  selection: { decision: string; reason: string; policy_id: string; input_feedback_sha256: string | null;
    selected_candidate_contract_sha256: string | null } | null;
  limits: unknown; cleanup: string;
};

export async function requestLocalProduct(path: string, init?: RequestInit) {
  const deadline = AbortSignal.timeout(12000);
  const signal = init?.signal ? AbortSignal.any([init.signal, deadline]) : deadline;
  signal.throwIfAborted();
  const response = await fetch(base + path, { ...init, cache: "no-store", signal });
  if (response.status === 409 && init?.method === "POST" && path === "/session"
      && response.headers.get("Content-Type") === "application/json"
      && response.headers.get("Content-Length") === String(notAdmittedReply.length)
      && await response.text().catch(() => null) === notAdmittedReply) {
    throw new SessionNotAdmitted();
  }
  if (response.status === 409 && (init?.method ?? "GET") === "GET" && /^\/investigation\/[a-f0-9]{32}$/.test(path)) {
    const value: unknown = await response.json().catch(() => null);
    if (value && typeof value === "object" && "error" in value &&
        (value.error === investigationSourceMismatch || value.error === investigationSessionUnconfirmed)) {
      throw new Error(value.error);
    }
  }
  if (!response.ok) throw new Error(`GATEWAY_${response.status}`);
  return response;
}

export const productApi = {
  capability: async (): Promise<Capability> => (await requestLocalProduct("/capability")).json(),
  session: async (id: string): Promise<Session> => (await requestLocalProduct("/session/" + encodeURIComponent(id))).json(),
  readRequest: async (id: string): Promise<Session> => (await requestLocalProduct("/request/" + encodeURIComponent(id))).json(),
  create: async (id: string): Promise<Session> => (await requestLocalProduct("/session", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mode, request_id: id }),
  })).json(),
  witness: async (id: string, kind: "witness" | "investigation" = "witness", signal?: AbortSignal) => {
    const response = await requestLocalProduct("/" + kind + "/" + encodeURIComponent(id), { signal });
    const length = Number(response.headers.get("Content-Length"));
    if (!Number.isInteger(length) || length < 1 || length > maxEvidenceBytes) throw new Error("WITNESS_SIZE");
    const bytes = await response.arrayBuffer();
    if (bytes.byteLength !== length) throw new Error("WITNESS_SIZE");
    const hash = await evidenceSha256(bytes);
    signal?.throwIfAborted();
    if (hash !== response.headers.get("X-Witness-SHA256")) throw new Error("WITNESS_HASH_MISMATCH");
    return { bytes, hash };
  },
};
