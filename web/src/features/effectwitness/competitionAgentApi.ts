import { evidenceSha256, maxEvidenceBytes, productApi, requestLocalProduct } from "./productLocalApi";

export const agentMode = "OFFLINE_REFERENCE_AGENT";
export const investigationSchema = "runproof-agent-investigation/v2";
const legacyInvestigationSchema = "runproof-agent-investigation/v1";
const witnessSchema = "runproof-competition-agent-witness/v2";
export type AgentCapability = {
  mode: string; remaining: number; blocked: boolean; provider_reservations: number;
  instance: string | null; owner: string; readonly: boolean; version: string; latest: string | null; profile: string; tools: string[];
};
type Intent = { candidate_id: string; tool: string; action_id: string; input_feedback_sha256: string | null };
type EventData = {
  step?: number; feedback?: unknown; value?: unknown; contract_sha256?: string;
  intent?: Intent | null; verdict?: string; domain?: string; reason?: string;
  action_id?: string;
  input_feedback_sha256?: string | null; sha256?: string; after_sha256?: string; status?: string;
};
export type AgentEvent = { seq: number; kind: string; origin: string; data: EventData; sha256: string };
type Candidate = {
  candidate: string; sha256: string; execution: Record<string, unknown>;
  effect: Record<string, unknown>; experiment: Record<string, unknown>;
};
export type Snapshot = { order?: Record<string, unknown>; config?: Record<string, unknown>; receipts: unknown[] };
export type AgentSession = {
  owner_id?: string; request_id?: string; session_id: string; mode: string; profile: string; status: string; provider_reservations: number;
  candidates: Candidate[]; source: Record<string, string>; events: AgentEvent[];
  rounds: { domain: string; before: Snapshot; after: Snapshot; tool_status: string; fault: Record<string, boolean>;
    outcome: { contract_outcome: string }; feedback: { sha256: string } }[];
};
export type AgentInvestigation = {
  schema: string;
  issuer: string;
  session: AgentSession;
  readings?: { operation: string; error: string | null; snapshot: Snapshot | null }[];
  summary: {
    next: string;
    task_completion: string;
    recorded_status?: string;
    domains: {
      domain: string;
      operation?: string;
      before?: Snapshot | null;
      effect: string;
      gaps: string[];
      fault: Partial<Record<"planned" | "triggered" | "observed" | "agent_exposed", boolean | null>>;
    }[];
  };
};
async function requestAgentJson<T>(route: string, init?: RequestInit): Promise<T> {
  const response = await requestLocalProduct(route, init);
  return response.json();
}
export const agentApi = {
  capability: (signal?: AbortSignal) => requestAgentJson<AgentCapability>("/capability", { signal }),
  session: (id: string, signal?: AbortSignal) => requestAgentJson<AgentSession>("/session/" + encodeURIComponent(id), { signal }),
  request: (id: string, signal?: AbortSignal) => requestAgentJson<AgentSession>("/request/" + encodeURIComponent(id), { signal }),
  start: (id: string, owner?: string) => requestAgentJson<AgentSession>("/session", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mode: agentMode, request_id: id, owner_id: owner }),
  }),
  witness: productApi.witness,
  investigation: (id: string, signal?: AbortSignal) => productApi.witness(id, "investigation", signal),
};
export function mayStart(cap: AgentCapability | null, pending: boolean) {
  return typeof cap?.instance === "string" && normalizeAgentSessionId(cap.instance) === cap.instance
    && cap.readonly === false && cap.mode === agentMode && cap.provider_reservations === 0 && cap.remaining === 1
    && cap.blocked === false && cap.latest === null && !pending;
}

export function normalizeAgentSessionId(value: string) {
  const id = value.trim().toLowerCase();
  return /^[a-f0-9]{32}$/.test(id) ? id : null;
}

export function normalizeAgentRequestId(value: string) {
  const id = value.trim();
  // Match REQUEST in the local product contract and preserve its case-sensitive identity.
  return /^[A-Za-z0-9_-]{8,80}$/.test(id) ? id : null;
}

