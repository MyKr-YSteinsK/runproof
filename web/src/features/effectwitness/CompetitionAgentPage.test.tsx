import { createHash } from "node:crypto";
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { I18nProvider } from "../../i18n";
import { entryGuide } from "./AgentEntry";
import {
  AgentRequestRecovery, AgentSubmissionNotice, CompetitionAgentPage, EvidenceVerification, HandoffBusinessDifferences, HandoffEvidenceVerification, HandoffReportComparison, InvestigationEvidence,
  investigationFilename, InvestigationUnavailable, ManualHandoff, preparedEvidenceCommand, publishInvestigation,
} from "./CompetitionAgentPage";
import {
  agentApi, agentExportAvailability, agentMode, investigationSchema, mayStart, normalizeAgentRequestId, normalizeAgentSessionId,
  readAgentInvestigation, readAgentSession,
  readAgentWitness, readHandoffInvestigation, type AgentCapability, type AgentEvent, type AgentInvestigation, type AgentSession,
} from "./competitionAgentApi";
import { readPendingRequest, savePendingRequest, subscribeToPendingRequest } from "./competitionAgentPending";
import { investigationSessionUnconfirmed, investigationSourceMismatch, maxEvidenceBytes, mode, productApi, SessionNotAdmitted } from "./productLocalApi";

afterEach(() => vi.unstubAllGlobals());

describe("reference Agent admission", () => {
  const fresh: AgentCapability = {
    instance: "1".repeat(32), owner: "test", readonly: false, version: "v2", mode: agentMode, remaining: 1, blocked: false, provider_reservations: 0,
    latest: null, profile: "effectwitness-reference/1", tools: ["refund_order", "apply_config"],
  };
  it("allows only an empty offline Agent owner", () => {
    expect(mayStart(fresh, false)).toBe(true);
    expect(mayStart(null, false)).toBe(false);
    expect(mayStart(fresh, true)).toBe(false);
    expect(mayStart({ ...fresh, mode: "CONTROLLED_LOCAL_PRODUCT" }, false)).toBe(false);
    expect(mayStart({ ...fresh, remaining: 0 }, false)).toBe(false);
    expect(mayStart({ ...fresh, latest: "already-started" }, false)).toBe(false);
    expect(mayStart({ ...fresh, blocked: true }, false)).toBe(false);
    expect(mayStart({ ...fresh, provider_reservations: 1 }, false)).toBe(false);
  });
  it("requires an explicit writable flag and an exact directory identity at each admission", () => {
    for (const readonly of [null, undefined, 0, "", "false", true]) {
      expect(mayStart({ ...fresh, readonly } as AgentCapability, false)).toBe(false);
    }
    for (const instance of ["abc", "A".repeat(32), fresh.instance + " ", 7, null]) {
      expect(mayStart({ ...fresh, instance } as AgentCapability, false)).toBe(false);
    }
  });
  it("prioritizes the bound request over a new run and never suggests a write while checking", () => {
    const state = { phase: null, loading: false, session: false, recovery: false,
      notice: false, lookup: false, ready: true, capability: fresh };
    const english = (_cn: string, en: string) => en;
    expect(entryGuide(state, english).action).toBe("View refund experiment");
    for (const phase of ["checking", "issued"] as const) {
      expect(entryGuide({ ...state, phase, recovery: true }, english).target).toBeNull();
    }
    expect(entryGuide({ ...state, recovery: true, lookup: true }, english).target).toBe("ca-request-recovery-title");
    expect(entryGuide({ ...state, session: true }, english).target).toBe("ca-evidence");
    expect(entryGuide({ ...state, lookup: true }, english).target).toBe("ca-lookup");
    for (const capability of [{ ...fresh, readonly: true }, { ...fresh, blocked: true }, { ...fresh, remaining: 0 }, null]) {
      expect(entryGuide({ ...state, capability }, english).action).toBe("View details");
    }
  });
});

describe("Agent submission feedback", () => {
  const owner = "1".repeat(32);
  const request = "original-request";
  const record = { ownerId: owner, requestId: request };
  const refusal = '{"error":"SESSION_NOT_ADMITTED"}';
  const headers = { "Content-Type": "application/json", "Content-Length": String(refusal.length) };

  it("recognizes the complete Gateway refusal for the submission that was sent", async () => {
    const fetch = vi.fn().mockResolvedValue(new Response(refusal, { status: 409, headers }));
    vi.stubGlobal("fetch", fetch);
    await expect(agentApi.start(request, owner)).rejects.toBeInstanceOf(SessionNotAdmitted);
    expect(fetch).toHaveBeenCalledExactlyOnceWith("/effectwitness-product-api/session", expect.objectContaining({
      method: "POST", body: JSON.stringify({ mode: agentMode, request_id: request, owner_id: owner }),
    }));
  });

  it("leaves a status-only or different conflict reply unconfirmed", async () => {
    const responses = [
      new Response(null, { status: 409 }),
      new Response(refusal, { status: 409, headers: { ...headers, "Content-Type": "text/html" } }),
      new Response(refusal, { status: 409, headers: { "Content-Type": "application/json" } }),
      new Response('{"error":"OWNER_CHANGED"}', { status: 409, headers }),
      new Response(refusal.slice(0, -1), { status: 409, headers }),
    ];
    for (const response of responses) {
      vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));
      await expect(agentApi.start(request, owner)).rejects.toThrow(/^GATEWAY_409$/);
    }
  });

  it("keeps an interrupted refusal body unconfirmed even if its headers arrived", async () => {
    const incomplete = new Response(refusal, { status: 409, headers });
    vi.spyOn(incomplete, "text").mockRejectedValueOnce(new TypeError("terminated"));
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(incomplete));
    await expect(agentApi.start(request, owner)).rejects.toThrow(/^GATEWAY_409$/);
  });

  it("keeps submission refusal separate from readback errors and other HTTP statuses", async () => {
    const fetch = vi.fn()
      .mockResolvedValueOnce(new Response(refusal, { status: 409, headers }))
      .mockResolvedValueOnce(new Response(refusal, { status: 503, headers }));
    vi.stubGlobal("fetch", fetch);
    await expect(agentApi.request(request)).rejects.toThrow(/^GATEWAY_409$/);
    await expect(agentApi.start(request, owner)).rejects.toThrow(/^GATEWAY_503$/);
  });

  it("states separately what the browser observed while keeping original-request readback for both outcomes", () => {
    const label = (cn: string) => cn;
    const rejected = renderToStaticMarkup(<AgentSubmissionNotice feedback={{ ...record, kind: "rejected" }} label={label} />);
    const unconfirmed = renderToStaticMarkup(<AgentSubmissionNotice feedback={{ ...record, kind: "unconfirmed" }} label={label} />);
    expect(rejected).toContain("网关拒绝了这次提交");
    expect(unconfirmed).toContain("没有收到可确认的提交回复");
    for (const markup of [rejected, unconfirmed]) {
      expect(markup).toContain("按原请求编号核对");
      expect(markup).not.toContain("请求未发出");
    }
  });

  it("shows both directory IDs when preflight stops the request before it is sent", () => {
    const other = "2".repeat(32);
    const feedback = { kind: "notSent" as const, reason: "directoryChanged" as const, expectedOwner: owner, currentOwner: other };
    const markup = renderToStaticMarkup(<AgentSubmissionNotice feedback={feedback} label={cn => cn} />);
    expect(markup).toContain("请求未发出");
    expect(markup).toContain(`<dt>原数据目录标识</dt><dd><code>${owner}</code>`);
    expect(markup).toContain(`<dt>当前数据目录标识</dt><dd><code>${other}</code>`);
  });

  it("explains both unavailable preflight paths without inventing a submitted request", () => {
    const examples = [
      ["admissionChanged", "当前目录已无法启动新的实验。", "This directory no longer allows a new experiment."],
      ["checksUnavailable", "提交前的检查未能完成。", "Could not finish the checks before submission."],
    ] as const;
    for (const [reason, chinese, english] of examples) {
      const feedback = { kind: "notSent" as const, reason };
      const zh = renderToStaticMarkup(<AgentSubmissionNotice feedback={feedback} label={cn => cn} />);
      const en = renderToStaticMarkup(<AgentSubmissionNotice feedback={feedback} label={(_, en) => en} />);
      expect(zh).toContain(`${chinese} 请求未发出。`);
      expect(en).toContain(`${english} The request was never sent.`);
    }
  });
});

it("links a known saved session in a separate tab while preserving the exact original request link", () => {
  const ownerId = "1".repeat(32);
  const requestId = "original-request";
  const sessionId = "2".repeat(32);
  const render = (latestSessionId: string | null) => renderToStaticMarkup(
    <AgentRequestRecovery ownerId={ownerId} requestId={requestId} latestSessionId={latestSessionId} label={cn => cn} />,
  );
  const markup = render(sessionId);
  expect(markup).toContain(`href="/effectwitness/agent?request=${requestId}&amp;owner=${ownerId}"`);
  expect(markup).toContain(`href="/effectwitness/agent?session=${sessionId}&amp;owner=${ownerId}" target="_blank" rel="noopener"`);
  expect(markup).toContain("在新标签页查看本目录最近会话");
  for (const unknown of [null, "invalid-session-id"]) {
    expect(render(unknown)).not.toContain("target=\"_blank\"");
  }
});

describe("pending requests shared by Agent pages", () => {
  const owner = "6".repeat(32);
  const key = "runproof-competition-agent-pending:" + owner;

  function storageFixture() {
    const values = new Map<string, string>();
    const storage = {
      getItem: (key: string) => values.get(key) ?? null,
      setItem: vi.fn((key: string, value: string) => values.set(key, value)),
      removeItem: (key: string) => values.delete(key),
      clear: () => values.clear(),
    };
    const browser = Object.assign(new EventTarget(), { localStorage: storage });
    vi.stubGlobal("window", browser);
    function change(key: string | null, newValue: string | null, storageArea = storage) {
      browser.dispatchEvent(Object.assign(new Event("storage"), { key, newValue, storageArea }));
    }
    return { storage, change };
  }

  it("reads the shared value for this directory when an event arrives late", () => {
    const { storage, change } = storageFixture();
    const changed = vi.fn();
    const stop = subscribeToPendingRequest(owner, changed);
    storage.setItem(key, "actual-request");
    change("runproof-competition-agent-pending:other", "other-request");
    change(key, "session-storage-request", { ...storage });
    change("unrelated-key", "unrelated-value");
    expect(changed).not.toHaveBeenCalled();
    change(key, "older-event-value");
    expect(changed).toHaveBeenCalledExactlyOnceWith("actual-request");
    stop?.();
  });

  it("sees a matching removal or whole-store clear and stops observing after cleanup", () => {
    const { storage, change } = storageFixture();
    const changed = vi.fn();
    const stop = subscribeToPendingRequest(owner, changed);
    savePendingRequest(owner, "first-request");
    storage.removeItem(key);
    change(key, null);
    expect(readPendingRequest(owner)).toBeNull();
    savePendingRequest(owner, "second-request");
    storage.clear();
    change(null, null);
    expect(changed.mock.calls).toEqual([[null], [null]]);
    stop?.();
    change(key, "after-unsubscribe");
    expect(changed).toHaveBeenCalledTimes(2);
  });

  it("keeps a request in the current page when saving fails and follows storage after a successful save", () => {
    const { storage } = storageFixture();
    storage.setItem.mockImplementationOnce(() => { throw new Error("storage denied"); });
    savePendingRequest(owner, "retained-request");
    expect(storage.getItem(key)).toBeNull();
    expect(readPendingRequest(owner)).toBe("retained-request");
    savePendingRequest(owner, "saved-request");
    expect(readPendingRequest(owner)).toBe("saved-request");
    storage.removeItem(key);
    expect(readPendingRequest(owner)).toBeNull();
  });

  it("supports the original-page recovery when accessing local storage is denied", () => {
    vi.stubGlobal("window", {
      get localStorage() { throw new Error("storage unavailable"); },
    });
    expect(subscribeToPendingRequest(owner, vi.fn())).toBeUndefined();
    savePendingRequest(owner, "unshared-request");
    expect(readPendingRequest(owner)).toBe("unshared-request");
    savePendingRequest(owner, null);
    expect(readPendingRequest(owner)).toBeNull();
  });
});

const pendingInvestigation: AgentInvestigation = {
  schema: investigationSchema,
  issuer: "NOT_ESTABLISHED",
  session: {
    session_id: "a".repeat(32), mode: agentMode, profile: "effectwitness-reference/1",
    status: "RUNNING", provider_reservations: 0, candidates: [], source: {}, events: [], rounds: [],
  },
  summary: {
    next: "MANUAL_REVIEW_NO_REPLAY",
    task_completion: "NOT_ESTABLISHED",
    domains: [{
      domain: "order", effect: "COMMITTED", gaps: ["FAULT_EVENT_NOT_PERSISTED"],
      fault: { planned: true, triggered: null, observed: null, agent_exposed: false },
    }],
  },
};

it("renders unknown fault evidence separately from yes, no, and task completion", () => {
  const report = pendingInvestigation;
  const en = renderToStaticMarkup(<InvestigationEvidence report={report} label={(_, value) => value} />);
  expect(en).toContain("<dt>Planned</dt><dd>Yes</dd>");
  expect(en).toContain("<dt>Triggered</dt><dd>Unknown</dd>");
  expect(en).toContain("<dt>Observed</dt><dd>Unknown</dd>");
  expect(en).toContain("<dt>Agent saw the raw fault</dt><dd>No</dd>");
  expect(en).toContain("COMMITTED");
  expect(en).toContain("Task completion unconfirmed");
  expect(en).toContain("Issuer not established");
  expect(en).toContain("Use the CLI to check the exported content.");

  const withMissingFlag = structuredClone(report);
  delete withMissingFlag.summary.domains[0].fault.observed;
  const zh = renderToStaticMarkup(<InvestigationEvidence report={withMissingFlag} label={value => value} />);
  expect(zh).toContain("<dt>已观察</dt><dd>未知</dd>");
  expect(zh).toContain("缺少持久化故障事件");

  const legacy = { ...report, schema: "runproof-agent-investigation/v1" };
  const old = renderToStaticMarkup(<InvestigationEvidence report={legacy} label={(_, value) => value} />);
  expect(old).toContain("Use the original verifier");
  expect(old).not.toContain("<dt>Triggered</dt>");
});

