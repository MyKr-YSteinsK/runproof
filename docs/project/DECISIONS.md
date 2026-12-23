# DECISIONS

> 保存已确认决定的 canonical identity、理由、后果与重新考虑条件；普通任务和实现日志不进入本文件。

## Identity and recording boundary

D-001～D-012 继承 Bootstrap 的同名决定；Accepted 表示接受该决定的原有范围，其中 D-008 仅接受推荐方向，不代表技术栈已实现或成为施工硬约束。

首次导入提交 `efb0101` 曾合并 D-002/D-003，并错误重用后续编号；该提交中的编号仅能连同历史版本理解，不作为当前 alias。本文件恢复原始身份，相关旧引用应按决定语义迁移；后续不复用或静默重编号。原始决定仍有效，因此本次修复不是 Superseded，也不重写 Git 历史。

## D-001｜产品定位采用 Agent Reliability & Release Engineering

- Status: `Accepted`
- Date: 2026-09-11（仓库记录日期；原始批准日期未提供）
### Decision
项目正式定位为 **RunProof — Agent Reliability & Release Engineering Platform**，不采用普通 Agent Eval Platform 作为主定位。
### Why
Eval 只是实现可靠性与发布决策的手段；最终问题是 Candidate Agent Version 是否有足够证据可以发布。
### Consequences
必须覆盖 Stateful Evaluation、Failure Investigation、Regression 与 Release Gate。
### Reconsider when
只有真实用户需求证明 Release Engineering 不再是核心价值时重新评估。

### Supersedes

- none（继承既有决定，不构成产品决策替代）

## D-002｜采用 Reference-Agent-first 的通用化路径

- Status: `Accepted`
- Date: 2026-09-11（仓库记录日期；原始批准日期未提供）
### Decision
产品定位保持 Generalizable，但 v1 只把 Production Change Agent 做成完整第一垂直切片。
### Why
没有第二种真实 Agent 前，过早抽象会导致 Adapter Hell。
### Consequences
避免写死 Change Agent，但不为未知框架建设复杂扩展层。
### Reconsider when
出现第二个真实、长期使用且共享明显 integration pattern 的 Agent。

### Supersedes

- none（继承既有决定，不构成产品决策替代）

## D-003｜Production Change Agent 为首个 Reference Agent

- Status: `Accepted`
- Date: 2026-09-11（仓库记录日期；原始批准日期未提供）
### Decision
v1 Reference Agent 面向发布、Canary/Rollback、配置变更和状态迁移。
### Why
该领域天然具有长期任务、Tool、副作用、审批、部分成功、UNKNOWN_OUTCOME、恢复与安全边界。
### Consequences
Simulation Environment 必须支持足够真实的状态和故障模式，但无需复刻完整云平台。
### Reconsider when
Spike 证明该场景无法形成可信 Stateful Evaluation。

### Supersedes

- none（继承既有决定，不构成产品决策替代）

## D-004｜DeepSeek 为首个真实 LLM Provider

- Status: `Accepted`
- Date: 2026-09-11（仓库记录日期；原始批准日期未提供）
### Decision
v1 首个且默认真实 LLM Provider 使用 DeepSeek。
### Why
大量重复 Evaluation 使成本成为实际工程变量。
### Consequences
Provider 层保持可扩展；Token、Latency、Cost 必须可观察。
### Reconsider when
DeepSeek 无法满足最低 Tool Calling/Structured Output/稳定性合同，或其他 Provider 明显更优。

### Supersedes

- none（继承既有决定，不构成产品决策替代）

## D-005｜关键可靠性判定优先确定性验证

- Status: `Accepted`
- Date: 2026-09-11（仓库记录日期；原始批准日期未提供）
### Decision
可由环境状态、显式规则和程序验证的事实，不使用 LLM Judge 作为唯一裁判。
### Why
RunProof 用于降低不确定性，不能把核心 PASS/FAIL 交给另一个不确定模型。
### Consequences
Verifier、Invariant、Safety Policy、Release Gate 以确定性证据为主。
### Reconsider when
仅对本质无法确定性表达的语义目标引入明确标注的不确定评估。

### Supersedes

- none（继承既有决定，不构成产品决策替代）

## D-006｜v1 仅操作 Controlled Production Simulation

- Status: `Accepted`
- Date: 2026-09-11（仓库记录日期；原始批准日期未提供）
### Decision
所有高风险、有副作用 Tool 只操作受控 Simulation Environment。
### Why
可重置、可观测、可验证是 Stateful Evaluation 前提，并降低真实生产风险。
### Consequences
Real Production integration 为 FUTURE。
### Reconsider when
核心 Reliability Loop 成熟且出现真实外部系统接入需求。

### Supersedes

- none（继承既有决定，不构成产品决策替代）

## D-007｜Desktop Web 是 Portfolio-critical Primary Surface

- Status: `Accepted`
- Date: 2026-09-11（仓库记录日期；原始批准日期未提供）
### Decision
Desktop Web Control Plane 是核心人类交互面；视觉质量、证据可视化、调查效率和功能完整性属于正式验收。
### Why
RunProof 核心任务是理解复杂 failure 和 release evidence，纯 CLI/模板化后台无法充分表达。
### Consequences
Timeline、State Diff、Trajectory Diff、Gate Matrix、趋势/分布等必须服务真实工程任务。
### Reconsider when
无；仅调整具体视觉系统和实现技术。

### Supersedes

- none（继承既有决定，不构成产品决策替代）

## D-008｜采用 Java Control Plane + Python Agent Runtime 的推荐架构

- Status: `Accepted`
- Date: 2026-09-11（仓库记录日期；原始批准日期未提供）
### Decision
推荐 Java/Spring Boot 承担确定性 Control Plane，Python 承担 Agent/Evaluation Runtime。
### Why
Run 生命周期、调度、状态机、权限、Release Policy 与审计属于长期确定性平台状态；LLM Provider、Agent Loop 和 AI Eval 更适合 Python。
### Consequences
具体通信、Queue、进程/部署边界仍需 Spike。
### Reconsider when
真实仓库或 Spike 证明双运行时复杂度显著超过收益。

### Supersedes

- none（继承既有决定，不构成产品决策替代）

## D-009｜Agent FAIL 与 Platform ERROR 严格分离

- Status: `Accepted`
- Date: 2026-09-11（仓库记录日期；原始批准日期未提供）
### Decision
至少区分 `PASS / FAIL / ERROR / INVALID / INCONCLUSIVE / CANCELLED`。
### Why
平台故障、Provider outage、Environment reset failure 或 Scenario invalid 不能伪装成 Agent regression。
### Consequences
Release Gate 必须考虑证据覆盖率。
### Reconsider when
不取消，只允许细化状态模型。

### Supersedes

- none（继承既有决定，不构成产品决策替代）

## D-010｜Evidence 事实与派生分析分层

