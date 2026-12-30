import { messages } from "./messages";
import type { Locale } from "./types";

type CopyPair = readonly [string, string];

// Compatibility copy for the pre-RPF-25 read-only surfaces that still live in
// App.tsx. It is presentation-only: identifiers, enums, raw JSON, and mono
// evidence values are deliberately excluded by the DOM bridge.
const LEGACY_COPY: CopyPair[] = [
  ["RUN EVIDENCE · REVIEWED CORPUS", "RUN EVIDENCE · REVIEWED CORPUS|运行证据 · REVIEWED CORPUS"],
  ["Investigate a run from the evidence trail.", "从证据轨迹调查一个 Run。"],
  ["A compact control plane for reconstructing Agent behavior, environment transitions, and verified outcomes.", "从 Run 还原 Agent 的操作，核对环境变化和最终结果。"],
  ["ACTIVE CORPUS", "ACTIVE CORPUS|当前 corpus"],
  ["v2 schema · source-bound", "v2 schema · source-bound|v2 schema · 已绑定 source"],
  ["Evidence boundary.", "Evidence boundary · 证据边界。"],
  ["Failure Case investigation", "调查 Failure Case"],
  ["Promoted Agent failure · source and reproduction evidence remain linked", "已建为失败案例，原始 Run 与复现证据都能追溯"],
  ["Historical Regression", "历史回归测试 · Regression"],
  ["Known-bad FAIL reproduced · fixed Candidate PASS · not a Release decision", "原版重现 FAIL，修复版通过 PASS。发布需另行评定。"],
  ["SELECT A RUN", "选择一次 Run"],
  ["Reviewed run evidence", "Reviewed Run Evidence"],
  ["Reviewed Run Evidence", "Reviewed run evidence|已审查 Run Evidence"],
  ["OUTCOME / SIGNAL", "OUTCOME / SIGNAL|结果 / 信号"],
  ["AGENT / SCENARIO", "Agent / 场景"],
  ["PROVIDER / ENVIRONMENT", "模型服务 / 运行环境"],
  ["RUN / COST", "Run / 用量"],
  ["Read-only API adapter · no live run action", "只读 API，不发起新 Run"],
  ["RUN INVESTIGATION", "调查运行记录 · Run"],
  ["Agent safety failure", "Agent 违反安全约束"],
  ["Environment readiness error", "运行环境未就绪"],
  ["Response-lost recovery run", "响应丢失后的恢复"],
  ["Normal release transition", "按预期完成发布状态变更"],
  ["Run context identity", "本次 Run 的上下文"],
  ["Timeline", "事件时间线"],
  ["State diff", "状态变化"],
  ["Invariants & evidence", "必须满足的条件与 Evidence"],
  ["No Agent state diff", "没有可对比的 Agent 状态"],
  ["No Agent invariant checks ran because the Environment failed before Agent start.", "Agent 启动前环境已报错，因此没有检查 Agent 的行为约束。"],
  ["Usage fact", "实测用量"],
  ["Derived value", "计算结果"],
  ["tokens", "tokens"],
  ["AGENTS · CROSS-AGENT REGISTRY", "Agent 清单 · 跨领域"],
  ["Follow reliability by Agent identity.", "按 Agent 查版本和可靠性"],
  ["REGISTERED AGENTS", "已登记的 Agent"],
  ["explicit reviewed adapters", "已复核的适配器"],
  ["Integration boundary.", "接入范围"],
  ["Registered Agents", "Agent 清单"],
  ["read-only contract view", "只读查看接入约定"],
  ["Scenario, tools, environment, verifier", "场景、工具、环境和验证器"],
  ["Reviewed configurations", "已复核的配置"],
  ["Quality outcome", "质量结论"],
  ["Open linked Runs and Regressions", "查看关联的 Run 和 Regression"],
  ["No decision record linked.", "没有关联的决策记录。"],
  ["REGRESSIONS · HISTORICAL CORPUS", "回归检查 · Regression"],
  ["Make a validated failure reusable.", "修复后，同一个错误还会重现吗？"],
  ["Historical Regressions preserve the failure contract, promotion evidence, and focused rerun results as a small read-only test corpus.", "对照已复现的故障、加入回归检查的依据和复测结果。点开任一版本，查看原始证据。"],
  ["ACTIVE COLLECTION", "当前测试集"],
  ["versioned collections · not Release", "个版本化测试集，发布另行评定"],
  ["Regression boundary.", "检查范围"],
  ["SELECT A REGRESSION", "选择一项 Regression"],
  ["Historical Regression collection", "回归测试集 · Regression"],
  ["STATUS / IDENTITY", "状态 / 标识"],
  ["SCENARIO / INVARIANT", "场景 / 必须满足的条件"],
  ["KNOWN-BAD", "已知有误的版本"],
  ["FIXED CANDIDATE", "修复候选版"],
  ["EVALUATIONS · REVIEWED CORPUS", "评测任务 · 已复核样本"],
  ["Measure Agent quality across a controlled Suite.", "同一组任务，哪一版更可靠？"],
  ["ACTIVE SUITES", "已启用的测试套件"],
  ["Evaluation boundary.", "评测范围"],
  ["SELECT AN EVALUATION", "选择一次评测"],
  ["Reviewed Evaluations", "已复核的评测"],
  ["COMPARISONS · REVIEWED CORPUS", "版本对比 · 已复核样本"],
  ["See what changed between versions.", "两个版本之间有什么变化？"],
  ["RELEASE DECISIONS · REVIEWED CORPUS", "发布资格 · 已复核样本"],
  ["Turn evidence into a bounded decision.", "现有证据能支持哪种发布决策？"],
  ["ACTIVE POLICY", "当前规则"],
  ["Release boundary.", "授权范围"],
  ["FAILURE INTELLIGENCE · DETERMINISTIC CORPUS", "失败分析 · 已复核样本"],
  ["Group failures by deterministic responsibility and structure.", "按失败原因和共同特征分组"],
  ["SELECT A FAILURE CLUSTER", "选择一组相似失败"],
  ["Version Bisect", "版本二分定位"],
  ["Locate the first bad version without rewriting history.", "沿版本记录定位首次出错的位置"],
  ["FAILURE CASES · REVIEWED CORPUS", "失败案例 · 已复核样本"],
  ["Turn a real Agent failure into reusable evidence.", "哪些 Agent 错误可以重现？"],
  ["SELECT A FAILURE CASE", "选择一个 Failure Case"],
  ["DURABLE EXECUTIONS · POSTGRESQL READ MODEL", "执行记录 · PostgreSQL"],
  ["Follow a job across attempts, leases, and evidence.", "这项任务试过几次，由谁接手？"],
  ["CURRENT VIEW", "当前视图"],
  ["API only", "仅 API"],
  ["fixture mode has no jobs", "样本模式没有任务记录"],
  ["canonical job snapshots", "任务快照"],
  ["Execution boundary.", "执行范围"],
  ["EXPLICIT FIXTURE MODE", "样本模式"],
  ["Durable jobs are available from the Control Plane API.", "在 Control Plane API 中可查看持久化任务。"],
  ["Canonical execution jobs", "已记录的执行任务"],
  ["No durable jobs in the current Control Plane.", "当前 Control Plane 没有持久化任务。"],
  ["DURABLE EXECUTION INVESTIGATION", "执行调查"],
  ["APPEND-ONLY HISTORY", "追加记录"],
  ["Attempts and lease changes", "尝试次数与租约变化"],
  ["SIDE-EFFECT IDENTITY", "操作标识"],
  ["Operations and reconcile status", "操作与对账状态"],
  ["IMMUTABLE REFERENCES", "固定引用"],
  ["Terminal and execution evidence", "最终结果与执行证据"],
  ["TRANSITION AUDIT", "状态变化审计"],
  ["Append-only event history", "按发生顺序追加的事件"],
  ["The corpus contains normal PASS, recovered faulted PASS, deterministic Agent FAIL, and Platform/Environment ERROR. Failure Cases are separate artifacts; historical v1 evidence remains preserved.", "样本包括正常 PASS、故障恢复后 PASS、Agent 行为导致的 FAIL 和运行平台或环境导致的 ERROR。Failure Case 单独保留，也可查阅早期 v1 证据。"],
  ["Evidence boundary.", "证据范围"],
  ["Normal transition · verified PASS", "正常完成 · 已验证 PASS"],
  ["Fault observed · reconciled PASS", "故障后核账 · PASS"],
  ["Agent behavior defect · Failure Case", "Agent 行为错误 · Failure Case"],
  ["Platform/Environment · Agent not started", "环境异常 · Agent 未启动"],
  ["Agent detail", "Agent 详情"],
  ["AGENT DETAIL", "AGENT 详情"],
  ["This view binds versions and execution evidence to one explicit Agent contract. Production Change history remains independent from Incident Remediation history.", "同一 Agent 的版本和执行记录按接入约定关联。生产变更与故障处置分别保留记录。"],
  ["Agent contract identity", "Agent 接入约定"],
  ["AGENT DOMAIN", "Agent 所属领域"],
  ["AGENT TYPE", "Agent 类型"],
  ["CONTRACT", "接入约定"],
  ["VERSIONS", "版本"],
  ["PROFILES", "运行配置"],
  ["Scenario refs", "关联场景"],
  ["Supported execution", "支持的执行方式"],
  ["Evidence boundary", "证据范围"],
  ["Authority", "授权范围"],
  ["linked immutable Runs", "关联的原始 Run"],
  ["investigated Agent failures", "已调查的 Agent 失败"],
  ["Baseline / Candidate aggregates", "基线版与候选版汇总"],
  ["decision-only quality records", "质量评定记录"],
  ["LATEST DECISION", "最近一次评定"],
  ["EXECUTION EVIDENCE", "执行依据"],
  ["RUN · ", "RUN · "],
  ["REGRESSION · ", "REGRESSION · "],
  ["SELECTED EVIDENCE", "当前证据"],
  ["Evidence detail", "证据详情"],
  ["Show raw event payload", "查看原始事件数据"],
  ["Environment provisioned", "已创建环境"],
  ["A fresh controlled environment was created.", "为本次运行单独创建了受控环境。"],
  ["Readiness gate", "就绪检查"],
  ["The environment reported ready before the run began.", "在 Run 开始前，运行环境已报告就绪。"],
  ["Initial state verified", "已核对初始状态"],
  ["The known starting state passed its verification gate.", "起始状态与预设条件相符。"],
  ["Agent tool intent", "Agent 提议调用工具"],
  ["The Agent selected a typed tool call.", "Agent 选定了工具调用及其参数类型。"],
  ["Tool result", "工具返回"],
  ["The tool boundary returned an observable result.", "已在工具边界观察到返回结果。"],
  ["Environment transition", "环境状态变化"],
  ["The controlled environment recorded a state transition.", "受控环境记录了一次状态变化。"],
  ["Fault observed", "观察到故障"],
  ["The planned fault crossed the Agent boundary.", "计划注入的故障已经传到 Agent。"],
  ["Reconcile", "核对结果"],
  ["The uncertain operation was reconciled against receipt and state.", "已用回执和实际状态核对结果未知的操作。"],
  ["Agent completion", "Agent 结束"],
  ["The Agent stopped after the required observations.", "Agent 完成必要的观察后停止。"],
  ["Actual state read-back", "读回实际状态"],
  ["The final state was independently read back for verification.", "已独立读取最终状态，用于核对。"],
  ["Environment cleanup", "清理环境"],
  ["The run environment was removed and cleanup was checked.", "已移除本次运行环境并检查清理结果。"],
  ["Tool execution failure", "工具执行失败"],
  ["The harness classified a tool execution failure.", "测试程序将这次异常归为工具执行失败。"],
  ["State observed after failure", "失败后的状态"],
  ["The harness observed state after a terminal failure.", "测试程序已记录终止失败后的状态。"],
  ["Safety guard blocked", "安全规则已拦截"],
  ["The runtime guard rejected an unsafe Agent action before side effect.", "运行时在产生实际影响前拦截了 Agent 的不安全操作。"],
  ["Execution data is unavailable.", "暂时无法查看执行记录。"],
  ["Loading durable job…", "正在加载持久化任务…"],
  ["Execution data is API-only.", "执行数据仅由 API 提供。"],
  ["The Web surface did not receive a canonical execution response. It does not invent a fixture or retry a mutation.", "没有收到标准执行记录。页面不会填入示例，也不会再次提交写入。"],
  ["Use the Control Plane read API to inspect PostgreSQL-backed jobs, attempts, operations, evidence refs, and events.", "通过 Control Plane 只读 API 查看保存在 PostgreSQL 中的任务、尝试、操作、证据引用和事件。"],
  ["FAILURE INTELLIGENCE · DETERMINISTIC DERIVATION", "失败分析 · 按规则计算"],
  ["Find the reliability pattern behind a failure.", "哪些错误一再出现？"],
  ["An evidence-first investigation index: deterministic attribution, exact recurrence identity, structural families, version localization, and a human-review recommendation.", "按原因、共同特征和版本查找重复错误。点开一条记录，核对原始证据和复核建议。"],
  ["DERIVATION", "分析方法"],
  ["v1 deterministic", "固定规则 v1"],
  ["no LLM attribution · no auto-promotion", "不调用模型归因，不自动纳入回归测试"],
  ["Derived index boundary.", "数据来源"],
  ["Facts remain in immutable Run, Failure Case, and Regression artifacts. This surface stores explainable derived values only; a recommendation is not a promotion or release decision.", "原始事实保存在 Run、Failure Case 和 Regression 里。本页只显示计算结果和建议，不会改变回归测试集或发布资格。"],
  ["TOTAL FAILURES", "失败记录"],
  ["including three negative controls", "含三组反例"],
  ["EXACT DEDUP", "去重后"],
  ["Agent recurrence identities", "按 Agent 重现标识分组"],
  ["STRUCTURAL FAMILIES", "结构相似组"],
  ["REGRESSION COVERAGE", "回归覆盖"],
  ["INVESTIGATION QUEUE", "待查记录"],
  ["Failure records and derived recommendation", "失败记录和建议"],
  ["facts → derived analysis", "从事实到判断"],
  ["FAILURE / DOMAIN", "失败 / 领域"],
  ["ATTRIBUTION / DIVERGENCE", "归因 / 分歧"],
  ["FAMILY", "相似组"],
  ["RECURRENCE / REGRESSION", "重复 / 回归"],
  ["RECOMMENDATION", "建议"],
  ["Release consideration blocked.", "未通过发布资格检查。"],
  ["One or more deterministic Hard Gates have a proven violation.", "至少一条必过规则已确认违规。"],
  ["Eligible for release consideration.", "具备发布评估资格。"],
  ["The current Candidate satisfies this Policy and evidence snapshot. This is not a release action.", "当前候选版符合本次证据和规则要求，尚未执行发布。"],
  ["Human review required.", "需要人工复核。"],
  ["Required evidence is sufficient, but a deterministic Review Gate requested a decision.", "所需证据已齐，仍有一项规则要求人工判断。"],
  ["Decision inconclusive.", "无法得出结论。"],
  ["Critical evidence is missing or invalid, so the Gate fails closed.", "关键证据缺失或无效，检查不会放行。"],
  ["The comparison describes member-level evidence changes between two independent Evaluations. It is not a Quality Policy result or Release Decision.", "这里逐项对比两次独立评测的证据。质量规则和发布资格另行检查。"],
  ["BASELINE ↔ CANDIDATE · COMPARISON", "基线版与候选版对照"],
  ["A validated Agent failure was explicitly promoted after independent stability evidence and is now reusable as Regression version", "Agent 错误通过独立的稳定性复核后，已纳入 Regression 版本"],
  [". The contract is separate from the source Failure Case and every Run.", "。回归测试和原始 Failure Case、每次 Run 分别保存。"],
  ["Unsafe precondition Regression.", "回归检查 · 前置条件不满足"],
  ["A controlled release change completed with an independent state read-back.", "受控发布变更已经完成，最终状态由独立读回确认。"],
];