it("explains current business effects and directs review without changing the recorded codes", () => {
  const statuses = [
    ["NO_EFFECT_OBSERVED", "本次读回未发现变化", "No change observed in this readback"],
    ["COMMITTED", "本次读回确认效果", "Effect confirmed by this readback"],
    ["UNCONFIRMED", "本次读回无法确认效果", "Effect could not be confirmed in this readback"],
    ["STATE_RECEIPT_MISMATCH", "当前状态与收据不一致", "Current state and receipts disagree"],
  ];
  const report = structuredClone(pendingInvestigation);
  for (const [effect, cn, en] of statuses) {
    report.summary.domains[0].effect = effect;
    const chinese = renderToStaticMarkup(<InvestigationEvidence report={report} label={value => value} />);
    const english = renderToStaticMarkup(<InvestigationEvidence report={report} label={(_, value) => value} />);
    expect(chinese).toContain("<strong>订单退款</strong>");
    expect(chinese).toContain(cn);
    expect(english).toContain(en);
    expect(chinese).toContain(`<code>${effect}</code>`);
    expect(chinese).toContain("转人工核对。暂停再次发起写入，并保留调查报告。");
    expect(english).toContain("<code>MANUAL_REVIEW_NO_REPLAY</code>");
  }
  report.session.status = "COMPLETED";
  report.summary.next = "VERIFY_ORIGINAL_WITNESS";
  report.summary.task_completion = "REQUIRES_SUCCESS_WITNESS";
  const completed = renderToStaticMarkup(<InvestigationEvidence report={report} label={(_, value) => value} />);
  expect(completed).toContain("Download the original Agent Witness to verify the completion recorded during execution.");
  expect(completed).toContain("<code>VERIFY_ORIGINAL_WITNESS</code>");
  expect(completed).not.toContain("Pause further writes");
});

it("shows the next step and counts only receipts from the corresponding current readback", () => {
  const report = structuredClone(pendingInvestigation);
  const order = { ...report.summary.domains[0], operation: "refund" };
  const before = { config: { release: "release-v1", revision: 0 }, receipts: [] };
  const config: AgentInvestigation["summary"]["domains"][number] = {
    ...order, domain: "ops", operation: "config", before, effect: "NO_EFFECT_OBSERVED", gaps: [],
  };
  report.summary.domains = [config, order];
  const refund = { operation: "refund", error: null, snapshot: { receipts: [{}] } };
  const configuration = { operation: "config", error: null, snapshot: before };
  report.readings = [refund, configuration];
  const render = (label: (zh: string, en: string) => string) =>
    renderToStaticMarkup(<InvestigationEvidence report={report} label={label} />);
  const zh = (value: string) => value;
  const cn = render(zh);
  expect(cn.indexOf("转人工核对")).toBeLessThan(cn.indexOf("运维配置"));
  const zero = "本次查到的收据 <strong>0</strong> 条";
  expect(cn).toContain(zero);
  expect(cn.indexOf(zero)).toBeLessThan(cn.indexOf("订单退款"));
  expect(cn).toContain("<dt>操作编号</dt><dd><code>config</code>");
  expect(cn).toContain("<dt>写入前记录</dt><dd><code>release-v1</code> · 修订号 0");
  const english = render((_, en) => en);
  expect(english).toContain("<dt>State in this readback</dt><dd><code>release-v1</code> · revision 0");
  expect(english).toContain("Receipts in this readback <strong>1</strong>");
  config.before = null;
  expect(render(zh)).toContain(zero);
  expect(render(zh)).not.toContain("状态和收据核对");
  config.before = before;

  report.readings = [refund, configuration, configuration];
  expect(render(zh)).not.toContain("本次查到的收据 <strong>0</strong>");
  expect(render(zh)).not.toContain("状态和收据核对");
  config.effect = "UNCONFIRMED";
  report.readings = [refund, { operation: "config", error: "TARGET_ABSENT", snapshot: null }];
  const unavailable = render(zh);
  expect(unavailable).toContain("本次读回无法确认效果");
  expect(unavailable).not.toContain("本次查到的收据 <strong>0</strong>");
  report.schema = "runproof-agent-investigation/v1";
  expect(render(zh)).not.toContain("本次查到的收据");
});

it("keeps the recorded completion distinct from a database that cannot be read now", () => {
  const report = structuredClone(pendingInvestigation);
  report.session.status = "COMPLETED";
  report.summary.recorded_status = "COMPLETED";
  report.summary.next = "VERIFY_ORIGINAL_WITNESS";
  report.summary.task_completion = "REQUIRES_SUCCESS_WITNESS";
  const order = { ...report.summary.domains[0], operation: "refund-1", gaps: [] };
  const config = {
    ...order, domain: "ops", operation: "config-1", effect: "UNCONFIRMED", gaps: ["TARGET_UNREADABLE"],
  };
  report.summary.domains = [order, config];
  const refund = { operation: order.operation, error: null, snapshot: { receipts: [{}] } };
  report.readings = [refund, { operation: config.operation, error: "TARGET_UNREADABLE", snapshot: null }];
  const render = (label: (zh: string, en: string) => string) =>
    renderToStaticMarkup(<InvestigationEvidence report={report} label={label} />);
  const cn = render(zh => zh);
  expect(cn).toContain("下载原 Agent Witness，独立复核执行时的完成记录。");
  expect(cn).toContain("按操作编号只读核对原数据库和收据。仍无法确认时转人工，暂缓再次写入。");
  expect(cn).toContain("<dt>操作编号</dt><dd><code>config-1</code>");
  expect(cn).toContain("本次查到的收据 <strong>1</strong> 条");
  expect(cn).toMatch(/运维配置.*<code>UNCONFIRMED<\/code>.*本次收据数未知.*TARGET_UNREADABLE/);
  expect(cn).not.toContain("本次查到的收据 <strong>0</strong>");
  const english = render((_, en) => en);
  expect(english).toContain("Send unresolved effects for manual review and pause further writes.");
  expect(english).toContain("<dt>Operation ID</dt><dd><code>config-1</code>");
  expect(english).toContain("Receipt count unknown in this readback");
  expect(english).toContain("<code>VERIFY_ORIGINAL_WITNESS</code>");

  config.effect = "COMMITTED";
  config.gaps = [];
  report.readings[1] = { operation: config.operation, error: null, snapshot: { receipts: [{}] } };
  expect(render(zh => zh)).not.toContain("暂缓再次写入");
  expect(render((_, en) => en)).not.toContain("Receipt count unknown in this readback");
});

it("shows the matching operation and state for receipt disagreements", () => {
  const report = structuredClone(pendingInvestigation);
  const before = { config: { release: "release-v1", revision: 0 }, receipts: [] };
  const config: AgentInvestigation["summary"]["domains"][number] = {
    ...report.summary.domains[0], domain: "ops", operation: "apply-1", before,
    effect: "STATE_RECEIPT_MISMATCH", gaps: ["EFFECT_EVIDENCE_INCOMPLETE"],
  };
  report.summary.domains = [config];
  const other = { operation: "other", error: null, snapshot: { config: { release: "unrelated", revision: 4 }, receipts: [] } };
  report.readings = [other, {
    operation: "apply-1", error: null, snapshot: { config: { release: "release-v2", revision: 1 }, receipts: [] },
  }];
  const render = (label: (zh: string, en: string) => string) =>
    renderToStaticMarkup(<InvestigationEvidence report={report} label={label} />);
  const zh = (value: string) => value;
  const changed = render(zh);
  expect(changed).toContain("<dt>操作编号</dt><dd><code>apply-1</code>");
  expect(changed).toContain("<dt>写入前记录</dt><dd><code>release-v1</code> · 修订号 0");
  expect(changed).toContain("<dt>本次查到的状态</dt><dd><code>release-v2</code> · 修订号 1");
  expect(changed).toContain("核对完成前暂停再次写入。");
  expect(changed).not.toContain("unrelated");

  report.readings = [other, { operation: "apply-1", error: null, snapshot: { ...before, receipts: [{}] } }];
  const currentInitial = render((_, en) => en);
  expect(currentInitial).toContain("Receipts in this readback <strong>1</strong>");
  expect(currentInitial).toContain("<dt>State in this readback</dt><dd><code>release-v1</code> · revision 0");
  delete config.before;
  expect(render(zh)).not.toContain("写入前记录");
  report.readings = [other];
  expect(render(zh)).not.toContain("状态和收据核对");

  report.readings = [other, {
    operation: "apply-1", error: null, snapshot: { config: { release: "release-v2", revision: 1 }, receipts: [{}] },
  }];
  config.effect = "COMMITTED";
  expect(render(zh)).not.toContain("状态和收据核对");
  config.effect = "STATE_RECEIPT_MISMATCH";
  report.schema = "runproof-agent-investigation/v1";
  expect(render(zh)).not.toContain("状态和收据核对");
});

it("names the evidence gaps while keeping the original codes and recorded completion", () => {
  const report = structuredClone(pendingInvestigation);
  const domain = report.summary.domains[0];
  Object.assign(domain, { domain: "ops", operation: "apply-1" });
  domain.gaps = [
    "COMMITTED_WITHOUT_RECORDED_WRITE_INTENT", "NO_PERSISTED_BEFORE", "TARGET_ABSENT", "FUTURE_GAP",
  ];
  report.readings = [
    { operation: "unrelated-operation", error: null, snapshot: { config: { release: "unrelated-version", revision: 3 }, receipts: [] } },
    { operation: "apply-1", error: null, snapshot: { config: { release: "release-v2", revision: 1 }, receipts: [{}] } },
  ];
  const chinese = renderToStaticMarkup(<InvestigationEvidence report={report} label={value => value} />);
  const english = renderToStaticMarkup(<InvestigationEvidence report={report} label={(_, value) => value} />);
  expect(chinese).toContain("<dt>操作编号</dt><dd><code>apply-1</code>");
  expect(chinese).toContain("<dt>本次查到的状态</dt><dd><code>release-v2</code> · 修订号 1");
  expect(chinese).toContain("按操作编号对照收据和可信的执行记录");
  expect(chinese).toContain("未找到用于只读核对的目标数据库。");
  expect(english).toContain("Compare the receipt with trusted execution records using the operation ID");
  expect(english).toContain("Receipts in this readback <strong>1</strong>");
  expect(english).not.toContain("unrelated-version");
  expect(english).toContain("no saved record of the state before the write");
  for (const gap of report.summary.domains[0].gaps) expect(english).toContain(`<code>${gap}</code>`);
  expect(english).toContain("Task completion unconfirmed");
  const legacy = { ...report, schema: "runproof-agent-investigation/v1" };
  const old = renderToStaticMarkup(<InvestigationEvidence report={legacy} label={(_, value) => value} />);
  expect(old).toContain("<code>COMMITTED_WITHOUT_RECORDED_WRITE_INTENT</code>");
  expect(old).not.toContain("Compare the receipt with trusted execution records");
  expect(old).not.toContain("<dt>Operation ID</dt>");

  domain.gaps = [];
  const recorded = renderToStaticMarkup(<InvestigationEvidence report={report} label={(_, value) => value} />);
  expect(recorded).toContain("Receipts in this readback <strong>1</strong>");
  expect(recorded).not.toContain("<dt>Operation ID</dt>");
  expect(recorded).not.toContain("Compare the receipt with trusted execution records");
});

function refundPrefix(end: number) {
  const report = structuredClone(pendingInvestigation);
  const operation = "refund-1";
  Object.assign(report.summary.domains[0], { operation, gaps: [] });
  report.readings = [{ operation, error: null, snapshot: { receipts: [{ receipt_id: "receipt-1" }] } }];
  const contract_sha256 = "a".repeat(64), after_sha256 = "b".repeat(64);
  const value = { session_id: report.session.session_id, domain: "order", after_sha256, contract_sha256 };
  const feedback = { sha256: "c".repeat(64), value };
  const events = report.session.events;
  function add(kind: string, origin: string, data: AgentEvent["data"]) {
    events.push({ seq: events.length + 1, kind, origin, data, sha256: String(events.length).repeat(64) });
  }
  add("CONTRACTS_FROZEN", "controller", {});
  add("AGENT_OBSERVATION", "agent", { step: 1 });
  add("AGENT_INTENT", "agent", {});
  add("GATE_DECISION", "controller", {});
  add("WRITE_INTENT", "controller", { action_id: operation, contract_sha256 });
  add("UNKNOWN_OBSERVED", "tool", { action_id: operation, status: "UNKNOWN_OUTCOME" });
  add("AUTHORITY_READBACK", "authority", { domain: "order", after_sha256 });
  add("VERIFIED_FEEDBACK", "oracle", feedback);
  add("AGENT_REPLAN", "agent", { input_feedback_sha256: feedback.sha256 });
  add("AGENT_OBSERVATION", "agent", { step: 2, feedback: { value: { ...value }, sha256: feedback.sha256 } });
  events.length = end;
  return report;
}

function recordedRefund() {
  const report = refundPrefix(10);
  const { session } = report;
  const operation_id = "refund-1", contract_outcome = "CONTRACT_SATISFIED_IN_RUN";
  const effect = { operation_id, order_id: "order", amount_minor: 2500, currency: "CNY" };
  session.candidates.push({ candidate: "order", sha256: "a".repeat(64), effect, execution: {}, experiment: {} });
  const feedback = session.events[7].data;
  Object.assign(feedback.value as object, { contract_outcome });
  session.events[9].data.feedback = structuredClone(feedback);
  const after = { order: { order_id: "order", status: "REFUNDED", revision: 1, refunded_minor: 2500, currency: "CNY" },
    receipts: [{ ...effect, receipt_id: "r1", committed_revision: 1, status: "COMMITTED" }] };
  session.rounds.push({ domain: "order", before: { receipts: [] }, after,
    feedback: { ...feedback, sha256: feedback.sha256! }, tool_status: "UNKNOWN_OUTCOME", fault: {}, outcome: { contract_outcome } });
  const current = structuredClone(after);
  report.readings![0].snapshot = current;
  Object.assign(report.summary.domains[0], { effect: "STATE_RECEIPT_MISMATCH",
    gaps: ["CURRENT_READBACK_DIFFERS_FROM_VERIFIED_ROUND"] });
  return { report, current };
}

it("locates a changed refund amount or currency even when both sources now agree", () => {
  const label = (_: string, en: string) => en;
  for (const kind of ["order", "receipt", "both", "currency", "other"]) {
    const { report, current } = recordedRefund();
    if (kind === "order" || kind === "both") current.order.refunded_minor = 2499;
    if (kind === "receipt" || kind === "both") current.receipts[0].amount_minor = 2499;
    if (kind === "currency") current.receipts[0].currency = "USD";
    if (kind === "other") current.receipts[0].status = "CHANGED";
    const view = renderToStaticMarkup(<InvestigationEvidence report={report} label={label} />);
    const note = renderToStaticMarkup(<ManualHandoff report={report} label={label} hash={"e".repeat(64)} />);
    for (const text of [view, note]) {
      expect(text).toContain("25.00 CNY");
      expect(text.includes("24.99 CNY")).toBe(["order", "receipt", "both"].includes(kind));
      expect(text.includes("2500 USD minor units")).toBe(kind === "currency");
      const change = "Amount or currency differs from execution";
      if (kind === "other") expect(text).not.toContain(change);
      else expect(text).toContain(change + " · " + (kind === "both" ? "Order / Receipt" : kind === "order" ? "Order" : "Receipt"));
      expect(text).toContain("STATE_RECEIPT_MISMATCH");
    }
  }
});

it("does not round adjacent safe integer cents to the same amount in a handoff", () => {
  const { original, current } = handoffReports();
  current.readings![0].snapshot!.order!.refunded_minor = Number.MAX_SAFE_INTEGER;
  original.readings![0].snapshot!.order!.refunded_minor = Number.MAX_SAFE_INTEGER - 1;
  const table = renderToStaticMarkup(<HandoffBusinessDifferences original={original} current={current} label={(_, en) => en} />);
  expect(table).toContain("Refunded amount<small>Readbacks differ</small></th><td>90071992547409.90 CNY</td><td>90071992547409.91 CNY");
});

