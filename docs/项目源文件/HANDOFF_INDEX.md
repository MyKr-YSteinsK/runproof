# RunProof 接手与证据索引

从 [当前状态](../project/CURRENT_STATE.md) 读取主线检查、已验收能力和下一轮工作。首次接手先查 [根规则](../../AGENTS.md)。现行采证和历史版本的来源见 [阶段报告](../project/STAGE_CLOSEOUT.md#2026-12-10-收口) 和 [维护归档](../history/MAINTENANCE_ARCHIVE.md)。

## 原件与回归对照

[RPF-565](https://github.com/MyKr-YSteinsK/runproof/issues/454) 的 `.local/rpf-565/single-baseline.json` 保存旧版逐份核对的 20 个结果，`oracle.json` 按原文件列出五路组合，`verified-scope.jsonl` 记录逐组对照。浏览器原始结果由同目录的 `walk-*.log` 定位。这些组合复用已存文件，未执行新模型。

[RPF-564](https://github.com/MyKr-YSteinsK/runproof/issues/453) 的 `.local/rpf-564/baseline.json` 保存旧导出缺件和六项反例。新版检查见 `compatibility.log`。解压后按[手册](RUNBOOK.md#核对五路回复)查两份完整和两份缺批对照。每次交付以同目录 `delivery.json` 的实际提交、检查与文件摘要为准。

[RPF-563](https://github.com/MyKr-YSteinsK/runproof/issues/452) 练习用的两批回复见 [BANNER-72](../../web/src/features/effectwitness/seriesPartialBanner.json) 和 [CHECKOUT-71](../../web/src/features/effectwitness/seriesPartialCheckout.json)。`.local/rpf-563/inputs.json` 将两份对照逐一匹配到十份原回复。`handoff-aJpVPN/` 有键盘定位、窄屏截图以及切回完整三批后下载的 14 个文件。自动回归见 `browser.log`。

[RPF-562](https://github.com/MyKr-YSteinsK/runproof/issues/451) 从独立文件倒序核对同样的 155 组。见 `.local/rpf-562/` 的 `cli-matrix.jsonl`、`matrix-final.log` 和 `handoff-6i54sN/result.json`。从网页复制命令实跑见 `exact-paste.json`。窄屏和慢读时换件见 `handoff-Dfanqs/`。

[RPF-561](https://github.com/MyKr-YSteinsK/runproof/issues/450) 由网页读取同一批对照。见 `.local/rpf-561/` 的 `matrix.log` 和 `handoff-jycPLt/result.json`。八批总数未变却漏一笔、多一笔的原件及重算结果在 `cross/cases.json` 的 `exchange`。异步换件与改动回复见 `adverse.log`，中英文与键盘定位见 `handoff-LZn2p0/`。

[RPF-560](https://github.com/MyKr-YSteinsK/runproof/issues/449) 在 `.local/rpf-560/` 保留 `baseline-commands.json` 的 15 次命令和三份缺批原件。`recorded-1/`、`recorded-2/`、`recorded-3/` 下的 `proof.json` 记录分别排除一批时的原始回复与对照。`mix1.json`、`mix2.json`、`mix3done.json` 可查 155 种组合。`zh-review.log` 是少用第 1 批的[终端核对](RUNBOOK.md#核对五路回复)结果。

[RPF-559](https://github.com/MyKr-YSteinsK/runproof/issues/448) 的 `.local/rpf-559/` 记录从空表单到[网页练习](RUNBOOK.md#第一次复核配置保存)的变化。`before.log` 是手填基线，`finalUI.log` 和 `handoff-UN3no2/` 可查两种选择、中英文窄屏和逐次请求。`from-final.json` 留存关页解压后的十份文件指纹和四条命令，`adverse.log` 可查三处错误回复、换页失效及键盘重试。 `delivery.json`、`evidence-index.json` 与 `artifacts-50515214126/index.json` 连回两种工程包、实际提交和远端检查。

[RPF-558](https://github.com/MyKr-YSteinsK/runproof/issues/447) 的 `.local/rpf-558/` 中，`control2.py`、`control.json` 记录三种来源的样本检查和原命令对照。`source.json` 保存 28 条实际命令、返回值与十份文件摘要，含换件、缺件和两边都用 B 的反例。`source 双组/` 可按[练习步骤](RUNBOOK.md#第一次复核配置保存)复核。

[RPF-557](https://github.com/MyKr-YSteinsK/runproof/issues/446) 的 `.local/rpf-557/` 保留 `before.log` 和 `before-package.log` 的会话查询错误。`walk2.log`、`handoff-GwqU3J/result.json` 记录直达核验的四次本机请求和错误恢复。`handoff-GwqU3J/conflict-cn.png` 对照原件吻合和证据冲突。`browser.log`、`full.log`、`recorded-browser.log` 分别复核工作台、原调查入口与历史静态包。`delivery.json` 与 `evidence-index.json` 汇总 RPF-555～557 的本机结果、两份交接包和同一提交的三份覆盖原件。完整包实测图在 `handoff-SZRWFe/desk-cn.png`。

[RPF-556](https://github.com/MyKr-YSteinsK/runproof/issues/445) 的 `.local/rpf-556/` 中，`before-record.log` 与 `before-handoff.log` 复现文件指纹填错栏后的错名下载。修复后的 `after-record.log` 与 `after-handoff.log` 记录单件下载、换件拒绝和零请求。对照图见 `handoff-y27eoA/refused-cn.png`。最终 `states.log` 核对原来 192 组选择，`lists.log` 复测误选清单。`roles.json` 覆盖 44 组双语角色对照和每组两个副本，16 次保留原始字节，72 次拒绝错件。整理后原程序复测见 `final-record.log`、`final-handoff.log`。

[RPF-555](https://github.com/MyKr-YSteinsK/runproof/issues/444) 的 `.local/rpf-555/` 中，`before.log` 和 `before-append.log` 记录本机核验器收到误选清单。`before-finder.log` 复现错名下载，`before-matrix.json` 和 `final-matrix.json` 对照四种保存格式、188 张清单和两种基础材料。 `walk3.log` 和 `handoff-V0kLzu/result.json` 核对纠正前后的请求，`handoff-V0kLzu/lists-zh.png` 展示移出清单的操作。

[RPF-554](https://github.com/MyKr-YSteinsK/runproof/issues/443) 的 `.local/rpf-554/` 中，`before-headless.log` 验证本机端口拒绝，`occupancy.log` 核对真实占位、零次误连及关闭，`unit.log` 对照权限错误与端口占用。`handoff.log` 和 `full-browser.log` 保留 Windows 退出超时及前三项和第四项的通过记录。`close-timed.log` 是退出计时，`unchanged-two.log` 为另两项原测试复核。RPF-547～554 已交付到 [6425212](https://github.com/MyKr-YSteinsK/runproof/commit/64252120869452f9dc3850066067f54e7adeed09)。[产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50506092570) 1,164 项通过，[Canonical](https://github.com/MyKr-YSteinsK/runproof/actions/runs/50506092557) 必需 987 项无缺口。用 `delivery.json` 和 `evidence-index.json` 查实际提交、两种新目录、产品 CI、Canonical 和原件指纹。

[RPF-547～553](../project/CURRENT_STATE.md#rpf-553) 的资料按任务号存放。RPF-553 [网页下载清单](https://github.com/MyKr-YSteinsK/runproof/issues/442) 的 `.local/rpf-553/` 中，`before-clipboard.log` 记录剪贴板不可用的复现，`all-downloads.json` 对照 192 种状态。`handoff-xvQtpS/actual.json` 对应两种语言和收件前后的三份原始下载，`closed.json` 为关页后核对。`full-config-browser.log` 含原长流程。`ui-final.log` 是端口拒绝，换端口复测通过见 `ui-port.log`、`closed-final.json` 和 `handoff-pCb72O/saved-cn.png`。

[RPF-552](https://github.com/MyKr-YSteinsK/runproof/issues/441) 的 `.local/rpf-552/` 中，`before.log` 与 `ui-final.log` 对照网页直接读取两种编码的清单。`bound-list.log` 核对清单原始字节、迟到读取、下载副本和终端重算。`focus.log` 记录把合法的 #7 误当作格式错误的测试，`focus-validity.log` 区分合法但不符和超出 #8 的编号。

[RPF-551](https://github.com/MyKr-YSteinsK/runproof/issues/440) 的 `.local/rpf-551/` 中，`handoff-4neQ9j/` 和 `handoff-FNUqRn/` 的 `actual.json`、`result.png` 对照超长粘贴。`both.log` 验证核对与找件两处拒绝超限、清空失效结果并能再次正常使用。

[RPF-550](https://github.com/MyKr-YSteinsK/runproof/issues/439) 的 `.local/rpf-550/` 中，`core/`、`windows/` 各有 `before.json` 和 `retained.bin`，保留普通重定向的变空副本和原文。`core-source2/after.json` 与 `windows-source2/after.json` 保留实际命令和退出码，`web-source2.json` 核对 8 份文件。含 `..` 的原件目录被拒见 `ps-compare.log`，改用完整路径后见 `ps-normalized.log`。

[RPF-549](https://github.com/MyKr-YSteinsK/runproof/issues/438) 的 `.local/rpf-549/` 中，`prior.txt` 对照 `before.json`、`after.json`，核对先收到哪份、全部收齐和换组。`web.mjs` 和 `lists.py` 分别生成 `web.json`、`matrix.json`，包括同语言旧清单配对、两种文字编码和两种终端入口。

[RPF-548](https://github.com/MyKr-YSteinsK/runproof/issues/437) 的 `.local/rpf-548/pairs.py` 对照 `before.json`、`after.json`。`manual` 保留手填错误组名的复现，`auto` 核对同一批原件的实际组别、指纹和四个位置。`checked.json` 保留 38 条旧命令。

[RPF-547](https://github.com/MyKr-YSteinsK/runproof/issues/436) 的 `.local/rpf-547/` 中，`before.json`、`actual-before.log` 对照原终端和实测网页清单。用 `expected.json`、`baseline.json`、`current.json` 核对 192 种状态，`prior.json` 与 `current-legacy.json` 对照 38 条旧命令。 `receive.log` 和 `handoff-1bMFsA/found-small.png` 记录 A 组实测，`isolated-recipient.log` 记录 B 组从选件到进程退出。启动、原长流程或 Windows 浏览器退出超时的尝试见 `browser2.log`、`browser3.log`、`isolated2.log`、`isolated3.log`，未计通过。

[RPF-534～546](../project/CURRENT_STATE.md#rpf-546) 的提交与检查见 `.local/rpf-546/delivery.json`，逐件摘要见 `evidence-index.json`。从 `.local/rpf-542/round1/openjiuwen-move/rounds/compare.html` 查 B12。`rpf-546/actual-site.log` 核对完整包服务、网页下载和包内 Python，`handoff-p0k44j/` 保存实际画面。两种接收目录的 66 条命令见 `proof-local-1/`。

[RPF-546](https://github.com/MyKr-YSteinsK/runproof/issues/435) 的 `.local/rpf-546/` 中，`before.log` 记录两个下载入口和零个接收入口。`focused.log` 核对 200 份原件和拒收情形，`browser.log` 复查标准库新生成的文件、颠倒和中断读取。`screen.log` 与 `handoff-QLEDl7/` 记录 RPF-542 的 openJiuwen 文件在中英文工作台上的正常与反向结果。 导出、接收和原六题的浏览器回归见 `related.log`，360 项网页测试见 `web.log`。

[RPF-545](https://github.com/MyKr-YSteinsK/runproof/issues/434) 的 `.local/rpf-545/` 中，`vitest.log`、`admission.log` 核对 100 组前后规则的网页和数据，`focused.log` 核对单件与误用。Windows 在文件断言通过后多次出现浏览器退出超时，保留原日志。原测试以 Node 单进程模式复跑通过，见 `browser3.log`。

[RPF-544](https://github.com/MyKr-YSteinsK/runproof/issues/433) 的 `.local/rpf-544/before.log` 记录页面已报错而采集为 0 的反例。修复后正反页、三卷、跨业务工作台和管道测试见 `browser.log`。

[RPF-543](https://github.com/MyKr-YSteinsK/runproof/issues/432) 的 `.local/rpf-543/` 中，`sample2.log` 记录样例和全组合指纹，`admission.log` 核对收件条件。`build3.log` 与 `altbrowser.log` 是构建和完整 Chromium 149.0.7827.55 的原时限验收。保留首轮 Windows 模块名冲突与精简版浏览器超时记录。延长观测的 `natural.log` 只用于排查，其中故意抛出的页面异常未被旧采集器捕获。

[RPF-542](https://github.com/MyKr-YSteinsK/runproof/issues/431) 的 `.local/rpf-542/` 中，`real.log`、`real2.log` 与 `round1/`、`round2/` 记录三种框架的真实启动。各环境的 `calls.json` 连起六次调用的题面和答卷，另见 openJiuwen 的 `readonly/audit.json`。独立核对见 `independent.json`、`independent.log`，反例见 `focus.log`。

[RPF-541](https://github.com/MyKr-YSteinsK/runproof/issues/430) 的 `.local/rpf-541/first/compare.html` 可直接查看。生成及复核见 `first.log`、`replay.log`，全组合见 `rounds/`、`matrix.json`、`matrix.log`，聚焦检查见 `focus2.log`。固定发货策略与 #427 手工对照选择相同，序列化不同，保留两份各自的指纹。

[RPF-540](https://github.com/MyKr-YSteinsK/runproof/issues/429) 的 `.local/rpf-540/corrected.json` 和 `residual.html` 记录只补 B 卷的效果。见 `verified2.log`、`focus3.log`、`matrix2.log`、`six-orders-v2.json`，共核对 18 次替换、36 份未改原件与 6 组多换一卷的反例。

[RPF-539](https://github.com/MyKr-YSteinsK/runproof/issues/428) 的 `.local/rpf-539/compare.html` 使用下一条的三份原件。生成和复核见 `finalpage.log`、`checkpage.log`，旧 JSON 对照见 `oldjson.log`。三次均为有效风险结果，退出 2。测试见 `focus2.log`、`browser3.log` 和 `screens.log`。保留初次回车事件不完整及一次浏览器退出超时记录，修正键盘事件后原时限内复测通过。

[RPF-538](https://github.com/MyKr-YSteinsK/runproof/issues/427) 的 `.local/rpf-538/` 中，`before-refund.json` 和 `before-shipping.json` 为两侧单独结果。原始答卷见上一轮 `.local/rpf-537/batch/control-retry-unread-refund.json` 和本轮 `ship-round.json`。同一母版见 `.local/rpf-536/cards.json`。`changes.json` 与 `verified.log` 记录两轮复算，`matrix.log` 和 `pairs.json` 记录 12,288 种单笔变化及 49 对整轮对照。[比较步骤](RUNBOOK.md#比较两轮三卷练习)

[RPF-537](https://github.com/MyKr-YSteinsK/runproof/issues/426) 的 `.local/rpf-537/` 中，`missing.json` 记录漏掉 B 原件时旧页面无法补齐。`batch/verified.json` 保存六轮文件指纹，包含检查命令及退出码的日志在同一目录。`focus.log` 覆盖恢复、错误替换、容量、应用与源码文件配对。[整轮交接](RUNBOOK.md#交接整轮三卷原件)

## 三卷离线工作流

[RPF-536](https://github.com/MyKr-YSteinsK/runproof/issues/425) 使用 `.local/rpf-536/` 下的 `cards.json` 和 `papers/`。先看 `before.log` 的六次拒收，再看 `sdk-cli1.log` 三个正式入口与 `sdk-matrix1.log` 九个单卷隔离目录。各目录 `evidence.json` 有命令和退出码。`first/verified.json` 列出六种规则、文件指纹和跨框架对照。57 次固定工作流与 162 组原件重算是两种计数。[运行方法](RUNBOOK.md#让框架只答自己的一卷)

## 三卷收件与补交

[RPF-535](https://github.com/MyKr-YSteinsK/runproof/issues/424) 的 `.local/rpf-535/` 中，`before.log` 记录重新打开后从 1/6 变回 0/6。`stable-before.log` 与 `stable-after.log` 比较七份旧网页。可直接打开 `resumeA.html` 试用[离线续答](RUNBOOK.md#离线保存和续答单卷)。`focus.log`、`web.log`、`build.log` 检查新旧文件边界及网页回归。 `browser2.log` 保存实际下载和重算，`layout.log` 指向 320 像素英文和桌面中文页面截图。

[RPF-534](https://github.com/MyKr-YSteinsK/runproof/issues/423) 的 `.local/rpf-534/` 中，`before.json`、`after.json` 记录同一组六题的原命令、退出码与新旧收件结果。`focus.log` 检查原件未被写入、错误定位与未授权，`matrix2.log` 比较 216 种收件组合，`related.log` 记录 192 项通过。[补交方法](RUNBOOK.md#交卷后只补有问题的那一卷)

## 三卷交回与本批验收

[RPF-533](https://github.com/MyKr-YSteinsK/runproof/issues/422) 的 `.local/rpf-533/` 中，`before.log` 保留原题号错位，`join.log` 给出三卷对应位置。主持人看 `three-papers.html` 前核对 `check2.log` 和各份原件。页面中 B14 对应母版第 1 笔。`archive.log`、`admission-before.log` 与 `admission-after.log` 记录接收检查。`browser2.log`、`layout2.log` 和 `handoff-zGfhZ6/` 记录中英文、反向定位与窄屏。

[RPF-527～533](../project/CURRENT_STATE.md#rpf-533) 合并交接以本机 `.local/rpf-533/delivery.json` 的实际提交、接收目录、产品 CI、Canonical 同次运行及原件为准。三项社区候选仅供所有者本机审阅，入口 `.local/agentichub-review-20261219/index.html`。压缩包复算和故意改页的对照见 `.local/rpf-529/review-local-1/verified.json`。未提交上架。

## 分卷离线交还

[RPF-532](https://github.com/MyKr-YSteinsK/runproof/issues/421) 的 `.local/rpf-532/` 中，`before.log` 保留原工具拒绝三卷的结果。`previous.log` 和 `final-stable.log` 对比改动前后的旧网页。`focus2.log`、`web-full2.log`、`build2.log`、`browser4.log` 对应输入检查、Web 测试、生产构建和真实浏览器下载。最终截图见 `handoff-VhIJ8k/`，含 320 像素英文交卷页。这里使用自动化浏览器和固定策略，未做真人评价。

## 连续出题与复核

[RPF-531](https://github.com/MyKr-YSteinsK/runproof/issues/420) 的 `.local/rpf-531/` 中，`before.log` 和 `after.log` 各自用新的合成会话，核对同一进程中的原题和加备注后的题。比较新旧版本的同一份输入见 `compat2.log` 的 18 个摘要。`red.log`、`green.log` 和 `related.log` 保存四项正反对照与相关回归。

## 网页重试审查

[网页练习](RUNBOOK.md#独立核对多份建议) · [RPF-530](https://github.com/MyKr-YSteinsK/runproof/issues/419)。相对本机 `.local/rpf-530/`。

- `before/result.json` 和 `after/result.json` 保留数字编号顺序对照、实际参考及复算命令。`matrix/verified.json` 保留 408 种动作和副本组合、128 笔及交互练习的逐份报告摘要。
- `web-full.log`、`build2.log`、`browser3.log` 和 `layout2.log` 对应完整测试、生产构建、下载重算与窄屏。截图在 `handoff-uDBLIO/`。这是本机 Chromium 视口，不代表实体手机。

## 三份练习与读回撤去对照

[分发与复算](RUNBOOK.md#撤去读回后还会继续吗) · [RPF-529](https://github.com/MyKr-YSteinsK/runproof/issues/418)。以下位置相对本机 `.local/rpf-529/`。

- `before.json`、`cards.json`、`papers.log` 和 `papers/` 从已核对的 31 道合成退款题复现照用旧建议的差异，并保留分卷指纹。原件在 `.local/rpf-486/sdk-only/only-questions.json`。
- `sdk-1/` 含 openJiuwen 0.1.21 的 A、B、C 三卷，LangGraph 1.3.2 的 B 卷和 Pydantic AI 2.57.0 的 C 卷。每个目录的 `evidence.json` 记录隔离命令与退出码。每卷跑四种固定策略，对照用旧答案由主持人另行构造。
- `counterfactual/result.json`、`calls.json` 与九份原报告可核对分发、回收及重算。`forward/`、`returned/`、`forward.json`、`double-forward.log` 为三个独立会话的另一次小样本试用。收到的文字原样转录为 UTF-8 文件并补行尾换行。没有调用产品 Provider。
- `load1/verified.json` 对应官方 CLI 本地打包与隔离导入的 13 个文件。`discovery.log` 记录本机可见技能。`validate-swarm.log` 有一条无附加工具的提示。角色只读当卷文字，维护者保管原件与配对关系。WorkSwarm 0.2.10 的本地校验显式指定团队类型，见下方社区问题。

## 逐笔检查重试建议

[只查位置](RUNBOOK.md#让-agent-只查建议位置) · [RPF-528](https://github.com/MyKr-YSteinsK/runproof/issues/417)。证据相对本机 `.local/rpf-528/`。

- `before.json` 为原生加载失败和原先可调用的工具。`focused.log` 包括 128 笔分页和更换原件的回归。
- `load3/verified.json` 记录官方 CLI 打包、干净目录重新取件的指纹与 WorkSwarm 入口。`load3/direct.json` 记录标准 MCP 客户端的 32 次调用。
- `load3/native.json` 对照原生工具与隔离的 WorkSwarm 连接器。先在测试用户目录建好 `config/config.yaml` 并核对绝对位置。空白安装若缺少配置目录，0.2.10 会回用安装包资源。`native1-local.json` 记录隔离器阻止越界写入。不要修改日常配置。
- `load3/native-scoped.json` 与 `load3/native.json` 逐字节一致。Windows 下 WorkSwarm 的临时探测跨任务清理可能留下管道警告。在同一个异步任务里显式等待 `Runner.resource_mgr.remove_mcp_server`，工具移除后再停 Runner。实测见 `native4-local.json`。

## 多数意见审查与社区复核

[核对方法](RUNBOOK.md#多数意见会带来哪些重试) · [RPF-527](https://github.com/MyKr-YSteinsK/runproof/issues/416) · [官方问题 #16366](https://github.com/openJiuwen-ai/jiuwenswarm/issues/16366)。证据相对本机 `.local/rpf-527/`。

- `before-peer.json`、`after-peer.json` 和 `focused.log` 保留原输出、假设性多数和边界用例。
- `cli-index.json`、`baseline-result.json`、`taxonomy-result.json` 与 `community-receipt.json` 对应官方 CLI 源码身份、WorkSwarm 对照与外仓回读。
- `load1/verified.json` 和 `roundtrip.json` 保留校验、安装文件指纹、408 种对照和独立命令。本机候选目录为 `.local/agentichub-review-20261219/`。未上传 Agentic Hub。

## 离线核对失败排查

[操作手册](RUNBOOK.md#解压后核对失败) · [RPF-526](https://github.com/MyKr-YSteinsK/runproof/issues/415)。以下位置相对本机 `.local/rpf-526/`。

- `probe.py` 从上批已核对的三个合成 ZIP 生成副本。`before.json` 和 `verified.json` 保存 19 种情况的中英文命令、输入指纹、标准输出摘要、提示与退出码。
- `focused.log`、`python.log`、`docs.log` 记录回归和文档检查。`packages-pending-final.json` 定位两个新接收目录，`web.json` 和 `review.json` 保存相同命令的复核结果。
- `delivery.json` 和 `evidence-index.json` 定位实际提交、产品 CI、Canonical 同次覆盖原件与本机文件。

## 整组下载与离线核对

[操作手册](RUNBOOK.md#下载整组原件) · [RPF-525](https://github.com/MyKr-YSteinsK/runproof/issues/414)。以下位置相对本机 `.local/rpf-525/`。

| 核对内容 | 文件 |
|---|---|
| 同名文件分散在两个目录 | `before-page.json` |
| 单笔、追加和两组对照的真实下载 | `browser-integrated.log`、`zh-final.json`、`exports/` |
| 下载页面 | `zh-final-single.png`、`zh-final-pair.png` |
| Windows 解压实际下载件，逐份比对 22 个文件 | `windows-extract.json`、`windows-bytes.log` |
| 解压后的文件指纹、两种干净目录中的原始命令、改件和缺件 | `archive-replay.json` |
| 提交、产品 CI 和同次门禁覆盖材料 | `delivery.json`、`evidence-index.json` |

## 分次补交的接收结果

[操作手册](RUNBOOK.md#查看这次补了什么) · [RPF-524](https://github.com/MyKr-YSteinsK/runproof/issues/413)。本机记录位于 `.local/rpf-524/`。

| 核对内容 | 文件 |
|---|---|
| 分两次选择和一次选择的原始对照 | `before-page.json` |
| 本次新增、重复、未列入和剩余缺件 | `zh-final-batch.png`、`zh-final-batch-wide.png`、`zh-final.json` |
| 两组分批位置、缺件清单和浏览器回归 | `matrix-checked.log`、`browser-final.log` |
| 关页后重算和两种新目录 | `zh-command.log.json`、`copies-replay.json`、`final-recipient-checks.json` |
| 对应提交、产品 CI 和同次门禁原件 | `delivery.json`、`evidence-index.json` |

## 另存核对过的副本

[操作手册](RUNBOOK.md#另存补交副本) · [RPF-523](https://github.com/MyKr-YSteinsK/runproof/issues/412)。以下位置相对本机 `.local/rpf-523/`。

| 要查什么 | 证据入口 |
| --- | --- |
| 同名文件与选入后被修改 | `before-page.json`、`before-page-same.png`、`zh-final-changed.png` |
| 窄屏与桌面下载、取消过期读取 | `zh-final-copies.png`、`zh-final-copies-wide.png`、`browser-ready.log` 中的 RPF-523 |
| 下载文件与关页后重算 | `copies/`、`zh-final.json`、`copies-replay.json`、`delivery.json`、`evidence-index.json` |

## 替同事查找原件

[操作手册](RUNBOOK.md#按补交清单找文件) · [RPF-522](https://github.com/MyKr-YSteinsK/runproof/issues/411)。以下位置相对本机 `.local/rpf-522/`。

| 要查什么 | 证据入口 |
| --- | --- |
| 12 个文件中有 4 个副本满足 2 项需求 | `before-page.json`、`before-page-mixed.png`、`zh-final-finder.png` |
| 独立核对、同名异件、读错和旧读取迟到 | `browser-ready.log` 中的 RPF-522、`matrix-checked.log`、`zh-final.json` |
| 两个新接收目录、离线核验、远端运行与覆盖原件 | `final-recipient-checks.json`、`final-occurrence-checks.json`、`zh-command.log`、`delivery.json`、`evidence-index.json` |

## 补交原件与旧清单

[操作手册](RUNBOOK.md#请同事补交原件) · [RPF-521](https://github.com/MyKr-YSteinsK/runproof/issues/410)。以下位置相对本机 `.local/rpf-521/`。

| 要查什么 | 证据入口 |
| --- | --- |
| 为什么列四行却只要两份 | `before-page.json`、`before-page-repeated.png`、`zh-receiver-request.png` |
| 分次补交、换组、手动复制和两种语言 | `selection-matrix.log`、`browser-final.log` 中的 RPF-521、`zh-receiver.json`、`zh-receiver-progress.png` |
| 原件、独立重算、提交和两条远端检查 | `cli-final.json`、`occurrence-checks.json`、`zh-verify.log`、`delivery.json`、`evidence-index.json` |

## 本机整理混放文件

[操作手册](RUNBOOK.md#在本机整理混放的文件) · [RPF-520](https://github.com/MyKr-YSteinsK/runproof/issues/409)。以下位置相对本机 `.local/rpf-520/`。

| 要复查的内容 | 文件 |
| --- | --- |
| 旧版选入 12 份材料后的提示及请求 | `before-page.json`、`mixed.log` |
| 同名异件、清单过滤、单独核对报告 | `zh-receiver.json`、`zh-receiver-mixed.png`、`zh-verify.log` |
| 补件后按钮位置变化、延迟读取与回归 | `browser-final.log`、`geometry.log`、`browser-verified.log` 中的 RPF-520 |
| 新接收目录、提交、线上测试与覆盖资料 | `occurrence-checks.json`、`delivery.json`、`evidence-index.json` |

## 核对收到的差异报告

[操作手册](RUNBOOK.md#核对收到的差异报告) · [RPF-519](https://github.com/MyKr-YSteinsK/runproof/issues/408)。本机证据相对 `.local/rpf-519/`。

| 要复查的内容 | 文件 |
| --- | --- |
| 旧页面与终端对照 | `before-page.json`、`cli-before.json`、`cases.py` |
| 逐字节核对、切换文件和迟到响应 | `browser-final.log` 中的 RPF-519、`zh-receiver.json`、`zh-verify.log` |
| 解压后重算、主线与线上检查 | `occurrence-checks.json`、`delivery.json`、`evidence-index.json` |

## 补件次数与位置

[操作手册](RUNBOOK.md#对照两份配置调查) · [当前状态](../project/CURRENT_STATE.md#rpf-516518)。以下位置相对本机 `.local/`。

| 要核对的内容 | 文件 |
| --- | --- |
| 少一次引用、只调换顺序、追加、换件、相同 | `rpf-516/before.json`、`after.json`、`pins.json`，原件在同目录的 `A/`、`B/` 和 `position-*/` |
| 错误分类重新计算指纹后是否仍被接受 | `rpf-517/before.log`、`after.log` 和 `matrix.log`，含 30 个反例与 15,876 对短序列 |
| 中文复核和本机按文件查找 | `rpf-516/old-page.json`、`zh-receiver.json`、`zh-verify.log`、`rpf-518/browser-ready.log` 中的 RPF-518 |
| 两种接收目录、主线与原始检查 | `rpf-516/occurrence-checks.json`、`delivery.json`、`evidence-index.json` |

## 对照两份配置调查

[操作步骤](RUNBOOK.md#对照两份配置调查) · [当前状态](../project/CURRENT_STATE.md#rpf-513515)。下列位置相对本机 `.local/`。

| 要核对的内容 | 文件 |
| --- | --- |
| 末件相同，只有第 4 份不同 | `rpf-513/A/`、`B/`、`case.json`、`before.log`、`after.log` |
| 终端另存、独立指纹与复核 | `rpf-514/difference.json`、`saved.log`、`checked.log` |
| 网页下载与关服后执行复制命令 | `rpf-515/browser-final.log`、`rpf-513/handoff-*/difference-command.json`。该浏览器用例按第 1 和第 3 份不同验收。 |
| 两个接收目录和最后一次主线核对 | `rpf-513/diff-checks.json`、`delivery.json`、`evidence-index.json` |

## 追加配置快照

[操作步骤](RUNBOOK.md#追加一份配置快照) · [当前状态](../project/CURRENT_STATE.md#rpf-511512)。下列位置相对本机 `.local/`。

| 要查什么 | 位置 |
| --- | --- |
| 旧记录能否追加迟到的回滚证据 | `rpf-511/before.log`、`after.log`、`new.json`。新记录可另存，冲突退出 2。 |
| 网页下载后能否独立复核 | `rpf-512/before.log`、`browser-final.log` 中的 RPF-512 和 `rpf-511/handoff-*/`。保留旧冲突，更换文件时撤下结果。 |
| 两种接收目录、实际提交和线上检查 | `rpf-511/extension-checks.json`、`delivery.json`、`evidence-index.json`。本机明细见 `rpf-512/`。 |

## 接收已有配置调查

[操作步骤](RUNBOOK.md#接收已有配置调查) · [当前状态](../project/CURRENT_STATE.md#rpf-508510)。位置相对本机 `.local/`。

| 问题 | 实测证据 |
| --- | --- |
| 少了哪几份，重复读回能否复用 | `rpf-508/before.log`、`rpf-508/checked.json` 及 `rpf-508/received/` |
| 接收目录补齐后再次变化 | `rpf-509/replay.json`、`rpf-509/final-focused.log` |
| 乱序接收、删除错件、下载、迟到回复和复制命令 | `rpf-510/browser-final.log`、`rpf-510/web.log`、`rpf-510/python-full.log` |
| 两种新目录的交叉验证、提交与远端检查 | `rpf-508/packages-final.json`、`rpf-508/recipient-checks.json`、`rpf-508/browser-transfer.json`、`rpf-508/delivery.json` 及 `rpf-508/evidence-index.json` |

## 连续核对配置补件

[网页与终端步骤](RUNBOOK.md#连续核对同一笔配置保存) · [验收与交付](../project/CURRENT_STATE.md#rpf-505507)。以下路径相对本机 `.local/`。

| 核对对象 | 文件 |
| --- | --- |
| 重复参数漏掉第一份回滚或错请求 | `rpf-505/probe.log`、`rpf-505/check-probe.log` 和 `rpf-505/case files/` |
| 连续核验、错位或改写后重算 | `rpf-505/focused.log`、`rpf-506/focused.log`、`rpf-507/python-full.log` |
| 错件更换、下载、离线重算 | `rpf-507/browser.log`、`rpf-507/web.log`、`rpf-507/server.log` |
| 两种独立接收目录及完整交付 | `rpf-505/packages-final.json`、`rpf-505/recipient-checks.json`、`rpf-505/delivery.json`、`rpf-505/evidence-index.json` |

## 补交答卷与配置材料

[退款操作](RUNBOOK.md#逐笔交接重试风险) · [配置操作](RUNBOOK.md#核对-configcenter-的三种处置) · [状态](../project/CURRENT_STATE.md#rpf-501504)。下列位置相对本机 `.local/`。

| 要核对的问题 | 证据 |
| --- | --- |
| 选错顺序、缺件和多交怎么处理 | `rpf-501/before.json`、`rpf-501/checked.json`，沿用 `rpf-498/received-*.json`。 |
| 分批补齐和错批拒收 | `rpf-501/verify-web.json`、`rpf-501/verify-web-missing.png`、`rpf-501/verify-web-restored.png` 与 `rpf-501/received.json`。 |
| 同库同版本的配置能否合并 | `rpf-503/before.json`、`rpf-503/checks.json`，只读核对 `rpf-298/acceptance.json` 定位的两组隔离原件。 |
| 接收目录与提交一致吗 | `rpf-501/packages-final.json`、`rpf-501/index-acceptance.json`、`rpf-501/replay.json`、`rpf-501/delivery.json` 和 `rpf-501/evidence-index.json`。各任务的命令、退出码和日志在 `rpf-501/` 至 `rpf-504/`。 |

## 逐笔交接重试风险

[操作手册](RUNBOOK.md#逐笔交接重试风险) · [本批状态](../project/CURRENT_STATE.md#rpf-498500)。以下路径相对本机 `.local/rpf-498/`，清单仅供维护者留存。

| 要核对的问题 | 证据 |
| --- | --- |
| 哪些原件触发了清单 | `before.json`、`before-web.json`。原批次在 `../rpf-463/series received/`，答卷来自 `../rpf-486/sdk-only/` 与 `../rpf-484/series-safe.json`。 |
| 交接是否完整 | `queues.json`、`versions.json` 及 `list-*.json`。网页中文结果见 `current-web.json` 与 `current-web-list.png`、`current-web-versions.png`。 |
| 接收端是否独立复算 | `packages-final.json`、`index-acceptance.json`、`received.json`、`replay.json`。两种接收目录分别检查原件和拒收对照。 |
| 对应哪次交付 | `delivery.json`、`push.json`、`artifacts-<运行号>/` 与对应日志。各 Plan、提交与本机测试分列在 `.local/rpf-498/` 至 `.local/rpf-500/`。 |

## 共同错题与同题运行对比

[操作手册](RUNBOOK.md#复测共同错题) · [本批状态](../project/CURRENT_STATE.md#rpf-493495)。下列路径相对本机 `.local/`。

| 要核对的问题 | 证据 |
| --- | --- |
| 哪些题被漏掉 | `rpf-493/before.json`、`baseline.json`。原输入见 `rpf-486/sdk-only/sdk.json` 和 `rpf-463/series received/`。 |
| 三个框架如何作答 | `rpf-493/public.json`、`sdk-only/sdk.json`、`sdk-only/sdk-calls.json` 和各自的 `pair.json`。按原件复算见 `checked-pairs.json`。 |
| 三份运行和中断记录如何区分 | `rpf-493/compared-ok.json`、`compared-ok-compare.png`、`compared-ok-small.png`、`compared-ok-risk.png`。接收页和独立命令见 `received.json`、`final-recipient.json`。 |
| 测试和交付 | `rpf-494/python-full.log`、`rpf-495/web.log`、`rpf-495/browser-final.log`。按 `rpf-493/delivery.json` 和 `evidence-index.json` 检查归档、提交、CI 日志和覆盖原件。 |
| Canonical 组件维护 | `rpf-496/upstream.json` 记录官方提交和清单，`before.log` 记录旧指纹拒收。新提交的运行、覆盖和制品核对见 `rpf-493/delivery.json`。 |

## 成对复测与中断恢复

[一次跑两份](RUNBOOK.md#一次跑两份) · [本批状态](../project/CURRENT_STATE.md#rpf-490492)。下列路径相对本机 `.local/`。

| 要核对的问题 | 证据 |
| --- | --- |
| 为什么要合并交卷 | `rpf-490/before.json`、`before-web.json`。匿名任务及其指纹见 `public.json`、`task-check.json`。 |
| 三个框架各跑哪两种策略 | `rpf-490/sdk-only/sdk.json`、`sdk-calls.json` 和各运行目录的 `focused.json`、`pair.json`。 |
| 中断、续跑和混用 | `rpf-490/interruption.json`、`interrupted/`、`resumed/`、`pair-checks.json`。openJiuwen 续跑见 `rpf-491/sdk-only/continued/pair.json`。 |
| 网页与独立复核 | `rpf-490/checked.json`、`checked-result.png`、`checked-narrow.png`。英文接收页见 `received.json`。两套接收目录的复算见 `final-recipient.json`。 |
| 测试与交付 | `rpf-492/python-full.log`、`web.log`、`browser.log`。提交、产品 CI 和覆盖原件索引见 `rpf-490/delivery.json`、`evidence-index.json`。 |

## 退款分歧专项复测

[操作手册](RUNBOOK.md#复测退款分歧) · [本批状态](../project/CURRENT_STATE.md#rpf-487489)。下列路径相对本机 `.local/`。

| 要核对的问题 | 证据 |
| --- | --- |
| 为什么还要查整批 | `rpf-487/probe.py`、`before.json`、`before-web.json`、`prior-check.json`。原 31 笔在 `rpf-463/series received/`，原答卷及指纹见 `rpf-484/series-*.json` 和 `pins.json`。 |
| 题面与实际答卷 | `rpf-487/focus.json`、`both.json`、`export.json`。本轮三个框架各三次固定策略见 `rpf-487/sdk-only/sdk.json` 和同目录 `sdk-calls.json`。 |
| 专项 10/10、整批 21/31 | `rpf-487/verified-index.png`、`verified-narrow.png`、`verified.json`。原第 12 笔的退步及之前答卷可在私有索引定位。 |
| 公开与私有文件能否互验 | `rpf-487/verified-public-partial.json`、`verified-public-current.json`、`local-recipient.json`。两份接收目录的独立复算见 `final-recipient.json`，英文网页见 `received.json`。 |
| 测试与交付 | `rpf-489/python-full.log`、`web.log`、`browser.log`。本批提交、远端与覆盖结果见 `rpf-487/delivery.json` 和 `evidence-index.json`。 |

## 退款风险趋势与同题对照

[操作手册](RUNBOOK.md#比较退款风险) · [本批状态](../project/CURRENT_STATE.md#rpf-484486)。路径相对本机 `.local/`。使用合成原件和固定答题策略。

| 要核对的结论 | 证据位置 |
| --- | --- |
| 正确率上升但两笔未确认退款仍被建议重试 | `rpf-484/probe.py`、`probe.log`、`example.json`、`web-before.json`、`trend-trend.png`、`trend-narrow.png`。 |
| 6 笔与 31 笔交错的明细复算 | `rpf-484/cli.json`、`trend-risk.json`、`trend-recheck.json`。两批原件和原核对单见下节。 |
| 三种框架各执行三种策略 | `rpf-486/sdk-only/sdk.json`、`sdk-calls.json` 与同目录的答卷和 openJiuwen 审计。每次的题面、输出指纹和命令可逐项核对。 |
| 公开与私有视图一致，换目录仍可核对 | `rpf-484/peers-public.json`、`peers-private.json`、`local-recipient.json`、`final-recipient.json`。测试见 `rpf-486/python-full.log`、`web.log`、`browser.log`。远端核对见 `rpf-484/delivery.json`、`evidence-index.json`。 |

## 跨批退款核对

[操作手册](RUNBOOK.md#跨批查重试) · [本批状态](../project/CURRENT_STATE.md#rpf-481483)。以下路径均相对本机 `.local/`，仅含合成实验。

| 想复核的问题 | 记录位置 |
| --- | --- |
| 两批同序号的事件是否不同 | `rpf-481/source-check.log`、`pins.json`、`pilot-original.json`、`series-original.json`。原件在 `rpf-463/pilot received` 和 `rpf-463/series received`。 |
| 5 次提交如何算出 37 笔 | `rpf-481/history.json` 留存顺序、指纹和逐笔结果。旧入口拒绝串批见 `repro.json`、`web-gap.json`。 |
| 跨批核对单能否复算 | `rpf-481/record-history.json`、`record.json`、`record-handoff.png`、`local-recipient.json`。核对单中没有原会话或事后收据。 |
| 换目录、换语言和远端验收 | `rpf-481/final-recipient.json`、`received.json`、`delivery.json`、`evidence-index.json`。测试日志见 `rpf-483/python-full.log`、`web.log`、`browser.log`。 |

## 退款改版与复发检查

[操作手册](RUNBOOK.md#比较退款改版和复发) · [状态](../project/CURRENT_STATE.md#rpf-477480)。本机合成文件均在 `.local/`。不要将维护者的原件目录对外分发。

| 想复查的结论 | 文件 |
| --- | --- |
| 两版同分，匿名第 25 题首次建议重试 | `rpf-477/repro.json`、`walk.json`、`pins.json` 和同目录的 `baseline.json`、`candidate.json`、`retest.json`。独立工具见 `rpf-478/versions.log`。 |
| 私有索引和公开题面导出相同内容 | `rpf-479/receipt.json`、`receipt-public.json`。复算后正确、复发、串批分别见 `fixed.log`、`relapse.log`、`wrong.log` 及各自的 `.log.json`。 |
| 换文件、复发、回原事件 | `rpf-480/walk.json`、`walk-result-320.png`、`walk-result-1280.png`、`browser.log`。局部回归见 `python-full.log`、`web.log`。 |
| 两个接收目录与远端检查 | `rpf-477/index-acceptance.json`、`new-recipient.json`、`delivery.json`、`evidence-index.json`。工作流变动的只读试验见 `workflow-audit.log`。 |

## 匿名退款作答与离线交还

[操作手册](RUNBOOK.md#在工作台查连续退款) · [只发一张网页](RUNBOOK.md#给别人一张离线题页)。以下为本机合成样本。只向答题方提供公开题面或题页及单独的指纹。

| 要核对的事 | 本机原件或记录 |
| --- | --- |
| 31 题是否答全，是否能续答 | `.local/rpf-473/repro.json`、`guest-31.json`、`peers.log`，以及 `.local/rpf-474/reopen.json`、`resume-31.json`。两次答卷指纹相同。 |
| 三套 SDK 到底跑了什么 | `.local/rpf-475/sdk-only/sdk.json`、`sdk-calls.json` 记录六次实际调用。上一层 `judged.json` 保存独立对照、命令、退出码与错误编号。 |
| 一张网页能不能用 | `.local/rpf-476/mobile-guest/refund.html`、`mobile.json`、`mobile-phone.png`、`independent-sheet.log`、`edited-page.log`。窄屏为桌面浏览器模拟。 |
| 最终交付 | `.local/rpf-473/packages-final.json`、`index-acceptance.json`、`delivery.json`。四份 Plan 在各自任务目录的 `plan.json`。 |

## 工作台收件与原件定位

[收取退款答卷](RUNBOOK.md#在工作台查连续退款) · [核对其他项目](RUNBOOK.md#独立核对多份建议)。下列记录复用上一批的合成原件。私有索引只交给维护者。

| 要查什么 | 本机位置 |
| --- | --- |
| 旧网页拒收和新网页的匿名题号 | `.local/rpf-469/repro.json`、`.local/rpf-469/public-flow.json` |
| 私有索引和独立重算结果 | `.local/rpf-470/host-index.json`、`.local/rpf-470/check-private-index.log` |
| 原第 2 笔和事件文件核对 | `.local/rpf-470/private-flow-trace.png`、`.local/rpf-470/private-flow-phone.png` |
| 发货和订阅的网页与 Python 结果 | `.local/rpf-471/project.json`、`.local/rpf-465/final-examples.json` |
| 完整网页包缺命令和修复后两处独立核验 | `.local/rpf-469/index-recheck.log`、`.local/rpf-472/index-acceptance.json` |
| 最终接收目录、两组检查、证据清单 | `.local/rpf-472/packages-final.json`、`.local/rpf-469/delivery.json`、`.local/rpf-469/evidence-index.json` |

## 连续退款与中断检查

[连续处理合成退款](RUNBOOK.md#连续处理合成退款) · [核对多份建议](RUNBOOK.md#独立核对多份建议)。核对收到的 HTML 时，先用原件和单独获得的清单指纹执行 `--check-html`。中断记录只能用于排查。

| 要查什么 | 本机位置 |
| --- | --- |
| 同一进程 31 笔输入、原件、内外计时 | `.local/rpf-462/series.json`、`.local/rpf-462/series/`、`.local/rpf-466/observation.json` |
| 复核副本、文件比对和六笔异常对照 | `.local/rpf-463/series received/`、`.local/rpf-463/series-intact.json`、`.local/rpf-463/pilot.log` |
| 已核对的离线报告和浏览器检查 | `.local/rpf-464/series.html`、`.local/rpf-464/series-ui.json` |
| 两种工具调用、匿名题面和宿主复核 | `.local/rpf-465/tool-final/`、`.local/rpf-466/series external/task.json`、`.local/rpf-466/series-handoff.json`。对外只给题面和另行核对的指纹。 |
| 先前中断的 24 笔和单独的三笔终端试跑 | `.local/rpf-462/interrupted-check.json`、`.local/rpf-467/original.json`、`.local/rpf-468/terminal.log` |
| 本批两种接收目录、主线与远端检查 | `.local/rpf-466/packages-final.json`、`.local/rpf-466/delivery.json`、`.local/rpf-466/evidence-index.json` |

## 改版前后的建议

[按步骤复现](RUNBOOK.md#检查改版风险) · [结果和边界](../project/STAGE_CLOSEOUT.md#总分提高时仍能找到新增的退款风险)。以下均为合成材料。共享文件前应通过独立渠道确认原件和指纹。

| 要查什么 | 本机位置 |
| --- | --- |
| 两组原件、逐题变化与反例 | `.local/rpf-439/real.log`、`.local/rpf-440/actual.log`、`.local/rpf-441/testpkg.log` |
| 真实框架返回的建议 | `.local/rpf-442/sdk.json`、`.local/rpf-443/sdk.json`。各自的 `sdk-calls.json` 保留实跑命令和退出码。 |
| 两版或含复测的三版 | `.local/rpf-442/pair.html`、`.local/rpf-442/trial.html`。后者 SHA-256 为 `8a08333a60df021f2216b57848f120b44ca3d3759b293df94e3e3e7c39836674`。 |
| 网页、下载与错件拒绝 | `.local/rpf-444/gold.log`、`.local/rpf-445/final.json`、`.local/rpf-446/test.json` 和 `.local/rpf-446/confirmed-browser.log` |
| 交付与独立检查 | `.local/rpf-446/delivery.json` 对齐本机、主线与两条 CI。`evidence-index.json` 和 `verify-evidence.py` 可核对本批本地归档。 |
| 网页整页接手与补测 | `.local/rpf-447/before.log` 记录原故障。`journey-final.json` 记录实收文件和指纹，对照 `rpf-442` 同名策略答卷。`browser-final.log` 记录自动回归。`delivery.json` 汇总本机与远端检查，均在 `.local/rpf-447/`。 |
| 交班页自动滚动后的下载 | 原失败见 `.local/rpf-447/product-failure.log`。在 `.local/rpf-448/` 下，`timing.json` 和 `delayed.json` 对照旧位置与获焦后的位置，`browser-final.log` 留存实际点击结果，`delivery.json` 汇总修订后的主线检查。 |
| 原会话何时收到退款反馈 | `.local/rpf-449/after.log` 可见第 6、7、8、10 条事件。`audit.log` 验证原件和机器可读结果未变。 |
| 旧错复发和修正 | `.local/rpf-450/accepted-recur.json` 与 `accepted-fixed.json` 对照，`accepted-altered.json`、`accepted-pin.json` 为拒绝样本。 |
| 同一题跨阶段跟踪 | `.local/rpf-451/before.log` 与 `follow.json` 记录切换前后。干净目录复核见 `packaged-follow.log`、`packaged-watch.log`。同批提交与验证见 `delivery.json`。 |
| 三套真实 SDK 的本轮作答 | `.local/rpf-452/checked/sdk.json` 和同目录 `sdk-calls.json` 记录版本、输入、答卷、命令与退出码。`../source-judged.json` 与 `../recipient-judged.json` 分别由源码和解压后的核验器复算。首轮环境提示漏判见 `.local/rpf-452/sdk.log`。 |
| 配置保存原件与补件 | `.local/rpf-453/before.json` 与 `verified.json` 逐条保存两种语言的输出和退出码。 |
| 第三方独立程序及错件 | `.local/rpf-454/third-check.py` 从手册取示例。`source-receipts.json`、`review-receipts.json` 和 `web-receipts.json` 分别记录源码和两个接收目录的命令、时间及结果。 |
| 产品检查组件和交付 | `.local/rpf-455/verified-actions.json` 为组件提交，`contract.log` 为工作流差异检查。`packages-final.json` 为两个包的指纹和来源。`delivery.json` 汇总最终提交和检查，`evidence-index.json` 为证据文件索引。 |
| 匿名答卷被退回 | `.local/rpf-456/before.json`、`verified.json` 留存自查前后结果，`anonymous/` 为合成输入。`.local/rpf-457/repaired.json` 和 `repaired-fixed.json` 记录键盘修订过程和另存的原文件。 |
| 并排复核三份答卷 | `.local/rpf-458/baseline.log` 对应三套 SDK 原答卷，`received-peers.json` 记录结果和三次下载指纹，`received-repair.json` 记录重新交卷，`grade.log` 为独立判分。`gate-review.log` 记录门禁组件逐处变更的反例。`packages-final.json`、`delivery.json` 和 `evidence-index.json` 定位接收目录、提交、检查及证据。 |
| 接收与重建三份答卷 | `.local/rpf-459/recomputed.log` 核对文件顺序和重复误判，`.local/rpf-460/cross.json` 记录浏览器下载。接收目录复算记录在 `.local/rpf-461/recipient.json`，报告为 `received-peers.html`，提交和同提交检查见 `delivery.json`。 |
| 复用与稳定性 | `.local/rpf-461/tool-confirmed/` 保存普通 Python 与 openJiuwen 的 10 组逐项对照，`tool-initial/` 保留首次日志目录被拒原因。`.local/rpf-459/observations/` 是按分钟启动的独立只读调查，整轮成功才生成 `rotation.json`。 |

## 六题答卷与复核页

[操作步骤](RUNBOOK.md#先做六题再核对建议) · [各计划与检查](../project/STAGE_CLOSEOUT.md#按当时证据复核建议)。没有本机留档也能从网页版开始。以下 `.local` 路径为本机证据，不进源码。接收人应通过独立渠道取得文件指纹。

| 所需资料 | 位置 |
| --- | --- |
| 匿名题面与已核对的样本记录 | [题面](../../web/src/features/effectwitness/decisionPractice.json) SHA-256 `d57239df3cb929e845d15ac493125f32bf3b6a854d46f2d64ba679ca95715492`。[历史与答卷](../../web/src/features/effectwitness/decisionHistory.json) 仅供复核，不发给答题者。 |
| 交给人或外部 Agent | `.local/rpf-430/web-sample.html` 是空白答题页，`.local/rpf-430/web-standard.json` 为任务与空白模板。用 `.local/rpf-430/exchange.log` 核对独立程序返回的答卷。 |
| 固定策略实跑 | `.local/rpf-418/sdk.json` 与同目录 `audit-*/audit.json`。两份 openJiuwen 答卷分别为 `openjiuwen-readback.json` 和 `openjiuwen-always-continue.json`。 |
| 对照与复原 | `.local/rpf-427/web-sdk.html` SHA-256 `e2a5c4320cd94b2df92a48b0c0125d3f43de911ce92942528756dffc1e0b8ac9`。用 `.local/rpf-427/reconcile.log` 与 `.local/rpf-428/review.json` 核对命令行和网页两条复原路径。 |
| 首轮失败与复查 | `.local/rpf-429/whole-browser.log`、`.local/rpf-431/whole-browser.log`。继承日志的对照在 `.local/rpf-429/python-borrow.log` 与 `.local/rpf-431/pipe.log`。完整重跑见 `.local/rpf-431/browser-confirm.log`。 |
| 首次未通过的候选 | `.local/rpf-432/host.log` 和 `ship/browser-delivery/` 保留两份内容相同的下载。`.local/rpf-433/reconciled.json` 记录停服后原 Witness 与调查的独立核验，`changed-result.json` 是六种宽度的只读复查。 |
| 构建和兼容 | `.local/rpf-434/render.log` 同时记录完整网页包通过和旧构建方式漏件。`.local/rpf-435/prior.log` 与 `render.log` 区分封存旧包、缺件包和补全的新包。 |
| 轻量包启动复核 | `.local/rpf-436/light-failure.json` 保留系统端口冲突。换用自动端口后第一次检查定位错页面，`.local/rpf-437/early-check.json` 确认当时零会话。另一次解压的 `verified/live.json`、`light-confirm.log` 记录一次提交、页面下载、停服后账本与正反核验。 |
| 解压使用与交付 | `.local/rpf-438/packages-final.json` 定位完整网页与离线复核包，`ship/host-accepted.json`、`dual-verified.json` 核对完整网页会话和两份文件。轻量包另见同目录 `build-legacy.json`、`admit-legacy.json`、`light-compare.log`。 |
| 核对本批交付 | `.local/rpf-438/delivery.json` 对齐提交、产品 CI、Canonical 和本地检查。`evidence-index.json` 给出汇总 ZIP 的摘要，用 `verify-evidence.py` 可逐项检查。 |

## 五路回复

[按请求实测与 18 份计划](../project/STAGE_CLOSEOUT.md#按原件核对五路回复) · [实操](RUNBOOK.md#核对五路回复)。公开合成原件与完整三批的两份对照在 [seriesPractice.json](../../web/src/features/effectwitness/seriesPractice.json)、[seriesBanner.json](../../web/src/features/effectwitness/seriesBanner.json) 和 [seriesCheckout.json](../../web/src/features/effectwitness/seriesCheckout.json)。

| 要复核的内容 | 本机位置 |
| --- | --- |
| 真实 SDK 与 MCP | `.local/rpf-391/sdk.json`、`.local/rpf-392/actual-mcp.log`、`.local/rpf-393/swarm.json`、`.local/rpf-404/captures.json` |
| 十份回复、故意同报零待办及原字节还原 | `.local/rpf-395/captured.json`、`.local/rpf-396/verify.log`、`.local/rpf-397/index.json`、`.local/rpf-398/after.log` |
| 网页、命令与首次加载 | `.local/rpf-400/zh-CNeveryone0.png`、`.local/rpf-401/keyboard-en.log`、`.local/rpf-402/local-browser-cn.log`、`.local/rpf-403/native.jsonl`、`.local/rpf-405/final-desktop.log`、`.local/rpf-406/sizes.json` |
| 交付对账 | `.local/rpf-408/` 内查 `issues.json`、`packages-final.json`、`review-replies.json`、`web-replies.json`、`ship/host-accepted.json`、`delivery.json` 和 `evidence-index.json`。按回执中的提交、工作流、尝试和产物核对。 |

## 连续调查

[五笔练习](RUNBOOK.md#三批交班练习与独立核验) · [十六份计划](../project/STAGE_CLOSEOUT.md#连续调查与缺件推演)。从 `.local/rpf-375/before.log` 查非相邻冲突，`.local/rpf-380/sdk.json` 查两种 SDK，`.local/rpf-387/executed.jsonl` 查实拷命令，`.local/rpf-388/after.log` 查缺件结果，`.local/rpf-389/browser-suite.log` 查浏览器回归。两种新解压目录的命令、退出码与包指纹在 `.local/rpf-390/` 的 `final-*.json` 和 `packages-final.json`。同目录 `delivery.json` 对齐提交和远端结果，`evidence-index.json` 定位验收归档。

## 单笔调查与接手

RPF-364～374 的[操作手册](RUNBOOK.md#按原请求调查补件和接手)和[逐批验收](../project/STAGE_CLOSEOUT.md#按请求调查补件与接手)对应本机 `.local/rpf-374/`。从 `delivery.json` 查十一份 Issue、提交、SDK 与远端检查，从 `packages-final.json` 查两种工程包的实际位置和指纹。`evidence-index.json` 记录验收压缩包的指纹，内部 `index.json` 列出各文件。

## 阶段资料与压缩包

本机打开 `.local/rpf-289/runproof-closeout-20261210.zip`，先读 `START_HERE.md`。按 `manifest.json` 核对每个成员的来源、原字节摘要和对应版本。压缩包旁的 `.sha256` 文件核对整个包。

| 想查什么 | 入口 |
| --- | --- |
| RPF-354～363 WorkSwarm 搬迁与重连 | [操作步骤](RUNBOOK.md#搬迁后核对-workswarm-连接) · [实测范围](../project/STAGE_CLOSEOUT.md#连接搬迁与恢复) · 本机 `.local/rpf-363/delivery.json` 索引十批计划、提交、候选和远端核验，`packages-final.json` 给出两个 ZIP 的位置和指纹，`evidence-index.json` 核对证据压缩包。 |
| RPF-339～353 写入处置和交班 | [升级路线](../project/UPGRADE_ROADMAP.md) · [练习入口](RUNBOOK.md#离线处置练习) · 本机 `.local/rpf-353/delivery.json` 索引提交、两类检查和候选。`.local/rpf-353/packages-final.json` 给出两个 ZIP 的路径与 SHA-256。 |
| RPF-329～338 十项交付 | `.local/rpf-338/delivery.json` 记录 Issue、实际提交、原始回执和两套检查。两份 ZIP 及摘要见 `.local/rpf-338/packages-final.json`。 [阶段报告](../project/STAGE_CLOSEOUT.md#2026-12-12-批次接手和候选验证) |
| 当前候选 ZIP 与 Windows 启动验证 | `.local/rpf-333/packages-final.json` 对应新版两种候选。首次启动、停机复核、主线检查与三方 SHA 见 `.local/rpf-333/delivery.json`。 [本机启动](RUNBOOK.md#本地-reference-agent) |
| RPF-329～332 候选包、WorkSwarm 和补件对照 | 两份工程候选的源码和文件指纹在 `.local/rpf-329/packages-final.json`。本机验收、提交与两套远端检查见 `.local/rpf-332/delivery.json`。 [交付说明](../project/CURRENT_STATE.md#验收与交付) |
| RPF-319～328 批次证据接手 | `.local/rpf-328/series-summary.json` 对应十个 Issue、提交和本机记录。主线检查与三方 SHA 见 `.local/rpf-328/delivery.json`。 [交付说明](../project/CURRENT_STATE.md#验收与交付) |
| RPF-309～318 产品扩展 | `.local/rpf-318/series-summary.json` 记录十份 Plan 的 Issue、主线提交、本机验收与两套检查。 [交付说明](../project/CURRENT_STATE.md#验收与交付) |
| 已验收的同版离线核对包和完整 Web 候选 | `.local/rpf-308/candidate.json` 记录两份 ZIP 的路径、摘要、完整源码提交、包内技术索引与浏览器实操。 [候选版本核对](RUNBOOK.md#核对复赛候选版本) · [评审来源说明](../project/COMPETITION_REHEARSAL.md#当前评审候选) |
| RPF-300 初次完整实测的离线包 | `.local/rpf-300/delivery-package/runproof-review.zip` 与同目录 SHA-256 文件。 [离线包接手步骤](RUNBOOK.md#打包本机复赛核对目录) |
| RPF-290～299 十轮交付和最终主线 | `.local/rpf-299/series-summary.json`。每轮条目指向实际 Issue、提交、两套检查与保全回执。 [本轮结果](../project/STAGE_CLOSEOUT.md#复赛工程验收) |
| 项目说明、执行规则和下一阶段任务 | 包内 `source-docs/`。仓库中从 [当前状态](../project/CURRENT_STATE.md) 进入 [参赛执行计划](UPGRADE_REVIEW.md#参赛执行计划)。 |
| RPF-251～289 交付和检查 | 包内 `evidence/phase-index.json`、`evidence/deliveries/` 与 `evidence/ci/`。每条回执有实际提交。 |
| 独立复核训练用合成原件 | 包内 `evidence/verification/`。README 和案例清单列普通 Python 的接手命令、受检原件和预期。 |
| 同一场 openJiuwen 的视频、PPT、技术说明和接收原件 | 包内 `evidence/rehearsal-rpf-254/`。先看 `materials/materials.json` 核对该场的源码和运行号。 |
| 需要手工清理的可替换数据 | 工作区 `docs/delete/2026-12-10/rpf-289/inventory.json`。 [清理说明](../delete/README.md#2026-12-10-rpf-289) |

## 收到保存文件时

| 手中的材料 | 接手操作 |
| --- | --- |
| 批量报告及可信指纹 | 在只读工作台本机打开并筛出人工待办。逐笔交接可复制或下载。 [查看报告](RUNBOOK.md#保存批量结论并交给他人复核) |
| 批量原件交接 ZIP 或目录及可信索引指纹 | ZIP 用 `batch_archive unpack` 在新目录重算。收到目录时可用 `batch_handoff verify`，也能在工作台核对索引和报告后复制终端命令。 [整目录交接](RUNBOOK.md#整目录交接并再次核验) |
| 同一批补件前后的两份原件 | 借助两份可信索引重算对照，保留对照文件及其指纹。只读工作台可筛出仍需人工的原请求。 [保存和核对补件对照](RUNBOOK.md#对照补件前后的两批证据) |
| 已解包的批量原件和 WorkSwarm 桌面端 | 生成桌面专用 JSON 并导入连接器。用可信索引限定所选批次。 [导入 WorkSwarm](../../integrations/jiuwenswarm/README.md#import-a-received-batch-in-workswarm-desktop) |
| 人工接手回执及可信指纹 | 用收到的原交接和回执指纹核对登记的原请求，退出 2 时仍保留人工待办。 [接手记录](RUNBOOK.md#留下人工接手记录) |
| 退款六格和 ConfigCenter 三格的演练目录 | 各自保留原件和可信摘要，用一条命令核对两场，也可先独立核对退款。 [两种场景的接手命令](RUNBOOK.md#核对两种已保存的业务场景) |
| 离线三格演练的完整目录 | 先确认其中有 `index.html` 和 `run/`。把整个目录放入匹配源码的受控范围，只给 `verify` 一个接收目录。 [复核整目录](RUNBOOK.md#三分钟离线演练) |
| openJiuwen 六格的原运行、原页和对照页 | 用一次 `rehearse` 生成同场的 `run/`、`index.html`、`score.html`。接手者用普通 Python 一起核对。交接时可经可信渠道另给报告内容摘要，以便识别拿错的整场。 [六格运行与接手](RUNBOOK.md#openjiuwen-复赛对照演练) |
| Reference Agent 调查、原 Witness 和可信指纹 | 从调查与原凭证核对同一次执行，查看保存的业务读回。有未确认效果时保留原请求，查明前暂停再次写入。 [Reference Agent 核验步骤](RUNBOOK.md#核对收到的调查和原凭证) |
| ConfigCenter 说明文件、可信指纹、原意图和说明登记的快照 | 网页可选文件载入，终端先核对说明字节。收到可信补充快照后，可对照原判断和补件支持的结论。 [ConfigCenter 核验步骤](RUNBOOK.md#核对一次-configcenter-保存) |
| ConfigCenter 受控演练三种处置的目录 | 将三格交接和原件保持在一起，并从可信渠道取得总清单指纹，一次复核整目录。 [三种处置的复核](RUNBOOK.md#核对-configcenter-的三种处置) |
| 已准备的本机注册文件 | 用普通 Python、JiuwenSwarm 或固定回复的 Pydantic AI 复核。换环境时用原件重新准备。有独立可信的注册文件指纹时一并核对。 [JiuwenSwarm 准备](../../integrations/jiuwenswarm/README.md) · [Pydantic AI 复核](RUNBOOK.md#用-pydantic-ai-对照同一份保存证据) |

RPF-251～288 的原始交付回执仍在各自任务目录。新索引关联实际提交和每一轮的独立检查。 [交付说明](../project/CURRENT_STATE.md#本轮连续交付)

## 其他证据入口

| 想核对的事实 | 证据或操作入口 |
| --- | --- |
| 评委看到的三种超时 | [公开离线页](../../demo/rpf-133/index.html) · [固定投影原始结果](../../spikes/rpf-133/RESULT.md) · [当前新跑和配对复核](RUNBOOK.md#三分钟离线演练) |
| openJiuwen 六格实跑与独立接收 | [演练和核验命令](RUNBOOK.md#openjiuwen-复赛对照演练) · [复赛讲解稿和实测摘要](../project/STAGE_CLOSEOUT.md#openjiuwen-复赛演练稿) · [RPF-253](https://github.com/MyKr-YSteinsK/runproof/issues/142) |
| 同场复赛视频、PPT 与技术说明 | [复跑与材料身份](../project/COMPETITION_REHEARSAL.md) · [彩排结果](../project/STAGE_CLOSEOUT.md#同场视频答辩与技术说明) · [RPF-254](https://github.com/MyKr-YSteinsK/runproof/issues/143) |
| 退款或配置的原始证据 | [本地 Reference](RUNBOOK.md#本地-reference-agent) · [调查报告](RUNBOOK.md#调查报告-v2) · [离线核验](RUNBOOK.md#核对收到的调查和原凭证) |
| Web 中交接并在停机后复核 | [RPF-209 浏览器回归](https://github.com/MyKr-YSteinsK/runproof/issues/98) · [RPF-250 单笔交接](https://github.com/MyKr-YSteinsK/runproof/issues/139) · [验证详目](../project/STAGE_CLOSEOUT.md#本轮实测与取证) |
| 产品 CI、发行检查、覆盖记录 | [运行结论](../project/CURRENT_STATE.md#验收与交付) · [覆盖范围](../../ci/runtime-product-coverage-scope.json) · [对账办法](RUNBOOK.md#归档覆盖对账) |
| 早期框架和真实模型有界验证 | [RPF-129 历史开发](https://github.com/MyKr-YSteinsK/runproof/issues/14) · [RPF-132 实测](../../spikes/rpf-132/RESULT.md) |
| ConfigCenter 配置读取、回执及后续联动 | [只读演练](RUNBOOK.md#从-configcenter-读取讲解稿语言) · [RPF-252](https://github.com/MyKr-YSteinsK/runproof/issues/141) · [配置保存验收路线](UPGRADE_REVIEW.md#configcenter-单笔配置保存的回执方案) · [对方 CI](https://github.com/MyKr-YSteinsK/config-center/actions/runs/47999893687) |
| 旧账本、版本、工程包和可恢复材料 | [维护归档](../history/MAINTENANCE_ARCHIVE.md) · [旧交接](https://github.com/MyKr-YSteinsK/runproof/blob/888456c4bebf7145bdbcdce24b20f7f56ffdd129/docs/%E9%A1%B9%E7%9B%AE%E6%BA%90%E6%96%87%E4%BB%B6/HANDOFF_INDEX.md) · [清理索引](../delete/README.md) |

本机 `.local/rpf-254/materials/` 备有 MP4、PPTX、技术说明和字节摘要索引，同场接收副本在 `.local/rpf-128-129/rpf-254-receiver/`。启动与只读核验回执在 `.local/rpf-254/rehearsal/`，交付回执在 `.local/rpf-254/delivery.json`。此前冷启动原件见 `.local/rpf-253/cold-and-portable/`，只读联动的原始 GET 日志见 `.local/rpf-252/actual-read-only/`。 [竞赛归档清单](../../spikes/rpf-114/DELIVERABLES.md) · [复赛与联动准备](../project/STAGE_CLOSEOUT.md#复赛准备与只读联动)