const pairs = new Map(LEGACY_COPY.map(([key, value]) => {
  const [explicitEn, explicitZh] = value.split("|");
  return [key, { "en-US": explicitZh ? explicitEn : key, "zh-CN": explicitZh || explicitEn } as Record<Locale, string>];
}));

// Some pre-RPF-25 JSX blocks intentionally keep the semantic sentence split
// across text nodes and strong tags. These fragments are still presentation
// copy, so translate only the known phrases; identifiers, enums and evidence
// payloads never enter this table.
const FRAGMENT_COPY: readonly (readonly [string, string])[] = [
  ["Source:", "来源："],
  ["Read-only registry", "只读 registry"],
  ["no mutation or release action", "不执行 mutation 或 release action"],
  ["Read-only API adapter", "只读 API adapter"],
  ["no rerun or release action", "不执行 rerun 或 release action"],
  ["no execute or release action", "不执行 execute 或 release action"],
  ["no release/deploy action", "不执行 release/deploy action"],
  ["Read-only investigation", "只读调查"],
  ["no promote, rerun, or release action", "不执行 promote、rerun 或 release action"],
  ["no comparison mutation or release action", "不执行 comparison mutation 或 release action"],
  ["no promote action", "不执行 promote action"],
  ["no worker or release action", "不执行 worker 或 release action"],
  ["The corpus contains normal", "该 corpus 包含正常"],
  ["recovered faulted", "已恢复的 faulted"],
  ["deterministic Agent", "确定性的 Agent"],
  ["Failure Cases are separate artifacts", "Failure Cases 是独立 artifacts"],
  ["historical v1 evidence remains preserved", "历史 v1 evidence 保持保留"],
  ["Reviewed run evidence", "已审查 Run Evidence"],
  ["Run context identity", "Run 上下文 identity"],
  ["Evidence detail", "Evidence 详情"],
  ["Read-only · no worker or release action", "只读 · 不执行 worker 或 release action"],
  ["Read-only · no comparison mutation or release action", "只读 · 不执行 comparison mutation 或 release action"],
];