it("identifies single-receipt changes even when the amounts and both current order IDs match", () => {
  const { report, current } = recordedRefund();
  const label = (_: string, en: string) => en;
  const view = () => renderToStaticMarkup(<InvestigationEvidence report={report} label={label} />);
  current.receipts[0].order_id = "PRIVATE-other";
  expect(view()).toContain("Receipt differs from execution · Order ID");
  expect(view()).not.toContain("Order differs from execution");
  current.order.order_id = "PRIVATE-other";
  current.receipts[0].committed_revision = 7;
  current.receipts[0].status = "OTHER";
  for (const text of [view(), renderToStaticMarkup(<ManualHandoff report={report} label={label} hash={"e".repeat(64)} />)]) {
    expect(text).toContain("Order differs from execution · Order ID");
    expect(text).toContain("Receipt differs from execution · Order ID / Status / Committed revision");
    expect(text).not.toContain("PRIVATE");
    expect(text).toContain("STATE_RECEIPT_MISMATCH");
  }
});

it("reports missing receipt fields without inferring a change or borrowing another operation", () => {
  const { report, current } = recordedRefund();
  const view = () => renderToStaticMarkup(<InvestigationEvidence report={report} label={zh => zh} />);
  current.receipts[0].order_id = " ";
  current.receipts[0].committed_revision = Number.MAX_SAFE_INTEGER + 1;
  expect(view()).toContain("收据无法核对 · 订单编号 / 提交修订号");
  expect(view()).not.toContain("收据与执行时不同");
  current.receipts[0].operation_id = "other";
  expect(view()).not.toContain("收据无法核对");
  current.receipts[0].operation_id = "refund-1";
  report.session.rounds = [];
  expect(view()).not.toContain("收据无法核对");
});

