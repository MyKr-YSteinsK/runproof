# RunProof 当前状态

2026-12-09。维护阶段为 `Stabilization`，当前工作聚焦 Agent 接入、业务结果核对和证据交接。RPF-265 将 Reference Agent 的请求号提取、调查与原 Witness 配对和 JiuwenSwarm 注册准备合到一个命令。工作区为 `D:/CS/runproof` 的 `main`，远端为 `MyKr-YSteinsK/runproof` 的 `origin/main`。 [Issue #154](https://github.com/MyKr-YSteinsK/runproof/issues/154)

## 当前能做什么

| 场景 | 入口与结论 |
| --- | --- |
| 运行和核对已登记的 Agent | 生产变更和故障处置各有执行入口、场景、版本和核验规则。可按版本运行，或拿已审查的用例重查旧故障。 [命令行用法](../项目源文件/RUNBOOK.md#运行已登记的-agent) |
| 将 SDK 提议接到一次配置保存 | openJiuwen 使用固定模型回复记录保存提议。Controller 在原操作目录独占记录发送，再调用已批准的保存动作。回复丢失后按原目录恢复核验，第二次写入提议会被拦下。 [受控实跑](../项目源文件/RUNBOOK.md#用-openjiuwen-提议一次配置保存) |
| 核对并交接 ConfigCenter 的一次保存 | 只读采集可查专用 MySQL 和停写的合成 H2。网页和终端可读写同一份交接说明，以原请求号和固定文件摘要复核原件，加入补充快照后分别展示实际结论。 [操作入口](../项目源文件/RUNBOOK.md#核对一次-configcenter-保存) |
| 从第三方工具核对保存的证据 | JiuwenSwarm 的只读 MCP 核对 Reference Agent 的调查与原 Witness，也核对 ConfigCenter 的 v1 保存交接。两条准备命令都从已核验材料识别原请求，保存原字节并生成一份独立的注册项。 [Reference Agent](../项目源文件/RUNBOOK.md#用-jiuwenswarm-按请求号核对保存的证据) · [ConfigCenter](../项目源文件/RUNBOOK.md#用-jiuwenswarm-核对-configcenter-保存交接) |
| 调查实际工具副作用 | 本地 Reference Agent 使用受控 SQLite。会话时间线保留执行时的独立读回，可另存当前调查与原 Witness，按请求、会话、操作或收据号定位。可信摘要可核对文件身份，签发者未独立建立。可在无服务时核对本机保全材料。 [本地操作](../项目源文件/RUNBOOK.md#本地-reference-agent) · [离线复核](../项目源文件/RUNBOOK.md#核对收到的调查和原凭证) |
| 对照超时后的业务状态 | 在合成数据上用相同的超时对照三种结果。能证实提交时继续，能证实回滚时结束，证据不足时转人工。用独立进程按 SQLite、事件和匹配的源码核验。 [离线运行](../项目源文件/RUNBOOK.md#三分钟离线演练) · [已审查回放](../../demo/rpf-133/index.html) |
| 工程质量和回归 | Golden Demo 含有状态运行、失败调查、回归和只读发布判断。Java/Spring、PostgreSQL、Python 任务执行器与 Web 的链路各有证据。 [工程验证](../DEMO.zh-CN.md) · [当前检查范围](../../ci/runtime-product-coverage-scope.json) |

前一阶段的离线实跑、计时彩排及材料、ConfigCenter 只读配置实测和保全档案，沿用原索引。 [阶段报告](STAGE_CLOSEOUT.md) · [RPF-254 证据](COMPETITION_REHEARSAL.md) · [历史证据](../history/MAINTENANCE_ARCHIVE.md)

## 验收与交付

RPF-265 实现提交为 `985764c1537961486f733b61fabc66c3c744b15f`。准备命令校验调查和原凭证的可信摘要，并在两份文件都提供时核对它们来自同一次执行。它复用 ConfigCenter 的隔离目录和原件复制逻辑。只有调查时可准备条目供人工核对。实际命令、退出码和主线对账见 `.local/rpf-265/delivery.json`。 [实现提交](https://github.com/MyKr-YSteinsK/runproof/commit/985764c1537961486f733b61fabc66c3c744b15f)

- **本机验收。** 51 项聚焦测试通过。用 Edge 实际下载两组调查与原 Witness，关闭网页后核对。真实 JiuwenSwarm 与独立终端对照 4 组，包含仅调查和读回失败的正确配对。3 组错误在注册前被拒绝，换会话后旧请求无法读取新证据。原件字节与摘要相同，ConfigCenter 按原方式登记并复核通过，Provider 0。
- **产品 CI。** 实现提交的 541 项通过，含 353 项 Python、168 项 Web、13 项浏览器回归、6 项 Node 和 1 项旧归档验证。日志核对了实际提交、5 项新增回归和浏览器下载原件的准备结果。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48273215733/job/148196140464)
- **Canonical Gate。** 实现提交使用 `product-runtime/v33`。登记 1,319 项，必需 987 项，982 项通过、5 项允许跳过、0 缺项。已核对同一次运行、同次尝试和同一提交的日志与制品。 [Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48273215748/job/148196141040)

网页与终端交接见 `.local/rpf-260/delivery.json` 和 `.local/rpf-261/delivery.json`，Reference Agent 的 JiuwenSwarm 接入见 `.local/rpf-262/delivery.json`，ConfigCenter 合成保存和准备命令见 `.local/rpf-263/delivery.json` 和 `.local/rpf-264/delivery.json`。 [终端操作](../项目源文件/RUNBOOK.md#核对一次-configcenter-保存)

## 当前风险与下一阶段

原件和摘要需从可信渠道交接。终端已能同时核对 ConfigCenter 的原交接和补充快照，现有 JiuwenSwarm 条目各返回一次核验结果。下一批可复用终端比较逻辑，在一次只读调用中同时保留补件前后的结论，以及原保存版本和快照采集时版本。用错请求和错库的已保全样本验证拒绝路径。预查的命令与结果见 `.local/rpf-265/next-candidate.json`。跨仓的实际实例和写入范围由所有者确认。 [配置保存验收草案](../项目源文件/UPGRADE_REVIEW.md#configcenter-单笔配置保存的回执方案)

旧实验业务账本、WAL、Witness、源码映射和初赛封存件按各自身份保全。需要复核旧文件时先匹配原源码。RPF-74 的不确定效果后重试仍是必须避免的反例。 [历史与本机保全](../history/MAINTENANCE_ARCHIVE.md) · [文件恢复](../项目源文件/RUNBOOK.md#从本地-git-候选定位源码)