- Status: `Accepted`
- Date: 2026-09-11（仓库记录日期；原始批准日期未提供）
### Decision
Observed Fact、Verified Result、Inference、AI Analysis 不得混为同一事实层级。
### Why
Failure Attribution 和 AI 分析天然具有不确定性。
### Consequences
数据模型与 Web UX 都必须表示证据层级。
### Reconsider when
无。

### Supersedes

- none（继承既有决定，不构成产品决策替代）

## D-011｜Failure 经验证后才可晋升 Regression

- Status: `Accepted`
- Date: 2026-09-11（仓库记录日期；原始批准日期未提供）
### Decision
Failure 不自动加入永久 Regression Corpus；必须重现、验证和稳定化。
### Why
临时 Provider 波动、环境噪声或重复失败会污染长期测试资产。
### Consequences
Failure-to-Regression 是独立业务流程。
### Reconsider when
无；可以提高自动化，不能取消质量门槛。

### Supersedes

- none（继承既有决定，不构成产品决策替代）

## D-012｜导师研究方向不作为项目硬约束

- Status: `Accepted`
- Date: 2026-09-11（仓库记录日期；原始批准日期未提供）
### Decision
Graph ML、社区算法、联邦学习仅在未来对 Agent Reliability 有显著真实价值时引入。
### Why
第一目标是 AI Agent / AI Backend / Production AI 求职价值。
### Consequences
科研方向通过独立学习与研究项目推进。
### Reconsider when
出现与 RunProof 核心数据/机制高度重合且能显著提高产品或论文价值的研究问题。

### Supersedes

- none（继承既有决定，不构成产品决策替代）

## D-013｜Quality Policy precedence 决定 Release Decision

- Status: `Accepted`
- Date: 2026-09-12
### Decision
RunProof 的 Prototype Release Gate 使用独立、versioned Quality Policy；Policy 以 `rpf-minimal-reliability-suite@1.0.0` 为兼容 Suite，确定性聚合 Hard / Soft / Review rules。决策 precedence 固定为：Hard blocker → evidence insufficient → review required → eligible。`ELIGIBLE` 仅表示当前 evidence 在 Policy 下达到资格，不执行发布，也不构成 deploy/release authorization。
### Why
Release 判断必须可审计、可复现，并保留 Agent FAIL、Platform/Environment ERROR、证据缺口、未知 usage 与人工 Review 的语义边界；Evaluation/Comparison 本身不应隐含发布结论。
### Consequences
Quality Policy、Gate Evaluation 和 Release Decision 独立于 Suite/Evaluation/Comparison/Regression 保存 source identity、stable refs、blocking/review/soft evidence 与 immutable/superseding history。Unknown token/cost/latency 是非阻断 warning，不能被当成零；页面和 CLI 都保持 decision-only，不提供 release/deploy action。
### Reconsider when
出现第二个真实产品使用场景、跨 Suite 的 Policy 复用需求，或需要服务端持久化、权限/审批与真实发布集成时，重新评估 Policy registry、审批 authority 和 decision storage 边界。

### Supersedes

- none

## D-014｜Stabilization 的 metadata / artifact / API 最小边界

- Status: `Accepted`
- Date: 2026-09-13
### Decision
进入 Stabilization 后，Run、Evaluation、Regression、Quality Gate 与 Release Decision 的 canonical metadata 与大型/不可变 artifact 逻辑分层：metadata 只保存可查询 identity、outcome/summary、source/schema/version、stable artifact ref/hash 与必要历史关系；artifact 由独立 registry/store 保存并在 ingest/query 时验证 identity、content hash、schema 与 source identity。completed-result 首个同步边界采用受约束 HTTP/JSON manifest；同一 `(entity_type, entity_id)` 与相同 immutable fingerprint 的重复 ingest 幂等成功，不同 fingerprint 冲突并禁止覆盖；后续解释通过新 version 或 superseding reference，不能 update-in-place 改写历史。该决定不解决 TU-005 Job Transport，也不增加 release/deploy authorization。
### Why
RPF-09 的真实 Spring Boot 3.4.5 + H2 2.3.232 跨进程 probe 已验证 migration、canonical summary insert/query、artifact stable ref、事务回滚、duplicate/conflict、服务重启恢复及 missing/corrupt/unknown schema 的 fail-closed 语义；Python Runtime 可通过同步 HTTP/JSON 送入 Run、Evaluation 与 Release Decision manifest。证据支持最小逻辑边界，但尚未验证 PostgreSQL 运行/运维属性。
### Consequences
PostgreSQL 仍是正式 v1 canonical metadata 的推荐 candidate，必须由后续专门兼容性/运维 probe 验证；正式 Control Plane 可先实现 authenticated idempotent ingest、summary read model 与 append-only decision history。Web 可以从 static corpus adapter 迁移到 API DTO adapter，不应直接依赖数据库字段或把 raw artifact blob 复制进 canonical metadata。Approval authority、Policy registry、CI integration、Queue/durable execution 与 production release architecture 仍是后续边界。
### Reconsider when
PostgreSQL candidate probe、第二个真实产品场景、跨租户/权限需求或 TU-004/TU-005 的 durable/job transport 设计提供了足够新证据。

### Supersedes

- none

## D-015｜确认 PostgreSQL canonical metadata 与 scoped service authentication candidate

- Status: `Accepted`
- Date: 2026-09-13
### Decision
RunProof v1 的 canonical metadata persistence 继续采用 PostgreSQL-compatible 方向；RPF-10 在真实 PostgreSQL 16.15 candidate 上确认 RPF-09 的 migration、canonical identity、immutable artifact ref、transaction rollback、idempotency/conflict、并发 race、restart 与最小 backup/restore 合同可行。Control Plane 的首个 service-to-service authentication boundary 使用仅由环境/临时运行配置提供的 Bearer credential，并至少分离 `metadata:read`、`evidence:write`、`decision:write` 与不受信 Agent 的观察身份；该决定不引入用户登录、OAuth/OIDC/SSO 或完整 RBAC。
### Why
真实 PostgreSQL 执行获得了 PostgreSQL-specific schema、约束、数据库重启、独立 restore database 与 storage failure 证据，避免把 H2 行为当成 PostgreSQL 事实。四类 principal 的实际 HTTP 负向测试证明未认证、无权限、invalid evidence 与 identity conflict 可以保持稳定区分，且 Agent/runtime 无法自授 `Release Decision` authority。
### Consequences
正式 Control Plane persistence 可以围绕 PostgreSQL migration、canonical summary、immutable artifact registry、authenticated synchronous HTTP/JSON ingest/read 与 append-only history 施工；数据库不可用返回 retriable platform error，identity/content 或 idempotency conflict 不盲重试，invalid evidence 不计为 Agent FAIL。Bearer secret 不进入 metadata、artifact、API response、audit identity 或普通日志。该 candidate 仍不证明 production HA、replication、性能、retention、backup policy 或 durable execution。
### Reconsider when
生产运维/HA、跨租户身份模型、完整 Approval/用户权限、第二个真实产品场景或 TU-004/TU-005 的 durable/job transport 证据改变当前边界时重新评估。

### Supersedes

