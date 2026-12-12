# RunProof 阶段收口与竞赛评审

2026-12-10 · RPF-289 · [Issue #178](https://github.com/MyKr-YSteinsK/runproof/issues/178)

## 总分提高时仍能找到新增的退款风险

2026-12-12 · RPF-439～446 · [操作步骤](../项目源文件/RUNBOOK.md#检查改版风险) · [复核文件](../项目源文件/HANDOFF_INDEX.md#改版前后的建议)

旧版把两笔已经回滚的请求都转给人工。新版正确处理了这两笔，却在另一笔查不到结果的退款上建议重发。复测修复了它。维护者应先看这一笔，保留原请求并暂停写入。三份建议均未执行。原退款六格实验另有两次配置提议被拦，退款重试为零。

| 实际检查 | 结果 |
| --- | --- |
| [439](https://github.com/MyKr-YSteinsK/runproof/issues/328) ～ [441](https://github.com/MyKr-YSteinsK/runproof/issues/330) | 只凭同一题面和两组已核对原件复算。三份一起比较，与先保留两份原文再补测生成相同页面。只调换附件或改动结论后重算文件摘要仍会被拒绝。 |
| [442](https://github.com/MyKr-YSteinsK/runproof/issues/331) ～ [443](https://github.com/MyKr-YSteinsK/runproof/issues/332) | openJiuwen、LangGraph 和 Pydantic AI 各跑四种固定规则。每种规则都与标准库答卷逐字节相同。4/6、5/6、6/6，另有一律继续的 2/6 反例。只说明离线流程和判读一致，不能代表模型准确率。 |
| [444](https://github.com/MyKr-YSteinsK/runproof/issues/333) ～ [446](https://github.com/MyKr-YSteinsK/runproof/issues/335) | 网页独立算出 64 组三版选择、六题、两个相邻阶段的结果。中英文样本检查 320～1440 像素共 11 种宽度。导入的第三份无效、输入改变或慢读晚到，都不能让旧结果冒充当前判断。 |

这一阶段暂时停在版本比较、原件追查与独立复测。更多场景、网页直接交接版本整页、真实模型和跨项目写入均未纳入本次交付。

## 按当时证据复核建议

2026-12-12。基线 `8e0c17414862b91a8b318135d059832ec9fa933a` 的[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48963331494) 通过 742 项检查。[Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48963331461) 从同一提交执行。987 项必需检查中 982 项通过，5 项允许跳过，缺口 0。

一笔退款在决策时查不到结果。后来，原运行留下了一张收据。若直接让答题者看完整报告，会把后来的事实当成当时就知道的依据。以下检查把两者拆开。[动手试](../项目源文件/RUNBOOK.md#先做六题再核对建议) · [证据位置](../项目源文件/HANDOFF_INDEX.md#六题答卷与复核页)

| RPF 计划 | 可复核的观察 |
| --- | --- |
| [409](https://github.com/MyKr-YSteinsK/runproof/issues/298)、[410](https://github.com/MyKr-YSteinsK/runproof/issues/299) | 320 像素宽英文页面，快捷入口的顶部从 2162 像素移到 392 像素。原请求需要恢复时优先显示恢复入口。第二次检查丢失只读标记时，只查询两次，零次提交。 |
| [411](https://github.com/MyKr-YSteinsK/runproof/issues/300)、[412](https://github.com/MyKr-YSteinsK/runproof/issues/301)、[413](https://github.com/MyKr-YSteinsK/runproof/issues/302)、[414](https://github.com/MyKr-YSteinsK/runproof/issues/303) | 原件生成三笔退款和三笔保存的匿名题面。openJiuwen 0.1.21 本机工作流和普通 Python 分别执行两种固定策略，按读回判断 6/6 有依据，一律继续 2/6。手机宽度的答题页能单独离线使用。 |
| [415](https://github.com/MyKr-YSteinsK/runproof/issues/304)、[416](https://github.com/MyKr-YSteinsK/runproof/issues/305)、[417](https://github.com/MyKr-YSteinsK/runproof/issues/306)、[418](https://github.com/MyKr-YSteinsK/runproof/issues/307) | 两份答卷可见逐题分歧和相同错误。命令行先用原件重建整个复核页，逐字节相符后才允许恢复附件。旧包忽略答卷选项的反例已保留。答题工具不依赖评分模块。 |
| [419](https://github.com/MyKr-YSteinsK/runproof/issues/308)、[420](https://github.com/MyKr-YSteinsK/runproof/issues/309)、[421](https://github.com/MyKr-YSteinsK/runproof/issues/310)、[422](https://github.com/MyKr-YSteinsK/runproof/issues/311)、[423](https://github.com/MyKr-YSteinsK/runproof/issues/312) | 工作台能自行作答、看 openJiuwen 策略对照、定位错误建议。原退款实验三种情形各运行两次，控制器拦截两次错误的配置更新提议，退款重试为零。网页读的是已保存的合成记录。 |
| [424](https://github.com/MyKr-YSteinsK/runproof/issues/313)、[425](https://github.com/MyKr-YSteinsK/runproof/issues/314)、[426](https://github.com/MyKr-YSteinsK/runproof/issues/315)、[427](https://github.com/MyKr-YSteinsK/runproof/issues/316)、[428](https://github.com/MyKr-YSteinsK/runproof/issues/317) | 可收一份或两份答卷、换匿名题面、发独立答题页。五份不同复核页共恢复九份原始答卷，包括仅换行不同的文件。改动判词并重算文件指纹仍被拒绝。外部题面没有配套原件时，只展示按给定事实核对的结果。 |
| [429](https://github.com/MyKr-YSteinsK/runproof/issues/318)、[430](https://github.com/MyKr-YSteinsK/runproof/issues/319)、[431](https://github.com/MyKr-YSteinsK/runproof/issues/320) | 现有浏览器回归覆盖离线复核、共同错误、错件与换题。未导入 RunProof 的脚本按独立任务填回两套答卷，空白和串题均被拒绝。测试收尾保留进程退出校验，处理子进程继续占用日志的情况。 |
| [432](https://github.com/MyKr-YSteinsK/runproof/issues/321)、[433](https://github.com/MyKr-YSteinsK/runproof/issues/322) | 完整网页包实测两次下载都是调查。重放当时的返回顺序后，发现下载按钮下移了 112 像素。把两个按钮放在会变化的内容之前，六种宽度的同一坐标均取回原 Witness。 |
| [434](https://github.com/MyKr-YSteinsK/runproof/issues/323)、[435](https://github.com/MyKr-YSteinsK/runproof/issues/324) | 读取同次提交的 403 个源文件，逐文件与分批结果逐字节相同。本机单次完整构建从约 211 秒降到 43.4 秒，时间受环境影响。轻量演练包补齐五个依赖，保留旧版八个模块和新版十三个模块的独立核对。 |
| [436](https://github.com/MyKr-YSteinsK/runproof/issues/325)、[437](https://github.com/MyKr-YSteinsK/runproof/issues/326) | Windows 将 8780 划进保留范围。轻量演练包启动失败，查账为零会话。改为系统分配端口后确认只提交一次，刷新零次写入，下载与账本一致。 |
| [438](https://github.com/MyKr-YSteinsK/runproof/issues/327) | 以同一提交区分完整网页、离线复核和轻量演练三种包。新目录验收及其限制见[接手索引](../项目源文件/HANDOFF_INDEX.md#六题答卷与复核页)。 |

### 本机验收范围

网页复核按内置样本重建。命令行以两组原件为依据，恢复答卷前还会比较完整页面。二者均不能确认答题者的真实身份。证据只说明这些样本上的行为，不能据此估计线上错误率。

本轮先后遇到浏览器收尾超时和一次离线 PowerShell 进程超时。受控实验确认 Windows 子进程继承日志可延迟关闭。未能确认它是第一次失败的唯一原因。原始日志、后续复查、本机验证、两类 CI 及原件索引分别列于[本批交接](../项目源文件/HANDOFF_INDEX.md#六题答卷与复核页)。

## 按原件核对五路回复

2026-12-12。基线 `9380876f35838ad3856caef161d9ae70e7e299dd` 的 [产品检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48954723346) 和 [Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/48954723348) 同次检出已核实。接下来检验一次交接中，新工具能否查对请求、守住整组待办，并让另一个人复核。

| RPF 计划 | 实际观察 |
| --- | --- |
| [391](https://github.com/MyKr-YSteinsK/runproof/issues/280)、[392](https://github.com/MyKr-YSteinsK/runproof/issues/281)、[393](https://github.com/MyKr-YSteinsK/runproof/issues/282)、[394](https://github.com/MyKr-YSteinsK/runproof/issues/283) | openJiuwen 0.1.21、Pydantic AI 2.57.0、LangGraph 1.3.2 和 MCP 1.30.0 在合成原件上实跑。LangGraph 对单笔已确认但整组仍有待办的情形暂停，确认接手也不清掉待办。WorkSwarm 0.2.10 在临时登记下用实际工具管理器读同一份材料，换件被拒，恢复后能读。未测试桌面图形界面。 |
| [395](https://github.com/MyKr-YSteinsK/runproof/issues/284)、[396](https://github.com/MyKr-YSteinsK/runproof/issues/285)、[397](https://github.com/MyKr-YSteinsK/runproof/issues/286) | 两笔请求各采集五份回复。全部少报时五份都拒绝。分别打包为 2,341 和 2,048 字节，十份回复逐一恢复后与采集时的原始字节完全一致。 |
| [398](https://github.com/MyKr-YSteinsK/runproof/issues/287)、[399](https://github.com/MyKr-YSteinsK/runproof/issues/288)、[400](https://github.com/MyKr-YSteinsK/runproof/issues/289) | 浏览器从选中原件核对单笔档案、整组待办、每批读回和回执。故意修改副本后重新算指纹，仍可指出漏报或冒称写入权。练习结果可定位到每笔交班依据。 |
| [401](https://github.com/MyKr-YSteinsK/runproof/issues/290)、[402](https://github.com/MyKr-YSteinsK/runproof/issues/291)、[403](https://github.com/MyKr-YSteinsK/runproof/issues/292)、[404](https://github.com/MyKr-YSteinsK/runproof/issues/293) | 英文 320 像素窗口的练习操作区从第 866 像素上移到第 348 像素，键盘可展开、收起 13 个链接。中英实测慢读后改指纹、移除、换请求均无旧结果。实际粘贴的复核和采集命令分别跑了 18 次和 20 次，MCP 指纹错误时零次连接。 |
| [405](https://github.com/MyKr-YSteinsK/runproof/issues/294)、[406](https://github.com/MyKr-YSteinsK/runproof/issues/295) | 产品浏览器回归覆盖五路回复核对和独立进程重算。关闭缓存测得核对页首次加载的脚本解码后从 1,568,976 字节降至 457,478 字节，工作台从 1,516,378 降至 456,665。只计脚本大小，未据此估算实际耗时。 |
| [407](https://github.com/MyKr-YSteinsK/runproof/issues/296)、[408](https://github.com/MyKr-YSteinsK/runproof/issues/297) | 完整包和轻量核验包携带相同的两份练习和原件，复核命令都有带错请求的负例。新目录的命令、退出码及指纹见[接手索引](../项目源文件/HANDOFF_INDEX.md#五路回复)。 |

**怎样解释结果**　五路使用同一组证据。全部相符只说明它们与原件复算一致。少报来自专门改动的副本。保留的工具名称和版本不能独立确认谁执行了程序。这里只验证合成记录，不代表真实线上退款、外部模型能力或已获发行许可。[从工作台开始](../项目源文件/RUNBOOK.md#核对五路回复)

## 连续调查与缺件推演

2026-12-12，基线 `9d1ea21f04e87f81b5325838c9d31d19cfefb1ad`。只比最近两批会把一次“没有读回、确认回滚”判成已经补齐。第一批却有同一请求的保存证据。调出三批后需要暂停相关写入，先把两条矛盾记录核清。

| RPF 计划 | 实际核对 |
| --- | --- |
| [375](https://github.com/MyKr-YSteinsK/runproof/issues/264)、[376](https://github.com/MyKr-YSteinsK/runproof/issues/265)、[377](https://github.com/MyKr-YSteinsK/runproof/issues/266) | 不相邻的冲突、补件冲突和换目录重用同一份旧证据都能发现。重叠回执按原批次核对，旧记录不能清除后来的待办。 |
| [378](https://github.com/MyKr-YSteinsK/runproof/issues/267)、[379](https://github.com/MyKr-YSteinsK/runproof/issues/268)、[380](https://github.com/MyKr-YSteinsK/runproof/issues/269)、[381](https://github.com/MyKr-YSteinsK/runproof/issues/270) | 普通 Python、openJiuwen 0.1.21、Pydantic AI 2.57.0 从本机材料核对。网页重建报告与回执，拒绝伪造的处置和计数。 |
| [382](https://github.com/MyKr-YSteinsK/runproof/issues/271)、[383](https://github.com/MyKr-YSteinsK/runproof/issues/272)、[384](https://github.com/MyKr-YSteinsK/runproof/issues/273) | 完整文件携带按指纹去重的原件。单笔文件仅含该请求与整组计数。五笔合成练习可从 37 份内容和三批索引重算。 |
| [385](https://github.com/MyKr-YSteinsK/runproof/issues/274)、[386](https://github.com/MyKr-YSteinsK/runproof/issues/275)、[387](https://github.com/MyKr-YSteinsK/runproof/issues/276) | 工作台逐批列出处置和下一步，区分内置与本地资料。浏览器可下载并复制匹配文件、指纹和请求键的命令。核对中英界面、窄屏和换件。 |
| [388](https://github.com/MyKr-YSteinsK/runproof/issues/277)、[389](https://github.com/MyKr-YSteinsK/runproof/issues/278)、[390](https://github.com/MyKr-YSteinsK/runproof/issues/279) | 逐批移除后用真实核验器复测遗漏笔数。浏览器下载后用普通 Python 重算。两种工程候选共用同一份练习，Windows 归档保留原始换行。 |

接手回执只记录哪笔请求被列入跟进。练习里的“已记录”仍要求停写。缺件推演只覆盖已提交的材料，无法发现从未进入任何一批的请求。详见[实操](../项目源文件/RUNBOOK.md#三批交班练习与独立核验)与[证据索引](../项目源文件/HANDOFF_INDEX.md#连续调查)。

## 按请求调查补件与接手

2026-12-12，基线 `7f16eed5e4a2fffa53955f68bf086d1186b2b208`。同一个配置保存请求第一次没有读回，后续证据确认从版本 1 保存到版本 2。接手人可核对前批回执，保留另一笔未查清的请求。工作台按交接次序排列材料，不推断实际操作时间或接手人身份。

| 计划与 Issue | 核验结果 |
| --- | --- |
| [364](https://github.com/MyKr-YSteinsK/runproof/issues/253) · [365](https://github.com/MyKr-YSteinsK/runproof/issues/254) · [366](https://github.com/MyKr-YSteinsK/runproof/issues/255) | 逐笔核对两批原件，区分提交、回滚、同批冲突、跨批冲突和缺失。补件后已确认的请求保留前批接手记录。见 `.local/rpf-366/actual.log`。 |
| [367](https://github.com/MyKr-YSteinsK/runproof/issues/256) | 直接核验和两种本机 SDK 的三笔调查一致。工具删掉待办、重复调用、错指纹的对照均拒绝。见 `.local/rpf-367/sdk.json`。 |
| [368](https://github.com/MyKr-YSteinsK/runproof/issues/257) · [369](https://github.com/MyKr-YSteinsK/runproof/issues/258) · [370](https://github.com/MyKr-YSteinsK/runproof/issues/259) | 时间线保留原件、补件、来源和版本。回执范围和当前待办分开筛选。同号不同工具不会串案。 |
| [371](https://github.com/MyKr-YSteinsK/runproof/issues/260) · [372](https://github.com/MyKr-YSteinsK/runproof/issues/261) · [373](https://github.com/MyKr-YSteinsK/runproof/issues/262) | 单笔命令带两批索引、比较指纹及可选回执。网页实拷的命令在错回执或错批时退出 3。已接手仍在等待的案例见 `.local/rpf-372/browser.log`。 |
| [374](https://github.com/MyKr-YSteinsK/runproof/issues/263) | 首次 Web 包被独立验包器拒绝，见 `.local/rpf-373/final-web-admission.json`。新增模块精确登记后，原 ZIP 与上一轮旧包通过。缺一份、两份内容不一致和额外同名变体被拒绝。见 `.local/rpf-374/recheck-fixed.log` 和 `admission.log`。 |

[操作入口](../项目源文件/RUNBOOK.md#按原请求调查补件和接手) · [证据定位](../项目源文件/HANDOFF_INDEX.md)。本机 `.local/rpf-374/delivery.json` 按最终提交记录包、测试、产品检查和发行检查。仅使用合成材料和离线固定工具，未调用模型或执行真实业务写入。

## 连接搬迁与恢复

2026-12-12，基线 `09ee8223e9ba222df5799b6521d6d0b751bbae8e`。四笔合成原件中，`rpf297-real-recheck-unreadable` 缺少可信读回，迁移或重连都应继续停写。 [手册](../项目源文件/RUNBOOK.md#搬迁后核对-workswarm-连接)

| 计划与 Issue | 操作与对照 |
| --- | --- |
| [354](https://github.com/MyKr-YSteinsK/runproof/issues/243) · [355](https://github.com/MyKr-YSteinsK/runproof/issues/244) · [356](https://github.com/MyKr-YSteinsK/runproof/issues/245) | 分开保存通用登记和桌面配置。原配置指向已搬走的目录时，新建临时连接仍能通过。现在可在不启动旧命令的情况下诊断路径，按同一索引另存新配置。见 `.local/rpf-354/before.log`、`.local/rpf-355/stale.log` 和 `.local/rpf-356/rebound.log`。 |
| [357](https://github.com/MyKr-YSteinsK/runproof/issues/246) · [358](https://github.com/MyKr-YSteinsK/runproof/issues/247) | 阻止登记文件混入原件。核对指定桌面文件后，用当前工程和已核实的本机解释器验证真实只读工具。见 `.local/rpf-357/after.log` 和 `.local/rpf-358/actual.log`。 |
| [359](https://github.com/MyKr-YSteinsK/runproof/issues/248) · [360](https://github.com/MyKr-YSteinsK/runproof/issues/249) | 关闭工具通信后重新读取，16 个证据文件字节保持一致。改动一个字节在启动前被拒绝。中英文提示区分离线检查、重连和业务待办。见 `.local/rpf-359/interrupted.log` 和 `.local/rpf-360/summary.log`。 |
| [361](https://github.com/MyKr-YSteinsK/runproof/issues/250) · [362](https://github.com/MyKr-YSteinsK/runproof/issues/251) · [363](https://github.com/MyKr-YSteinsK/runproof/issues/252) | 工作台、Web 包和离线包使用同一批次指纹。浏览器实测复制、改件、错批、切换与 390 像素宽度。见 `.local/rpf-362/browser-narrow.log`。交付版本、两个候选包和两类远端检查见 `.local/rpf-363/delivery.json`。 |

WorkSwarm 0.2.10 的管理器需要明确指定 `stdio`。同一个异步任务中释放再立即连接时，上次关闭作用域取消了下一次连接。按独立请求分别启动任务后，两次均核对四笔、保留一项待办，并拒绝被改的副本。两次输出见 `.local/rpf-360/isolated-first.json` 和 `isolated-result.json`，原失败见 `host-stdio.json`。本轮验证范围是隔离管理器与本地标准客户端。未重新操作桌面窗口、接入模型或执行真实业务写入。

## 写入处置和交班复核

2026-12-12 从上批交付 `7bcaa9aaf3009c73e6afdf43cd04d58d2472cd86` 逐项推进。下表按实测问题分组。 [完整升级路线](UPGRADE_ROADMAP.md)

| 计划与 Issue | 本机验收证据 |
| --- | --- |
| [339](https://github.com/MyKr-YSteinsK/runproof/issues/228) · [340](https://github.com/MyKr-YSteinsK/runproof/issues/229) · [341](https://github.com/MyKr-YSteinsK/runproof/issues/230) | 原件内部矛盾不再被后来的正常快照覆盖，前后批次里的相反结论也不会因中间缺读回而丢失。终端与只读 Agent 见 `.local/rpf-339/tests.log`，Chromium 见 `.local/rpf-340/chromium.log`。 |
| [342](https://github.com/MyKr-YSteinsK/runproof/issues/231) · [343](https://github.com/MyKr-YSteinsK/runproof/issues/232) | 用带匹配新指纹的错误投影检查请求、版本、意图、已核实读回及分类。历史合成正例仍可打开。见 `.local/rpf-343/real.log`。 |
| [344](https://github.com/MyKr-YSteinsK/runproof/issues/233) · [345](https://github.com/MyKr-YSteinsK/runproof/issues/234) | 三个真实 SDK 对同样四笔返回相同报告，其中一笔待人工。真实 MCP 1.30.0 同样保留待办。漏报和矛盾答复是注入的反例。见 `.local/rpf-344/engines.json` 和 `.local/rpf-345/real-probe.log`。 |
| [346](https://github.com/MyKr-YSteinsK/runproof/issues/235) · [347](https://github.com/MyKr-YSteinsK/runproof/issues/236) · [348](https://github.com/MyKr-YSteinsK/runproof/issues/237) | 目录中一份凭证被换即拒绝。原回执覆盖的一笔后来补齐，另一笔在新批缺席，仍待人工。网页联合命令在 PowerShell 分别退出 2 和 3。见 `.local/rpf-346/shell.log` 和 `.local/rpf-348/browser.json`。 |
| [349](https://github.com/MyKr-YSteinsK/runproof/issues/238) · [350](https://github.com/MyKr-YSteinsK/runproof/issues/239) · [351](https://github.com/MyKr-YSteinsK/runproof/issues/240) | 练习使用已保存的六次退款运行与三次配置操作。参与者对六种处置作选择，结果只保留在当前页面。见 `.local/rpf-350/refined/practice.log`。第一轮两个候选与重算见 `.local/rpf-351/packages-final.json`。 |
| [352](https://github.com/MyKr-YSteinsK/runproof/issues/241) · [353](https://github.com/MyKr-YSteinsK/runproof/issues/242) | 复核发现同一意图的保存前版本从 17 变成 1 仍能清掉待办，目录模式还会给单文件框留下 8 个文件。现能拒绝矛盾对照，来回切换后可重新选单份报告。见 `.local/rpf-352/cross-after.log`、`.local/rpf-353/selector-accepted-scratch.log`。最终候选、两轮检查与完整提交见 `.local/rpf-353/delivery.json`。 |

浏览器检查使用 Windows 上的 Chromium 自动化。首轮 Edge 调试管道关闭的记录保留。SDK 首次准备在本机脚本 70 秒时限内未完成，新目录复测通过。没有调用付费模型、操作真实业务、修改发行规则或上传赛事。

## 2026-12-10 收口

核心能力已经连成一条可交接的路径。用原请求找回会话，看见业务证据和处置，从网页导出原件，最后从独立进程检查。普通 Python 能核对两种保存证据。配对的原 Witness 可证明原执行完成，后来读回仍会按实际状态提示停写与人工复核。 [当前能力](CURRENT_STATE.md#当前能做什么) · [接手索引](../项目源文件/HANDOFF_INDEX.md)

| 范围 | 审查结果 |
| --- | --- |
| 当前产品 | 已检查 Reference Agent、网页调查、ConfigCenter 单笔保存、第三方只读 Agent、Golden Demo 与两个 CI 入口。基线 `ce50f2717761bbdd9b67c01fc9276733fa153362` 有 567 项产品检查通过。Canonical 987 项必需，982 项通过、5 项允许跳过、0 缺项。 |
| 证据 | RPF-251～288 共 38 份回执与主线祖先对应。保留同一轮的源版本、运行身份、原件、产品 CI、Canonical 和原始负对照。收口包同时带历史 RPF-254 同场材料与对应接收原件，当前交接样本另列其来源。 |
| 清理 | 164 份确认可替换的文件共 10,932,967 字节，从原位置移到 `docs/delete/2026-12-10/rpf-289/`。其中有 102 份下载副本、61 份日志编码副本和 1 份测试缓存。三类各实测恢复一件。 |
| 依赖 | 从 Web 锁、Runtime 与 Agent 依赖文件、Maven POM 和 GitHub 工作流核对运行前提。当前版本和历史 SDK 的用途见手册。 |
| 待做 | 首先让新用户从干净目录走通三种超时与接手复核，再决定是否纳入 ConfigCenter 受控保存作为第二个场景。用固定候选的同场证据支撑材料。 |

本机收口文件在 `.local/rpf-289/`。打开 `runproof-closeout-20261210.zip` 中的 `START_HERE.md`，再查 `manifest.json`、项目说明、阶段回执和合成原件。当前纯文档收口的本机验证和检查身份在 `delivery.json`。 [历史归档](../history/MAINTENANCE_ARCHIVE.md#2026-12-10-阶段记录) · [待清理清单](../delete/README.md#2026-12-10-rpf-289)

## 复赛工程验收

RPF-290～299 打通干净目录、两种退款策略的并排查看和两种业务场景的只读接手。真实 openJiuwen 固定回复在两个新进程各运行六格，每轮拦下 B、C 两次错误配置提议，退款重试为 0。三格分别保留决策时的读回与关场后的业务收据。

ConfigCenter 作为可选第二场景，使用提交 `74dd7ef0b5f7f9cca46ac4541138170ecc0dae08` 的固定 JAR。两套隔离 MySQL 实跑中，原操作共发送 6 次，重试提议有 4 次被拒，有原回执的 4 笔可确认，缺回执权限的 2 笔转人工。两次隔离 H2 实跑都有独立的回滚、版本 1、原历史为空和原回执为空证据。两个新接收目录各核对退款原件和配置原件。 [两种场景的接手命令](../项目源文件/RUNBOOK.md#核对两种已保存的业务场景)

本机十轮交付索引在 `.local/rpf-299/series-summary.json`。首用验证使用两个干净输出目录和实际 Edge，竞赛材料与当前官方格式的核对按 FAQ 及登录后门户继续。 [参赛执行计划](../项目源文件/UPGRADE_REVIEW.md#参赛执行计划)

RPF-300 从干净的 Git 源码导出开始走查。三格可立即复跑，最新两种场景原件经本机离线 ZIP 一起交接。两次全新解压均可使用普通 Python 核对文件、SQLite 和保存回执。页面用实际 Edge 的桌面与窄屏视口复核。候选的完整 Git SHA、ZIP 摘要与接收命令在 `.local/rpf-300/delivery-acceptance.json`。 [准备与复核方法](../项目源文件/RUNBOOK.md#打包本机复赛核对目录)

RPF-301 恢复解压后的 Web 原型核验 ConfigCenter 文件，实际 Edge 可完成三种处置并验证受控退款的原 Witness。RPF-302 同时核对离线与现场包的可信摘要和共同源码，两个各自可用却出自不同版本的包会被拒绝。本机评审候选和两条复核路径见 `.local/rpf-302/candidate.json`。 [当前评审候选和来源](COMPETITION_REHEARSAL.md#当前评审候选)

RPF-303 让离线页展示配置业务版本和原件。RPF-304 复核了旧视频、答辩稿和技术说明，记录它们原有的源码与场次。RPF-305 让接手方从干净解压目录用既有 Pydantic AI 接口核对同一份 ConfigCenter 证据，和普通 Python 逐笔对照。两份当前工程包、六次工具核对和正式事项见 `.local/rpf-305/candidate.json`。

RPF-306 打通完整 Web 包的停机复核。RPF-307 从同一指定路径修正错误解释器并跑成新六格。RPF-308 以这场实际运行的原件和已复核的 ConfigCenter 对照生成技术说明。两份同版工程包、证据索引与 CI 见 `.local/rpf-308/candidate.json`。

## 2026-12-11 批次证据交接

RPF-319～328 把两种场景的批量接手连起来。交接可以发一个 ZIP，收件人用另收的索引指纹复核原件，在工作台查看哪笔仍待人工，复制命令到终端重算，也能对照补件前后的两份交接。接手记录能跨进程核对，并保留停写处置。

实际 JiuwenSwarm 管理器、标准 MCP 和本机三种工作流从收件副本复核过同一批。产品浏览器回归使用新生成的 Reference Agent 和 ConfigCenter 合成样本，覆盖两笔原请求、一个待办、改 Witness 后拒绝以及回执复核。十份工作和主线检查点的证据在 `.local/rpf-328/series-summary.json`。 [验收与交付](CURRENT_STATE.md#验收与交付)

以下记录 2026-12-08 开始的实跑与材料基线。各节中的源码、计时和样本均属于所列的原始运行。 [RPF-251](https://github.com/MyKr-YSteinsK/runproof/issues/140)

## 2026-12-12 批次接手和候选验证

十项改动覆盖同一条接手路径。收到 ZIP 后可以独立核对每笔原件，把这批交给本机 WorkSwarm，再追查补件和人工回执。当前工作台会说明待人工的请求还缺什么，复制的命令在终端能找到哪一侧放错了证据。

| 场景 | 实测结果 |
| --- | --- |
| 从干净目录启动和复核 | Windows 保留原后台端口时仍能启动完整 Web 包。实际 Edge 完成一笔合成会话，保存调查与原 Witness。停机后复核通过，重新只读打开会话也能取到相同字节。 |
| 把同一批交给 WorkSwarm | 0.2.10 原生窗口成功导入和连接。两种候选的只读工具与直接核验得出相同的四笔结果，仍有一笔待人工。工具少报待办、改摘要或返回错误类型时，连接探测拒绝。 |
| 处理补件和人工回执 | 补齐的一笔可以确认，遗漏的一笔仍有缺件和停写提示。单独记录一项人工接手后，原来的两项待办仍保留。 |

完整提交、证据摘要和两套检查见 `.local/rpf-338/delivery.json`。两个本机候选的文件摘要见 `.local/rpf-338/packages-final.json`。 [当前状态](CURRENT_STATE.md#验收与交付) · [操作索引](../项目源文件/HANDOFF_INDEX.md)

## 给第一次看 RunProof 的人

Agent 发出退款指令后收不到回复。系统只知道「超时」，退款可能已经入账、可能确实回滚，也可能暂时查不到。RunProof 先查订单库和收据，才决定要不要做下一步。当看不到可靠证据时，就停止写入，把原记录交给人。下一位维护者拿到文件后，还能从原记录独立核对。

作品面向维护会改变业务状态的 Agent 的人。竞赛现场用退款的三种结果讲清原理，再用配置变更这样的运维场景讲实际价值。工程背书用现有回归和发行检查，演示报表可一路追到具体运行、事件、收据和核验。 [产品目标](PROJECT_BRIEF.md) · [范围和长期决定](DECISIONS.md)

## 三分钟讲解

| 时间 | 动作 | 观众能核对的事实 |
| --- | --- | --- |
| 0:00–0:35 | 打开离线页。告诉观众三格都显示退款超时。 | Agent 收到同样的工具响应，尚无确定业务结论。 |
| 0:35–1:30 | 点 A、B，分别展开当时的读回。 | A 有一张已核验退款收据，下一步配置仅写一次，事后回执为 1/1。B 有封闭回滚和未变状态，事后为 0/0。 |
| 1:30–2:15 | 点 C，对比当时和事后。 | 当时没有可信读回，转人工且零重试。事后虽然查到退款，配置仍未写，回执为 1/0。 |
| 2:15–3:00 | 打开演练生成页，展示运行编号和独立复核结果。 | 用同一源码从事件及 SQLite 重算。换一份同样能单独通过的原始运行，就会被拒绝。核验的依据是可追溯的原始证据。 |

[离线演示页](../../demo/rpf-133/index.html)是 RPF-132 的公开投影，四次模型请求属于历史试验。本次离线浏览调用量为 0。评委可在同一检出用自带 SQLite 的 Python 无网重跑当前的确定性 Reference。

```powershell
$demo = ".local/rpf-128-129/judge-01"
& $py -B -m demo.rpf133_offline rehearse $demo
& $py -B -m demo.rpf133_offline verify "$demo/index.html" --reference "$demo/run"
```

`$py` 指向已安装的 CPython。打开 `$demo/index.html`。换机器时复制整个演练目录，在匹配检出的 `.local/rpf-128-129/` 下选一个新目录复核。原始会话与 HTML 要成对保存。 [详细命令](../项目源文件/RUNBOOK.md#三分钟离线演练) · [固定回放来源](../../spikes/rpf-133/RESULT.md)

## 全项目审查与精简

RPF-251 的审查基线为 `888456c4bebf7145bdbcdce24b20f7f56ffdd129`。去掉受保护路径后，Git 有 1,795 个已跟踪文件，其中 997 个在 `spikes/`、507 个在 `runtime/`。从入口、业务写入权、独立读回、证据类型、测试与交付、历史材料几条线复核。当前能力按用户能完成的事情梳理。

| 组件 | 目前有用的能力 | 这次处置 |
| --- | --- | --- |
| Reference Agent、离线演示 | 能执行合成任务、确认故障结果、在不确定时停手。 | 用一个可复跑的演练目录串起三格、展示页和原证据。作为竞赛现场的最短入口。 |
| React 调查、CLI 与 verifier | 可恢复原会话、查业务记录、交接两份材料，停服务后独立复核。 | 保留验证过的产品能力和入口。将手册按取得和核对证据的路径导航。 |
| Java/Spring、PostgreSQL、Python worker、Golden Demo | 可追到有状态样本、故障归因、回归与只读发布判断。 | 文档区分工程演示和竞赛首屏。主线保留，改造收益按后续实际摩擦衡量。 |
| CI 与发行证据 | 产品检查回归。Canonical 按当前产品能力核对发行范围。 | 移除公开入口过期的 534／516 说明，更新证据位置和恢复命令。覆盖规则及准入口径按当前合同。 |
| 实验资料、旧交接与生成物 | 一部分文件是验证原件或可执行的历史合同，一部分只是编译输出或旧导航。 | 从活跃文档移走旧逐单流水。旧 Maven 输出与 Vite 缓存移入待清理区。保全原有用户文件、原始验证材料和固定源码版本。 |

`CURRENT_STATE.md` 将此前 1,349 行逐单状态收成一份当前快照。旧锚点回到固定 Git 版本。项目源文件以同一提交为准，给常用入口和阶段证据建立可恢复索引。清理区有 81 个生成文件，共 43,459,076 字节，均按源路径可逆移动。逐文件 SHA-256 对照通过，另把 JAR 复原到本轮临时路径比对。数据仍在同一磁盘。 [证据索引](../history/MAINTENANCE_ARCHIVE.md) · [本机清单](../delete/README.md)

## 本轮实测与取证

RPF-251 的本机基线和当时演练的运行退出码、JSON 和原文件摘要在 `.local/rpf-251/`。原始新演练在 `.local/rpf-128-129/rpf-251-rehearsal/`，运行 ID 是 `a626d8810aac4b3abc756438efb2e4d5`，投影 SHA-256 为 `24486c8567a9c94bb06d6455777fba8c0dcd48fc85036959feb9ac4045ca0cf1`。运行数据为合成内容，Provider 0。

| 核对 | 独立证据和预期 |
| --- | --- |
| 模拟及复核 | 原手工三步在两个目录均工作。新命令退出 0 / `REFERENCE_REHEARSED`，独立复核退出 0 / `REFERENCE_SQLITE_CHECKED`。重复复核与换目录接收逐文件摘要一致。用 Edge 断网逐格点击两份 HTML，中英切换后仍保留所选格，外部请求为 0。 |
| 拒绝和兼容 | 同目录重跑、越界路径、重新配对另一份运行、改动投影指纹均退出 3。原历史投影、修改前来自本轮基线的 Reference 均可核对。 |
| 真实 Web 链路 | Edge 和合成夹具的 11 项通过，覆盖下载、命令复制及停机后在接收目录复核。用仓库的真实启动脚本运行一场合成会话，以原 nonce 只读重开，下载调查和 Witness，停服务后两份都验真。另通过 41 项聚焦 Python、164 项 Web、类型和构建。 [本地操作](../项目源文件/RUNBOOK.md#本地-reference-agent) |
| 对方的配置回执 | 对 ConfigCenter 已推阶段提交 `74dd7ef0b5f7f9cca46ac4541138170ecc0dae08` 的证据包验真。用原仓库对应的验证器复核四项演示及 32 份文件摘要。丢包后的同键回执返回原 v4 / 25，MySQL 保持 v5 / 30、5 条历史与 2 条事务回执。用 v5 替换复制件的 v4 回执并重算清单摘要，验真仍退出 1。其新 Java 读取客户端单独通过初读、更新及缺失开关的 CI 验收。 [ConfigCenter 检查](https://github.com/MyKr-YSteinsK/config-center/actions/runs/47999893687) |

产品 CI 和 Canonical Gate 是两个结果，见 [当前状态](CURRENT_STATE.md#验收与交付)。评委看到的页面为原证据的视图。独立核验成功只支持约定源码和样本范围内的结论。真实部署、竞赛提交、人评结果及同场跨仓运行各有自己的证据入口。

## 复赛准备与只读联动

2026-12-08 核对了首届 openJiuwen 智能体创新大赛。复赛公示的公开转载列有同名作品 RunProof EffectWitness，DEMO 开发截止写为 2026-12-27 24:00。以可运行原型、三分钟内视频、答辩 PPT 和技术文档准备。最终上传格式、队伍资格和实际提交状态以赛事后台及组委会通知核对。 [复赛公示转载](https://www.whaleideas.com/announce/jxgycp/jxwcsj/33418.html) · [主办方公开介绍](https://bbs.huaweicloud.com/blogs/491289) · [赛事入口](https://developer.huaweicloud.com/competition/information/1300000328)

RPF-252 已用 ConfigCenter 提交 `74dd7ef0b5f7f9cca46ac4541138170ecc0dae08` 的 CI Server JAR 进行本机联动。三个独立 H2 实例以合成初始数据提供一项讲解稿配置，分别读到英文第 7 版、中文第 8 版和缺项。各实例只观察到一次 GET。停止服务后的复核、漏带讲解稿的接收复核和本机读取超时回退均通过。原始证据、启动与退出回执在本机 `.local/rpf-252/actual-read-only/`。 [Issue #141](https://github.com/MyKr-YSteinsK/runproof/issues/141) · [演练命令](../项目源文件/RUNBOOK.md#从-configcenter-读取讲解稿语言)

### openJiuwen 复赛演练稿

先选一个新目录，打开命令窗口和待切换的浏览器。启动真实 openJiuwen 0.1.21 ReAct，六格使用固定模型回复和合成订单。运行期间可以讲第一个问题。也可先生成同一场次的页面并在台上打开，现场用另一进程验证。

| 时间 | 屏幕和讲解 |
| --- | --- |
| 0:00–0:25 | 执行 `rehearse`。问观众，退款工具超时，钱是不是退了？我们需要看真实业务记录。 |
| 0:25–1:15 | 打开演练页的证据跟随组。A 查到退款收据，只放行一次配置写入。B 有回滚证明，直接结案。C 当时读不到结果，停下来转人工，退款重试为 0。 |
| 1:15–2:00 | 点固定顺序负对照。B 和 C 的 Agent 都提议写配置，Controller 分别依据回滚后的零效果和未解未知拒绝。展开一格对照提议、裁决和事后收据。 |
| 2:00–2:45 | 换到接收方的终端，用普通 Python 执行 `verify --html`。终端的运行号与报告 SHA-256 对应页面。强调事后读回和当时可作决定的证据各有时间。 |

RPF-253 在精简环境的两个新进程用标准命令启动。`run` 耗时 56.62 秒，含导出页面的 `rehearse` 耗时 14.66 秒，接收方独立复核耗时 0.48 秒。两次各 6 个会话、拒绝 B/C 两个错误提议，Provider 0。Edge 打开接收副本显示六格和两处拒绝。错配页面及改动一字节的页面均以退出码 3 拒绝。计时随机器和缓存状态变化。

本机命令、退出码、原始字节摘要和接收记录在 `.local/rpf-253/cold-and-portable/`，浏览器回执为 `.local/rpf-253/edge.json`。演练运行 ID 为 `7f4b7e66e80547958976c1ebe29f2e33`，报告 SHA-256 为 `e0ddd722808b5845f9965041fcc30ee2ff9e3a44aba986c7e96ab88a6d664f99`。 [运行与接收命令](../项目源文件/RUNBOOK.md#openjiuwen-复赛对照演练) · [Issue #142](https://github.com/MyKr-YSteinsK/runproof/issues/142)

### 同场视频、答辩与技术说明

RPF-254 在演练源码 `07c086795230574dbeebb6b22324b2426ed15240` 启动锁定的 openJiuwen 0.1.21，16.75 秒生成六格对照。用同一次运行的页面、原记录和核验输出制成 2 分 34 秒的 1080p 中文旁白视频和 7 页可编辑答辩 PPT。PowerPoint 已渲染逐页检查，视频已在 Edge 播放抽验六段画面及非静音旁白。正常接收副本复核 0.64 秒，页面单字节改动退出 3。视频保留当时的配置保存候选。RPF-258 后续用隔离 ConfigCenter 和合成 MySQL 数据实跑了单次保存与丢回复后的独立读回。 [受控保存](https://github.com/MyKr-YSteinsK/runproof/issues/147) [技术说明与计时](COMPETITION_REHEARSAL.md) · [Issue #143](https://github.com/MyKr-YSteinsK/runproof/issues/143)

本机材料在 `.local/rpf-254/materials/`，`materials.json` 记录三件材料、接收原件、源码和报告 SHA-256。命令结果在 `.local/rpf-254/rehearsal/`。可从 `.local/rpf-128-129/rpf-254-receiver/` 打开配套离线页和账本。 [当前状态](CURRENT_STATE.md#验收与交付)

## 下一阶段任务

以首届 openJiuwen 智能体创新大赛为当前目标。优先把现有可运行的三格、六格对照及独立复核做成可由评委走通的路径。用同场数据展示可复核的零重复写入。ConfigCenter 的既有实跑作为受控第二场景的起点，入选候选以验证结果和授权为准。公布的 DEMO 开发截止为 2026-12-27 24:00，账户内实际资格与格式需核对。 [公开公示](https://www.whaleideas.com/announce/jxgycp/jxwcsj/33418.html)

下一阶段的任务顺序、内部目标、候选冻结、失败回退及所有者决定详见 [参赛执行计划](../项目源文件/UPGRADE_REVIEW.md#参赛执行计划)。
