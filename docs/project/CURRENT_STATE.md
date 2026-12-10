# RunProof 当前状态

2026-12-10。维护阶段为 `Stabilization`，当前工作聚焦业务结果核对、证据交接和第三方接入。工作区为 `D:/CS/runproof` 的 `main`，远端为 `MyKr-YSteinsK/runproof` 的 `origin/main`。

## 当前能做什么

| 场景 | 入口与结论 |
| --- | --- |
| 运行和核对已登记的 Agent | 生产变更和故障处置各有执行入口、场景、版本和核验规则。可按版本运行，或拿已审查的用例重查旧故障。 [命令行用法](../项目源文件/RUNBOOK.md#运行已登记的-agent) |
| 将 SDK 提议接到一次配置保存 | openJiuwen 使用固定模型回复记录保存提议。Controller 在原操作目录独占记录发送，再调用已批准的保存动作。回复丢失后按原目录恢复核验，第二次写入提议会被拦下。 [受控实跑](../项目源文件/RUNBOOK.md#用-openjiuwen-提议一次配置保存) |
| 核对并交接 ConfigCenter 的一次保存 | 只读采集可查专用 MySQL 和停写的合成 H2。网页可下载说明和指纹，网页、终端及只读 Agent 准备都能先核对说明文件字节，再按同一原请求复核原件和补件。 [操作入口](../项目源文件/RUNBOOK.md#核对一次-configcenter-保存) |
| 从第三方工具核对保存的证据 | JiuwenSwarm 可通过只读 MCP 核对 Reference Agent 的调查和原 Witness，或对照 ConfigCenter 的原交接与补件。两种原件都可准备为本机注册文件。普通 Python 或 Pydantic AI 可核对注册文件的可信指纹，再读取保存的证据，终端可显示中英处置。 [Reference Agent](../项目源文件/RUNBOOK.md#用-jiuwenswarm-按请求号核对保存的证据) · [ConfigCenter](../项目源文件/RUNBOOK.md#用-jiuwenswarm-核对-configcenter-保存交接) · [注册文件核验](../项目源文件/RUNBOOK.md#用-pydantic-ai-对照同一份保存证据) |
| 调查实际工具副作用 | 本地 Reference Agent 使用受控 SQLite。会话时间线保留执行时的独立读回，可另存当前调查与原 Witness，按请求、会话、操作或收据号定位。可信摘要可核对文件身份，签发者未独立建立。可在无服务时核对本机保全材料。 [本地操作](../项目源文件/RUNBOOK.md#本地-reference-agent) · [离线复核](../项目源文件/RUNBOOK.md#核对收到的调查和原凭证) |
| 对照超时后的业务状态 | 在合成数据上用相同的超时对照三种结果。能证实提交时继续，能证实回滚时结束，证据不足时转人工。用独立进程按 SQLite、事件和匹配的源码核验。 [离线运行](../项目源文件/RUNBOOK.md#三分钟离线演练) · [已审查回放](../../demo/rpf-133/index.html) |
| 工程质量和回归 | Golden Demo 含有状态运行、失败调查、回归和只读发布判断。Java/Spring、PostgreSQL、Python 任务执行器与 Web 的链路各有证据。 [工程验证](../DEMO.zh-CN.md) · [当前检查范围](../../ci/runtime-product-coverage-scope.json) |

前一阶段的离线实跑、计时彩排及材料、ConfigCenter 只读配置实测和保全档案，沿用原索引。 [阶段报告](STAGE_CLOSEOUT.md) · [RPF-254 证据](COMPETITION_REHEARSAL.md) · [历史证据](../history/MAINTENANCE_ARCHIVE.md)

## 验收与交付

### 本轮连续交付

| 任务 | 本机已验收 | 本机交付回执 |
| --- | --- | --- |
| [RPF-288](https://github.com/MyKr-YSteinsK/runproof/issues/177) | 66 项聚焦测试通过。两种原注册文件带可信指纹时保留业务结论，改字节和错指纹在打开证据前退出。 | `.local/rpf-288/delivery.json` |
| [RPF-287](https://github.com/MyKr-YSteinsK/runproof/issues/176) | 65 项聚焦测试通过。两种准备命令可保存注册 JSON，独立复核和原有用法通过，模拟落盘失败未留下不完整条目。 | `.local/rpf-287/delivery.json` |
| [RPF-286](https://github.com/MyKr-YSteinsK/runproof/issues/175) | 65 项聚焦测试通过。两类合成证据的四种核验情形均可读到中英处置，原 JSON 与退出码逐项相同。 | `.local/rpf-286/delivery.json` |
| [RPF-285](https://github.com/MyKr-YSteinsK/runproof/issues/174) | 22 项聚焦测试通过。普通 Python、Pydantic AI 和真实 JiuwenSwarm 对照三组原件，区分原执行完成、后来读回缺失和仍缺原凭证。 | `.local/rpf-285/delivery.json` |
| [RPF-284](https://github.com/MyKr-YSteinsK/runproof/issues/173) | 2 项 Edge 回归通过。换文件、改可信指纹和粘贴新说明都清空旧请求，新增旧请求核验为 0。重新载入后仍可对照补件。 | `.local/rpf-284/delivery.json` |
| [RPF-283](https://github.com/MyKr-YSteinsK/runproof/issues/172) | 42 项配置证据测试和 2 项 Edge 回归通过。同字节副本显示为原快照，错文件指纹照常拒绝，原件摘要一致。 | `.local/rpf-283/delivery.json` |
| [RPF-282](https://github.com/MyKr-YSteinsK/runproof/issues/171) | 52 项聚焦回归通过。独立终端在三个保全操作目录区分收到回复、丢回复后已确认和仍缺读回，保留原文件。 | `.local/rpf-282/delivery.json` |
| [RPF-281](https://github.com/MyKr-YSteinsK/runproof/issues/170) | 51 项相关回归通过。三个摘要与实查 ConfigCenter JAR 一致，原正文可用，四种独立正确指纹的错配正文均未进入发送。 | `.local/rpf-281/delivery.json` |
| [RPF-280](https://github.com/MyKr-YSteinsK/runproof/issues/169) | 49 项聚焦回归通过。完整和截断的残留回复都能拦住再次发送，回复原字节保持，仍可凭可信快照只读核对。 | `.local/rpf-280/delivery.json` |
| [RPF-279](https://github.com/MyKr-YSteinsK/runproof/issues/168) | 普通 CPython 直接读取已登记的 Reference Agent 与 ConfigCenter 文件。5 组合成对照与原 Pydantic AI 证据结果一致，测试进程禁止 SDK、数据库和网络。 | `.local/rpf-279/delivery.json` |
| [RPF-278](https://github.com/MyKr-YSteinsK/runproof/issues/167) | 2 项 Edge 回归通过。两份摘要与原件核验不符，网页暂停转交，独立终端退出 3。换回匹配说明后可核验并转交补件。 | `.local/rpf-278/delivery.json` |
| [RPF-277](https://github.com/MyKr-YSteinsK/runproof/issues/166) | 48 项聚焦测试通过。真实 Pydantic AI 运行 7 个文件核验对照，脚本显式选择后能按退出码判断何时转人工，两个模式的 JSON 字节一致。 | `.local/rpf-277/delivery.json` |
| [RPF-276](https://github.com/MyKr-YSteinsK/runproof/issues/165) | 41 项 ConfigCenter 测试和 7 个独立 PowerShell 对照通过。正确的大小写指纹得到同一结果，错指纹和无效字符按原因退回。 | `.local/rpf-276/delivery.json` |
| [RPF-275](https://github.com/MyKr-YSteinsK/runproof/issues/164) | 2 项 Edge 回归通过。四种补件失败显示人工处置，原摘要可逐字节下载，修正补件后恢复同一请求的两份版本对照。 | `.local/rpf-275/delivery.json` |
| [RPF-274](https://github.com/MyKr-YSteinsK/runproof/issues/163) | 40 项 ConfigCenter 测试和 2 项 Edge 回归通过。真实 JiuwenSwarm、Pydantic AI 和终端对照已回滚、缺读回、读回缺回执三组，只有已确认回滚给出结案指引。 | `.local/rpf-274/delivery.json` |
| [RPF-273](https://github.com/MyKr-YSteinsK/runproof/issues/162) | 39 项 ConfigCenter 测试和 2 项 Edge 回归通过。提交与回滚证据相反时，两种顺序均保留原件与补件，终端退出 2，只读 Agent 转人工，网页停止生成单份结论摘要。 | `.local/rpf-273/delivery.json` |
| [RPF-267](https://github.com/MyKr-YSteinsK/runproof/issues/156) | 52 项聚焦测试通过。Pydantic AI 2.57.0 与真实 JiuwenSwarm、独立终端对照 4 组，另有两组错请求。每组 SDK 调用只读取一次，证据摘要和修改时间一致，Provider 0。 | `.local/rpf-267/delivery.json` |
| [RPF-268](https://github.com/MyKr-YSteinsK/runproof/issues/157) | 92 项相关 Web 测试和构建通过。Edge 下载两份交接说明，核对字节和指纹，下载新增核验请求为 0。独立终端和本机准备入口接收原文件，改动一个字节时拒绝，Provider 0。 | `.local/rpf-268/delivery.json` |
| [RPF-269](https://github.com/MyKr-YSteinsK/runproof/issues/158) | 92 项相关 Web 测试和构建通过。Edge 直接载入下载原件，拒绝错摘要、无效字符和超限文件。清空后迟到的读取被丢弃，载入新增核验请求为 0。 | `.local/rpf-269/delivery.json` |
| [RPF-270](https://github.com/MyKr-YSteinsK/runproof/issues/159) | 62 项聚焦测试通过。用 Edge 下载说明的指纹在终端复核，缺读回保留待人工，补件后确认保存。错指纹、改字节或缺说明提前退出，原有 MCP 准备回归通过。 | `.local/rpf-270/delivery.json` |
| [RPF-271](https://github.com/MyKr-YSteinsK/runproof/issues/160) | 65 项聚焦测试通过。真实 SDK 用注册文件和原命令对照 3 组，另有两组错请求。非法参数提前退回，注册文件的启动字段只作为数据读取，Provider 0。 | `.local/rpf-271/delivery.json` |
| [RPF-272](https://github.com/MyKr-YSteinsK/runproof/issues/161) | 5 份接手文档的 11 个操作锚点通过。用新目录接收两类原件，按手册运行准备、独立终端和 Pydantic AI。原凭证配对与配置补件结论一致，错指纹和错请求被拒绝，原件保持原字节。 | `.local/rpf-272/delivery.json` |

### 已核对的远端基线

- **产品 CI。** RPF-287 提交 `da5a2e086f5435c79ad61c9473bb26e1cb9f4e9c` 的 566 项通过。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48457857362/job/148850424393)
- **Canonical Gate。** 同一提交的 `product-runtime/v33` 有 987 项必需检查，982 项通过、5 项允许跳过、0 缺项。 [Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48457857427/job/148850424994)

RPF-279 至 RPF-288 的完整提交、产品检查、门禁和本机回执见 `.local/rpf-288/series-summary.json`。

RPF-273 至 RPF-278 的完整提交、产品检查、门禁与本机原始回执见 `.local/rpf-278/series-summary.json`。

本阶段文档提交的复核记录在 `.local/rpf-272/delivery.json`。从首页或接手页可按手头原件进入实际操作。 [接手索引](../项目源文件/HANDOFF_INDEX.md#收到保存文件时)

Reference Agent 的调查与原 Witness 一步准备见 `.local/rpf-265/delivery.json`。ConfigCenter 的合成保存和原交接准备见 `.local/rpf-263/delivery.json` 和 `.local/rpf-264/delivery.json`。 [终端操作](../项目源文件/RUNBOOK.md#核对一次-configcenter-保存)

## 当前风险与下一阶段

原件和摘要需从可信渠道交接。已用合成操作核对网页、终端及只读 Agent 的提交、回滚、缺证据和冲突处置。RPF-281 以固定版本的 ConfigCenter JAR 对照已批准的保存意图摘要。当前注册文件指向创建它的本机目录。下一批可用原件在全新目录实测接手，再用固定版本的合成材料核对 ConfigCenter 意图、回执和只读采集的衔接。跨仓的实际实例和写入范围由所有者确认。 [配置保存验收草案](../项目源文件/UPGRADE_REVIEW.md#configcenter-单笔配置保存的回执方案)

旧实验业务账本、WAL、Witness、源码映射和初赛封存件按各自身份保全。需要复核旧文件时先匹配原源码。RPF-74 的不确定效果后重试仍是必须避免的反例。 [历史与本机保全](../history/MAINTENANCE_ARCHIVE.md) · [文件恢复](../项目源文件/RUNBOOK.md#从本地-git-候选定位源码)