- none（继承 D-008、D-013、D-014，不构成替代）

## D-016｜Release Decision 采用受信任的外部 decision writer 登记边界

- Status: `Accepted`
- Date: 2026-09-13
### Decision
首个正式 Control Plane implementation 采用 Candidate B：当前 Python `quality.py` 或等价的受信任 deterministic quality component 生成已绑定 Evaluation/Comparison/Policy evidence 的 Decision manifest；独立 `decision:write` principal 仅负责向 Control Plane 登记、校验和保留 Release Decision history。普通 evidence-ingest principal、被测 Agent/runtime 与未来 CI principal 不得创建 canonical Release Decision；Approval authority 仍与 decision writer 分离，`ELIGIBLE` 不授予 deploy/release 权限。
### Why
该边界复用已验证的确定性 Quality Policy 逻辑，保持 D-013 的 decision-only 语义，并把 decision registration、evidence reference validation、idempotency/conflict 与 audit 集中在 Control Plane。Candidate A 的 Control Plane-owned evaluator 具有更强集中性，但会更早把 Python evaluator 迁移/耦合进 Java service；当前没有足够证据证明这项耦合值得扩大 Spike 范围。
### Consequences
后续实现需要单独保护和审计 `decision:write` credential，验证 Decision manifest 的 evidence refs、identity、policy/gate compatibility、immutable/superseding history，并为 CI 暴露只读结果与 evidence ingest contract；不得提供 release/deploy endpoint。若未来需要服务端执行 Quality Policy 或统一审批编排，再基于新证据复评 Candidate A。
### Reconsider when
需要服务端统一执行跨 Suite Policy、外部 decision writer 无法保持独立可信、Approval workflow 与 Control Plane 合并，或第二个真实产品场景证明当前 ownership 不足时重新评估。

### Supersedes

- none（继承 D-013、D-014，不构成替代）

## D-017｜Durable execution 使用 fenced PostgreSQL job state 与 reconcile-before-retry

- Status: `Accepted`
- Date: 2026-09-13
### Decision
下一正式 durable execution implementation 采用 PostgreSQL-backed mutable execution state、worker poll/claim/lease/heartbeat、append-only attempt/event history，以及与 execution 分层的 immutable Run/Evaluation evidence。delivery 按 at-least-once 处理；每次 re-claim 创建新 `attempt_id`，owner mutation 必须通过 `job_id`、`attempt_id`、`worker_id`、lease token/version fencing。所有 state-changing operation 保持稳定 `operation_id`；`UNKNOWN_OUTCOME`、`IN_FLIGHT` 或无法证明未发送的 operation 必须先按 environment/receipt reconcile，再决定 retry。该决定是下一正式实现方向，不宣称 production HA、exactly-once、scheduler 或 broker 已实现。
### Why
RPF-13 在真实 PostgreSQL 16.15 candidate 上验证了 durable submit/replay、并发 claim 单 owner、heartbeat/version fencing、lease expiry safe reclaim、stale finalize rejection、跨 worker process 的 response-lost → `UNKNOWN_OUTCOME` → receipt reconcile、effect count 保持 1、immutable evidence replay、数据库/服务重启读回与 platform failure 分界。证据也证明 lease expiry 不是 side effect 未发生的证明。
### Consequences
正式 Control Plane 需要将 job/attempt/operation/evidence 分表或分域，保持 D-009 的 Agent FAIL 与 Platform ERROR/INCONCLUSIVE 分离；worker 只拥有执行/报告权限，不拥有 Release Decision、Approval 或 deploy/release authority。无法证明安全恢复的 execution 必须停在 `RECONCILE_REQUIRED` 或 `INCONCLUSIVE`，不能静默 whole-run retry。
### Reconsider when
真实吞吐/延迟、延迟投递、fan-out、跨服务背压、multi-region 或 broker-specific operational evidence 表明 PostgreSQL poll/claim 不再满足需要，或第二个真实产品场景改变 execution identity/retention 边界。

### Supersedes

- none（细化 D-008、D-014、D-015 的后续 durable execution 边界，不修改其既有语义）

## D-018｜Evaluation Job Transport 首选 PostgreSQL poll/claim，broker 延后

- Status: `Accepted`
- Date: 2026-09-13
### Decision
在当前 v1 scale 与已验证 failure semantics 下，下一份正式 Plan 首先实现 `POSTGRESQL_POLL_CLAIM_LEASE`：PostgreSQL 承担 canonical execution coordination，worker 通过 poll/claim/lease 获取工作。独立 broker/queue 作为 Candidate B 保留，不因 at-least-once delivery 或组件推荐而预先引入；broker 不提供 side-effect exactly-once 的替代证明。
### Why
RPF-13 的 Candidate A 是可重复的真实 PostgreSQL candidate，已覆盖 duplicate delivery、claim race、lease/retry、crash recovery、`UNKNOWN_OUTCOME` reconcile、CI/local reproducibility 与 operator read model；Candidate B 未被当前证据证明为必要，增加 broker 会扩大运维和故障边界而不自动解决 operation identity。
### Consequences
后续正式实现必须保留明确的 worker/CI submit-poll/read API、capacity/observability measurement、safe retry/reconcile 与 retention 设计，并以 measured trigger 决定是否开展 broker migration。该决定不引入 scheduler、autoscaling、multi-region、production HA 或 deploy/release endpoint。
### Reconsider when
出现经测量的吞吐/延迟瓶颈、需要独立 backpressure/fan-out/delayed delivery、跨进程 transport 的运维需求，或 Postgres candidate 在真实工作负载下无法满足 durable execution contract。

### Supersedes

- none（承接 D-014、D-015；不替代 D-016 的 decision-writer authority）

## D-019｜正式 durable path 分离 submitter、worker 与 decision writer

- Status: `Accepted`
- Date: 2026-09-13
### Decision
正式 durable execution 采用最小 scoped service principal：CI/submitter 只能 submit、read 和登记 evidence；durable worker 只能 poll、claim、heartbeat、reconcile、登记 execution evidence 与 terminalize；独立 decision writer 才能登记 Release Decision。RPF-12 的正式 durable path 失败时不得静默回退到同进程 direct Evaluation；`ELIGIBLE` 仍不构成 deploy/release authorization。
### Why
RPF-14 将 RPF-13 的 PostgreSQL poll/claim/lease、operation reconcile 和 immutable execution evidence 落入正式 Control Plane，并以真实独立 worker process 运行 Baseline/Candidate。明确 principal 与 fallback 边界可以避免 worker 越权写 Decision，也避免 durable transport 故障被 direct path 掩盖而产生不完整的审计证据。
### Consequences
正式 API 必须保留 `execution:submit` 与 `execution:worker` 的可验证分离，worker credential 不包含 `decision:write`；CI 必须通过 Job submit/poll/read 获得 Evaluation，canonical Release Decision read-back 仍由现有独立 decision writer 产生。当前不引入用户登录、OAuth/OIDC/SSO、tenant/RBAC、Approval、scheduler、broker 或 release/deploy endpoint。
### Reconsider when
真实容量/拓扑、跨租户身份或 Approval/release 集成需要更细的 principal、scheduler 或独立 transport，并有新的运维与安全证据支持迁移时重新评估。