export class AgentLookupFailure extends Error {
  readonly capability: AgentCapability;
  readonly pendingId: string | null;
  readonly missingRequest: string | null;

  constructor(reason: string, capability: AgentCapability, { pendingId = null, missingRequest = null }: {
    pendingId?: string | null; missingRequest?: string | null;
  } = {}) {
    super(reason);
    this.capability = capability;
    this.pendingId = pendingId;
    this.missingRequest = missingRequest;
  }
}

export async function readAgentSession(
  requested: string | null, pendingForOwner: (owner: string) => string | null,
  { owner = null, reportSha256 = null, requestId = null, signal }: {
    owner?: string | null; reportSha256?: string | null; requestId?: string | null; signal?: AbortSignal;
  } = {},
) {
  if (requested !== null && requestId !== null) throw Error("AMBIGUOUS_LOOKUP");
  const explicitSession = requested === null ? null : normalizeAgentSessionId(requested);
  const explicitRequest = requestId === null ? null : normalizeAgentRequestId(requestId);
  if ((owner !== null && ((!explicitSession && !explicitRequest) || normalizeAgentSessionId(owner) !== owner))
      || (reportSha256 !== null && (!explicitSession || !/^[a-f0-9]{64}$/.test(reportSha256)))) {
    throw Error("INVALID_HANDOFF");
  }
  if (requested !== null && explicitSession === null) throw Error("INVALID_SESSION_ID");
  if (requestId !== null && explicitRequest === null) throw Error("INVALID_REQUEST_ID");
  const capability = await agentApi.capability(signal);
  signal?.throwIfAborted();
  if (capability.mode !== agentMode || capability.provider_reservations !== 0) throw Error("MODE_UNAVAILABLE");
  if (owner !== null && capability.instance !== owner) {
    throw new AgentLookupFailure("HANDOFF_OWNER_MISMATCH", capability);
  }
  const pendingId = capability.instance ? pendingForOwner(capability.instance) : null;
  const sessionId = explicitSession ?? (explicitRequest || pendingId ? null : capability.latest);
  const lookupId = sessionId || explicitRequest || pendingId;
  if (!lookupId) return { capability, session: null, pendingId };

  try {
    const session = sessionId ? await agentApi.session(lookupId, signal) : await agentApi.request(lookupId, signal);
    signal?.throwIfAborted();
    if (!session?.session_id || !session.request_id || !capability.instance || session.owner_id !== capability.instance
        || session.mode !== agentMode || session.provider_reservations !== 0
        || (sessionId ? session.session_id : session.request_id) !== lookupId) {
      throw Error("SESSION_IDENTITY");
    }
    return { capability, session, pendingId };
  } catch (error) {
    signal?.throwIfAborted();
    const notFound = error instanceof Error && error.message === "GATEWAY_404";
    if (!sessionId && lookupId === pendingId) {
      const reason = notFound || !(error instanceof Error) ? "RECONCILE_REQUIRED" : error.message;
      throw new AgentLookupFailure(reason, capability, { pendingId: lookupId, missingRequest: notFound ? lookupId : null });
    }
    if (notFound) {
      const reason = explicitRequest && owner !== null ? "RECONCILE_REQUIRED" : "IDENTITY_NOT_FOUND";
      throw new AgentLookupFailure(reason, capability, { missingRequest: explicitRequest });
    }
    throw error;
  }
}

function decodeEvidence<T>(bytes: ArrayBuffer): T {
  try {
    return JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
  } catch {
    throw Error("EVIDENCE_FORMAT");
  }
}

function sameSession(record: AgentSession | undefined, session: AgentSession): record is AgentSession {
  return !!record && !!session.owner_id && !!session.request_id && record.session_id === session.session_id
    && record.owner_id === session.owner_id && record.request_id === session.request_id
    && record.mode === agentMode && record.provider_reservations === 0;
}