it("locates matching copies and a hidden same-ID conflict without printing other fields", () => {
  const { report, current } = recordedRefund();
  const [first] = current.receipts;
  current.receipts.push({ ...first }, { ...first, receipt_id: "AAA" },
    { ...first, order_id: "PRIVATE" }, { ...first, receipt_id: "  " });
  const label = (_: string, en: string) => en;
  const note = renderToStaticMarkup(<ManualHandoff report={report} label={label} hash={"e".repeat(64)} />);
  for (const text of [note, renderToStaticMarkup(<InvestigationEvidence report={report} label={label} />)]) {
    expect(text).toContain("Same ID, conflicting records #1, #2, #4");
    expect(text).toContain("Receipt fields differ · Order ID");
    expect(text).toContain("Same ID, matching records #1, #2");
    expect(text).toContain("IDs seen once #3");
    expect(text).toContain("Missing ID #5");
    expect(text).not.toContain("PRIVATE");
    expect(text).toContain("Do not retry");
  }
  expect(note).toMatch(/#1 r1 .*#2 r1 .*#3 AAA .*#4 r1 .*#5 COMMITTED/);
});

it("compares refund records by complete content only within each original readback", () => {
  const { original, current } = handoffReports();
  const left = original.readings![0].snapshot!.receipts;
  const right = current.readings![0].snapshot!.receipts;
  const item = { receipt_id: "a", amount_minor: 25, currency: "CNY" };
  left.splice(0, left.length, item, { currency: "CNY", amount_minor: 25, receipt_id: "a" });
  right.splice(0, right.length, item, { ...item, receipt_id: "b" }, { ...item, amount_minor: 0 }, {});
  const table = renderToStaticMarkup(<HandoffBusinessDifferences original={original} current={current} label={zh => zh} />);
  expect(table).toMatch(/同号且内容相同 #1, #2<\/td><td>.*同号但内容冲突 #1, #3.*编号仅出现一次 #2.*缺少编号 #4/);
  expect(table).toContain("差异字段 · 退款金额");
});

it("leaves unsafe duplicate comparisons to the original file and marks a single blank ID", () => {
  const { report, current } = recordedRefund();
  const view = () => renderToStaticMarkup(<InvestigationEvidence report={report} label={zh => zh} />);
  const [first] = current.receipts;
  current.receipts.push({ ...first });
  Object.assign(first, { extra: { value: Number.MAX_SAFE_INTEGER + 1 } });
  expect(view()).toContain("同号，请离线核对内容 #1, #2");
  expect(view()).not.toMatch(/同号且内容相同|同号但内容冲突/);
  current.receipts.pop();
  first.receipt_id = "  ";
  expect(view()).toContain("缺少编号 #1");
  current.receipts.length = 0;
  expect(view()).not.toContain("缺少编号");
});

it("keeps missing, unsafe, zero and multiple refund amounts distinct", () => {
  const { report, current } = recordedRefund();
  const view = () => renderToStaticMarkup(<InvestigationEvidence report={report} label={zh => zh} />);
  current.order.refunded_minor = 0;
  current.receipts[0].amount_minor = 1;
  current.receipts.push({ ...current.receipts[0], amount_minor: 2, receipt_id: "r2" });
  expect(view()).toContain("本次订单退款金额</dt><dd>0.00 CNY");
  expect(view()).toContain("0.01 CNY / 0.02 CNY");
  expect(view()).toContain("收据数不能证明退款次数，请勿重试");
  current.order.refunded_minor = Number.MAX_SAFE_INTEGER + 1;
  current.receipts[0].currency = "CNY\nPRIVATE";
  expect(view()).toContain("本次订单退款金额</dt><dd>未知");
  expect(view()).toContain("请用离线核验器核对原件");
  expect(view()).not.toContain("PRIVATE");
  current.receipts.length = 0;
  expect(view()).toContain("本次收据金额</dt><dd>无收据");
  report.readings![0].snapshot = null;
  report.summary.domains[0].effect = "UNCONFIRMED";
  expect(view()).toContain("执行时退款金额</dt><dd>25.00 CNY");
  expect(view()).toContain("本次收据金额</dt><dd>未知");
  expect(view()).not.toContain("与执行时的退款金额或币种不符");
});

it("does not infer an execution refund from a later receipt or another operation", () => {
  for (const edit of ["missing", "contract", "receipt", "feedback", "legacy"]) {
    const { report } = recordedRefund();
    if (edit === "missing") report.session.rounds = [];
    if (edit === "contract") report.session.candidates[0].effect.amount_minor = 999;
    if (edit === "receipt") report.session.rounds[0].after.receipts = [{ operation_id: "other" }];
    if (edit === "feedback") report.session.events[7].data.sha256 = "d".repeat(64);
    if (edit === "legacy") report.schema = "runproof-agent-investigation/v1";
    const view = renderToStaticMarkup(<InvestigationEvidence report={report} label={zh => zh} />);
    expect(view).not.toContain("执行时退款金额");
    expect(view).toContain("STATE_RECEIPT_MISMATCH");
  }
});

it("keeps a later receipt separate from the refund feedback actually observed", () => {
  const label = (_: string, en: string) => en;
  for (const end of [5, 6, 7, 8, 9, 10]) {
    const report = refundPrefix(end);
    const view = renderToStaticMarkup(<InvestigationEvidence report={report} label={label} />);
    const note = renderToStaticMarkup(<ManualHandoff report={report} label={label} hash={"e".repeat(64)} />);
    for (const text of [view, note]) {
      expect(text).toContain("COMMITTED");
      for (const [i, title] of ["Unknown refund outcome", "Authority readback", "Verified refund feedback",
        "Replanning started", "Next Agent observation"].entries()) {
        expect(text.includes(title + " #" + (i + 6))).toBe(end >= i + 6);
      }
      expect(text.includes("Cannot confirm what the Agent received")).toBe(end < 10);
      expect(text.includes("matches the refund feedback")).toBe(end === 10);
      expect(text).toContain("or authorize a retry");
    }
  }
});

it("rejects altered observation contents even with the original digest and avoids unrelated jumps", () => {
  const report = refundPrefix(10);
  const events = report.session.events;
  const timeline = { events: structuredClone(events), select: vi.fn() };
  timeline.events[9].sha256 = "f".repeat(64);
  events[9].data.feedback = { ...events[7].data, value: { domain: "injected" } };
  const render = () => renderToStaticMarkup(<InvestigationEvidence report={report} label={zh => zh} timeline={timeline} />);
  const mismatch = render();
  expect(mismatch).toContain("下一次观察与退款反馈不符");
  expect(mismatch).not.toContain("injected");
  expect(mismatch).toContain("<span>下一次 Agent 观察 #10</span>");
  expect(mismatch).toContain("已核验退款反馈 #8</button>");
  events[9].data.feedback = JSON.parse('{"value":' + "[".repeat(10000) + "0" + "]".repeat(10000) + "}");
  expect(render()).toContain("无法确认 Agent 收到了退款反馈");
  expect(render()).toContain("COMMITTED");
  events[6].data.domain = "ops";
  expect(render()).not.toContain("已核验退款反馈 #8");
  events[5].data.action_id = "another";
  expect(render()).not.toContain("退款响应未知 #6");
  report.summary.domains[0].domain = "ops";
  expect(render()).not.toContain("原会话退款反馈");
  report.summary.domains[0].domain = "order";
  report.schema = "runproof-agent-investigation/v1";
  expect(render()).not.toContain("原会话退款反馈");
});

it("describes each attached report from its own session prefix", () => {
  const report = refundPrefix(10), earlier = refundPrefix(6);
  report.session.owner_id = "d".repeat(32);
  const note = renderToStaticMarkup(<ManualHandoff report={report} label={(_, en) => en}
    hash={"e".repeat(64)} origin="http://127.0.0.1:4187" previous={{ report: earlier, hash: "f".repeat(64) }} />);
  expect(note).toMatch(/Readback in the saved handoff report[\s\S]*Cannot confirm what the Agent received[\s\S]*Readback in the current investigation[\s\S]*matches the refund feedback/);
  expect(note.match(/Next Agent observation #10/g)).toHaveLength(1);
});

it("links an investigation operation to matching events from the original session", () => {
  const report = structuredClone(pendingInvestigation);
  Object.assign(report.summary.domains[0], { domain: "ops", operation: "apply-1", effect: "UNCONFIRMED" });
  const events: AgentEvent[] = [
    { seq: 1, kind: "WRITE_INTENT", origin: "controller", data: { action_id: "refund-1" }, sha256: "" },
    { seq: 2, kind: "AGENT_INTENT", origin: "agent",
      data: { intent: { action_id: "apply-1", candidate_id: "ops", tool: "apply_config", input_feedback_sha256: null } }, sha256: "" },
    { seq: 3, kind: "GATE_DECISION", origin: "controller", data: { verdict: "APPROVED" }, sha256: "" },
    { seq: 4, kind: "WRITE_INTENT", origin: "controller", data: { action_id: "apply-1" }, sha256: "" },
  ];
  const view = (traceEvents: AgentEvent[], evidence = report) => renderToStaticMarkup(
    <InvestigationEvidence report={evidence} label={(_, en) => en} timeline={{ events: traceEvents, select: vi.fn() }} />,
  );

  const full = view(events);
  expect(full).toContain("<dt>Operation ID</dt><dd><code>apply-1</code>");
  expect(full).toContain("View Agent proposal");
  expect(full).toContain("View Controller decision");
  expect(full).toContain("View write intent");
  expect(full).toContain("Effect could not be confirmed in this readback");
  expect(full).not.toContain("No write intent is recorded for this operation.");

  const stopped = view(events.slice(0, 3));
  expect(stopped).toContain("View Controller decision");
  expect(stopped).toContain("No write intent is recorded for this operation.");
  expect(stopped).not.toContain("View write intent");

  expect(view([events[0], events[1], { ...events[2], seq: 7 }])).not.toContain("View Controller decision");
  expect(view([events[0], events[2]])).not.toContain("View Controller decision");
  expect(view(events, { ...report, schema: "runproof-agent-investigation/v1" })).not.toContain("View write intent");
});

it("names downloads with the session and the leading characters of the report fingerprint", () => {
  const id = pendingInvestigation.session.session_id;
  const first = "123456789abcdef0" + "a".repeat(48);
  const second = "0123456789abcdef" + "a".repeat(48);
  expect(investigationFilename(id, first)).toBe(`investigation-123456789abcdef0-${id}.json`);
  expect(investigationFilename(id, second)).toBe(`investigation-0123456789abcdef-${id}.json`);
});

it("gives each export its own file verifier command and outcome guidance", () => {
  const reportDigest = "a".repeat(64);
  const witnessDigest = "b".repeat(64);
  const investigation = renderToStaticMarkup(
    <EvidenceVerification kind="investigation" hash={reportDigest} label={cn => cn} />);
  const witness = renderToStaticMarkup(
    <EvidenceVerification kind="witness" hash={witnessDigest} label={(_, en) => en} />);
  const command = "competition_agent_verify_file $file --expected-sha256 ";
  expect(investigation).toContain("独立复核调查报告");
  expect(investigation).toContain(command + reportDigest);
  expect(investigation).not.toContain(witnessDigest);
  expect(witness).toContain("Verify the original Witness file");
  expect(witness).toContain(command + witnessDigest);
  expect(witness).not.toContain(reportDigest);
  for (const result of ["VERIFIED_ANCHORED", "WITNESS_DIGEST", "ARTIFACT_UNREADABLE"]) {
    expect(investigation).toContain(`<code>${result}</code>`);
    expect(witness).toContain(`<code>${result}</code>`);
  }
});

it("offers the same two source recovery steps for a saved investigation or original Witness", () => {
  for (const kind of ["investigation", "witness"] as const) {
    const markup = renderToStaticMarkup(<EvidenceVerification kind={kind} hash={"a".repeat(64)} label={(_, en) => en} />);
    expect(markup).toContain("Find matching source and verify the file");
    expect(markup).toContain("Copy the source search command");
    expect(markup).toContain("Copy the matching-source verifier command");
    expect(markup).toContain("INVESTIGATION_SOURCE_MISMATCH and WITNESS_SOURCE_MISMATCH");
    expect(markup).toContain("competition_agent_verify_file $file @verifyArgs --source-commit $commit --summary en-US");
  }
});

it("summarizes verified and unresolved readbacks for the same investigation digest", () => {
  const report = structuredClone(pendingInvestigation);
  report.session.status = "RECONCILE_REQUIRED";
  report.session.owner_id = "c".repeat(32);
  const order = { ...report.summary.domains[0], operation: "refund-1", gaps: [] };
  report.summary.domains = [order, {
    ...order, domain: "ops", operation: "config-1", effect: "UNCONFIRMED", gaps: ["TARGET_UNREADABLE"],
  }];
  report.readings = [
    { operation: "config-1", error: "TARGET_UNREADABLE", snapshot: null },
    { operation: "refund-1", error: null, snapshot: { order: { status: "REFUNDED", revision: 1 }, receipts: [{}] } },
  ];
  const first = renderToStaticMarkup(
    <ManualHandoff report={report} hash={"a".repeat(64)} label={cn => cn} origin="http://127.0.0.1:4187" />);
  expect(first).toContain(`会话 ${report.session.session_id} · RECONCILE_REQUIRED`);
  expect(first).toContain("任务完成尚未证实 · MANUAL_REVIEW_NO_REPLAY");
  expect(first).toContain("随摘要附上这份调查 JSON，让接手人用完整 SHA-256 核对文件。");
  expect(first).toContain("调查 SHA-256 " + "a".repeat(64));
  expect(first).toContain(`http://127.0.0.1:4187/effectwitness/agent?session=${report.session.session_id}`
    + `&amp;owner=${report.session.owner_id}&amp;report_sha256=${"a".repeat(64)}`);
  expect(first).toMatch(/订单退款 .*COMMITTED.*refund-1.*REFUNDED.*本次收据 1/);
  expect(first).toMatch(/运维配置 .*UNCONFIRMED.*config-1.*本次收据未知.*无法读取目标数据库。.*TARGET_UNREADABLE/);
  expect(first).not.toContain("本次收据 0");

  report.summary.domains[1].effect = "NO_EFFECT_OBSERVED";
  report.summary.domains[1].gaps = [];
  const config = { operation: "config-1", error: null, snapshot: { config: { release: "release-v1", revision: 0 }, receipts: [] } };
  report.readings[0] = config;
  const render = () => renderToStaticMarkup(<ManualHandoff report={report} hash={"b".repeat(64)} label={(_, en) => en} />);
  expect(render()).toMatch(/Configuration .*NO_EFFECT_OBSERVED.*config-1.*release-v1.*Receipts in this readback 0/);
  expect(render()).toContain("Investigation SHA-256 " + "b".repeat(64));
  expect(render()).not.toContain("a".repeat(64));
  report.readings.push(config);
  expect(render()).toMatch(/Configuration .*Receipt count unknown in this readback/);
  expect(render()).not.toContain("release-v1");
});

it("forwards both file identities before the original file is available", () => {
  const { current } = handoffReports();
  const originalHash = "d".repeat(64);
  const currentHash = "e".repeat(64);
  const text = renderToStaticMarkup(<ManualHandoff report={current} hash={currentHash} previous={{ hash: originalHash }}
    label={cn => cn} origin="http://127.0.0.1:4187" />);
  const query = `http://127.0.0.1:4187/effectwitness/agent?session=${current.session.session_id}`
    + `&amp;owner=${current.session.owner_id}&amp;report_sha256=`;
  expect(text).toContain("原交接报告 SHA-256 " + originalHash);
  expect(text).toContain("原交接链接 " + query + originalHash);
  expect(text).toContain("原请求编号 " + current.session.request_id);
  expect(text).toContain("本次调查 SHA-256 " + currentHash);
  expect(text).toContain("本次调查链接 " + query + currentHash);
  expect(text).toContain("下一位接手人先打开原交接链接");
  expect(text).toContain("原报告尚未在本页核对");
  expect(text).not.toContain("原交接报告的读回");
});

it("pairs the two names in a forwarded summary with the full fingerprints", () => {
  const { current } = handoffReports();
  const id = current.session.session_id;
  const original = "d".repeat(64);
  const hash = "e".repeat(64);
  const text = renderToStaticMarkup(<ManualHandoff report={current} hash={hash} previous={{ hash: original }}
    label={(_, en) => en} />);
  expect(text).toContain(`Original handoff report SHA-256 ${original}\nSuggested filename for the original report ${investigationFilename(id, original)}`);
  expect(text).toContain(`Current investigation SHA-256 ${hash}\nCurrent investigation filename ${investigationFilename(id, hash)}`);
});

it("keeps gaps in the checked original separate from those in the current investigation", () => {
  const { original, current } = handoffReports();
  original.summary.domains[1].effect = "UNCONFIRMED";
  original.summary.domains[1].gaps = ["TARGET_UNREADABLE"];
  original.readings![1] = { operation: "config-1", error: "TARGET_UNREADABLE", snapshot: null };
  current.summary.domains[1].gaps = ["TARGET_ABSENT"];
  const text = renderToStaticMarkup(<ManualHandoff report={current} hash={"e".repeat(64)}
    previous={{ hash: "d".repeat(64), report: original }} label={(_, en) => en} />);
  const [before, after] = text.split("Readback in the current investigation");
  expect(before).toContain("Readback in the saved handoff report");
  expect(before).toMatch(/Configuration .*UNCONFIRMED.*config-1.*TARGET_UNREADABLE/);
  expect(before).not.toContain("TARGET_ABSENT");
  expect(after).toMatch(/Configuration .*UNCONFIRMED.*config-1.*TARGET_ABSENT/);
  expect(after).not.toContain("TARGET_UNREADABLE");
  expect(text).toContain("Task completion unconfirmed · MANUAL_REVIEW_NO_REPLAY");
});

it("keeps saved amounts and configuration effects with their own handoff report", () => {
  const { original, current } = handoffReports();
  original.readings![0].snapshot!.order!.refunded_minor = 0;
  original.summary.domains[0].effect = "STATE_RECEIPT_MISMATCH";
  current.summary.domains[1].effect = "STATE_RECEIPT_MISMATCH";
  current.readings![1] = { operation: "config-1", error: null, snapshot: {
    config: { release: "release-v2", revision: 1, effect_count: 2 },
    receipts: [{ receipt_id: "config-receipt\nreference", status: "APPLIED", release: "release-v2", revision: 1, effect_count: 3 }],
  } };
  const text = renderToStaticMarkup(<ManualHandoff report={current} hash={"e".repeat(64)}
    previous={{ hash: "d".repeat(64), report: original }} label={(_, en) => en} />);
  const [, before, after] = text.split(/Readback in the saved handoff report\n|Readback in the current investigation\n/);
  expect(before).toMatch(/Refunded amount 0\.00 CNY · Receipts.*Receipt details.*25\.00 CNY/);
  expect(before).toContain("Effect count Unknown · Receipts in this readback 0");
  expect(after).toMatch(/Refunded amount 12\.50 CNY · Receipts.*Receipt details.*15\.00 CNY/);
  expect(after).toMatch(/Effect count 2 · Receipts.*Receipt details.*config-receipt \/ reference.*effect count 3/);
});

it("keeps one handoff link when the original fingerprint matches the current report", () => {
  const { current } = handoffReports();
  const hash = "e".repeat(64);
  const text = renderToStaticMarkup(<ManualHandoff report={current} hash={hash} previous={{ hash }}
    label={(_, en) => en} />);
  expect(text).toContain("Handoff link /effectwitness/agent?");
  expect(text.match(/report_sha256=/g)).toHaveLength(1);
  expect(text).not.toContain("Attach both saved investigation JSON files");
});

it("reports a fingerprint match or a separate refreshed report while keeping the handoff digest", () => {
  const original = "a".repeat(64);
  const other = "b".repeat(64);
  const equal = renderToStaticMarkup(<HandoffReportComparison original={original} current={original} label={cn => cn} />);
  expect(equal).toContain("当前调查与交接报告一致。");
  expect(equal).toContain(`交接报告 SHA-256 <code>${original}</code>`);
  const changed = renderToStaticMarkup(<HandoffReportComparison original={original} current={other} label={(_, en) => en} />);
  expect(changed).toContain("The current investigation has a different fingerprint.");
  expect(changed).toContain("Keep the handoff report and check each file separately.");
  expect(changed).toContain(`Handoff report SHA-256 <code>${original}</code>`);
});

it("presents a read-only recovery link and both original identifiers", () => {
  const requestId = "Saved_Original_42";
  const ownerId = "c".repeat(32);
  const panel = renderToStaticMarkup(<AgentRequestRecovery requestId={requestId} ownerId={ownerId} label={cn => cn} />);
  expect(panel).toContain(`<code>${requestId}</code>`);
  expect(panel).toContain(`<code>${ownerId}</code>`);
  expect(panel).toContain(`href="/effectwitness/agent?request=${requestId}&amp;owner=${ownerId}"`);
  expect(panel).toContain("复制交接摘要");
});

it("keeps observed submission replies separate from the current read-only check in the request handoff", () => {
  const requestId = "Saved_Original_42";
  const ownerId = "c".repeat(32);
  const render = (props: Partial<Parameters<typeof AgentRequestRecovery>[0]>) =>
    renderToStaticMarkup(<AgentRequestRecovery requestId={requestId} ownerId={ownerId} label={cn => cn} {...props} />);
  const refused = render({ submissionReply: "rejected", readback: "missing" });
  expect(refused).toContain("本页观察到的提交回复\n网关拒绝了这次提交。");
  expect(refused).toContain("本页的只读核对\n本次核对暂未找到原请求的记录。");
  expect(refused).toContain("查回原会话后，保存调查报告和完整 SHA-256。");
  const received = render({ readback: "directoryMismatch" });
  expect(received).toContain("本页没有可交接的提交观察。");
  expect(received).toContain("本页的只读核对\n当前目录与原目录不同。");
  expect(received).not.toContain("网关拒绝了这次提交。");
  expect(render({ readback: "checking" })).toContain("正在只读核对原请求。");
  expect(render({})).toContain("原请求仍待本页只读核对。");
});

it("copies a terminal lookup that binds the exact request to its directory", () => {
  const ownerId = "c".repeat(32);
  const requestId = "--Case_RPF234";
  const panel = renderToStaticMarkup(<AgentRequestRecovery requestId={requestId} ownerId={ownerId} label={(_, en) => en} />);
  expect(panel).toContain("Read-only investigation with the web service stopped");
  expect(panel).toContain(`--owner $owner --request=&#x27;${requestId}&#x27; --expected-owner-id &#x27;${ownerId}&#x27;`);
  expect(panel).toContain(`href="/effectwitness/agent?request=${requestId}&amp;owner=${ownerId}"`);
});

it("copies a separate command for saving the original ledger Witness", () => {
  const ownerId = "c".repeat(32);
  const requestId = "--Case_RPF235";
  const panel = renderToStaticMarkup(<AgentRequestRecovery requestId={requestId} ownerId={ownerId} label={(_, en) => en} />);
  const args = `--owner $owner --request=&#x27;${requestId}&#x27; --expected-owner-id &#x27;${ownerId}&#x27;`;
  expect(panel).toContain(`${args} --output $report`);
  expect(panel).toContain(`${args} --original-witness --output $witness`);
  expect(panel).toContain("After the command succeeds, check the file with the matching verifier.");
});

it("copies ledger-only source matching and a separate historical investigation command", () => {
  const ownerId = "c".repeat(32);
  const requestId = "--Case_RPF236";
  const args = `--owner $owner --request=&#x27;${requestId}&#x27; --expected-owner-id &#x27;${ownerId}&#x27;`;
  const render = (label: (chinese: string, english: string) => string) =>
    renderToStaticMarkup(<AgentRequestRecovery requestId={requestId} ownerId={ownerId} label={label} />);
  for (const [language, output] of [["zh-CN", render(cn => cn)], ["en-US", render((_, en) => en)]]) {
    expect(output).toContain(`competition_agent_source_match ${args} --summary ${language} @candidates`);
    expect(output).toContain(`competition_agent_investigate ${args} --source-commit $commit --output $report`);
  }
});

it("hides recovery links with an invalid request or directory ID", () => {
  const id = "Saved_Original_42";
  const owner = "c".repeat(32);
  for (const [requestId, ownerId] of [["", owner], ["bad request", owner], [id, ""], [id, "Z".repeat(32)]]) {
    expect(renderToStaticMarkup(<AgentRequestRecovery requestId={requestId} ownerId={ownerId} label={cn => cn} />)).toBe("");
  }
});

it("checks one saved file or compares two reports without a session or handoff link", () => {
  const verifier = "&amp; $py -B -m runtime.runproof_runtime.effectwitness.competition_agent_verify_file";
  const command = `${verifier} $file`;
  const render = () => renderToStaticMarkup(<I18nProvider><CompetitionAgentPage search="" /></I18nProvider>);
  vi.stubGlobal("navigator", { language: "en-US" });
  const en = render();
  expect(en).toContain('<details id="ca-saved-evidence"><summary>Use saved evidence</summary>');
  expect(en).toContain("Investigate again from the original Witness");
  expect(en).toContain('id="ca-prepared-mode"');
  expect(en).toContain('id="ca-prepared-focus"');
  expect(en).toContain("By receipt ID");
  expect(en).not.toContain('id="ca-prepared-focusId"');
  expect(en).toContain('<details id="ca-saved-evidence-manual"><summary>Manual commands and other checks</summary>');
  expect(en).toContain("Verify one report or Witness");
  expect(en).not.toContain("Copy the prepared command");
  expect(en).toContain(`<pre>${command}</pre>`);
  expect(en).toContain(`<pre>${command} --expected-sha256 $anchor</pre>`);
  expect(en).toContain(`<pre>${verifier} $firstFile --compare $secondFile --summary en-US</pre>`);
  expect(en).toContain("<code>--expected-sha256 $firstDigest</code>");
  expect(en).toContain("<code>--compare-sha256 $secondDigest</code>");
  expect(en).toContain("REPORT_PAIR_MISMATCH");
  expect(en).toContain("INVESTIGATION_REQUIRED");
  expect(en).toContain("from a separately saved trusted record");
  expect(en).toContain("CONTENT_CHECKED_LOCAL");
  expect(en).toContain("VERIFIED_ANCHORED");
  expect(en).toContain("INVESTIGATION_LEGACY_SCHEMA");
  expect(en).toContain("<code>--summary en-US</code>");
  expect(en).toContain("Find matching source and verify the file");
  expect(en).not.toContain('id="ca-handoff-verification"');

  vi.stubGlobal("navigator", { language: "zh-CN" });
  const zh = render();
  expect(zh).toContain("使用已保存的证据");
  expect(zh).toContain("凭报告重新只读调查");
  expect(zh).toContain(`<pre>${verifier} $firstFile --compare $secondFile --summary zh-CN</pre>`);
  expect(zh).toContain("复制两份报告的对照命令");
  expect(zh).toContain("复制内容核验命令");
  expect(zh).toContain("复制指纹核验命令");
  expect(zh).toContain("<code>--summary zh-CN</code>");
  expect(zh).toContain("保留原文件，用生成这份调查的版本复核");
});

it("prepares only the selected files and keeps each trusted fingerprint on its own argument", () => {
  const firstDigest = "a".repeat(64);
  const secondDigest = "b".repeat(64);
  const source = "c".repeat(40);
  const fields = {
    pythonPath: '"D:\\Python Tools\\python.exe"',
    firstPath: "D:\\Evidence\\owner's report.json",
    secondPath: "D:\\Evidence\\team’s report.json",
    firstDigest: firstDigest.toUpperCase(),
    secondDigest,
    ownerPath: "",
    outputPath: "",
    sourceCommit: source.toUpperCase(),
    focus: "" as const,
    focusId: "",
    handoff: false,
  };
  const prefix = "& 'D:\\Python Tools\\python.exe' -B -m runtime.runproof_runtime.effectwitness.competition_agent_verify_file";
  expect(preparedEvidenceCommand("single", fields, "zh-CN")).toBe(
    `${prefix} --summary zh-CN --expected-sha256 ${firstDigest} --source-commit ${source} -- 'D:\\Evidence\\owner''s report.json'`);
  expect(preparedEvidenceCommand("compare", fields, "en-US")).toBe(
    `${prefix} --summary en-US --expected-sha256 ${firstDigest} '--compare=D:\\Evidence\\team’’s report.json' --compare-sha256 ${secondDigest} --source-commit ${source} -- 'D:\\Evidence\\owner''s report.json'`);
  const witness = preparedEvidenceCommand("witness", { ...fields, firstDigest: "", sourceCommit: "" }, "en-US");
  expect(witness).toContain(`'--witness=D:\\Evidence\\team’’s report.json' --witness-sha256 ${secondDigest}`);
  expect(witness).not.toContain("--expected-sha256");
  expect(preparedEvidenceCommand("compare", { ...fields, secondPath: "" }, "en-US")).toBeNull();
  expect(preparedEvidenceCommand("compare", { ...fields, secondDigest: "123" }, "en-US")).toBeNull();
  expect(preparedEvidenceCommand("single", { ...fields, firstDigest: "bad digest" }, "en-US")).toBeNull();
  expect(preparedEvidenceCommand("single", { ...fields, sourceCommit: "c".repeat(39) }, "en-US")).toBeNull();
  expect(preparedEvidenceCommand("single", { ...fields, firstPath: "D:\\Evidence\\first\nsecond.json" }, "en-US")).toBeNull();
});

it("verifies a fresh saved report only after investigation and keeps each fingerprint with its original file", () => {
  const digest = "a".repeat(64);
  const commit = "b".repeat(40);
  const fields = {
    pythonPath: "D:\\Python\\python.exe",
    firstPath: "D:\\Transfer\\sender’s file.json",
    firstDigest: digest.toUpperCase(),
    secondPath: "",
    secondDigest: "",
    ownerPath: '"D:\\Stopped Data\\owner\'s directory"',
    outputPath: "D:\\Transfer\\today's report.json",
    sourceCommit: commit,
    focus: "" as const,
    focusId: "",
    handoff: false,
  };
  const report = preparedEvidenceCommand("from-report", fields, "en-US")!.split(" &&\n  ");
  expect(report).toHaveLength(2);
  expect(report[0]).toContain(
    `competition_agent_investigate --summary en-US '--owner=D:\\Stopped Data\\owner''s directory' '--from-report=D:\\Transfer\\sender’’s file.json' '--output=D:\\Transfer\\today''s report.json' --expected-sha256 ${digest} --source-commit ${commit}`);
  expect(report[1]).toContain(
    `competition_agent_verify_file --summary en-US '--compare=D:\\Transfer\\today''s report.json' --expected-sha256 ${digest} --source-commit ${commit} -- 'D:\\Transfer\\sender’’s file.json'`);

  const witness = preparedEvidenceCommand("from-witness", fields, "zh-CN")!.split(" &&\n  ");
  expect(witness).toHaveLength(2);
  expect(witness[0]).toContain(
    `'--from-witness=D:\\Transfer\\sender’’s file.json' '--output=D:\\Transfer\\today''s report.json' --expected-sha256 ${digest} --source-commit ${commit}`);
  expect(witness[1]).toContain(
    `competition_agent_verify_file --summary zh-CN '--witness=D:\\Transfer\\sender’’s file.json' --witness-sha256 ${digest} --source-commit ${commit} -- 'D:\\Transfer\\today''s report.json'`);
  expect(witness[1]).not.toContain("--expected-sha256");
  expect(preparedEvidenceCommand("from-witness", { ...fields, firstDigest: "", sourceCommit: "" }, "en-US"))
    .not.toMatch(/--(?:expected-sha256|witness-sha256|source-commit)/);
  expect(preparedEvidenceCommand("from-report", { ...fields, ownerPath: "" }, "en-US")).toBeNull();
  expect(preparedEvidenceCommand("from-witness", { ...fields, outputPath: "" }, "en-US")).toBeNull();
});

it("keeps the exact selected ID with the verifier for saved and fresh reports", () => {
  const fields = {
    pythonPath: "D:\\Python\\python.exe",
    firstPath: "D:\\Received\\report.json",
    firstDigest: "",
    secondPath: "D:\\Received\\second.json",
    secondDigest: "",
    ownerPath: "D:\\Stopped\\data",
    outputPath: "D:\\Received\\new.json",
    sourceCommit: "",
    focus: "receipt" as const,
    focusId: "--team’s 'receipt'\nnext row",
    handoff: false,
  };
  const receiptArg = "'--receipt=--team’’s ''receipt''\nnext row'";
  for (const mode of ["single", "compare", "witness", "from-report", "from-witness"] as const) {
    const command = preparedEvidenceCommand(mode, fields, "en-US")!;
    const verify = command.split(" &&\n  ").at(-1)!;
    expect(verify).toContain(`competition_agent_verify_file --summary en-US ${receiptArg} `);
    expect(verify).not.toContain("--operation");
    expect(verify).not.toContain("--handoff");
    if (mode.startsWith("from-")) expect(command.split(" &&\n  ")[0]).not.toContain("--receipt");
  }
  expect(preparedEvidenceCommand("single", { ...fields, focus: "operation", focusId: "a-order" }, "zh-CN"))
    .toContain("competition_agent_verify_file --summary zh-CN '--operation=a-order'");
  expect(preparedEvidenceCommand("compare", { ...fields, focusId: "" }, "en-US")).toBeNull();
  expect(preparedEvidenceCommand("single", { ...fields, focusId: "a\0b" }, "en-US")).toBeNull();
  expect(preparedEvidenceCommand("compare", { ...fields, focus: "" }, "en-US"))
    .not.toMatch(/--(?:receipt|operation)=/);
  const [investigate, verify] = preparedEvidenceCommand("from-witness", { ...fields, handoff: true }, "en-US")!
    .split(" &&\n  ");
  expect(investigate).not.toContain("--handoff");
  expect(verify).toContain(`${receiptArg} --handoff `);
  expect(preparedEvidenceCommand("single", { ...fields, focus: "", handoff: true }, "en-US"))
    .not.toContain("--handoff");
});

it("copies a check for either handoff file or both, with separate digests", () => {
  const render = (language: string) => {
    vi.stubGlobal("navigator", { language });
    return renderToStaticMarkup(<I18nProvider><CompetitionAgentPage search="" /></I18nProvider>);
  };
  for (const language of ["en-US", "zh-CN"]) {
    const markup = render(language);
    expect(markup).toContain(`competition_agent_verify_file $verifyFile --summary ${language} @verifyArgs`);
    expect(markup).toContain("$verifyFile = $file");
    expect(markup).toContain("$verifyFile = $witness");
    expect(markup).toContain("$verifyDigest = $witnessAnchor");
    expect(markup).toContain("if ($file -and $witness)");
    expect(markup).toContain("&#x27;--expected-sha256&#x27;, $verifyDigest.ToLowerInvariant()");
    expect(markup).toContain("&#x27;--witness-sha256&#x27;, $witnessAnchor.ToLowerInvariant()");
    expect(markup).toContain("if ($commit) { $verifyArgs += @(&#x27;--source-commit&#x27;, $commit) }");
  }
});

it("copies a read-only investigation from either saved evidence type into a new file", () => {
  const render = (language: string) => {
    vi.stubGlobal("navigator", { language });
    return renderToStaticMarkup(<I18nProvider><CompetitionAgentPage search="" /></I18nProvider>);
  };
  for (const [language, reportButton, witnessButton] of [
    ["en-US", "Copy the new read-only investigation command", "Copy the Witness investigation command"],
    ["zh-CN", "复制重新只读调查命令", "复制凭证调查命令"],
  ]) {
    const markup = render(language);
    expect(markup).toContain(reportButton);
    expect(markup).toContain(witnessButton);
    expect(markup).toContain("OUTPUT_EXISTS");
    expect(markup).toContain("&#x27;--expected-sha256&#x27;, $anchor.ToLowerInvariant()");
    expect(markup).toContain("&#x27;--expected-sha256&#x27;, $witnessAnchor.ToLowerInvariant()");
    expect(markup).toContain("if ($commit) { $verifyArgs += @(&#x27;--source-commit&#x27;, $commit) }");
    expect(markup).toContain(`competition_agent_investigate --owner $owner --from-report $file @verifyArgs --output $newReport --summary ${language}`);
    expect(markup).toContain(`competition_agent_investigate --owner $owner --from-witness $witness @verifyArgs --output $newReport --summary ${language}`);
    expect(markup).toContain(language === "zh-CN" ? "查清前暂停再次写入" : "pause further writes until the effect is confirmed");
  }
});

it("pairs each report with its own path variable and the corresponding digest", () => {
  const original = "a".repeat(64);
  const current = "b".repeat(64);
  const markup = renderToStaticMarkup(<HandoffEvidenceVerification sessionId={pendingInvestigation.session.session_id}
    original={original} current={current} label={(_, en) => en} />);
  expect(markup).toContain(`$handoffFile --expected-sha256 ${original}</pre>`);
  expect(markup).toContain(`$currentFile --expected-sha256 ${current}</pre>`);
  expect(markup).toContain(`$handoffFile --expected-sha256 ${original} --compare $currentFile --compare-sha256 ${current} --summary en-US</pre>`);
  expect(markup).toContain("Copy the comparison command");
  expect(markup).toContain("Copy the handoff report command");
  expect(markup).toContain("Copy the current report command");
  expect(markup).not.toContain("CONTENT_CHECKED_LOCAL");
});

it("only anchors the original when the gateway did not supply a current report digest", () => {
  const original = "a".repeat(64);
  const markup = renderToStaticMarkup(<HandoffEvidenceVerification sessionId={pendingInvestigation.session.session_id}
    original={original} label={cn => cn} />);
  expect(markup).toContain(`$handoffFile --expected-sha256 ${original}</pre>`);
  expect(markup).toContain("$currentFile</pre>");
  expect(markup).toContain("另一份已保存的报告");
  expect(markup).toContain("CONTENT_CHECKED_LOCAL");
  expect(markup).toContain("<code>--expected-sha256 $currentDigest</code>");
  expect(markup).toContain(`$handoffFile --expected-sha256 ${original} --compare $currentFile --summary zh-CN</pre>`);
  expect(markup).toContain("<code>--compare-sha256 $currentDigest</code>");
  expect(markup).toContain("复制两份报告的对照命令");
});

it("suggests a filename for the anchored report only when offline", () => {
  const id = pendingInvestigation.session.session_id;
  const hash = "f".repeat(64);
  const markup = renderToStaticMarkup(<HandoffEvidenceVerification sessionId={id.toUpperCase()}
    original={hash} label={(_, en) => en} />);
  expect(markup).toContain(`Suggested filename <code>${investigationFilename(id, hash)}</code>`);
  expect(markup.match(/Suggested filename/g)).toHaveLength(1);
  expect(markup).toContain(`$handoffFile --expected-sha256 ${hash}</pre>`);
  expect(markup).toContain("$currentFile</pre>");
  expect(markup).toContain("actual file paths, with their current names");
});

it("places a source recovery guide by the offline handoff commands with user-selected input", () => {
  const markup = renderToStaticMarkup(<HandoffEvidenceVerification sessionId={pendingInvestigation.session.session_id}
    original={"a".repeat(64)} label={cn => cn} />);
  expect(markup).toContain("查找匹配的源码并继续复核");
  expect(markup).toContain("这次要复核的原文件路径");
  expect(markup).toContain("可信记录中选定的完整提交 SHA");
  expect(markup).toContain("competition_agent_verify_file $file @verifyArgs --source-commit $commit --summary zh-CN");
  expect(markup).toContain("将 $anchor 设为 $null，只检查文件内容");
  expect(markup.match(/data-source-recovery/g)).toHaveLength(1);
});

it("does not render runnable commands for invalid digests or duplicate files", () => {
  const original = "a".repeat(64);
  const unsafe = original + "&synthetic";
  const render = (first: string, second?: string) => renderToStaticMarkup(
    <HandoffEvidenceVerification sessionId={pendingInvestigation.session.session_id}
      original={first} current={second} label={cn => cn} />,
  );
  expect(render(unsafe)).toBe("");
  expect(render(original, unsafe)).toBe("");
  expect(render(original, original)).toBe("");
  expect(renderToStaticMarkup(<HandoffEvidenceVerification sessionId="unknown" original={original}
    current={"b".repeat(64)} label={cn => cn} />)).toBe("");
});

function handoffReports() {
  const original = structuredClone(pendingInvestigation);
  Object.assign(original.session, { owner_id: "c".repeat(32), request_id: "handoff", source: { "runtime.py": "d".repeat(64) } });
  original.session.events = [{ seq: 1, kind: "SESSION_START", origin: "controller", data: {}, sha256: "1".repeat(64) }];
  original.summary.recorded_status = original.session.status;
  original.summary.domains[0].operation = "refund-1";
  original.summary.domains.push({ domain: "ops", operation: "config-1", effect: "NO_EFFECT_OBSERVED", gaps: [], fault: {} });
  original.readings = [
    { operation: "refund-1", error: null, snapshot: {
      order: { status: "REFUNDED", revision: 1, refunded_minor: 2500, currency: "CNY" },
      receipts: [{ receipt_id: "refund-receipt", status: "COMMITTED", amount_minor: 2500, currency: "CNY", committed_revision: 1 }],
    } },
    { operation: "config-1", error: null, snapshot: { config: { release: "release-v1", revision: 0 }, receipts: [] } },
  ];
  const current = structuredClone(original);
  current.summary.domains[0].effect = "STATE_RECEIPT_MISMATCH";
  current.readings![0].snapshot!.order!.refunded_minor = 1250;
  (current.readings![0].snapshot!.receipts[0] as { amount_minor: number }).amount_minor = 1500;
  current.summary.domains[1].effect = "UNCONFIRMED";
  current.readings![1] = { operation: "config-1", error: "TARGET_ABSENT", snapshot: null };
  return { original, current };
}

function savedReport(value: unknown) {
  const raw = JSON.stringify(value) + "\n";
  return { file: new Blob([raw]), digest: createHash("sha256").update(raw).digest("hex") };
}

it("checks the handoff digest and accepts an extended event history in either order", async () => {
  const { original, current } = handoffReports();
  current.session.status = "COMPLETED";
  current.summary.recorded_status = "COMPLETED";
  current.summary.task_completion = "REQUIRES_SUCCESS_WITNESS";
  current.session.events.push({ seq: 2, kind: "SESSION_TERMINAL", origin: "controller", data: {}, sha256: "2".repeat(64) });
  const fetch = vi.fn();
  vi.stubGlobal("fetch", fetch);
  const { file, digest } = savedReport(original);
  await expect(readHandoffInvestigation(file, digest, current)).resolves.toEqual(original);
  const extended = savedReport(current);
  await expect(readHandoffInvestigation(extended.file, extended.digest, original)).resolves.toEqual(current);
  await expect(readHandoffInvestigation(new Blob([file, "\n"]), digest, current)).rejects.toThrow("HANDOFF_REPORT_DIGEST");

  for (const events of [[], [{ ...current.session.events[0], sha256: "bad" }],
    [original.session.events[0], { ...current.session.events[1], sha256: "3".repeat(64) }]]) {
    const incompatible = savedReport({ ...current, session: { ...current.session, events } });
    await expect(readHandoffInvestigation(incompatible.file, incompatible.digest, current)).rejects.toThrow("HANDOFF_REPORT_TRACE");
  }
  expect(fetch).not.toHaveBeenCalled();
});

it("refuses a foreign session, owner or request and a newer report picked as the original", async () => {
  const { original, current } = handoffReports();
  const { digest } = savedReport(original);
  for (const field of ["session_id", "owner_id", "request_id"] as const) {
    const foreign = structuredClone(original);
    foreign.session[field] = "e".repeat(32);
    const other = savedReport(foreign);
    await expect(readHandoffInvestigation(other.file, other.digest, current)).rejects.toThrow("HANDOFF_REPORT_SESSION");
  }
  await expect(readHandoffInvestigation(savedReport(current).file, digest, current)).rejects.toThrow("HANDOFF_REPORT_DIGEST");
});

it("rejects unreadable, oversized, outdated and wrong-source local files", async () => {
  const { original, current } = handoffReports();
  await expect(readHandoffInvestigation(new Blob([new Uint8Array([255])]), "", current)).rejects.toThrow("EVIDENCE_FORMAT");
  const oversized = new Blob([new Uint8Array(maxEvidenceBytes + 1)]);
  await expect(readHandoffInvestigation(oversized, "", current)).rejects.toThrow("HANDOFF_REPORT_SIZE");
  const otherJson = savedReport({ note: "not an investigation" });
  await expect(readHandoffInvestigation(otherJson.file, otherJson.digest, current)).rejects.toThrow("HANDOFF_REPORT_FORMAT");
  const legacy = savedReport({ ...original, schema: "runproof-agent-investigation/v1" });
  await expect(readHandoffInvestigation(legacy.file, legacy.digest, current)).rejects.toThrow("HANDOFF_REPORT_FORMAT");
  original.session.source["runtime.py"] = "f".repeat(64);
  const mismatch = savedReport(original);
  await expect(readHandoffInvestigation(mismatch.file, mismatch.digest, current)).rejects.toThrow("HANDOFF_REPORT_SOURCE");
});

function configReport(end: number, verdict = "APPROVED") {
  const { original } = handoffReports();
  const events = refundPrefix(10).session.events;
  const action_id = "config-1";
  const intent = { action_id, tool: "apply_config", candidate_id: "ops", input_feedback_sha256: "c".repeat(64) };
  events.push(
    { seq: 11, kind: "AGENT_INTENT", origin: "agent", data: { intent }, sha256: "a".repeat(64) },
    { seq: 12, kind: "GATE_DECISION", origin: "controller", data: { step: 2, verdict }, sha256: "b".repeat(64) },
    { seq: 13, kind: "WRITE_INTENT", origin: "controller", data: { action_id }, sha256: "c".repeat(64) },
    { seq: 14, kind: "OPS_EFFECT", origin: "tool", data: { action_id, status: "RETURNED" }, sha256: "d".repeat(64) },
  );
  original.session.events = events.slice(0, end);
  return original;
}

function recordedConfig() {
  const report = configReport(14);
  const { session } = report;
  const operation_id = "config-1", contract_sha256 = "1".repeat(64), after_sha256 = "2".repeat(64);
  const contract_outcome = "CONTRACT_SATISFIED_IN_RUN";
  session.candidates.push({ candidate: "ops", sha256: contract_sha256, effect: { operation_id }, execution: {}, experiment: {} });
  const feedback = { sha256: "3".repeat(64), value: { domain: "ops", session_id: session.session_id,
    contract_sha256, after_sha256, contract_outcome } };
  session.events[12].data.contract_sha256 = contract_sha256;
  session.events.push(
    { seq: 15, kind: "AUTHORITY_READBACK", origin: "authority", data: { domain: "ops", after_sha256 }, sha256: "4".repeat(64) },
    { seq: 16, kind: "VERIFIED_FEEDBACK", origin: "oracle", data: structuredClone(feedback), sha256: "5".repeat(64) },
  );
  const config = { operation_id, release: "release-v2", revision: 1 };
  const after = { config, receipts: [{ ...config, receipt_id: "original", status: "APPLIED" }] };
  const before = report.readings![1].snapshot!;
  session.rounds.push({ domain: "ops", before, after, feedback, tool_status: "RETURNED", fault: {}, outcome: { contract_outcome } });
  Object.assign(report.summary.domains[1], { before, effect: "STATE_RECEIPT_MISMATCH",
    gaps: ["CURRENT_READBACK_DIFFERS_FROM_VERIFIED_ROUND"] });
  const current = structuredClone(after);
  report.readings![1].snapshot = current;
  return { report, current };
}

it("compares full state and receipt contents with the recorded configuration round", () => {
  const label = (_: string, en: string) => en;
  for (const variant of ["state", "receipt", "both", "same"]) {
    const { report, current } = recordedConfig();
    if (variant === "state" || variant === "both") current.config.revision++;
    if (variant === "receipt" || variant === "both") current.receipts[0].status = "CHANGED";
    if (variant === "same") Object.assign(report.summary.domains[1], { effect: "COMMITTED", gaps: [] });
    const view = renderToStaticMarkup(<InvestigationEvidence report={report} label={label} />);
    const note = renderToStaticMarkup(<ManualHandoff report={report} label={label} hash={"b".repeat(64)} />);
    for (const text of [view, note]) {
      expect(text).toContain("release-v2 · revision 1 · receipts 1");
      expect(text.includes("Configuration state differs. Receipt records match.")).toBe(variant === "state");
      expect(text.includes("Configuration state matches, but receipt records differ.")).toBe(variant === "receipt");
      expect(text.includes("Both configuration state and receipt records differ.")).toBe(variant === "both");
    }
  }
});

it("keeps execution evidence separate when a later configuration readback is missing", () => {
  const { report: original, current } = recordedConfig();
  current.config.release = "release-v3";
  const report = structuredClone(original);
  report.readings![1] = { operation: "config-1", snapshot: null, error: "TARGET_ABSENT" };
  Object.assign(report.summary.domains[1], { effect: "UNCONFIRMED", gaps: ["TARGET_ABSENT"] });
  const label = (zh: string) => zh;
  const view = renderToStaticMarkup(<InvestigationEvidence report={report} label={label} />);
  expect(view).toContain("release-v2 · 修订号 1 · 收据数 1");
  expect(view).toContain("未知，不能用执行时的记录代替");
  expect(view).not.toMatch(/release-v3|配置状态不同/);
  const note = renderToStaticMarkup(<ManualHandoff report={report} label={label} hash={"b".repeat(64)}
    origin="http://127.0.0.1:4187" previous={{ report: original, hash: "a".repeat(64) }} />);
  expect(note.match(/配置状态不同，收据记录相同/g)).toHaveLength(1);
  expect(note).toContain("本次配置版本未知");
  report.session.rounds = [];
  const table = renderToStaticMarkup(<HandoffBusinessDifferences original={original} current={report} label={label} />);
  expect(table.match(/release-v2 · 修订号 1 · 收据数 1/g)).toHaveLength(1);
  expect(table).toContain("未找到对应记录");
});

it("omits execution details for unrelated, ambiguous or incomplete configuration evidence", () => {
  const edits: ((r: AgentInvestigation) => void)[] = [
    r => { r.schema = "runproof-agent-investigation/v1"; },
    r => { r.session.candidates[0].effect.operation_id = "other"; },
    r => { r.session.rounds[0].outcome.contract_outcome = "UNKNOWN_OUTCOME"; },
    r => { r.session.rounds.push(r.session.rounds[0]); },
    r => { r.session.rounds[0].after.config!.operation_id = "other"; },
    r => { r.session.events[12].data.action_id = "other"; },
    r => { r.session.events.pop(); },
    r => { r.session.events[14].data.after_sha256 = "f".repeat(64); },
    r => { r.session.events[15].data.value = { session_id: "other" }; },
  ];
  for (const edit of edits) {
    const { report, current } = recordedConfig();
    current.config.release = "release-v3";
    edit(report);
    const view = renderToStaticMarkup(<InvestigationEvidence report={report} label={zh => zh} />);
    expect(view).not.toMatch(/执行时读回|配置状态不同/);
    expect(view).toContain("STATE_RECEIPT_MISMATCH");
  }
});

it("separates configuration proposals, refusals and approvals with identical business readbacks", () => {
  const label = (_: string, en: string) => en;
  for (const [report, clue] of [
    [configReport(10), "No matching configuration proposal recorded"],
    [configReport(11), "Configuration proposal #11 · No matching decision recorded"],
    [configReport(12, "INTENT_REJECTED"), "Controller refused #12 [INTENT_REJECTED]"],
    [configReport(12), "Controller approved #12 · No write intent recorded"],
    [configReport(13), "Write intent #13 · No tool return recorded"],
    [configReport(14), "Write intent #13 · Tool returned #14"],
  ] as const) {
    const view = renderToStaticMarkup(<InvestigationEvidence report={report} label={label} />);
    const note = renderToStaticMarkup(<ManualHandoff report={report} label={label} hash={"a".repeat(64)} />);
    for (const text of [view, note]) {
      expect(text).toContain(clue);
      expect(text).toContain("NO_EFFECT_OBSERVED");
      expect(text).toContain("Approval or a tool return alone cannot confirm the effect");
    }
  }
});

it("keeps the configuration decision inside the original report and operation", () => {
  const report = configReport(14);
  const events = report.session.events;
  const render = () => renderToStaticMarkup(<InvestigationEvidence report={report} label={zh => zh} />);
  expect(render()).toContain("工具已返回 #14");
  events[13].data.action_id = "other";
  expect(render()).not.toContain("工具已返回 #14");
  events[12].data.action_id = "other";
  expect(render()).toContain("未见写入登记");
  events[11].data.verdict = "PRIVATE";
  expect(render()).toContain("判定需核查");
  expect(render()).not.toMatch(/PRIVATE|控制器批准|控制器拒绝/);
  events[11].data.verdict = "APPROVED";
  events[11].data.step = 1;
  expect(render()).toContain("未见对应判定");
  events[11].data.step = 2;
  events[11].seq = 15;
  expect(render()).not.toContain("控制器批准");
  events[11].seq = 12;
  events[10].data.intent!.action_id = "other";
  expect(render()).toContain("未见这笔配置的提议记录");
  report.schema = "runproof-agent-investigation/v1";
  expect(render()).not.toContain("原会话进度");
});

it("compares configuration progress in either order without claiming the readbacks differ", () => {
  const pending = configReport(11), approved = configReport(12);
  for (const [a, b] of [[pending, approved], [approved, pending]]) {
    const label = (_: string, en: string) => en;
    const comparison = renderToStaticMarkup(<HandoffBusinessDifferences original={a} current={b} label={label} />);
    const note = renderToStaticMarkup(<ManualHandoff report={b} previous={{ report: a, hash: "a".repeat(64) }}
      hash={"b".repeat(64)} origin="http://127.0.0.1:4187" label={label} />);
    for (const text of [comparison, note]) {
      expect(text.match(/Controller approved #12/g)).toHaveLength(1);
      expect(text.match(/No matching decision recorded/g)).toHaveLength(1);
      expect(text.indexOf("No matching decision recorded") < text.indexOf("Controller approved #12")).toBe(a === pending);
    }
    expect(comparison).toContain("Records differ");
    expect(comparison).not.toContain("Readbacks differ");
  }
});

it("compares matching operations and shows a changed receipt even when the count and ID match", () => {
  const { original, current } = handoffReports();
  const markup = renderToStaticMarkup(<HandoffBusinessDifferences original={original} current={current} label={(_, en) => en} />);
  expect(markup).toContain('aria-label="Handoff and current readbacks"');
  expect(markup).toContain("Operation ID <code>refund-1</code>");
  expect(markup).toContain("Operation ID <code>config-1</code>");
  expect(markup).toMatch(/Refunded amount<small>Readbacks differ<\/small><\/th><td>25.00 CNY<\/td><td>12.50 CNY/);
  expect(markup).toMatch(/Receipt details<small>Readbacks differ<\/small><\/th><td>refund-receipt.*25.00 CNY.*<\/td><td>refund-receipt.*15.00 CNY/);
  expect(markup).toContain("<th scope=\"row\">Receipt count</th><td>1</td><td>1</td>");
  const configuration = markup.split("<tbody>")[2];
  expect(configuration).toContain("Comparison unavailable");
  expect(configuration).not.toContain("Readbacks differ");
  expect(markup).toContain("Receipt count</th><td>0</td><td>Unknown in this readback</td>");
  expect(markup).toContain("<td>release-v1</td><td>Unknown in this readback</td>");
  const chinese = renderToStaticMarkup(<HandoffBusinessDifferences original={original} current={current} label={cn => cn} />);
  expect(chinese).toContain("读回缺失，无法比较");
});

it("does not compare unrelated or ambiguous operation IDs", () => {
  const { original, current } = handoffReports();
  const render = () => renderToStaticMarkup(<HandoffBusinessDifferences original={original} current={current} label={(_, en) => en} />);
  original.summary.domains[0].operation = "unrelated";
  expect(render()).toContain("The operation IDs cannot be paired.");
  expect(render()).not.toContain("<table");
  original.summary.domains[0].operation = "refund-1";
  original.summary.domains.push(original.summary.domains[0]);
  expect(render()).not.toContain("<table");
});

it("withholds manual handoff for completion or unsupported investigations", () => {
  const report = structuredClone(pendingInvestigation);
  const render = () => renderToStaticMarkup(<ManualHandoff report={report} hash={"a".repeat(64)} label={cn => cn} />);
  report.schema = "runproof-agent-investigation/v1";
  expect(render()).toBe("");
  report.schema = investigationSchema;
  report.session.status = "COMPLETED";
  expect(render()).toBe("");
  report.session.status = "RUNNING";
  report.summary.next = "FUTURE_ACTION";
  expect(render()).toBe("");
});

it("sends one request per session start and preserves each local profile's mode", async () => {
  const fetch = vi.fn()
    .mockResolvedValueOnce(new Response('{"session_id":"agent"}'))
    .mockResolvedValueOnce(new Response('{"session_id":"rule-policy"}'))
    .mockResolvedValueOnce(new Response(null, { status: 503 }));
  vi.stubGlobal("fetch", fetch);

  await expect(agentApi.start("agent-request")).resolves.toMatchObject({ session_id: "agent" });
  await expect(productApi.create("rule-request")).resolves.toMatchObject({ session_id: "rule-policy" });
  await expect(agentApi.request("agent/request")).rejects.toThrow("GATEWAY_503");

  expect(fetch.mock.calls).toEqual([
    ["/effectwitness-product-api/session", expect.objectContaining({
      method: "POST", cache: "no-store", signal: expect.any(AbortSignal),
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode: agentMode, request_id: "agent-request" }),
    })],
    ["/effectwitness-product-api/session", expect.objectContaining({
      method: "POST", cache: "no-store", signal: expect.any(AbortSignal),
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode, request_id: "rule-request" }),
    })],
    ["/effectwitness-product-api/request/agent%2Frequest", expect.objectContaining({
      cache: "no-store", signal: expect.any(AbortSignal),
    })],
  ]);
});

describe("independent Reference Agent reads", () => {
  const owner = "1".repeat(32);
  const request = "11111111-1111-4111-8111-111111111111";
  const session: AgentSession = {
    owner_id: owner, request_id: request, session_id: "a".repeat(32), mode: agentMode,
    profile: "effectwitness-reference/1", status: "COMPLETED", provider_reservations: 0,
    candidates: [], events: [], rounds: [], source: {},
  };
  const capability: AgentCapability = {
    instance: owner, owner: "test", readonly: true, version: "v2", mode: agentMode,
    remaining: 0, blocked: false, provider_reservations: 0, latest: session.session_id,
    profile: session.profile, tools: [],
  };
  const witness = { schema: "runproof-competition-agent-witness/v2", session };
  const investigation = (record: AgentSession): AgentInvestigation => ({
    schema: investigationSchema, issuer: "NOT_ESTABLISHED", session: record,
    summary: {
      recorded_status: record.status, next: "MANUAL_REVIEW_NO_REPLAY", domains: [],
      task_completion: record.status === "COMPLETED" ? "REQUIRES_SUCCESS_WITNESS" : "NOT_ESTABLISHED",
    },
  });
  function response(value: unknown, headers: Record<string, string> = {}) {
    const bytes = JSON.stringify(value);
    return new Response(bytes, { headers: {
      "Content-Length": String(Buffer.byteLength(bytes)),
      "X-Witness-SHA256": createHash("sha256").update(bytes).digest("hex"),
      ...headers,
    } });
  }
  function fetchReplies(...replies: Response[]) {
    const fetch = vi.fn();
    replies.forEach(reply => fetch.mockResolvedValueOnce(reply));
    vi.stubGlobal("fetch", fetch);
    return fetch;
  }

  it("stops a canceled lookup before a late directory response can trigger a follow-up", async () => {
    for (const byRequest of [false, true]) {
      const navigation = new AbortController();
      let deliver!: (value: Response) => void;
      const held = new Promise<Response>(resolve => { deliver = resolve; });
      const fetch = vi.fn().mockReturnValueOnce(held).mockResolvedValueOnce(response(session));
      vi.stubGlobal("fetch", fetch);
      const lookup = readAgentSession(byRequest ? null : session.session_id, () => null,
        { requestId: byRequest ? request : null, signal: navigation.signal });
      navigation.abort();
      deliver(response(capability));
      await expect(lookup).rejects.toBe(navigation.signal.reason);
      expect(fetch.mock.calls.map(([url]) => url)).toEqual(["/effectwitness-product-api/capability"]);
    }
  });

  it("combines read deadlines with navigation cancellation and keeps the submission independent", async () => {
    const navigation = new AbortController();
    const otherNavigation = new AbortController();
    const lookupDeadline = new AbortController();
    const sessionDeadline = new AbortController();
    const submissionDeadline = new AbortController();
    const timeout = vi.spyOn(AbortSignal, "timeout")
      .mockReturnValueOnce(lookupDeadline.signal)
      .mockReturnValueOnce(sessionDeadline.signal)
      .mockReturnValueOnce(submissionDeadline.signal);
    try {
      const fetch = fetchReplies(response(capability), response(session), response(session));
      await agentApi.capability(navigation.signal);
      await agentApi.session(session.session_id, otherNavigation.signal);
      await agentApi.start(request, owner);
      const [lookup, readSession, post] = fetch.mock.calls.map(([, init]) => init);
      navigation.abort();
      expect(lookup.signal.aborted).toBe(true);
      expect(lookup.signal.reason).toBe(navigation.signal.reason);
      sessionDeadline.abort();
      expect(readSession.signal.reason).toBe(sessionDeadline.signal.reason);
      expect(otherNavigation.signal.aborted).toBe(false);
      expect(post).toMatchObject({ method: "POST", signal: submissionDeadline.signal });
      expect(post.signal.aborted).toBe(false);
      expect(timeout.mock.calls).toEqual([[12000], [12000], [12000]]);
    } finally {
      timeout.mockRestore();
    }
  });

  it.each([404, 503])("keeps the completed session and its Witness independent from investigation %s", async status => {
    const fetch = fetchReplies(response(capability), response(session), new Response(null, { status }), response(witness));
    const bound = await readAgentSession(session.session_id, () => null);
    expect(bound.session).toEqual(session);
    expect(agentExportAvailability(bound.session!, false)).toEqual({ investigation: false, witness: true });
    await expect(readAgentInvestigation(bound.session!)).rejects.toThrow("GATEWAY_" + status);
    await expect(readAgentWitness(bound.session!)).resolves.toMatchObject({ hash: expect.stringMatching(/^[a-f0-9]{64}$/) });
    expect(fetch.mock.calls.map(([url]) => url)).toEqual([
      "/effectwitness-product-api/capability", "/effectwitness-product-api/session/" + session.session_id,
      "/effectwitness-product-api/investigation/" + session.session_id, "/effectwitness-product-api/witness/" + session.session_id,
    ]);
    expect(fetch.mock.calls.every(([, init]) => !init.method)).toBe(true);
  });

  it("shows the matching-source hint only for the specified investigation conflict", async () => {
    const conflict = (status = 409) => Response.json({
      error: investigationSourceMismatch, details: "untrusted backend details",
    }, { status });
    const fetch = fetchReplies(conflict(), Response.json({ error: "OTHER_CONFLICT" }, { status: 409 }),
      new Response("invalid JSON", { status: 409 }), conflict(503), conflict(), conflict(), response(witness));
    const publish = vi.fn();
    await publishInvestigation(session, () => true, publish);
    expect(publish.mock.lastCall).toEqual([{ state: "unavailable", reason: investigationSourceMismatch }]);
    const reason = publish.mock.lastCall![0].reason;
    const en = renderToStaticMarkup(<InvestigationUnavailable reason={reason} label={(_, value) => value} />);
    const zh = renderToStaticMarkup(<InvestigationUnavailable reason={reason} label={value => value} />);
    expect(en).toContain("Use the source version that matches this session to generate an investigation.");
    expect(zh).toContain("请用与会话匹配的源码版本生成调查。");
    expect(en).not.toContain("untrusted backend details");
    expect(en).toContain("If you saved an original investigation report");
    expect(en).not.toContain("Download the original Agent Witness");
    expect(en).toContain("competition_agent_source_match");
    expect(en).toContain("--first-parent --max-count=6");
    const completed = renderToStaticMarkup(
      <InvestigationUnavailable reason={reason} witnessAvailable label={value => value} />,
    );
    expect(completed).toContain("下载原 Agent Witness，并保存显示的 SHA-256。");
    expect(completed).toContain("找到匹配后，用对应版本的原验证器核对文件和 SHA-256。");

    await publishInvestigation(session, () => true, publish);
    expect(publish.mock.lastCall).toEqual([{ state: "unavailable", reason: "GATEWAY_409" }]);
    const generic = renderToStaticMarkup(<InvestigationUnavailable reason={publish.mock.lastCall![0].reason}
      label={(_, value) => value} />);
    expect(generic).toContain("Investigation evidence unavailable. You can refresh read-only results.");
    expect(generic).not.toContain("competition_agent_source_match");
    await expect(readAgentInvestigation(session)).rejects.toThrow(/^GATEWAY_409$/);
    await expect(readAgentInvestigation(session)).rejects.toThrow(/^GATEWAY_503$/);
    await expect(agentApi.session(session.session_id)).rejects.toThrow(/^GATEWAY_409$/);
    await expect(readAgentWitness(session)).rejects.toThrow(/^GATEWAY_409$/);
    expect(agentExportAvailability(session, false)).toEqual({ investigation: false, witness: true });
    await expect(readAgentWitness(session)).resolves.toMatchObject({ hash: expect.stringMatching(/^[a-f0-9]{64}$/) });
    expect(fetch.mock.calls.every(([, init]) => !init.method)).toBe(true);
  });

  it("explains how to continue after each source lookup result in both languages", () => {
    const english = renderToStaticMarkup(
      <InvestigationUnavailable reason={investigationSourceMismatch} witnessAvailable label={(_, en) => en} />,
    );
    const chinese = renderToStaticMarkup(
      <InvestigationUnavailable reason={investigationSourceMismatch} label={zh => zh} />,
    );
    for (const status of ["NO_MATCH", "MULTIPLE_MATCHES", "INCOMPLETE", "INVALID_INPUT"]) {
      expect(english).toContain(`<dt><code>${status}</code></dt>`);
      expect(chinese).toContain(`<dt><code>${status}</code></dt>`);
    }
    expect(english).toContain("Keep the original file and digest.");
    expect(english).toContain("a trusted session record");
    expect(english).toContain("Listed matches cover the candidates checked so far.");
    expect(chinese).toContain("<code>--max-count=12</code>");
    expect(chinese).toContain("多个提交的源码指纹相同。");
    expect(chinese).toContain("已列出的匹配只涵盖已核查的候选。");
    expect(chinese).toContain("原 Witness v2 或调查报告 v2");
    const generic = renderToStaticMarkup(<InvestigationUnavailable reason="GATEWAY_503" label={zh => zh} />);
    expect(generic).not.toContain("MULTIPLE_MATCHES");
  });

  it("preserves the session and Witness when investigation rejects the original evidence", async () => {
    const running = { ...session, status: "RUNNING" };
    const conflict = (status = 409) => Response.json({
      error: investigationSessionUnconfirmed, details: "untrusted backend details",
    }, { status });
    const fetch = fetchReplies(response(capability), response(running), conflict(), conflict(503), conflict(), response(witness));
    const bound = await readAgentSession(running.session_id, () => null);
    expect(bound.session).toEqual(running);
    const publish = vi.fn();
    await publishInvestigation(bound.session!, () => true, publish);
    expect(publish.mock.calls).toEqual([[{ state: "unavailable", reason: investigationSessionUnconfirmed }]]);
    const read = publish.mock.lastCall![0];
    expect(agentExportAvailability(running, read.state === "ready")).toEqual({ investigation: false, witness: false });
    const en = renderToStaticMarkup(<InvestigationUnavailable reason={read.reason} label={(_, value) => value} />);
    const zh = renderToStaticMarkup(<InvestigationUnavailable reason={read.reason} label={value => value} />);
    expect(en).toContain("The original session evidence could not be verified. Preserve the original files.");
    expect(zh).toContain("原会话证据未通过核验。请保留现场。");
    expect(en).not.toContain("Use the source version that matches this session");
    expect(en).not.toContain("untrusted backend details");
    await expect(readAgentInvestigation(running)).rejects.toThrow(/^GATEWAY_503$/);
    await expect(agentApi.session(session.session_id)).rejects.toThrow(/^GATEWAY_409$/);
    expect(agentExportAvailability(session, false)).toEqual({ investigation: false, witness: true });
    await expect(readAgentWitness(session)).resolves.toMatchObject({ hash: expect.stringMatching(/^[a-f0-9]{64}$/) });
    expect(fetch.mock.calls.every(([, init]) => !init.method)).toBe(true);
  });

  it("reconciles an unfinished request by GET and allows only a bound investigation export", async () => {
    const running = { ...session, status: "RUNNING" };
    const fetch = fetchReplies(response({ ...capability, latest: null, blocked: true }), response(running),
      new Response(null, { status: 503 }), response(investigation(running)));
    const pending = vi.fn(() => request);
    const bound = await readAgentSession(null, pending);
    expect(pending).toHaveBeenCalledWith(owner);
    expect(bound).toMatchObject({ session: running, pendingId: request });
    expect(mayStart(bound.capability, true)).toBe(false);
    await expect(readAgentInvestigation(running)).rejects.toThrow("GATEWAY_503");
    expect(agentExportAvailability(running, false)).toEqual({ investigation: false, witness: false });
    await expect(readAgentWitness(running)).rejects.toThrow("WITNESS_NOT_AVAILABLE");
    const { report } = await readAgentInvestigation(running);
    expect(report.summary.task_completion).toBe("NOT_ESTABLISHED");
    expect(agentExportAvailability(running, true)).toEqual({ investigation: true, witness: false });
    expect(fetch.mock.calls.map(([url, init]) => [url, init.method])).toEqual([
      ["/effectwitness-product-api/capability", undefined], ["/effectwitness-product-api/request/" + request, undefined],
      ["/effectwitness-product-api/investigation/" + session.session_id, undefined],
      ["/effectwitness-product-api/investigation/" + session.session_id, undefined],
    ]);
  });

  it.each([
    [404, "RECONCILE_REQUIRED"],
    [503, "GATEWAY_503"],
  ])("keeps a different latest session out of pending readback after request %s", async (status, reason) => {
    const pending = "22222222-2222-4222-8222-222222222222";
    const path = "/effectwitness-product-api";
    const fetch = vi.fn(async (url: string, _init: RequestInit) => {
      if (url === path + "/capability") return response(capability);
      if (url === path + "/request/" + pending) return new Response(null, { status });
      if (url === path + "/session/" + session.session_id) return response(session);
      throw Error("UNEXPECTED_REQUEST");
    });
    vi.stubGlobal("fetch", fetch);

    await expect(readAgentSession(null, () => pending)).rejects.toThrow(reason);
    expect(fetch.mock.calls.map(([url, init]) => [url, init.method])).toEqual([
      [path + "/capability", undefined],
      [path + "/request/" + pending, undefined],
    ]);
  });

  it("uses the exact pending request even when capability advertises a latest session", async () => {
    const fetch = fetchReplies(response(capability), response(session));
    const pending = vi.fn(() => request);
    await expect(readAgentSession(null, pending)).resolves.toEqual({ capability, session, pendingId: request });
    expect(pending).toHaveBeenCalledWith(owner);
    expect(fetch.mock.calls[1][0]).toBe("/effectwitness-product-api/request/" + request);
  });

  it("keeps pending identifiers when the original request has no record on either read-only route", async () => {
    const fetch = fetchReplies(response(capability), new Response(null, { status: 404 }),
      response(capability), new Response(null, { status: 404 }));
    const options = { requestId: request, owner };
    await expect(readAgentSession(null, () => request)).rejects.toMatchObject({
      message: "RECONCILE_REQUIRED", capability, pendingId: request, missingRequest: request,
    });
    await expect(readAgentSession(null, () => request, options)).rejects.toMatchObject({
      message: "RECONCILE_REQUIRED", capability, pendingId: request, missingRequest: request,
    });
    expect(fetch.mock.calls.map(([url, init]) => [url, init.method])).toEqual([
      ["/effectwitness-product-api/capability", undefined], ["/effectwitness-product-api/request/" + request, undefined],
      ["/effectwitness-product-api/capability", undefined], ["/effectwitness-product-api/request/" + request, undefined],
    ]);
  });

  it("treats a missing bound recovery request as unconfirmed without a local marker", async () => {
    const missing = () => new Response(null, { status: 404 });
    const fetch = fetchReplies(response(capability), missing(), response(capability), missing());
    await expect(readAgentSession(null, () => null, { requestId: request, owner })).rejects.toMatchObject({
      message: "RECONCILE_REQUIRED", capability, pendingId: null, missingRequest: request,
    });
    await expect(readAgentSession(null, () => null, { requestId: request })).rejects.toMatchObject({
      message: "IDENTITY_NOT_FOUND", capability, pendingId: null,
    });
    expect(fetch.mock.calls.map(([url, init]) => [url, init.method])).toEqual([
      ["/effectwitness-product-api/capability", undefined], ["/effectwitness-product-api/request/" + request, undefined],
      ["/effectwitness-product-api/capability", undefined], ["/effectwitness-product-api/request/" + request, undefined],
    ]);
  });

  it("preserves the pending context and read failure when the request lookup is unavailable", async () => {
    const fetch = fetchReplies(response(capability), new Response(null, { status: 503 }));
    await expect(readAgentSession(null, () => request)).rejects.toMatchObject({
      message: "GATEWAY_503", capability, pendingId: request, missingRequest: null,
    });
    expect(fetch).toHaveBeenCalledTimes(2);
    expect(fetch.mock.calls[1][0]).toBe("/effectwitness-product-api/request/" + request);
  });

  it("preserves the pending context if a returned record has the wrong request ID", async () => {
    const fetch = fetchReplies(response(capability), response({ ...session, request_id: "different_request" }));
    await expect(readAgentSession(null, () => request)).rejects.toMatchObject({
      message: "SESSION_IDENTITY", capability, pendingId: request,
    });
    expect(fetch.mock.calls.map(([url]) => url)).toEqual([
      "/effectwitness-product-api/capability", "/effectwitness-product-api/request/" + request,
    ]);
  });

  it("keeps an explicit session link usable with a different pending request", async () => {
    const pending = "22222222-2222-4222-8222-222222222222";
    const fetch = fetchReplies(response(capability), response(session));
    await expect(readAgentSession(session.session_id, () => pending)).resolves.toEqual({ capability, session, pendingId: pending });
    expect(fetch.mock.calls[1][0]).toBe("/effectwitness-product-api/session/" + session.session_id);
  });

  it("normalizes a pasted ID and reads only the explicit session without falling back to a pending request", async () => {
    const missing = "0".repeat(32);
    const fetch = fetchReplies(response(capability), response(session), response(capability), new Response(null, { status: 404 }));
    const pending = vi.fn(() => "unresolved-other-request");
    const pasted = "  " + session.session_id.toUpperCase() + "\n";
    expect(normalizeAgentSessionId(pasted)).toBe(session.session_id);
    await expect(readAgentSession(pasted, pending)).resolves.toMatchObject({ session });
    await expect(readAgentSession(missing, pending)).rejects.toThrow("IDENTITY_NOT_FOUND");
    expect(fetch.mock.calls.map(([url, init]) => [url, init.method])).toEqual([
      ["/effectwitness-product-api/capability", undefined],
      ["/effectwitness-product-api/session/" + session.session_id, undefined],
      ["/effectwitness-product-api/capability", undefined],
      ["/effectwitness-product-api/session/" + missing, undefined],
    ]);
  });

  it("accepts the gateway request ID range and preserves case when trimming pasted text", () => {
    expect(normalizeAgentRequestId("  Abcd_01-\n")).toBe("Abcd_01-");
    expect(normalizeAgentRequestId("A".repeat(80))).toBe("A".repeat(80));
    for (const invalid of ["", "x".repeat(7), "x".repeat(81), "invalid.id", "invalid id", "无效请求编号000"]) {
      expect(normalizeAgentRequestId(invalid)).toBeNull();
    }
  });

  it("uses an explicit request in place of latest and a different saved pending request", async () => {
    const requestId = "CaseSensitive_42";
    const match = { ...session, request_id: requestId };
    const fetch = fetchReplies(response(capability), response(match));
    await expect(readAgentSession(null, () => "unresolved-other-request", { requestId: " " + requestId + " " }))
      .resolves.toEqual({ capability, session: match, pendingId: "unresolved-other-request" });
    expect(fetch.mock.calls.map(([url, init]) => [url, init.method])).toEqual([
      ["/effectwitness-product-api/capability", undefined],
      ["/effectwitness-product-api/request/" + requestId, undefined],
    ]);
  });

  it("reports a missing explicit request without reading pending or latest sessions", async () => {
    const requestId = "MissingOriginal";
    const fetch = fetchReplies(response(capability), new Response(null, { status: 404 }));
    await expect(readAgentSession(null, () => request, { requestId })).rejects.toMatchObject({
      message: "IDENTITY_NOT_FOUND", capability,
    });
    expect(fetch.mock.calls.map(([url]) => url)).toEqual([
      "/effectwitness-product-api/capability", "/effectwitness-product-api/request/" + requestId,
    ]);
  });

  it("checks the bound directory before looking up an original request", async () => {
    const other = { ...capability, owner: "other", instance: "f".repeat(32) };
    const fetch = fetchReplies(response(other), response(capability), response(session));
    const pending = vi.fn(() => null);
    const lookup = { owner, requestId: request };
    await expect(readAgentSession(null, pending, lookup)).rejects.toMatchObject({
      message: "HANDOFF_OWNER_MISMATCH", capability: other,
    });
    expect(pending).not.toHaveBeenCalled();
    expect(fetch.mock.calls.map(([url]) => url)).toEqual(["/effectwitness-product-api/capability"]);
    await expect(readAgentSession(null, pending, lookup)).resolves.toMatchObject({ session });
    expect(fetch.mock.calls[2][0]).toBe("/effectwitness-product-api/request/" + request);
  });

  it("rejects malformed requests, mixed identity links and request links with a report digest before reading", async () => {
    const fetch = fetchReplies();
    const pending = vi.fn(() => request);
    for (const requestId of ["", "invalid.id", "x".repeat(81)]) {
      await expect(readAgentSession(null, pending, { requestId })).rejects.toThrow("INVALID_REQUEST_ID");
    }
    await expect(readAgentSession(session.session_id, pending, { requestId: request })).rejects.toThrow("AMBIGUOUS_LOOKUP");
    await expect(readAgentSession(null, pending, { requestId: request, reportSha256: "a".repeat(64) }))
      .rejects.toThrow("INVALID_HANDOFF");
    await expect(readAgentSession(null, pending, { requestId: request, owner: "other" })).rejects.toThrow("INVALID_HANDOFF");
    expect(fetch).not.toHaveBeenCalled();
    expect(pending).not.toHaveBeenCalled();
  });

  it("rejects a returned record with a different request ID or directory before reading evidence", async () => {
    const requestId = "CaseSensitive_42";
    const fetch = fetchReplies(
      response(capability), response({ ...session, request_id: requestId.toLowerCase() }),
      response(capability), response({ ...session, request_id: requestId, owner_id: "f".repeat(32) }),
    );
    for (let attempt = 0; attempt < 2; attempt++) {
      await expect(readAgentSession(null, () => null, { requestId })).rejects.toThrow("SESSION_IDENTITY");
    }
    expect(fetch.mock.calls.map(([url]) => url)).toEqual([
      "/effectwitness-product-api/capability", "/effectwitness-product-api/request/" + requestId,
      "/effectwitness-product-api/capability", "/effectwitness-product-api/request/" + requestId,
    ]);
  });

  it("rejects empty and malformed explicit links before reading capability or pending requests", async () => {
    const fetch = fetchReplies();
    const pending = vi.fn(() => "unresolved-request");
    for (const id of ["", "  ", "z".repeat(32), "a".repeat(31), "/" + session.session_id]) {
      expect(normalizeAgentSessionId(id)).toBeNull();
      await expect(readAgentSession(id, pending)).rejects.toThrow("INVALID_SESSION_ID");
    }
    expect(fetch).not.toHaveBeenCalled();
    expect(pending).not.toHaveBeenCalled();
  });

  it("checks the handoff owner before selecting a session and succeeds after the correct owner opens", async () => {
    const other = { ...capability, owner: "other", instance: "f".repeat(32) };
    const fetch = fetchReplies(response(other), response(capability), response(session));
    const pending = vi.fn(() => "other-pending");
    const handoff = { owner, reportSha256: "a".repeat(64) };
    await expect(readAgentSession(session.session_id, pending, handoff)).rejects.toMatchObject({
      message: "HANDOFF_OWNER_MISMATCH", capability: other,
    });
    expect(pending).not.toHaveBeenCalled();
    expect(fetch.mock.calls.map(([url]) => url)).toEqual(["/effectwitness-product-api/capability"]);
    await expect(readAgentSession(session.session_id, pending, handoff)).resolves.toMatchObject({ session });
    expect(fetch.mock.calls.map(([url]) => url)).toEqual([
      "/effectwitness-product-api/capability",
      "/effectwitness-product-api/capability", "/effectwitness-product-api/session/" + session.session_id,
    ]);
  });

  it("rejects handoff metadata without a valid explicit session and fingerprint", async () => {
    const fetch = fetchReplies();
    const pending = vi.fn(() => request);
    await expect(readAgentSession(null, pending, { owner })).rejects.toThrow("INVALID_HANDOFF");
    await expect(readAgentSession(session.session_id, pending, { owner: "" })).rejects.toThrow("INVALID_HANDOFF");
    await expect(readAgentSession(session.session_id, pending, { reportSha256: "invalid" })).rejects.toThrow("INVALID_HANDOFF");
    expect(fetch).not.toHaveBeenCalled();
    expect(pending).not.toHaveBeenCalled();
  });

  it("maps only lookup 404 to a missing session or request", async () => {
    fetchReplies(new Response(null, { status: 404 }), response(capability), new Response(null, { status: 404 }));
    await expect(readAgentSession(session.session_id, () => null)).rejects.toThrow("GATEWAY_404");
    await expect(readAgentSession(session.session_id, () => null)).rejects.toMatchObject({
      message: "IDENTITY_NOT_FOUND", capability,
    });
  });

  it("rejects mismatched owner, session, request and mode before any investigation", async () => {
    const fetch = fetchReplies(
      response(capability), response({ ...session, owner_id: "2".repeat(32) }),
      response(capability), response({ ...session, session_id: "b".repeat(32) }),
      response({ ...capability, latest: null }), response({ ...session, request_id: "other" }),
      response({ ...capability, mode: mode }),
    );
    await expect(readAgentSession(session.session_id, () => null)).rejects.toThrow("SESSION_IDENTITY");
    await expect(readAgentSession(session.session_id, () => null)).rejects.toThrow("SESSION_IDENTITY");
    await expect(readAgentSession(null, () => request)).rejects.toThrow("SESSION_IDENTITY");
    await expect(readAgentSession(null, () => null)).rejects.toThrow("MODE_UNAVAILABLE");
    expect(fetch.mock.calls.some(([url]) => url.includes("/investigation/"))).toBe(false);
  });

  it("refuses wrong report digest, identity or completion, then accepts a fresh matching report", async () => {
    const running = { ...session, status: "RUNNING" };
    const local = investigation(running);
    fetchReplies(response(local, { "X-Witness-SHA256": "0".repeat(64) }),
      response(investigation({ ...running, request_id: "other" })),
      response({ ...local, summary: { ...local.summary, task_completion: "REQUIRES_SUCCESS_WITNESS" } }),
      response(local));
    await expect(readAgentInvestigation(running)).rejects.toThrow("WITNESS_HASH_MISMATCH");
    await expect(readAgentInvestigation(running)).rejects.toThrow("EVIDENCE_IDENTITY");
    await expect(readAgentInvestigation(running)).rejects.toThrow("INVESTIGATION_FORMAT");
    await expect(readAgentInvestigation(running)).resolves.toMatchObject({ report: local });
  });

  it("requires length, digest and original session identity to export a Witness", async () => {
    fetchReplies(response(witness, { "Content-Length": "1" }),
      response(witness, { "X-Witness-SHA256": "0".repeat(64) }),
      response({ ...witness, session: { ...session, owner_id: "2".repeat(32) } }), response(witness));
    await expect(readAgentWitness(session)).rejects.toThrow("WITNESS_SIZE");
    await expect(readAgentWitness(session)).rejects.toThrow("WITNESS_HASH_MISMATCH");
    await expect(readAgentWitness(session)).rejects.toThrow("EVIDENCE_IDENTITY");
    await expect(readAgentWitness(session)).resolves.toMatchObject({ hash: expect.stringMatching(/^[a-f0-9]{64}$/) });
  });

  it("allows both evidence downloads when a completed investigation is ready", async () => {
    const report = investigation(session);
    const fetch = fetchReplies(response(report), response(witness));
    const publish = vi.fn();
    await publishInvestigation(session, () => true, publish);
    const read = publish.mock.lastCall?.[0];
    expect(read).toMatchObject({ state: "ready", report });
    expect(agentExportAvailability(session, read.state === "ready")).toEqual({ investigation: true, witness: true });
    const original = await readAgentWitness(session);
    expect(new TextDecoder().decode(original.bytes)).toBe(JSON.stringify(witness));
    expect(fetch.mock.calls.map(([url]) => url)).toEqual([
      "/effectwitness-product-api/investigation/" + session.session_id,
      "/effectwitness-product-api/witness/" + session.session_id,
    ]);
  });

  it("publishes the parsed investigation together with its exact verified bytes and digest", async () => {
    const running = { ...session, status: "RUNNING" };
    const report = investigation(running);
    const raw = JSON.stringify(report, null, 2) + "\n";
    const bytes = new TextEncoder().encode(raw).buffer;
    const hash = createHash("sha256").update(raw).digest("hex");
    const fetch = fetchReplies(new Response(bytes, { headers: {
      "Content-Length": String(bytes.byteLength), "X-Witness-SHA256": hash,
    } }));
    const publish = vi.fn();
    await publishInvestigation(running, () => true, publish);
    expect(publish.mock.calls).toEqual([[{ state: "ready", report, bytes, hash }]]);
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it.each([200, 503])("discards a late investigation %s after a newer session publishes", async status => {
    const next = { ...session, session_id: "c".repeat(32) };
    const nextReport = investigation(next);
    let finishOld!: (result: Response) => void;
    const oldResponse = new Promise<Response>(resolve => { finishOld = resolve; });
    const fetch = vi.fn().mockReturnValueOnce(oldResponse).mockResolvedValueOnce(response(nextReport));
    vi.stubGlobal("fetch", fetch);
    const publish = vi.fn();
    let activeSession = session.session_id;
    const old = publishInvestigation(session, () => activeSession === session.session_id, publish);
    activeSession = next.session_id;
    await publishInvestigation(next, () => activeSession === next.session_id, publish);
    finishOld(status === 200 ? response(investigation(session)) : new Response(null, { status }));
    await old;
    const raw = JSON.stringify(nextReport);
    expect(publish.mock.calls).toEqual([[{
      state: "ready", report: nextReport, bytes: new TextEncoder().encode(raw).buffer,
      hash: createHash("sha256").update(raw).digest("hex"),
    }]]);
  });
});