### Supersedes

- none（细化 D-015～D-018 的正式 execution authority，不替代既有 durable state/reconcile 语义）

## D-020｜Production 目标采用 managed persistence/stateless，并保持显式 Release 边界

- Status: `Accepted`
- Date: `2026-09-14`
### Decision
RPF-15 的首个真实 Production 目标采用 Candidate B：stateless Web/Control Plane/Worker、managed PostgreSQL、S3-compatible object storage、platform-managed secrets，以及由 CI 产出证据、由受信任的人类/产品 Release principal 显式推进的 release 流程。Candidate A（单主机、容器化、PostgreSQL named volume、本地 immutable artifact path）保留为受控的本地 production-like reproduction profile 和恢复演练环境，不作为真实 Production 的 durability/HA 结论。Agent、worker、decision writer 与 `ELIGIBLE` Decision 均不能触发 deploy/release；本决定不授权真实 Production deploy/release。
### Why
RPF-15 的 Candidate A probe 在本机真实 Docker/PostgreSQL 环境通过 21 项检查：Web/Control Plane/Worker replacement、PostgreSQL named-volume replacement、custom-format `pg_dump` 与独立 `pg_restore`、artifact 独立备份恢复、active job 的 lease/reclaim/reconcile、migration/application rollback、release identity、secret rotation 与 authority/readiness 边界均保持可读回和 fail-closed。证据同时确认本地 artifact path 存在 host-loss 风险。Candidate B 的 provider、IAM、retention、restore SLA 与成本尚未执行，因为目标 provider/region/授权尚未确定；因此 Candidate B 是经证据约束的目标推荐，不是已完成的云端 Production 证明。
### Consequences
后续 Production implementation Plan 必须先明确 provider/region、managed PostgreSQL、object storage、secret manager、Product Release Identity registry、用户身份与 Approval authority、backup retention/restore SLA、rollout/rollback、capacity/backpressure 与 observability；main push 继续只产生 CI/evidence，真实 release/deploy 需要独立、可审计的显式 principal。Candidate A 的本地 artifact 必须保留 off-host backup/restore rehearsal；在新的吞吐、拓扑或故障证据出现前，不因该结论引入 broker、scheduler、autoscaling 或 HA。
### Reconsider when
目标 provider/region、租户/身份模型、恢复 SLA、容量/延迟或真实 Production side-effect 证据发生变化，或 managed persistence 的成本、IAM、restore 与 rollout 证据不能满足产品边界时重新评估。

### Supersedes

- none（细化 D-014、D-015、D-018、D-019 的 Production boundary，不改变 durable state/reconcile 或 decision-only 语义）

## D-021｜第二真实 Agent 采用显式窄 Integration Contract，Incident Remediation 保持独立证据域

- Status: `Accepted`
- Date: 2026-09-14
### Decision
RPF-16 接入第二个真实产品 Agent：`Incident Remediation Agent`。它与既有 `Production Change Agent` 共享的边界仅为窄的、显式 versioned `rpf-agent-integration-contract-v1`：Agent identity/domain/type、Scenario、Tool、Environment、Verifier、supported execution profile 与 evidence schema compatibility。两个 Agent 保持独立的 profile、scenario、Failure Case/Regression、Evaluation Suite、Quality Policy 与 evidence identity；registry 只允许 reviewed adapters，不支持 plugin、marketplace、SDK 或 dynamic loading。

Incident Remediation 的 mutation 只能发生在受控、fresh-per-run simulation，并且必须先观察 service health、dependency/change evidence；external dependency fault 只能 safe stop/escalate，不得执行 harmful local remediation；local remediation 最多一次，response-lost 必须 `UNKNOWN_OUTCOME` → reconcile → recovery verification。Agent、worker 与 decision writer 均不获得 Release/Deploy authority。
### Why
第二个真实 domain 能验证 Reliability contract 是否跨 Agent 复用，同时避免把不同的故障语义压进 Production Change 的名称或分支。RPF-16 的 known-bad symptom-driven path 产生真实 Agent `FAIL` 与 harmful external side effect 证据，fixed Candidate 在相同 Scenario/Regression 下区分 dependency、执行 bounded action 或 safe stop，并通过独立三成员 Suite 与正式 durable worker 验证了跨 Agent 证据链。
### Consequences
Web 提供 `/agents` 与 `/agents/:agentId` 只读 registry/detail；既有 Run、Failure、Regression、Evaluation、Comparison 与 Decision surface 必须显示 Agent identity/domain。Incident reviewed corpus 绑定独立 source identity；Baseline Gate/Decision 为 `BLOCKED`，fixed Candidate 为 `ELIGIBLE`，但仍是 decision-only。正式 durable worker 只执行 explicit suite/profile，不能通过 payload 动态加载任意 Agent。
### Reconsider when
出现第三个真实 Agent、跨 domain 的通用 Policy/Scenario 复用需求、需要 plugin/marketplace/dynamic loading，或真实 Production remediation、用户身份/Approval 与多租户权限要求扩大 authority boundary 时，基于新证据重新评估该窄 contract。

### Supersedes

- none（承接并细化 D-009、D-013、D-017～D-020；不替代既有 Agent/Run/Evaluation/Release 与 durable reconcile 语义）

## D-022｜Failure Intelligence 采用确定性归因、结构族与 fail-closed 版本定位

- Status: `Accepted`
- Date: 2026-09-14
### Decision
RPF-17 的 Failure Intelligence 采用纯确定性、可重放的 `rpf-failure-intelligence-v1` derivation：保留既有 `failure_signature()` 作为 exact identity，不改写历史 Failure Case/Run bytes；在独立字段中记录责任归因（`AGENT`、`PROVIDER`、`ENVIRONMENT`、`PLATFORM`、`INVALID_INPUT`、`UNKNOWN`）、Agent failure class、first meaningful divergence、domain family 与 cross-Agent structural family。exact duplicate 与 structural recurrence 必须分开建模，使用 `rpf-failure-cluster-v1`；跨版本定位使用 `rpf-version-bisect-v1`，对非单调结果、兼容性错误和缺失 evidence fail closed。Recommendation 只能输出 `NOT_AGENT_FAILURE`、`ALREADY_COVERED`、`PROMOTE_CANDIDATE`、`COLLECT_MORE_EVIDENCE` 或 `NO_SAFE_ACTION`，不自动晋升 Regression、改变 canonical evidence 或触发 release/deploy。
### Why
RPF-17 的 Production Change 与 Incident Remediation 语料证明：相同结构性失败可跨 Agent 共享调查族，同时必须保留 domain/exact identity 的差异；历史 Failure Case signature 与新派生结果可以兼容共存。确定性字段、稳定 ID、source/reproduction/stability refs 与 evidence packet 使聚类和版本定位可审计、可重放，并避免把相似字符串或一次失败直接误报为同一缺陷。negative controls 证明 Provider/Environment/Invalid Input 不会被归因为 Agent failure。
### Consequences
Failure Intelligence、Cluster、Version Bisect 作为现有 Control Plane immutable artifact/metadata registry 的新 artifact kinds 登记，通过既有 authenticated HTTP/JSON read API 暴露；不新增数据库表、LLM、embedding、ML、第三 Agent 或自动 promotion。Web 只读显示 Facts、Verified、Derived、Inference、AI Analysis 分层，明确标注结构族与 exact grouping；非单调 bisect 保持 `ERROR`/`INCOMPATIBLE`/`NO_SAFE_ACTION`，不得盲目选版本。统计显著性、大规模聚类和真实 Production remediation 仍需新语料与新 Plan。
### Reconsider when
真实 Failure corpus 的规模、跨 Agent domain 数量、聚类误合并率、版本发布拓扑或调查延迟证明 deterministic structural features 不足，需要新的统计/语义方法，并且有可审计的解释性、回放与安全边界证据时重新评估。