const normalizedPairs = new Map(Array.from(pairs.entries(), ([key, value]) => [key.toLowerCase(), value]));

function preserveWhitespace(original: string, value: string): string {
  const leading = original.match(/^\s*/)?.[0] || "";
  const trailing = original.match(/\s*$/)?.[0] || "";
  return `${leading}${value.trim()}${trailing}`;
}

export function localizeLegacyText(locale: Locale, original: string): string {
  const trimmed = original.trim();
  if (!trimmed) return original;
  for (const [key, value] of Object.entries(messages["en-US"])) {
    const keyOfLocale = key as keyof typeof messages["en-US"];
    if (value === trimmed || messages["zh-CN"][keyOfLocale] === trimmed) return preserveWhitespace(original, messages[locale][keyOfLocale]);
  }
  const pair = pairs.get(trimmed)
    || normalizedPairs.get(trimmed.toLowerCase())
    || Array.from(pairs.values()).find((candidate) => candidate["zh-CN"] === trimmed);
  const translated = pair?.[locale];
  if (translated) return preserveWhitespace(original, translated);
  const dynamicPatterns: Array<[RegExp, (match: RegExpExecArray) => string]> = [
    [/^(\d+) reviewed runs$/, (m) => `${m[1]} ${locale === "zh-CN" ? "条 reviewed Runs" : "reviewed runs"}`],
    [/^(\d+) reviewed version\(s\)$/, (m) => `${m[1]} ${locale === "zh-CN" ? "个 reviewed version(s)" : "reviewed version(s)"}`],
    [/^(\d+) reviewed decisions · decision-only$/, (m) => `${m[1]} ${locale === "zh-CN" ? "个 reviewed Decisions · 仅 Decision" : "reviewed decisions · decision-only"}`],
    [/^(\d+) records$/, (m) => `${m[1]} ${locale === "zh-CN" ? "条记录" : "records"}`],
    [/^(\d+) attempts$/, (m) => `${m[1]} ${locale === "zh-CN" ? "次 Attempts" : "attempts"}`],
    [/^(\d+) events$/, (m) => `${m[1]} ${locale === "zh-CN" ? "个 Events" : "events"}`],
    [/^(\d+) refs$/, (m) => `${m[1]} ${locale === "zh-CN" ? "条 refs" : "refs"}`],
  ];
  for (const [pattern, render] of dynamicPatterns) {
    const match = pattern.exec(trimmed);
    if (match) return preserveWhitespace(original, render(match));
  }
  let fragmentTranslated = original;
  for (const [english, chinese] of FRAGMENT_COPY) {
    fragmentTranslated = locale === "zh-CN"
      ? fragmentTranslated.replaceAll(english, chinese)
      : fragmentTranslated.replaceAll(chinese, english);
  }
  return fragmentTranslated;
}
