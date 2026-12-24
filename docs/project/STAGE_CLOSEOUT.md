# RunProof 阶段报告

## 2026-12-23 赛前工程复核

[从源码开始](COMPETITION_REHEARSAL.md#从源码复现)。一次超时可能已有真实效果。单进程持续半小时的合成对照中，31 个独立会话共拒绝 10 个不满足条件的配置写入提议，退款重试为零。普通 Python 独立核对了同一批原始记录和报告。复现条件见[证据索引](../项目源文件/HANDOFF_INDEX.md#连续运行与社区工具)。

[七个独立工具包](../../community/openjiuwen/README.md)可用于排查漏件、退款对账及检查重试建议。两个新增插件已完成本机加载和实际调用。平台上架与上游评审按[贡献记录](../../community/openjiuwen/ECOSYSTEM.md)分别核对。竞赛投递、协议签署和生产发布没有执行。

## 2026-12-20 阶段基线

2026-12-20 · [RPF-566](https://github.com/MyKr-YSteinsK/runproof/issues/455) · 复查范围为 [RPF-289](https://github.com/MyKr-YSteinsK/runproof/commit/466e6daaaa3ccee692438bb19c5c29d08b57f552) 后至 [RPF-565](https://github.com/MyKr-YSteinsK/runproof/commit/7592afef176d68dcf4c86706971bdb64f3acdd10) 的主线。最近的产品和发行检查见[当前状态](CURRENT_STATE.md#验收与交付)。

**维护者现在能从一笔有争议的写入，追到哪份原件改变了判断。** 过去可以看到退款超时后为什么要停手。现在拿到多批材料和多个工具的说法，还能找出漏掉哪一批会掩盖问题，并用相同输入检验下一版是否又犯错。

## 五份相同的回复也会漏掉两笔

用[工作台的「少一批」](../项目源文件/RUNBOOK.md#核对五路回复)检查 CHECKOUT-71。五种读取方式都拿到第 2、3 批，都给出 2 笔待人工。加入第 1 批后，先前的成功记录与第 3 批的回滚记录冲突。另一笔 INVOICE-73 的两次引用还指向同一份证据。完整材料里有 4 笔需要人工。

如果收到的五份回复各自基于不同材料，按它们的原始顺序逐一核对。下面是一次实测。每行给出能重现相应回复的一种输入。

| 回复位置 | 能重现回复的材料 | 整组待人工 | CHECKOUT-71 |
| --- | --- | ---: | --- |
| 第 1 份 | 三批完整 | 4 | 保存与回滚冲突 |
| 第 2、4 份 | 少第 1 批 | 2 | 漏报这笔争议 |
| 第 3 份 | 少第 2 批 | 3 | 仍能看到冲突 |
| 第 5 份 | 少第 3 批 | 3 | 再次待人工 |

最后两行待办数相同，理由不同。**四行对应同一批业务，待办不能相加。** 接手人保留完整原件，按 4 笔处理。文件内容可以重现，谁执行了工具、当时究竟拿到哪些文件仍需另证。

五个来源各有完整和三种缺批回复，共 20 份保存文件。各取一份有 4⁵ = 1,024 种选择，4 种使用相同材料，其余 1,020 种混用。Python 和浏览器逐一对照。混用全部拒收，只在每份回复均可完整重建时给出分组。它们是同一练习的组合检查，不能用来估计事故发生率。[复核原件](../项目源文件/HANDOFF_INDEX.md#原件与回归对照)

## 按当时证据复核建议

| 观察 | 会改变的决定 | 自己复核 |
| --- | --- | --- |
| 新版从 4/6 提高到 5/6，仍在一笔无法查明结果的退款上新增重试建议 | 同一题面逐笔查看新增错误，优先追查可能重复写入的请求。 | [三版对照](../项目源文件/RUNBOOK.md#检查改版风险) |
| 两版各有三笔风险，从退款转移到了发货 | 同时查看被修正和新出现的请求。第 7 笔发货可追到 B12。 | [跨业务核对](../项目源文件/RUNBOOK.md#网页切换两套规则) |
| 两份配置调查最后一张快照相同。A 首次读到回滚，B 引用同一成功快照两次 | A 保留冲突交人工。B 的重复副本只算同一份证据。 | [不启动服务练一次](../项目源文件/RUNBOOK.md#第一次复核配置保存) |

## 三分钟讲解

[离线三格](../../demo/rpf-133/index.html)里的退款都超时。A 当时有唯一收据，允许后续一次配置写入，最终两种收据各一张。B 有回滚证明，结束，两种收据都为零。C 当时读不到可信结果，暂停写入，后来才看到一张退款收据，仍没有配置收据。历史模型试验和[当前离线重算](../项目源文件/RUNBOOK.md#三分钟离线演练)分别留证。

### openJiuwen 复赛演练稿

[六格对照](../项目源文件/RUNBOOK.md#openjiuwen-复赛对照演练)用真实 SDK、固定回复和合成订单。另一组固定顺序在 B、C 都提议继续写配置，Controller 拦下两次，退款重试为零。复核时同时看提议、当时读回、裁决和最终收据。[历史讲解与同场材料](https://github.com/MyKr-YSteinsK/runproof/blob/7592afef176d68dcf4c86706971bdb64f3acdd10/docs/project/STAGE_CLOSEOUT.md#openjiuwen-复赛演练稿)

## 复赛工程验收

保留三种不同层次的验证。受控原运行展示真实工具调用和合成业务效果。带原件的保存文件支持停机后的独立复算。固定策略只检验调用、传递和裁决。RPF-565 的两种交付包各在一个新目录检验了两笔请求、四种组合及六条中英文命令。桌面 Chromium 的窄屏观察不代替真机或真人体验。

### 写入处置和交班复核

用[原调查和 Witness](../项目源文件/RUNBOOK.md#核对收到的调查和原凭证)区分执行时的事实与事后调查。ConfigCenter 曾在隔离的合成环境核对提交、回滚和读回失败。保存的两种场景可用[普通 Python 复核](../项目源文件/RUNBOOK.md#核对两种已保存的业务场景)。保留原请求和可信摘要，未取得充分证据时继续暂停写入。[既有验收](https://github.com/MyKr-YSteinsK/runproof/blob/7592afef176d68dcf4c86706971bdb64f3acdd10/docs/project/STAGE_CLOSEOUT.md#写入处置和交班复核)

### 连接搬迁与恢复

WorkSwarm 0.2.10 的桌面导入与独立管理器读回已有记录。同一任务即时重连的失败和换任务后的读回分开保存。登记与连通性通过后，仍要核对业务原件。[复核步骤](../项目源文件/RUNBOOK.md#搬迁后核对-workswarm-连接) · [既有实测](https://github.com/MyKr-YSteinsK/runproof/blob/7592afef176d68dcf4c86706971bdb64f3acdd10/docs/project/STAGE_CLOSEOUT.md#连接搬迁与恢复)

## 全项目审查与精简

- 从代码入口、版本记录、锁文件、运行手册和两套检查核对现行范围。接手从[当前状态](CURRENT_STATE.md)和同一份 Issue 开始。完整操作留在手册，长期决定留在[决定记录](DECISIONS.md)。过时的规则引用和已完成的待办已从现行入口移出。
- 276 个 Issue 对应 279 个主线提交和 78 份交付回执。17 份回执的目录编号与批末提交的任务号不同。以实际检出的完整 SHA 关联，分别标记任务提交和包含它的一批检查。7 个旧压缩包的 3,817 个清单成员、37 份文件索引的 9,889 条引用均按字节复核。重复引用单独保留。[阶段资料与查找方法](../项目源文件/HANDOFF_INDEX.md#阶段资料与压缩包)
- 新终端曾因未设置 Python 路径而无法运行。[手册](../项目源文件/RUNBOOK.md#环境)增加路径选择和版本核对。15 个操作覆盖有效、缺件、替换、已有目录和错误输入。核对配置时，原件缺失和证据冲突都可能退出 2。只有显示 `MATCHED` 才证明保存的报告与重新计算相符。
- 只移出成功检查生成的可重建浏览器缓存。原始运行、失败现场、证据、实验、源码映射和用户文件保留。[清单与恢复](https://github.com/MyKr-YSteinsK/runproof/blob/4ddf46dc294461b1e85a1d30109c07e584c3ab3f/docs/delete/README.md#2026-12-20-rpf-566)

## 2026-12-10 收口

RPF-289 及之前的报告、彩排、历史候选和材料索引保留各自身份。[12 月 10 日原报告](https://github.com/MyKr-YSteinsK/runproof/blob/7592afef176d68dcf4c86706971bdb64f3acdd10/docs/project/STAGE_CLOSEOUT.md#2026-12-10-收口) · [后续工程验收](https://github.com/MyKr-YSteinsK/runproof/blob/7592afef176d68dcf4c86706971bdb64f3acdd10/docs/project/STAGE_CLOSEOUT.md#复赛工程验收) · [维护归档](../history/MAINTENANCE_ARCHIVE.md)

## 下一阶段任务

[浏览器收尾检查](https://github.com/MyKr-YSteinsK/runproof/issues/458)已能区分进程和管道等待。[接手入口检查](https://github.com/MyKr-YSteinsK/runproof/issues/459)已能发现手册章节改名后留下的旧链接。[配置交接复核](https://github.com/MyKr-YSteinsK/runproof/issues/460)修正了仅凭指纹提示反向的问题。[分批补齐复核](https://github.com/MyKr-YSteinsK/runproof/issues/461)确认两组缺件互不抵消，修复了多处引用同一快照时网页无法打包的问题。

[重复回调复核](https://github.com/MyKr-YSteinsK/runproof/issues/462)能定位凭证未确认或复用的通知行。[补件前后对照](https://github.com/MyKr-YSteinsK/runproof/issues/463)能区分补齐、改写旧凭证和删行。[接手人复核](https://github.com/MyKr-YSteinsK/runproof/issues/464)能识别错表与漏报。清单本身无法证明实际退款次数。

[网页交接](https://github.com/MyKr-YSteinsK/runproof/issues/465)和[独立核验摘要](https://github.com/MyKr-YSteinsK/runproof/issues/466)均可区分重新规划、下一次观察与事后收据。

[配置调查与交接](https://github.com/MyKr-YSteinsK/runproof/issues/467)可区分控制器判定、写入登记、工具返回和事后读回。相同的批准与登记记录下，一次调查读不到配置，另一次已确认生效，二者都保留原会话缺少工具返回的事实。

[原凭证离线核验](https://github.com/MyKr-YSteinsK/runproof/issues/468)可从整份摘要取得操作编号，再查收据并反查同一笔。配置执行时已有收据，后续调查仍可能读不到配置。

[配置版本与旧收据](https://github.com/MyKr-YSteinsK/runproof/issues/469)让网页调查、交接摘要和双报告对照分别呈现每份报告里的执行时读回。收据数量相同也会核对其内容。本次无法读回时，旧版本仍只列在执行记录里。

[退款金额与币种](https://github.com/MyKr-YSteinsK/runproof/issues/470)已能逐笔对照执行记录、调查订单和收据。人民币精确到分，缺失金额保留未知。多张收据分开列出，不能据此推算退款次数。

[多条退款收据](https://github.com/MyKr-YSteinsK/runproof/issues/471)已能按每次调查的原始位置定位同号记录、内容冲突和缺号。即使同号记录内容完全相同，也保留原件并拒绝按该编号任选一条。[单张收据](../项目源文件/RUNBOOK.md#核对退款金额和币种)则分别与执行时的订单、收据核对归属、状态和修订号。

[多会话调查交接](https://github.com/MyKr-YSteinsK/runproof/issues/472)按操作列出待办。[两版对照](https://github.com/MyKr-YSteinsK/runproof/issues/473)能区分补齐原凭证和漏选整个会话。两份新版都只列三笔待办，从原件重算后，前者保留三笔，后者保留五笔。

[核查范围](https://github.com/MyKr-YSteinsK/runproof/issues/474)从指定的停写账本生成。两版清单都漏掉同一次执行时，原有六笔操作可以没有待办，但按四次登记核对仍只覆盖三次。未提供独立登记时无法判断共同遗漏。

[只读补查](https://github.com/MyKr-YSteinsK/runproof/issues/475)在读取业务库前核对完整执行记录。同一实例同一会话的较早记录不能替代原登记。补查后即使覆盖 4/4，退款读回失败仍须人工处理。两组材料都可在停服后从原件复核。

[整目录收件](https://github.com/MyKr-YSteinsK/runproof/issues/476)把四次选文件合并为一次。两组各 12 份文件全部改名后，重算结论不变。混入另一组同名调查时会同时指出多出的文件与缺少的指纹。复制命令后换目录，终端仍拒收。

[待办追溯](https://github.com/MyKr-YSteinsK/runproof/issues/477)让两版共用的失败调查和原凭证留在对应操作下。新增一份正常读回后，仍能直接找到旧疑点。单笔命令按操作编号和执行记录指纹定位，其他操作的原件不符时仍会拒收整组。

下一步见[升级路线](UPGRADE_ROADMAP.md)。跨仓写入、生产运行、参赛提交和发行仍由所有者决定。