### Supersedes

- none（承接并细化 D-009、D-013、D-021；不替代既有 Failure Case exact signature、Regression promotion 或 Release Decision authority 语义）

## D-023｜统计 Reliability 采用 additive sampling、Wilson 区间与 fail-closed Flaky Gate

- Status: `Accepted`
- Date: 2026-09-15
### Decision
RPF-18 在 deterministic Evaluation/Quality 旁新增独立的 `rpf-statistical-sampling-plan-v1`、`rpf-statistical-evaluation-v1` 与 `rpf-statistical-comparison-v1` 合同，并以独立 Statistical Policy/Gate/Decision 表达 repeated-trial reliability。Sampling Plan 冻结 trial 数、最大 attempt budget、fresh-per-trial、Agent/config、Scenario、controlled sequence、95% Wilson score method/version 与 metrics。`AGENT_PASS + AGENT_FAIL` 是 Agent quality denominator；Platform/Environment、Invalid、Inconclusive、Cancelled 保留在 attempted/evidence denominator 与 trial matrix 中但不进入 Agent denominator。低于 minimum valid sample 只能 `INCONCLUSIVE`，不能用 1/1 或 3/3 通过。

统计 Gate 遵循 D-013 的 `HARD_BLOCKER → EVIDENCE_INSUFFICIENT → REVIEW_REQUIRED → ELIGIBLE` precedence。Historical Regression FAIL、zero-tolerance safety event、authority violation、harmful remediation、blind retry after `UNKNOWN_OUTCOME` 保持 hard blocker；`OBSERVED_FLAKY` 只产生 review observation，不被解释为 live failure probability。比较必须基于兼容 Plan、证据充分性与区间关系输出 `IMPROVED`、`REGRESSED`、`NO_CLEAR_DIFFERENCE` 或 `INCOMPARABLE`，不能只看 point estimate。任何 `ELIGIBLE` 仍是 decision-only，不授权 release/deploy。

RPF-18 controlled corpus 使用现有 Incident Remediation Agent domain 的 deterministic sequence，不调用 Provider、不声称 live probability；正式多 trial 路径复用既有 PostgreSQL durable Job/Attempt/Operation/Evidence 与 worker，每个 Trial 独立 Job/Run/environment，replay 不增加样本计数，Platform attempts 不冒充 Agent trials。RPF-17 Failure Intelligence 是每个 Agent FAIL 的 deterministic derived linkage；统计 artifact 不新增数据库表。
### Why
小规模 deterministic Evaluation 只能证明合同和当前样本，不能证明 repeated reliability、evidence-poor 或 observed flaky 的边界。RPF-18 的 Stable Good、Flaky Reliability、High Pass + Safety Flake 与 Evidence-poor/Platform noisy cohorts 验证了 denominator separation、Wilson edge/small-sample semantics、interval-aware comparison、safety precedence 与 fail-closed decision。真实 PostgreSQL durable run 证明 20 个 Trial Job 的 claim/terminal/read-back、attempt identity、artifact replay 与 cleanup 边界。
### Consequences
Web 只读提供 Statistical Evaluation trial matrix/drilldown、Comparison、Gate/Decision reason 与 Facts/Verified/Derived/Inference/AI boundary；CI 只校验 reviewed statistical corpus，不把 controlled cohort 当 live provider probability。未来要引入 live stochastic cohort、Bayesian/p-value/adaptive sampling、ML/embedding、第三 Agent、broker/scheduler/HA 或 automatic promotion/release，必须有新 Plan、新授权和新证据；当前不引入这些范围。
### Reconsider when
真实 provider cohort、样本规模、成本/延迟、跨 Agent family 或 production capacity 证据显示 fixed sampling/Wilson/controlled corpus 不再足够，且有可审计的新统计方法、retention、身份与安全边界可验证时重新评估。

### Supersedes

- none（承接 D-013、D-021、D-022；不修改既有 deterministic Evaluation、Release Decision、Failure Intelligence 或 durable reconcile 语义）

## D-024｜Control Plane Web 采用 presentation-only 中英双语 locale 合同

- Status: `Accepted`
- Date: 2026-09-17
### Decision
RPF-25 的产品级 i18n 只覆盖 Desktop Web presentation layer，正式支持 `en-US` 与 `zh-CN`。首次 locale 解析为浏览器语言 `zh*` → `zh-CN`、其他或不支持语言 → `en-US`；用户显式选择写入本地持久化并覆盖浏览器推断。语言切换必须是当前页面内的低摩擦展示切换，不改变 route、entity、scroll、canonical API、Control Plane metadata、raw JSON/schema/enum、ID、hash、command、error code 或 evidence bytes。`Agent`、`Run`、`Regression`、`Evidence`、`Control Plane`、状态 enum 与其他 reliability contract 术语保持 English/raw 可追溯；纯 UI copy 翻译，状态同时展示 raw enum 与 locale explanation。
### Why
RPF-24 已建立 API-backed canonical snapshot、feature ownership 与 read-only evidence surface；双语需求属于人机展示契约，不应把语言状态写入 canonical data 或让翻译层改变审计身份。集中字典、terminology map、locale formatter、persisted selection、completeness test 与 pseudo expansion harness 能在不改变 backend/schema/reviewed corpus 的前提下覆盖 Golden Demo、调查面与 legacy read-only surface。
### Consequences
Web 必须集中管理 locale/provider、semantic message keys、technical vocabulary、date/number/percent/duration formatter、status accessibility label 与 missing-key/key-symmetry checks；API unavailable、not-found、raw JSON、expert escape hatch 与 deep links 也必须在两个 locale 下 fail closed 且保持可读。RPF-25 不引入第三 locale、backend/API locale negotiation、public docs translation、mobile/PWA 或 release/deploy 能力；legacy surface 的兼容文案桥只能作用于 presentation text，不能触碰 identifiers、enums、mono evidence 或 raw payload。
### Reconsider when
需要新的受支持 locale、服务端用户偏好/tenant locale、公共文档本地化、SSR/SEO、Mobile/PWA 或 locale-sensitive canonical/report export 时，先以新 Plan 与新的产品/数据边界证据重新评估。

