# RunProof 下一阶段升级评审

2026-12-08。竞赛竞争力优先已由所有者决定。以下实现路线按价值和风险排序，供下一阶段决定。当前开发、测试和权责以 [阶段报告](../project/STAGE_CLOSEOUT.md) 和 [项目合同](../project/PROJECT_BRIEF.md) 为准。

## 1. 服务什么人

维护带写入能力的 Agent 的工程师，要对一笔操作作三类决定。

- **能继续。** 能用相同的操作身份、独立读回和唯一收据证明写入发生，校验预期副作用后由 Controller 决定下一步。
- **确实没发生。** 具备可信的回滚或同等证据、确认保护范围内没有在途写入，再结束并说明依据。
- **必须交人。** 目标不可读、证据丢失或身份不符时停写。保留当时的观测，后续读回按独立时点呈现。

评委应能在三分钟内看清这个不同于传统答题式评测的价值。实际使用者还需要从原请求找回会话、保存证据、换目录独立复核，以及把确认的行为加入回归。当前这些核心能力已有 Reference 路线的可操作基础。 [离线让人体验](RUNBOOK.md#三分钟离线演练) · [实际能力](../project/CURRENT_STATE.md)

## 2. 能力取舍

| 路线 | 价值 | 成本或失去的能力 | 再评估条件 |
| --- | --- | --- | --- |
| 以 Reference 故障处置为入口，保留已有工程底座 | 现场启动短，能复核，同时还有独立工作流、回归和发行证据供追问。 | 两条演示要明确用途，维护者需要了解底座与展示的关系。 | 当前推荐。用一次受控联动和一次新用户走查收集真实成本。 |
| 全面简化成一个 Python 服务 | 少一套 Java/PostgreSQL 开发环境。 | durable worker、归档读取、跨进程执行与 canonical evidence 的替代都需证据，短期会挤占竞赛准备。 | 若实测新用户需要的核心能力被部署复杂度反复阻断，再列出等价合同和按阶段迁移的验收。 |
| 直接做多框架插件平台 | 能被多项目发现，可能产生更多适配案例。 | 权限隔离、模型版本、目标回执语义和框架行为分散，需要真实第二用例。 | 一个 ConfigCenter 用例和两个框架明确复用同一受限提议及核验合同，就有依据抽通用层。 |

## 3. 外部 Agent 接入

| 候选 | 当前证据 | 小规模验收 |
| --- | --- | --- |
| openJiuwen / JiuwenSwarm | RPF-95 在固定版使用真实 MCP 工具读取已有证据，范围限于已试的资源管理和只读工具。RPF-129 有固定回复 ReAct，RPF-132 有有限的历史模型请求。 | 若目标赛事需要 Jiuwen，先复用提议入口和现有证据；用正常与错误提议各覆盖一次 Controller 判定。 [集成入口](../../integrations/jiuwenswarm/README.md) · [RPF-132](../../spikes/rpf-132/RESULT.md) |
| LangGraph | 框架提供 checkpoint 与恢复机制。RunProof 仍按业务系统原状态、原 operation 和确定性验证器核对副作用。 | 用合成工具模拟调用中断后重开，检查编排恢复与业务写入身份。候选作为第二套框架整体对照。 [Persistence](https://docs.langchain.com/oss/python/langgraph/persistence) |
| MCP 工具接口 | 仓库已有历史 stdio 实证。工具 schema 提供可发现的输入和结果；工具的调用授权由宿主根据上下文决定。 | 先暴露受限的只读状态和文件验证；需要提交提议时用明确操作类型和业务范围，逐笔交由 Controller。 [MCP 工具规范](https://modelcontextprotocol.io/specification/2025-11-25/server/tools) |

首届 openJiuwen 大赛的公开资料提到应用场景、技术说明、部署材料和三分钟 DEMO。若以这一赛事为目标，核实本团队的阶段资格、指定框架与当期提交要求后再定。 [公开竞赛说明](https://bbs.huaweicloud.com/blogs/491289)

## 4. config-center 集成候选

本轮同时核对 ConfigCenter 的已推阶段提交 `74dd7ef0b5f7f9cca46ac4541138170ecc0dae08`。它支持按调用范围和请求号保存同事务回执，回执绑定写入意图 SHA。配置保存支持版本前提，回放能取回原响应。只读 `RollbackRecoveryCheck` 针对配置与开关回滚请求，用同一数据库快照区分匹配、缺失、请求不符与无效回执。配置写入的精确回执查询是联动要补的接口；现有公共读接口可查询状态、版本及历史。 [写入回执](https://github.com/MyKr-YSteinsK/config-center/blob/74dd7ef0b5f7f9cca46ac4541138170ecc0dae08/docs/project/WRITE_RECEIPTS.md) · [对方实测](https://github.com/MyKr-YSteinsK/config-center/actions/runs/47999893687)

**先用只读路径接通。** 对方新加的 Java 客户端已用打包服务验证初次读值、更新与缺失开关。RunProof 的 Python Runtime 可以走同一 HTTP 读取协议，给合成演示读取一个可选参数，绑定应用、环境、参数版本和请求结果。分别验收读到、更新、空值与服务不可用。参数只用于演示配置，不参与证明生成或写入裁决。 [ConfigCenter 集成说明](https://github.com/MyKr-YSteinsK/config-center/blob/74dd7ef0b5f7f9cca46ac4541138170ecc0dae08/docs/project/INTEGRATION.md)

**第一笔写入验收**是独立合成命名空间内的一次配置保存，指定 `expectedVersion`，制造提交后响应丢失。RunProof 绑定原 operation、请求号、应用、环境、键和意图摘要。Agent 提议，Controller 准入，ConfigCenter 保存业务状态与回执，Authority 只读核对对应回执和效果，verifier 对保存的证据重算结论。先用已证实的回滚核对工具及事务回执模型设计保存操作的只读查询，核对取证权限后再选择本地只读工具或服务 API。

| 观察到的结果 | 验收证据及处置 |
| --- | --- |
| 提交且丢回复 | 同一个请求和意图，只有一次版本增量、一张对应回执和一条操作记录；读回符合预期。复核路径不执行新的 POST。 |
| 已证实没有落账 | 只在受控执行器有事务闭合和可靠原状态时报告。验证恢复或切换中的缺回执情形会保持停写。 |
| 读回失败、缺回执或请求身份不符 | 给出未确认原因并交人。运行日志、版本、摘要出处和停止条件均可追踪。 |
| 错版本、同键不同意图、后续独立修改 | 可验证范围分别反映版本前提、意图绑定及事后状态变化，保持原操作的证据时点。 |

首轮通过后，再用同一核验方法评估 rollback、flag 及第二个框架。已有 ConfigCenter 单独测试的重放行为属于其自身合同。RunProof 处在 `UNKNOWN_OUTCOME` 时须沿用只读对账和人工边界。未知是否落账时的重试策略、跨仓运行许可和演示界面由范围评审定。公开或生产集成另验权限、部署和恢复。 [阶段清单](../project/STAGE_CLOSEOUT.md#下一阶段任务)

固定的上一版升级评审记录了此前的前提和候选，可按源码恢复。 [旧版评审](https://github.com/MyKr-YSteinsK/runproof/blob/888456c4bebf7145bdbcdce24b20f7f56ffdd129/docs/%E9%A1%B9%E7%9B%AE%E6%BA%90%E6%96%87%E4%BB%B6/UPGRADE_REVIEW.md)