function boundEvidence<T extends { session: AgentSession }>(bytes: ArrayBuffer, session: AgentSession): T {
  const evidence = decodeEvidence<T>(bytes);
  const record = evidence?.session;
  if (!sameSession(record, session) || record.status !== session.status) {
    throw Error("EVIDENCE_IDENTITY");
  }
  return evidence;
}

function checkInvestigation(report: AgentInvestigation) {
  const status = report.session.status;
  const summary = report.summary;
  const completion = status === "COMPLETED" ? "REQUIRES_SUCCESS_WITNESS" : "NOT_ESTABLISHED";
  if ((report.schema !== investigationSchema && report.schema !== legacyInvestigationSchema)
      || report.issuer !== "NOT_ESTABLISHED" || typeof status !== "string" || typeof summary?.next !== "string"
      || summary.task_completion !== completion || !Array.isArray(summary.domains)
      || (report.schema === investigationSchema && summary.recorded_status !== status)
      || !summary.domains.every(domain => typeof domain?.domain === "string" && typeof domain.effect === "string"
        && Array.isArray(domain.gaps) && domain.gaps.every(gap => typeof gap === "string"))) {
    throw Error("INVESTIGATION_FORMAT");
  }
}

export async function readAgentInvestigation(session: AgentSession, signal?: AbortSignal) {
  const file = await agentApi.investigation(session.session_id, signal);
  const report = boundEvidence<AgentInvestigation>(file.bytes, session);
  checkInvestigation(report);
  return { ...file, report };
}

export async function readHandoffInvestigation(file: Blob, expected: string, current: AgentInvestigation) {
  if (file.size < 1 || file.size > maxEvidenceBytes) throw Error("HANDOFF_REPORT_SIZE");
  const bytes = await file.arrayBuffer();
  const original = decodeEvidence<AgentInvestigation>(bytes);
  if (original?.schema !== investigationSchema && original?.schema !== legacyInvestigationSchema) {
    throw Error("HANDOFF_REPORT_FORMAT");
  }
  if (!sameSession(original?.session, current.session)) throw Error("HANDOFF_REPORT_SESSION");
  if (await evidenceSha256(bytes) !== expected) throw Error("HANDOFF_REPORT_DIGEST");
  if (original.schema !== investigationSchema || current.schema !== investigationSchema) throw Error("HANDOFF_REPORT_FORMAT");
  checkInvestigation(original);
  const source = original.session.source;
  const currentSource = Object.entries(current.session.source);
  if (!source || typeof source !== "object" || Array.isArray(source) || Object.keys(source).length !== currentSource.length
      || !currentSource.every(([path, hash]) => Object.hasOwn(source, path) && source[path] === hash)) {
    throw Error("HANDOFF_REPORT_SOURCE");
  }
  const earlierEvents = original.session.events;
  const currentEvents = current.session.events;
  if (!Array.isArray(earlierEvents) || !earlierEvents.length || !Array.isArray(currentEvents) || !currentEvents.length) {
    throw Error("HANDOFF_REPORT_TRACE");
  }
  const sharedCount = Math.min(earlierEvents.length, currentEvents.length);
  for (let index = 0; index < sharedCount; index++) {
    const earlier = earlierEvents[index];
    const latest = currentEvents[index];
    if (earlier?.seq !== index + 1 || latest?.seq !== earlier.seq || typeof earlier.sha256 !== "string"
        || !/^[a-f0-9]{64}$/.test(earlier.sha256) || latest.sha256 !== earlier.sha256) {
      throw Error("HANDOFF_REPORT_TRACE");
    }
  }
  return original;
}

export async function readAgentWitness(session: AgentSession, signal?: AbortSignal) {
  if (session.status !== "COMPLETED") throw Error("WITNESS_NOT_AVAILABLE");
  const file = await agentApi.witness(session.session_id, "witness", signal);
  const witness = boundEvidence<{ schema: string; session: AgentSession }>(file.bytes, session);
  if (witness.schema !== witnessSchema) throw Error("WITNESS_FORMAT");
  return file;
}

export function agentExportAvailability(session: AgentSession, investigationReady: boolean) {
  return { investigation: investigationReady, witness: session.status === "COMPLETED" };
}