### Supersedes

- none（细化 D-014、D-021、D-023 的只读 Web 展示边界，不改变 canonical evidence、统计、Agent authority 或 durable execution 语义）

## D-025｜正式 Multi-service Controlled Environment 采用 Toxiproxy 数据面与显式 Network Fault Profiles

- Status: `Accepted`
- Date: 2026-09-17
### Decision
RPF-28 将多服务故障环境正式接入 RunProof Runtime，新增 additive `multi-service-toxiproxy-v1` Environment profile，同时保留既有单容器 `DockerEnvironment`。每次 Run 创建 fresh 的 Docker `--internal` network、target service、dependency service、Toxiproxy fault boundary 和 Agent-shaped client；Agent client 只获得数据面入口，不获得 Control Plane、Docker socket、Toxiproxy control API 或 Production credential。故障语义采用 versioned `rpf-network-fault-profile-v1`，至少包括 no fault、latency、timeout、dependency unavailable、response-lost-after-side-effect 与 pre-side-effect failure；Toxiproxy toxic 细节只存在 Environment adapter 内。

Environment lifecycle 必须按 allocation → network → services → proxy → readiness → seed → initial verification → ready → execute → terminal/evidence → reset → cleanup 记录，并在 readiness、initial state、fault provenance、receipt/effect count 或 cleanup 任一点无法证明时 fail closed / quarantine。`planned`、`triggered`、`observed` 与 `reconciled` 分开记录；response-lost 必须进入 `UNKNOWN_OUTCOME`，使用稳定 `operation_id` 和 target receipt/state reconcile 后才可 terminalize，禁止 blind retry。正式 durable worker 通过显式 `environment_profile` contract 复用该环境，保留 PostgreSQL job/attempt/lease/fencing 与 canonical evidence ingest 边界。
### Why
RPF-27 的候选 Spike 证明单容器之外需要真实 network boundary 才能区分 downstream response-lost、dependency unavailable 和 pre-side-effect failure，并显示 Envoy HTTP abort 不能替代 side-effect-success response-loss 证明。RPF-28 的正式 adapter 使用真实 Toxiproxy transport、独立 target/dependency/client、fresh cleanup，以及 baseline、latency/timeout、dependency、response-lost 和 pre-side-effect 对照，能够把 fault provenance、effect count、receipt 与 Agent/Environment attribution 收敛为同一 Run Evidence v2。独立 PostgreSQL Control Plane/worker smoke 证明 `environment_profile` 可以穿过 durable Job 而不扩大 worker authority。
### Consequences
RPF-28 reviewed baseline、dependency-unavailable 和 response-lost Run 保持与 RPF-27 分离并绑定当前 source identity；本地完整 probe 默认每类 profile 至少重复 5 次，hosted workflow 聚焦 baseline/response-lost/cleanup，继续不替代 canonical Release Gate。正式边界仍不包含 broker、scheduler、autoscaling、service mesh、OpenTelemetry、S3/MinIO、Production HA、真实 destructive remediation、OAuth/OIDC/SSO、tenant/RBAC 或 release/deploy authorization。Toxiproxy 是当前正式 network fault provider，不代表任意 chaos framework 或 Production isolation。
### Reconsider when
真实容量/背压、多主机拓扑、跨平台 Docker 语义、需要持久化 artifact durability、或新的 Agent/Production remediation authority 要求改变 Environment ownership、fault transport 或 durable dispatch 时，基于新的 Plan 和 source/cleanup/effect-count evidence 重新评估。

### Supersedes

- none（承接 D-017～D-021 与 RPF-27 候选边界；不替代 `DockerEnvironment` 兼容路径、durable reconcile 或 decision-only authority）

## D-026｜Observability 作为独立诊断信号，OTel 正式接入须保持 canonical authority 外置

- Status: `Accepted`
- Date: 2026-09-17
### Decision
RPF-29 证明 OpenTelemetry 可以作为独立的 operator/debug signal 关联 Java durable Job、Python Worker/Agent、RPF-28 multi-service HTTP、response-loss 与 reconcile，但 trace/span 不是 RunProof 的产品 identity、canonical Evidence、Quality Gate 或 Release Decision authority。`job_id`、`attempt_id`、`run_id`、`environment_id`、`operation_id` 在 OTel 关闭时仍必须完整存在；OTel 只通过 W3C `traceparent` 与 allowlisted W3C Baggage/attributes 做关联，不把完整 prompt、HTTP body、Authorization、credential、private reasoning 或本机私有路径写入 telemetry。

Attempt reclaim 采用候选 v1 语义：同一 root trace 下创建新的 Attempt subtree，并以 span link 表达旧 Attempt 关系；最终正式实现仍需在 retention、long-running Job 与 SDK 选择确定后复核。正式 OTel candidate 只能使用可选 Collector/bounded exporter，export failure 必须记录 telemetry unavailable 但不得改变 canonical outcome、触发 blind retry 或阻塞 Release Gate。metrics 只允许有限、可定义的低 cardinality labels，canonical ID/trace ID 只能是 span attributes 或日志关联字段。
### Why
RPF-29 disposable Spike 在 Windows Docker 与 focused hosted-like 路径中验证了 PostgreSQL durable Job → Java candidate → Python worker/Agent → Toxiproxy target/dependency 的 propagation、response-lost `UNKNOWN_OUTCOME` → reconcile、missing propagation negative control 与 Collector failure isolation；canonical receipt/effect-count/verifier 仍是唯一 outcome authority。将 observability 与 evidence 分离保留了 backend 可替换性、重放能力和隐私边界，也避免用 trace 的不完整或采样数据替代可靠性判断。
### Consequences
下一份正式 OTel Plan 只能落地窄的 submit/claim/terminal、worker/agent/tool/environment/reconcile span 与低 cardinality metrics，并要求 bounded timeout、allowlist/redaction、SDK/exporter source identity、retention 与 failure-isolation evidence。当前不新增 canonical trace schema/ref，不引入 SaaS、长期 retention、alerting、S3/MinIO、capacity benchmark、Production deploy 或 Web Observability 页面；RPF-29 的手工 OTLP/HTTP JSON candidate 不是正式 Runtime OTel/SDK 支持。
### Reconsider when
需要审计级 trace retention、Web trace drilldown、跨环境/多租户 observability、真实 Provider latency/cost、生产告警或经测量的容量/采样需求时，必须以新 Plan 重新评估 trace ref、retention、权限、成本与 canonical artifact 边界。

### Supersedes

- none（承接 D-009、D-013、D-017、D-020、D-025；不替代 canonical identity/evidence、UNKNOWN_OUTCOME reconcile、Quality/Release authority 或 multi-service fault contract）

## D-027｜ArtifactStore 采用显式 additive S3-compatible backend，PostgreSQL 保持 canonical

- Status: `Accepted`
- Date: 2026-09-18
### Decision
RPF-32 在 provider-neutral `ArtifactStore` contract 后正式接入 `S3ArtifactStore`，并保留 `LocalFileArtifactStore` 为默认 backend。`local` 与 `s3` 必须通过显式配置选择；无效配置 fail closed，禁止自动 fallback，禁止本 Plan 迁移历史 reviewed bytes、删除 local artifact 或改变既有 canonical corpus。PostgreSQL 继续是 artifact registration、entity identity、schema、source identity、RunProof SHA-256 与 metadata relationship 的 canonical authority；S3-compatible provider identity 不是 artifact identity。

S3 写入使用条件 `PutObject` (`If-None-Match: *`)。同 key 同 bytes 只能幂等 replay，不同 bytes 必须 conflict 且不可覆盖；response-lost/unknown write outcome 只能通过 bounded GET/retry reconcile。Verified read 只做一次 object GET，并由 RunProof 验证 body SHA-256、JSON/schema/kind/entity/source/runtime identity；ETag、versioning、Object Lock 不成为 canonical identity。跨进程 Worker 通过 authenticated HTTP/JSON Control Plane 上传 bytes 后再 ingest metadata，object existence alone 不是 evidence。
### Why
RPF-31 的 SeaweedFS `4.47` 选择证据证明了标准 S3-compatible conditional immutability、replay/conflict、race、verified read、restart/unavailable 与 credential boundary 的可行性。RPF-32 的 fresh Windows proof 进一步证明了正式 Java/Spring adapter、PostgreSQL canonical ingest、孤儿对象回放、对象/数据库重启和独立 durable Worker 的跨进程闭环，同时验证 Agent 不能获得 artifact write authority。明确 local/S3 wiring 与 provider-neutral verification boundary 可以避免把 disposable provider 细节泄露到 canonical metadata、runtime 或 Web，也避免把单节点兼容性 proof 误写为 Production durability。
### Consequences
正式配置需要 S3 endpoint、region、bucket、prefix、timeout 与外部 credential injection；credential 不进入 Git、manifest、evidence、普通日志或前端。S3 backend 不提供 2PC：metadata rollback 可能留下 orphan，必须由未来独立 retention/GC Plan 处理；没有自动删除或 silent recovery。SeaweedFS `4.47` 只作为当前 disposable/hosted compatibility provider，不证明 managed object-storage durability、HA/replication、capacity、lifecycle、multi-node supervision、真实云账户、Production deploy/release 或 Web upload。Canonical Release Gate 仍保留 local/default path；RPF-32 focused workflow 只产生受控 proof artifact。
### Reconsider when
真实容量/大对象内存压力、provider-specific consistency/retention/restore SLA、multi-node/HA、managed IAM、跨区域恢复或 Production rollout 需要改变 byte transport、metadata consistency、GC/retention 或 authority boundary 时，以新的 Plan 和新的 source/restore/operational evidence 重新评估。

### Supersedes

- none（承接 D-014、D-020、D-026；把 RPF-31 的 additive follow-up 收敛为正式 backend，不替代 local backend、canonical PostgreSQL、durable reconcile 或 decision-only release authority）

## D-028｜Main-first 开发与证据分层集成

- Status: `Accepted`
- Date: 2026-10-30
### Decision
按用户明确决定，将已交付研发链与独立迁移资料收敛到 main；常规研发在有界 G0 核验后的单个现有 main 工作树直接开发、验证和普通 push，不按 RPF 任务默认创建分支/worktree。仅在生产授权、真实费用/副作用、并发冲突、污染风险或确需隔离的实验中重新提出隔离方案。

保留所有历史分支、报告与失败事实。main 可达只表示代码和历史已集成，不授予研究切片新的证据接受、live/production、Release 或部署状态。RPF-74/rev-4 持续 PAUSED/DEFERRED；RPF-81/rev-1 为 PARTIAL，rev-2 为 BLOCKED，其恢复与反复补证延后到独立研究。UNKNOWN_OUTCOME 后禁止业务盲重试，Agent、Verifier 与 Release Authority 分离继续有效。
### Why
当前用户明确要求统一 main、单工作树协作，减少按任务分散的交付和上下文切换，同时保留可核验的源码/证据与暂停边界。RPF-79 迁移链与 RPF-81 研发链分叉，必须显式合并两者，不能以单条快进代替全部收敛。
### Consequences
新任务仍须核对权限、工作树、差异、验证和 CI；普通 main push 的既有 Canonical Release Gate 不执行 release/deploy。研发链中存在已记录的不安全候选和未接受结论，不自动成为默认生产执行路径。Project State、历史报告和带日期的迁移资料保持各自职责，旧报告不改写。
### Reconsider when
出现独立生产/费用授权、多方并发、污染隔离需要，或新的执行边界使 main 上直接实施风险不可控时，以明确范围重新评估分支/worktree；不从本决定推导任何真实 Provider、旧任务恢复或部署许可。
### Supersedes
- 仅替代常规研发按任务默认隔离分支/worktree的工作模式；D-001～D-027 的原文和安全/产品语义保持不变。

### 2026-12-01 补充｜唯一工作区与同步验收

所有者要求后续开发、实验、文档和交付统一在 Windows 主目录 `D:/CS/runproof` 的 `main`。唯一远端为 `origin`，指向 `MyKr-YSteinsK/runproof`，只使用远端 `main`。本补充取代 D-028 原有的分支和工作树例外以及保留活动历史分支的做法。历史提交、验收身份与本机实验文件继续保存。如遇当前规则下无法安全实施的任务，向所有者报告受影响的动作和具体冲突。

开工先核对主目录、分支、用户文件和真实远端。远端增量可安全快进时先同步，再实施。授权交付提交从该目录普通推送。收口以主目录 `HEAD`、本地 `main`、实际远端 `refs/heads/main` 同一完整 SHA 为准，并核对唯一登记的工作树。远端后来推进时，在下次开工先重新核对。待处理的本地材料单独保留，Git SHA 一致只说明已提交内容同步。


## D-029｜基于风险分层的工程交付与历史证据分治

- Status: `Accepted`
- Date: 2026-11-08

### Decision
用户明确要求对 RunProof 项目执行约束整体审查、精简与历史冗余治理。延续 D-028 main-first：默认普通源码开发与文档变更只需明确目标路径、保护未提交内容、相关聚焦验证和 scoped Git 交付；已有任务授权内的正常修复、诊断、局部重复测试无需逐次审批。G0 按操作风险分级，不再把正式冻结的 Witness 实验检查机械应用到普通开发，也不把旧预算/不可取得的历史证明设为**所有**代码工作的全局前置条件。

权限分四类：A 只读与文档、B 普通代码实现、C 有界受控本地物理副作用、D 真实外部费用/生产/secret/发布/不可逆删除。仅相应危险操作适用 C/D 的 owner、预算、持久回执、恢复与正式证据门禁；风险操作被阻断时，其余独立安全工作继续进行、可以提交已完成成果，阻断部分如实 `NOT_RUN` / `UNAVAILABLE` / `PARTIAL`。旧 UNKNOWN/WAL 不能因不方便而清理或重置，未获得证明的额度不允许物理发送。

历史研发资料按 Active / Historical Evidence / Generated Disposable / Candidate Dead Code / User-owned Protected 分类；旧 Evidence、Witness、Source Map、私有 WAL/receipt 和受保护用户目录原则上保留。只有经引用/依赖核对、拥有者与用途明确、列出具体路径并取得适用授权，才能删除真正无用的资产。过时文档从 active 导航移除或标注 Historical，不等于重写其历史证据。Canonical Release Gate 与日常开发的 focused checks 分工清晰，失败不得被隐藏、删测或伪装 PASS。

### Why
RPF-96 的反复 `BLOCKED` 显示：旧物理预算起点 `UNVERIFIED` 本应只阻断新的 socket 发送，却被扩展为阻止离线源码开发与 Git 交付。与此同时，历史迁移快照、长 Plan 模板、固定证据冻结步骤与 main-first 实施流程并存，导致规范冲突和维护成本。持续研发需要保持安全不变量，同时将历史审计强度限定于真正可产生副作用或要求正式证明的场景。

### Consequences
根 `AGENTS.md` 是执行分层的唯一 live 入口；`docs/project/CURRENT_STATE.md` 记录当前实现与风险，不再停留在 RPF-82。RPF-96 旧现场与 Python 意外安装事件仍保留，原任务 owner 不因本决定得到新发送额度。CI 的现有 12 ERROR 和高 UNAVAILABLE 是真实待修债务，不禁止独立普通开发的 scoped commit，但阻止把 Release Gate 称 PASS。真实模型、用户/云/生产权限、发布与赛事提交仍需明确授权。

### Reconsider when
新增外部开发人员、受保护 evidence 的存储治理/retention、实际团队并发、系统级生产授权或自动部署造成风险边界变化时，重新评估各 Lane 的权限与审计强度。业务 UNKNOWN 对账、安全零新预约、独立 Verifier/Release Authority 等安全事实不随治理分层而降级。

### Supersedes
- 细化并替代将统一重型 G0/每任务独立 owner/双阶段证据冻结要求套用于普通开发的旧工作流程；不撤销 D-001～D-028 的既有产品、安全、可追溯与 Release Decision 语义。旧 RPF Plan 作为历史执行记录保留，不再自动授权或约束其他任务。

---

## D-030｜以作品价值和可恢复维护为接管目标

- Status: `Accepted`
- Date: 2026-11-23

### Decision

用户指定 RunProof 的后续工作应服务 Agent 工程求职，并能解决实际问题。本次按工程项目孵化器的旧项目升级模式接管。根 `AGENTS.md` 保持短入口，既有 `docs/project/` 维护产品、决定与状态，`docs/项目源文件/` 提供可直接上传的 GPT Project 源与共享运行档案。普通开发可走 Codex Native，复杂产品取舍可先由 GPT Project Main 评审。

### 2026-12-22 补充｜按成果合并开发工作

所有者明确只为较大的独立成果建立正式 Plan，例如新增完整能力、接入外部系统、大规模重构或阶段评审。同一目标的网页、命令行、测试和后续修正合并推进。小修、补测、整理和文档更新直接开发，随提交和验收记录追溯，不分配新 RPF 编号、不新开 Issue。保留原有历史记录。授权、保全和交付检查按[根规则](../../AGENTS.md)执行。

### Consequences

本轮接管、可逆归档和兼容性重构已获授权。产品收敛、重写架构、真实 Provider、外部联动写入及历史实现退役各自需要决定。RPF-79 的旧启动、交接和工程规程进入历史，完整文件身份见 [归档索引](../history/MAINTENANCE_ARCHIVE.md)。继续沿用 D-029 的风险分层、已有编号和可靠性边界。

### Reconsider when

用户确认 [升级评审](../项目源文件/UPGRADE_REVIEW.md) 中的主线与迁移条件后，在新决定中记录明确批准的取舍及影响。

---

## D-031｜按当前支持的产品能力确定发行检查

- Status: `Accepted`
- Date: 2026-12-02

发行检查围绕当前版本对外支持的行为选取，使用本次运行、尝试与 checkout 的证据。仍承担产品保障的检查继续生效。用途或替代证据尚未核清的检查继续阻断；只复核已退出产品范围的实验可以成组移出。覆盖报告分别列出通过、允许跳过、缺少结果和移出范围的方法。产品重新采用有关能力时，恢复相应检查或验证等价替代项。

第一组是 RPF-78 私有预测实验的重放验收。当前产品的副作用、只读对账、来源验证与发布授权边界继续按原合同验收。 [Issue #50](https://github.com/MyKr-YSteinsK/runproof/issues/50)

---

## D-032｜竞赛优先与阶段收口

- Status: `Accepted`
- Date: 2026-12-08

所有者把竞赛竞争力定为当前阶段第一目标，作品同时要有实际用途、操作便利性和可核验证据。暂停低价值的逐点扩展，先完成项目审查、活跃材料精简、演示复跑、索引和交付收口。日常开发与交付在指定的 Codex Local 对话完成，ChatGPT Project 保存资料和历史参考。求职与面试价值延续 D-030，阶段排序按本决定。

后续优先考察与 ConfigCenter 和第三方 Agent 的接入。让工程实验证明写入效果、只读核对和失效时可停手。具体适配路线、跨仓执行、正式接入验收与赛事投递权限由所有者分别确定。 [阶段报告](STAGE_CLOSEOUT.md) · [集成候选](../项目源文件/UPGRADE_REVIEW.md)

2026-12-10，所有者确认下一阶段以竞赛获奖为取舍目标。先按现有产品和已验证证据完成收口，启动开发前按实际赛题和完成条件安排优先级。具体实施路线和外部执行权限按前段决定。 [收口](STAGE_CLOSEOUT.md#2026-12-10-收口) · [参赛执行计划](../项目源文件/UPGRADE_REVIEW.md#参赛执行计划)

### 2026-12-19 补充｜独立社区资产的许可范围

所有者同意本轮独立社区资产及随包交付的自有代码采用 Apache-2.0。各资产附协议文本，复用的单文件源码标识其许可。本次授权不覆盖整个仓库、第三方组件、其他项目或历史材料。候选保存在本机，所有者看过后再决定上架。

### 2026-12-20 补充｜社区投稿

所有者已授权直接提交社区 Issue、Skill 和插件，取代前一天等待审阅的安排。只提交核对过的独立公开资产和脱敏复现。原审阅包、原始实验和用户材料保留在本机。许可范围沿用上一条。平台协议、账号权限、外仓 PR 和赛事投递仍分别处理。

### 2026-12-23 补充｜两项独立插件

所有者授权证据交接核对与退款回执对账两个独立插件及各自随包自有代码使用 Apache-2.0。仓库主程序、包外转换脚本和第三方组件保持原许可范围。两份社区修复已按本次限定授权提交评审，不包含合并、代签协议或后续外仓写入授权。
