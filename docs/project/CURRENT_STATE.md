# CURRENT_STATE — RunProof / EffectWitness

> 2026-11-23 接管历史基线。核对基线为 `main@b076d2c4206683ba96eb8ffc6ae2cd290074af0c`。此 SHA 是整理前本地与远端共同基线；当前版本以所在 Git 提交为准。产品合同见 [PROJECT_BRIEF](PROJECT_BRIEF.md)，长期决定见 [DECISIONS](DECISIONS.md)。

## 2026-12-01 · 单一工作区与主线同步

RunProof 从 `33cf231` 快进接回 RPF-148 的 `f713725`。94 个本地历史分支和 72 个远端历史分支的提交已由该主线覆盖。RPF-124 的本地验收提交 `ebf1763c55ad0c57c2ba8edbf20d430adbc41f59` 与正式提交的代码一致，旧报告引用其 SHA，因此补接到主线历史并核对主线树未变化。

38 份独立工作树已取消登记，原目录及实验文件保留，原登记和分支名与提交的映射存于本机 Git 忽略目录 `.local/one-main-2026-12-01/`。已有的未跟踪研究文件保留原位。唯一开发及交付目录为 `D:/CS/runproof` 的 `main`。 [D-028 补充](DECISIONS.md#2026-12-01-补充唯一工作区与同步验收) · [GPT Project 同步](../项目源文件/00-START_HERE.md#同步-gpt-project)

## 2026-12-05 · RPF-215 从调查定位同一操作的原执行事件

现行 v2 调查的业务项显示操作编号。接手人可按编号定位原会话中的 Agent 提议、紧随该提议的 Controller 判定和对应的写入登记。点击或用键盘操作会选中并聚焦时间线事件，原交接指纹随事件书签保留。缺少写入登记时页面会说明，当前业务效果按调查状态和收据核对。 [Issue #104](https://github.com/MyKr-YSteinsK/runproof/issues/104)

Windows Edge 1280 和 390 像素用正常写入、写入前停手但查到收据、登记写入后读回未知三案作对照。退款和配置各定位到自己的原事件，停手案未把退款事件接到配置。跳转新增业务请求 0 次，显式刷新和会话切换共完成 13 次只读夹具请求。两次浏览器验收均下载三份调查和一份原 Witness，关服务后八次文件核验通过。原字节、修改时间和机器可读核验输出一致。Provider 0。149 项 Web、两项浏览器产品回归、类型、构建和公开文档检查通过。证据见 `.local/rpf-215/`。

实现提交 `9817e6acf15604ada041b984dffe8593ea133695` 的产品 CI 通过 422 项。Canonical `product-runtime/v33` 的 987 项必需检查为 982 项通过、5 项按规则跳过、0 缺项。核对实际 checkout、交接链接中的事件定位及同次三份发行检查制品。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47512705883/job/145651368815) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47512705885/job/145651369020)

下一轮从接手人只有保存报告、Gateway 已关闭的场景入手。用操作编号试找报告内的原提议、判定和写入登记，同时对照独立核验的当前业务结论。用无写入登记和结果未知作对照，按实测缺口补离线查看路径。

## 2026-12-05 · RPF-214 补齐已确认但来源待核对的操作线索

本次读回确认状态和收据且原会话缺少对应写入发起记录时，网页调查区直接列出该操作编号、能核对的状态和收据数。人工交接摘要与终端的中英文摘要提示按同一编号对照收据和可信执行记录。收据编号与调查目标不符时，终端解释如何核对。原会话状态、任务完成结论和人工停手指令按已有证据显示。 [Issue #103](https://github.com/MyKr-YSteinsK/runproof/issues/103)

用两个合成会话及三个隔离副本实测。原会话在配置前停手，后续夹具单独写入配置，查到版本 release-v2、修订号 1、一张收据。原会话仍无对应写入记录和完成 Witness。未写入、缺收据、收据编号错配、正常带写入记录均分别对照。Windows Edge 1280／390 像素 16 次只读夹具请求，下载的五份调查和一份原 Witness 与原件字节一致。关闭服务后按完整指纹分别核验检查，默认 JSON 修复前后逐字节一致，库和文件的字节及修改时间不变。Provider 0。18 项 Python、148 项 Web、类型、构建和公开文档通过。证据见 `.local/rpf-214/`。

实现提交 `5e11373f497a7eef0598c061a2cc35e59a748e36` 的产品 CI 通过 421 项。Canonical `product-runtime/v33` 的 987 项必需检查为 982 项通过、5 项按规则跳过、0 缺项。已核对实际 checkout、配置来源回归和同次三份发行检查制品。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47509417849/job/145641026200) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47509417858/job/145641026388)

下一轮实走从调查的操作编号到原执行时间线的路径。用正常执行、写入前停手和已登记写入意图但结果未知三案，核对界面能否定位对应事件，并分清 Agent 提议、Controller 决定、原写入记录和经收据确认的效果。根据实际卡点补可复现的导航或说明。

## 2026-12-05 · RPF-213 在终端说明本次调查与原执行记录的差异

现行文件核验的中英文摘要会说明同一操作在本次读回和执行时的状态或收据有差异，并提示按操作编号只读核对原库，查清前暂停再次写入。「本次读回未发现变化」对应调查时点。原 Witness 继续用于核对执行时的完成记录。 [Issue #102](https://github.com/MyKr-YSteinsK/runproof/issues/102)

合成原退款记录有一张收据。在隔离副本中，订单恢复到初始状态且收据为零时，调查报告保留两个时点的差异。另用正常读回、已退款但缺收据、数据库不可读三案作对照。原 Witness 和四份调查按各自完整指纹通过核验，默认 JSON 修复前后逐字节一致。文件及合成库的字节与修改时间一致，Provider 0。Edge 对照网页已有差异说明和操作编号，两份下载匹配原字节，共 4 次夹具 GET。16 项相关 Python 和公开文档检查通过，扩展的回归在基线复现缺提示。证据见 `.local/rpf-213/`。

实现提交 `c3f76e3f933ec595022b373ba68bd77054a6b586` 的产品 CI 通过 421 项。Canonical `product-runtime/v33` 的 987 项必需检查为 982 项通过、5 项按规则跳过、0 缺项。核对实际 checkout、两时点差异回归及同次三份发行检查制品。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47497013215/job/145602274620) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47497013179/job/145602274608)

下一轮实测原会话已停手、之后查到一张有效配置收据的情况。从网页和终端沿同一操作编号找写入意图及收据，确认接手人能区分现有业务效果与执行归属。用原会话有写入记录、收据不匹配的情形对照，再修实测遗漏。

## 2026-12-05 · RPF-212 完成会话可复制两份证据的交接摘要

完成会话的调查与原 Agent Witness 就绪后，证据区可以展开并复制一份摘要。摘要带会话编号、两份建议文件名与各自完整 SHA-256。发送者随摘要附上两份下载的 JSON。接手人用调查了解本次业务读回，用原 Witness 复核执行时的完成记录。刷新和换会话会清除旧摘要，原 Witness 在调查读取期间仍可独立下载。 [Issue #101](https://github.com/MyKr-YSteinsK/runproof/issues/101)

Windows Edge 在 1280 和 390 像素实测下载、两种语言的摘要、剪贴板拒绝后的手动复制、刷新及切换会话。上一会话迟到的 Witness 没有触发下载。停止本地服务后，六份下载按各自指纹独立验证通过，三次交叉错配均拒绝。完成场景 13 次只读夹具请求，离线阶段 0 次。合成原件和下载的字节与修改时间一致，Provider 0。两项浏览器回归、148 项 Web、14 项相关 Python、类型、构建及公开文档检查通过。新完成场景在基线构建中复现摘要缺失。证据见 `.local/rpf-212/`。

实现提交 `335d38859a25e1cace688b684893bca8c0b2d069` 的产品 CI 通过 421 项。Canonical `product-runtime/v33` 的 987 项必需检查为 982 项通过、5 项按规则跳过、0 缺项。已核对两个实际 checkout、产品中的完成交接用例和同次三份发行检查结果。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47387333677/job/145231071926) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47387333939/job/145231072681)

下一轮从完成会话出现「本次读回未发现变化」的场景入手。复用原 Witness 与新调查做对照，检查终端能否提示两个时点的证据有差异，以及接手人该按哪个操作编号核对。正常读回和状态／收据不一致分别作对照，按实际遗漏补提示与回归。

## 2026-12-05 · RPF-211 说明离线交接缺少哪些材料

只有证据文件时，核验摘要提示向原交接人补要可信记录中这份原文件的完整 SHA-256。本地源码比较可用 `--summary zh-CN` 或 `--summary en-US`。查不到匹配时提示扩大本批候选或补要完整原提交或对应源码包。候选无法比较时提示先核对已有匹配和不可用列表，再决定补要哪些版本材料。 [Issue #100](https://github.com/MyKr-YSteinsK/runproof/issues/100)

本机复用两份合成报告。默认核验结果和三种源码查找结果的 JSON 原始字节及退出码一致。部分缺失仍报告已找到的匹配，匹配历史源码后的原验证器复核通过，保全输入的字节与修改时间一致。文件核验和源码查找的相关 Python 套件及公开文档检查通过。Provider 0。证据见 `.local/rpf-211/`。

实现提交 `cbe1453627ba594f49363925500e2891b165999d` 的产品 CI 通过 420 项。Canonical `product-runtime/v33` 的 987 项必需检查为 982 项通过、5 项按规则跳过、0 缺项。核对实际 checkout 和同次三份发行检查制品。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47380841300/job/145208208728) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47380841280/job/145208208331)

下一轮实走完成会话的发送者交接。核对调查报告和原执行凭证能否连同各自的完整指纹交给接手人。交换文件做拒绝对照。复用现有下载和核验入口，复现后再决定需要修复的步骤。

## 2026-12-05 · RPF-210 为离线核验失败提供终端操作提示

用 `--summary zh-CN` 或 `--summary en-US` 核验保存的证据时，指纹错配会提示依据可信交接记录换文件，源码不符会提示保留原件及指纹并从本地 Git 寻找匹配版本。不可读文件与超出大小限制也分别给出操作提示。提示输出到 stderr，stdout 继续提供原 JSON 错误。 [Issue #99](https://github.com/MyKr-YSteinsK/runproof/issues/99)

本机从同一会话的两个报告复现摘要错配，用另一份旧报告复现源码不符。两案修复前后均退出 3，stdout 原字节相同，输入文件字节与修改时间一致。14 项相关 Python 检查通过，包括匹配旧源码后用原验证器复核。本机 Edge 和 PowerShell 的交接回归验证了正确文件、错配拒绝和英文提示，公开文档检查通过。Provider 0。证据见 `.local/rpf-210/`。

实现提交 `d25bb5954b2df401a779971d8ae108b2e2a185b0` 的产品 CI 通过 420 项。Canonical `product-runtime/v33` 的 987 项必需检查为 982 项通过、5 项按规则跳过、0 缺项。核对实际 checkout 和同次三份发行检查制品。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47374331078/job/145185300829) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47374330523/job/145185300445)

下一轮从一个只收到原报告的接手场景实测。检查报告缺少可信指纹或查不到匹配源码时，已有入口能否说明应向交接人补要哪些材料，再修复实测卡点。

## 2026-12-05 · RPF-209 将调查交接的完整核验流程接入产品 CI

产品 CI 构建网页后，在真实浏览器下载同一合成会话的两份调查，复制交接链接及两条绑定文件指纹的命令。关掉只读测试服务后，两份文件各用对应命令独立核验均退出 0。原报告核验摘要保留「退款已确认、配置未知、继续转人工」，同会话的另一份文件配原命令退出 3 / `WITNESS_DIGEST`。 [Issue #98](https://github.com/MyKr-YSteinsK/runproof/issues/98)

Windows Edge 的原构建通过，临时把交接命令的文件变量改错后，回归在运行 PowerShell 前失败。首轮 GitHub Chrome 等待调试端点超时，改用所启动浏览器进程的调试管道，修正后 Windows Edge 和 GitHub Chrome 都完成了全流程。两套实测各有 6 次夹具 GET，核验阶段 0 次请求，真实 Provider 0。下载原字节与修改时间核对一致。另通过 148 项本机 Web、类型、构建和公开文档检查。证据见 `.local/rpf-209/`。 [首轮失败日志](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47368165779/job/145163544267)

实现提交 `bf731023a717380df460cbe001bcc83324800ea2` 的产品 CI 共通过 420 项（265 Python、148 Web、6 Node 和 1 原验证器）。Canonical `product-runtime/v33` 的 987 项必需检查为 982 项通过、5 项按规则跳过、0 缺项。核对实际 checkout 和同次三份发行检查制品。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47370149949/job/145170530023) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47370149927/job/145170530264)

下一轮从终端核验拒绝的情形继续。分别用错摘要和错版本实测接手人能否判断该换文件还是找匹配源码，优先修复新增的误读卡点。

## 2026-12-04 · RPF-208 在文件核验后显示业务读回和处置建议

当前文件核验命令可追加 `--summary zh-CN` 或 `--summary en-US`。核验成功后，终端按项显示报告中已确认的业务效果、未确认原因、操作编号和下一步。退款已确认、配置库暂时读不到时，提示保留报告、按编号转人工只读核对并暂停再次写入。原 Witness 摘要指向当时的完成记录。网页给出随页面语言选择的参数。 [Issue #97](https://github.com/MyKr-YSteinsK/runproof/issues/97)

本机用 Edge 的 390 和 1280 像素宽度核对同一批调查，再关闭测试服务并执行复制的 PowerShell 命令。五份合成输入原件和副本均保全。按旧提交重新执行默认文件核验入口，核对八组 stdout 原字节与退出码，同时确认 13 个证据来源文件一致。中英文摘要保留任务完成和当前业务效果的区别，错误指纹与缺少文件分别按原错误退出。12 次产品请求为只读 GET，文件核验阶段无查询，Provider 0。14 项相关 Python、148 项 Web、类型、构建和公开文档通过。证据见 `.local/rpf-208/`。

实现提交 `909170511ff8244f6fba02de9e282102dab4775b` 的产品 CI 通过 265 项 Python、148 项 Web、5 项 Node 和 1 项原验证器检查。Canonical `product-runtime/v33` 的 987 项必需检查为 982 项通过、5 项按规则跳过、0 缺项。核对实际 checkout 与同次三份发行检查制品。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47359333794/job/145132296686) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47359333763/job/145132296625)

下一轮查找现有回归中从网页取证到终端核验的连接缺口。优先复用一份配置读回未知的合成报告，用错摘要和正确证据做对照，验证操作者看到的后续动作与独立验证结论一致。

## 2026-12-04 · RPF-207 从普通入口核验保存的证据

Reference Agent 普通页新增「核验已保存的证据文件」。接手人可以用现有独立验证器核对调查 JSON 或原 Witness。手上只有文件时核验内容。另有单独保存的可信 SHA-256 时可核对指定字节。源码不符时复用既有查找与原版验证器，出现旧格式提示时保留原件并使用生成它的版本。 [Issue #96](https://github.com/MyKr-YSteinsK/runproof/issues/96)

Windows Edge 在 390 和 1280 像素实测普通入口、模拟 Gateway 可用与不可用、有效交接链接、键盘展开和剪贴板回退。停掉本地测试服务后，运行页面复制的命令，现行调查与原 Witness 带摘要及不带摘要均通过。同一会话的另一份调查配错指纹被拒绝，缺文件与旧格式也各有诊断。旧调查由当前源码拒绝后，用页面命令找到 `8065f220aa1505465dfbff477e070a99867e1acd`，对应原版按两种方式均复核通过。既有交接命令继续使用各自指纹。8 次产品请求均为能力 GET，核验没有新增请求。4 份合成输入原件和副本字节、修改时间一致，真实 Provider 调用 0。148 项 Web、类型、构建和公开文档检查通过。命令、退出码和证据见 `.local/rpf-207/`。

实现提交 `0f933b12b61dabab6bfbf2fd1f78ea08bee8a860` 的产品 CI 通过 263 项 Python、148 项 Web、5 项 Node 和 1 项原验证器检查。Canonical `product-runtime/v33` 的 987 项必需检查结果为 982 项通过、5 项按规则跳过、0 缺项。两项检查均核对实际 checkout，并对账同次三份发行检查制品。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47350956904/job/145102941068) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47350956895/job/145102942360)

下一轮用一份退款可确认、配置读回未知的报告，从独立核验输出判断两项业务结果和下一步动作。复查现有命令输出及说明，修复把文件复核通过误当作业务完成的实测提示缺口。

## 2026-12-04 · RPF-206 把调查与证据放到时间线前

找到原会话后可先看本次调查、下载或转交，再核对执行时间线。当前数据库读不到时，明确显示效果和收据数量未知，保留报告、核对原库后再刷新。完成会话可独立下载原 Witness 核验当时的执行结果。首次人工交接摘要提示附上调查 JSON，接手人用摘要中的完整 SHA-256 核对。 [Issue #95](https://github.com/MyKr-YSteinsK/runproof/issues/95)

本机 Edge 用两套合成 SQLite 验证完成、需人工及原库暂不可读。390 像素视口的待人工调查从距顶部 2,584 像素提前到 1,354，下载从 3,402 提前到 2,194。核对五份调查和一份原 Witness 的下载原字节及摘要，刷新禁用旧调查，完成会话在加载期间仍可取原 Witness。选错交接文件被拒绝，正确文件在浏览器内通过核对。停掉网关后，两条从页面复制的命令和各份文件均通过核验，互换摘要退出 3。27 次产品请求均为 GET，两个原目录核对无变化，真实 Provider 调用 0。本机通过 147 项 Web、15 项相关 Python、类型检查、构建和公开文档检查。证据见 `.local/rpf-206/`。

实现提交 `99f818e54b869dd5990be498c5a012bb3120376c` 的产品 CI 通过 263 项 Python、147 项 Web、5 项 Node 和 1 项原验证器检查。现行发行检查 `product-runtime/v33` 通过，987 项必需结果中 982 项通过、5 项按规则跳过、0 缺项。核对两项工作的实际 checkout 和同次三份发行检查制品，必需用例与上一主线相同。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47345914392/job/145085440413) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47345914432/job/145085440558)

下一轮从只拿到调查或 Witness 文件、手头没有交接链接的情形验收。关闭 Gateway 后从普通入口定位核验方法，检查已有可信摘要和只有文件两种结果是否容易区分。遇旧文件时复用 RPF-182 的源码匹配和原验证器，修复实际复现的入口或提示缺口。

## 2026-12-04 · RPF-205 验证证据下载和锁冲突恢复，补齐当前发行检查

真实回环只读网关提供已审查报告下载。下载的 1,071,675 字节与固定指纹、会话号和原凭证对应，提交请求返回 409。关闭网关后用匹配来源的原验证器复查下载文件，正确、缺少和错误指纹分别退出 0、2、3。扩充原产品 CI 用例验证已核对下载、故障观察和只读入口。 [Issue #94](https://github.com/MyKr-YSteinsK/runproof/issues/94)

退款实际提交后，独立 SQLite 连接锁住会话账本。三次 `SQLITE_BUSY` 对应首次执行记录保存、停止状态保存和原请求重提。锁住时仍可按原编号查看已保存记录。重开后只读证实原退款发生一次，配置未执行，原编号继续使用同一会话，新编号无法预约。调查按独立摘要复核后建议人工核对。Windows 和无外网 Linux 各通过 29 项，另有 6 项执行器和 20 项覆盖对账通过。真实 Provider 调用 0，命令、退出码和证据在 `.local/rpf-205/`。

8 项原测试接入常规执行。`product-runtime/v33` 将旧普通网关的 1 项和旧 JSONL 发送／锁机制的 2 项交由现行用例接替。原上下文、原凭证和历史测试保留。实现提交 `7b62b32e9642cf0015470d354da27660bf596de6` 的产品 CI 通过 263 项 Python、146 项 Web、5 项 Node 和 1 项原验证器检查。发行检查登记 1,319 项，其中 987 项必需，982 项通过，5 项按规则跳过，缺项从 11 降到 0 项。核对同次三份制品和实际 checkout。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47337240497/job/145055630921) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47337240494/job/145055632078)

下一轮从新合成目录检查首次调查和交接流程。分别走通正常完成、退款已发生但需人工核对、目标暂不可读三种状态。用实际文件和独立命令确认新维护者能判断已经发生的效果和可执行的下一步，再修复实测卡点。

## 2026-12-04 · RPF-204 让实验选择、会话预约和证据核验进入常规发行检查

迁入 18 项现有检查。验证实验选择和返回内容符合授权，两个进程不能重复预约，用量不明、账本损坏或来源不符时安全停手。修复合成配置日志可能同一时刻落两条记录的测试故障。原验证器接受正常的四种序列，仍拒绝相同时间、被改写后重新计算摘要的证据，以及不匹配的原凭证。 [Issue #93](https://github.com/MyKr-YSteinsK/runproof/issues/93)

Windows 和无网络 Linux 各跑通同一批 23 项。Windows 的选择序列长用例耗时约 6 分钟，在延长本机验证时限后完成。执行器和覆盖对账、当前产品回归通过。首轮 GitHub 查到旧样本的 Windows 检出换行与 Git 字节不一致，修正后两种换行都通过，改动样本内容仍被拒绝。用两个实际进程同时预约，从独立重开读得一笔 RESERVED，再次预约被拒绝且两份账本快照字节一致。模型服务调用 0，命令、退出码与原始证据见 \`.local/rpf-204/\`。

实现提交 \`dfa162a3b54d0f8ebbb172d79f54c0943dfaea0e\` 的产品 CI 通过 262 项 Python、146 项 Web、5 项 Node 和 1 项原验证器检查。发行范围 \`product-runtime/v32\` 登记 1,318 项、989 项必需、973 项通过、5 项允许跳过、11 项缺结果、329 项范围外。三份同次制品与实际 checkout 核对通过，缺项从 29 降至 11，发行仍阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47330309665/job/145031972758) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47330309713/job/145031973592)

下一轮核查剩余 11 项，优先核对跨域已审查报告的真实下载与独立复核、SQLite 提交后的只读读回，以及旧任务在结果或用量不明时的停写。逐项核实当前产品是否已有可替代的结果和何时仍需专用检查。

## 2026-12-04 · RPF-203 验证退款断连后停手并处理 RPF-74 发行缺项

现行 Reference Agent 用新合成 SQLite 提交退款。在退款事务实际提交后注入工具回执丢失，回环客户端也实际遇到 `RemoteDisconnected`。重开后原编号查询与重提返回同一 `RECONCILE_REQUIRED` 会话，新编号返回 409。会话预约和记录各只有一笔，Provider 预约为 0。独立只读连接核对一张 2,500 分、版本 1 的原退款收据，无配置库和完成 Witness。原文件字节和修改时间一致。保存的原调查按正确摘要独立验证退出 0，错误摘要以 `WITNESS_DIGEST` 拒绝并退出 3。 [Issue #92](https://github.com/MyKr-YSteinsK/runproof/issues/92)

RPF-74 原 14 项在新源码导出和合成 owner 中通过。保留测试原字节，按 45 个源文件的身份核对隔离副本，并在子进程的新目录内执行 13 个原缺项。其余常规测试与本轮新增现行回归在 Windows 和无网络 Linux 各组成同样的 26 项，通过。Windows 完整请求重提 49 项、10 项执行器控制、20 项覆盖与对账及公共文档检查通过。新旧源码指纹分别核对通过和拒绝，真实 Provider 0。原始日志和调查原件在 `.local/rpf-203/`。

`product-runtime/v32` 精确移出旧 scripted 账本固定禁用 Provider 资源的一个方法。现行入口继续验证拒绝伪加额度及待确认模型请求阻断后续运行。RPF-74 的原生 UNKNOWN 后仍可预约反例及 rev-4 暂缓决定继续记录。

实现提交 `bc556ffde2dfb480aad7eb015bd3ec738581c700` 的产品 CI 通过 262 项 Python、146 项 Web、5 项 Node 和 1 项原验证器。发行登记 1,318 项、989 项必需、955 项通过、5 项允许跳过、29 项缺少结果、329 项范围外。同次三份制品与实际 checkout 核对通过，13 项原方法和 1 项现行回归新增通过，1 项旧合成要求退出范围，其余逐项结果一致。缺项由 43 降到 29，发行继续阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47310546469/job/144964471186) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47310546403/job/144964470682)

## 2026-12-04 · RPF-202 将 RPF-72 版本来源和恢复纳入常规发行检查

在新的 Windows 源码导出中运行原版 1 项和 rev-3 的 14 项，全部通过。两版完整来源身份分别包含 59 和 84 个文件，各自的凭证通过，互换以 `SOURCE_DECLARED_OBSERVED` 拒绝。只改隔离副本中的 rev-3 专有文件时，原版凭证继续通过，rev-3 旧凭证拒绝，重新观察当前来源后通过。完成对照后恢复副本字节。

rev-3 合成子进程在预约检查后、原生预约落账后分别以 72、73 退出。原生记录保留 0 笔和 1 笔预约，两次独立重开均拒绝，原账本字节与修改时间一致。重复结算只增加拒绝审计，正常退款和回复不明的退款分别用独立只读 SQLite 核对一张原收据。Windows 与无网络 Linux 的常规执行入口各通过同一 16 项。另有 8 项执行器控制、20 项覆盖及对账检查与公共文档检查通过。四个证据脚本更新源码指纹，旧指纹对照被拒。真实 Provider 0。 [Issue #91](https://github.com/MyKr-YSteinsK/runproof/issues/91)

盘点 RPF-74 的 14 个缺项，记录当前 Controller、请求账本、退款与只读恢复各自已有的证据和待核对点。旧合成账本禁用 Provider 资源的一项列为候选。14 项仍计入发行要求，原生 UNKNOWN 后仍可预约的反例继续记录。实跑原件和盘点在 `.local/rpf-202/`。

实现提交 `7e4d9df86b80ebb91219b8f3780d9ac9392d1335` 的产品 CI 通过 261 项 Python、146 项 Web、5 项 Node 和 1 项原验证器。发行范围 `product-runtime/v31` 登记 1,317 项，989 项必需，941 项通过，5 项允许跳过，43 项缺少结果。核对同次三份制品、日志 checkout 和逐方法结果，新增通过的正是上述 15 项，RPF-88 原版 18 项和其余方法状态一致。缺项由 58 降到 43，发行继续阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47304243306/job/144943094129) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47304243346/job/144943094335)

## 2026-12-04 · RPF-201 将中断恢复和重复结算纳入常规发行检查

RPF-71 和 RPF-72 rev-2 各用合成子进程在预约检查之后和原生预约落账之后退出，实际退出码分别为 72 和 73。原生账本分别保留 0 笔和 1 笔预约，策略重开均以 `ORPHAN_BUDGET_CHECK` 拒绝，原账本字节和修改时间一致。重复结算只追加拒绝审计，原结算仍为一次。用独立只读连接核对两个版本各自的正常退款和回复不明退款，四个 SQLite 库均只含一张 2,500 分的已提交收据，与原账本及读回一致。真实 Provider 调用 0。 [Issue #90](https://github.com/MyKr-YSteinsK/runproof/issues/90)

原 27 个方法在隔离 Windows 源码导出中通过。复用已有执行入口，两个版本的 owner 与共用 RPF-68 来源都从同一临时副本读取数据，保持原测试字节和源文件摘要。Windows 首轮合跑的外层时间上限无法容纳两个模块，保留第一组退出证据并单跑第二组。两组共 28 项通过，无网络 Linux 也通过同样的 28 项。7 项执行器控制、20 项覆盖与对账回归和公共文档检查通过。四个证据脚本同步源码指纹，旧指纹对照被拒。原始日志与合成数据在 `.local/rpf-201/`。

实现提交 `85f5cdb09b9697b2335a8b826d4d35048f7cf486` 的产品 CI 通过 261 项 Python、146 项 Web、5 项 Node 和 1 项 CPython 3.14 原验证器检查。发行范围 `product-runtime/v31` 登记 1,317 项，989 项必需，926 项通过，5 项允许跳过，58 项缺少结果。同次三个制品与实际 checkout 核对通过，新增通过的正是这 27 项，其余方法状态一致。缺项由 85 降到 58，发行继续阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47299738359/job/144927996089) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47299738300/job/144927996760)

## 2026-12-04 · RPF-200 将异常回复与停写纳入常规发行检查

用一条缺少用量字段的合成回复复现停手。原账本记下一个模拟请求，用量继续未知，配置写入数为零。重开后，两种角色的下一次预约和业务写入均被拒，账本字节及修改时间一致。退款对照中，真正写入合成 SQLite 后，预算预检拦住下一次发送，新增模型预约为零。重开后再次写入被拒，独立只读连接确认一张金额 2,500 分的原收据。真实 Provider 调用 0。 [Issue #89](https://github.com/MyKr-YSteinsK/runproof/issues/89)

原 29 项在无网络 Linux 中复跑。首轮原流程在 220 秒上限前完成 14 项。按源码原字节复用语法解析和遍历后，29 项在 37.507 秒通过。常规执行器使用新的临时目录，保留原测试、原字节、逐次文件读取及摘要核对。Windows 和无网络 Linux 各通过同一批 33 项。执行器对照确认改动隔离副本会触发来源拒绝、旧专用 SDK 方法无法进入普通路线。覆盖核对原先因旧执行器指纹拒绝本机结果，四个脚本的指纹同步后，旧指纹对照仍被拒，20 项覆盖及对账检查通过。日志和原始合成文件在 `.local/rpf-200/`。

实现提交 `5da1ba5df2630c1d65491c603d6d8e205c711df0` 的产品 CI 通过 261 项 Python 3.12、146 项 Web、5 项 Node 和 1 项 CPython 3.14.7 原验证器检查。发行范围 `product-runtime/v31` 登记 1,317 项，989 项必需，899 项通过，5 项允许跳过，85 项缺结果。核对同次制品及执行器指纹，新增通过的正是本轮迁入普通执行的 29 项。缺项由 114 降到 85，发行继续阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47292910077/job/144905365844) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47292910206/job/144905366566)

## 2026-12-04 · RPF-199 将账本重启与凭证核验纳入常规发行检查

合成账本损坏后，重开仍保留原文件。已预约退款但效果未知时，重启后同一操作的重试和进入下个业务都被拒绝，预约记录、文件字节和修改时间一致。合成 SQLite 的故意违规对照用第二个只读连接查到只退 1,250 分及一张记录 2,500 分的收据。独立验证器确认违规。正确摘要、缺少摘要、错误摘要和重算摘要后的虚假 Agent 失败声明分别退出 0、2、3、3。 [Issue #88](https://github.com/MyKr-YSteinsK/runproof/issues/88)

原 24 项基线在完整源码导出的无网络 Linux 中通过。首次 Windows 候选运行时，合成冷启动事件取到相同时间戳，有效凭证先被拒绝。现用固定递增时间，先验证一份合成凭证，再为各用例复制；账本写入与重启仍各用新目录。修正后 Windows 与无网络 Linux 的受约束入口各通过同一批 60 项，其中含本轮 30 项及既有配置和退款 30 项。另通过 4 项兼容、20 项覆盖与对账检查和公共文档核对。真实 Provider 0。原始记录在 `.local/rpf-199/`。

实现提交 `515d0f7624a9c2702c01c93a3cc444be5212de7f` 的产品 CI 通过 261 项 Python 3.12、146 项 Web、5 项 Node 和 1 项 CPython 3.14.7 原验证器检查。发行检查在 `product-runtime/v31` 下登记 1,317 项，989 项必需，870 项通过，5 项允许跳过，114 项缺结果。与上一轮的同类制品逐项比较，新增通过的 24 项为八项订单探索、八项共享账本、五项违规凭证和三项旧格式凭证。缺项由 138 降到 114，发行继续阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47286912251/job/144885691257) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47286912100/job/144885691162)

## 2026-12-04 · RPF-198 将配置和退款的实际结果纳入常规发行检查

在合成 SQLite 数据库中，工具报成功但业务状态未改变时，配置和退款都判定违反合同。独立读回确认零收据，数据库字节和修改时间一致。业务已提交但回复丢失时，原操作先停写，恢复读回后确认原操作和唯一收据。将成功回执里的收据编号替换为无关编号，两域回归均能发现。配置读回失败时，测试验证数据库移入隔离目录，并只读确认一张原收据、一次效果和重置代数 0。 [Issue #87](https://github.com/MyKr-YSteinsK/runproof/issues/87)

在独立源码导出目录复跑 26 项基线检查，全部通过。常规检查使用新临时目录，Windows 和无网络 Linux 的运行器各通过 54 项，覆盖本轮的 30 项与共用夹具的 24 项。配置、退款和固定摘要的原格式 Witness 在独立进程中验证，正确、缺少、错误摘要分别退出 0、2、3。另通过 4 项兼容检查、20 项覆盖与对账检查，以及公共文档核验。真实 Provider 调用 0。记录在 `.local/rpf-198/`。

实现提交 `381582f8c4b476018fdb464914e893a6ef9f111c` 的产品 CI 通过 261 项 Python 3.12、146 项 Web、5 项 Node 和 1 项 CPython 3.14.7 原验证器检查。发行范围 `product-runtime/v31` 登记 1,317 项，989 项必需，846 项通过，5 项允许跳过，138 项缺结果。与上一轮同类制品核对，新增通过的 26 项正是从专用路线转入常规执行的 14 项配置与跨域检查及 12 项退款检查。发行缺项从 164 降至 138，发行继续阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47277546850/job/144854871914) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47277546847/job/144854872515)

## 2026-12-04 · RPF-197 在常规 CI 运行订单 Lab 与共用入口检查

订单探索和共用网关的既有 24 项测试使用各自新建的临时目录。生产路径核对、回环 HTTP、SQLite、锁和重开入口均照常执行。Provider 传输使用合成结果，真实模型调用 0。基线在受约束的 Windows 运行中有一项在等待线程 5 秒后提前失败，同一方法将等候上限延至 20 秒后通过。候选普通运行与受约束运行均通过 24 项。 [Issue #86](https://github.com/MyKr-YSteinsK/runproof/issues/86)

在网关关停后独立核验订单和配置的原下载，两份文件的正确、缺少与错误摘要分别退出 0、2、3。两个合成写入后中断对照重开时保持待对账，原编号返回原会话，新编号被拒。两份隔离业务库的原收据各一张，重置代数和文件指纹保持原值。

当前 Runtime 清单为原 24 个方法改用普通执行入口，产品 CI 同时运行两个既有模块。原发行范围 `product-runtime/v31` 继续决定适用项。首轮托管发行执行器在 Linux 清理阶段误将相对 `.local` 视为仓库数据目录，记录了两个模块共 24 个错误。用离线 Linux 复现后，清理改从已校验的绝对路径开始。修正版本在 Windows 与 Linux 的受约束入口各通过 24 项。真实 Provider 0。日志和两份原下载在 `.local/rpf-197/`。 [首轮诊断](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47270702545/job/144832322410)

修正提交 `070056c50857fceba598af6d5709376a602f0e3f` 的产品 CI 通过 261 项 Python 3.12、146 项 Web、5 项 Node 和 1 项 CPython 3.14.7 原验证器检查。发行日志及同次三个制品登记 1,317 项，989 项适用、820 项通过、5 项允许跳过、164 项缺少专用结果。原 24 项均在普通路线通过，缺项从 188 降至 164，发行继续阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47272566014/job/144838445659) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47272566004/job/144838446880)

## 2026-12-04 · RPF-196 将配置 SDK 的现行保护纳入常规发行检查

跨域 Lab 的配置执行仍通过 `config_live_external.py` 使用文件和网络限制。本轮在新的合成目录验证 SDK 和 Python 运行库只读、临时目录可写、目录联接不能越过限制，以及指定回环端口、DNS 和进程限制。恢复核对 Python 归档路径与相邻文件的边界。共享 JSON 解析器拒绝重复字段。 [Issue #85](https://github.com/MyKr-YSteinsK/runproof/issues/85)

当前请求路径用合成 HTTPS 响应和实际账本核对提交和计费顺序。超额请求在预约与连接前拒绝，账本保持原样。缺少用量时，脱敏响应先落盘，原预约等待核对，重开后拒绝再次发送。正常用量更新原预约。Provider 0。

Windows 常规和隔离运行器各通过 11 项跨域用例。在独立 Git 源码导出目录复跑 18 项旧检查和原 Python 归档检查，共 19 项通过。按 `product-runtime/v31` 用六项现行回归接替 18 个旧专用方法，复用已有契约、证据、互斥和中断恢复的通过结果。原始记录在 `.local/rpf-196/`。 [发行范围](../../ci/runtime-product-coverage-scope.json)

实现提交 `c059aba093a48975bc09bdbfb3d3ecca6d22811d` 的产品 CI 通过 237 项 Python 3.12、146 项 Web、5 项 Node 和 1 项 CPython 3.14.7 原验证器检查。发行检查日志及同次三个制品登记 1,317 项，989 项适用、796 项通过、5 项允许跳过、188 项缺少专用结果。六项新增检查均在同次普通运行中通过。对照基线仅迁出上述 18 个旧方法，缺项从 206 减至 188，发行继续阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47265745093/job/144815807498) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47265745066/job/144815806081)

## 2026-12-04 · RPF-195 将旧配置账本检查迁入现行回归

Windows 用新合成目录和实际回环网关验证配置完成后的坏账本。先提交一次并读回同一会话，再将该目录中的一条会话记录改成无效 JSON。查询和调查返回 503 / `READBACK_UNAVAILABLE`，原编号与新编号提交都返回 503 / `RECONCILE_REQUIRED`，读写两种模式重开均拒绝。损坏后的文件字节和修改时间不变，保留一个预约、一个退款收据和一个配置收据。先前保存的 Witness 仍能独立核验。 [Issue #84](https://github.com/MyKr-YSteinsK/runproof/issues/84)

现有请求回归新增坏账本用例，补查伪加角色或 Provider 额度字段时不预约、配置已写但回执丢失时第二进程不能写入，以及重开后仍能按原编号查到待对账会话。Windows 常规和隔离测试入口各通过 48 项。按 `product-runtime/v30` 迁出 RPF-57 账本组四个老用例。现行 SQLite 的完整性、单次写入和恢复仍有产品回归，RPF-57 的固定角色与报价只适用于其研究 runner。Provider 0。原始记录在 `.local/rpf-195/`。 [发行范围](../../ci/runtime-product-coverage-scope.json)

实现提交 `b048059b3c293213cf4a01955492b957067ca2eb` 的产品 CI 通过 231 项 Python 3.12、146 项 Web、5 项 Node 和 1 项 CPython 3.14.7 原验证器检查。发行检查的日志与同次三个制品登记 1,311 项，1,001 项适用、790 项通过、5 项允许跳过、206 项缺少专用结果。新坏账本用例在同一次运行中通过，缺项由 210 减至 206，差集为 RPF-57 的四个方法。发行继续阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47257839811/job/144789553188) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47257839892/job/144789553857)

## 2026-12-04 · RPF-194 在当前网页只读复核旧凭证

新增 `--reviewed-only` 启动选项。用固定提交中的 RPF-59 原验证器复核原字节，成功后用同一份已核验快照提供已审查页和下载。网关只提供这份历史记录和只读状态。当前普通入口的源码错配仍拒绝。原凭证在匹配源码下使用 CPython 3.14.7 可验过，3.12.13 在原验证器中以 `ACTUAL_CALLABLE` 拒绝。只读启动先检查版本与证据。 [Issue #83](https://github.com/MyKr-YSteinsK/runproof/issues/83) · [使用和复核步骤](../项目源文件/RUNBOOK.md#复核跨域-lab-的-rpf-59-原凭证)

Windows Edge 158.0.4370.45 在 1280 和 390 像素核对页面、下载和刷新。浏览器查阅请求全为 GET。下载正文长度 1,071,675 字节，与原件逐字节一致，关闭本机两个监听端口后调用独立验证器退出 0。新建会话按钮保持禁用，合成提交对照返回 409 / `REVIEWED_ONLY`。Provider 0，封存原件字节和修改时间核对一致。

实现提交 `865e624356d1cd83d1468bf2f5d7abd919ef9480` 的产品 CI 通过 230 项 Python 3.12、146 项 Web、5 项 Node 和 1 项 CPython 3.14.7 原验证器检查。发行检查日志与同次三个制品登记 1,310 项，1,004 项适用、789 项通过、5 项允许跳过、210 项缺少专用结果。新的只读路由检查在同次制品中通过。要求原验证器在网页复核的旧检查仍缺专用结果，维持 `product-runtime/v29`，发行继续阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47254469412/job/144778158381) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47254469438/job/144778158423)

在本机按实现提交复跑四项现行配置故障和写入互斥检查，并在独立导出目录复跑四项旧的合成配置检查。损坏账本与重复提交、角色与额度、进程互斥、预约未确认后重启恢复均通过，Provider 0。旧配置检查的结果目前仅作本机对照。原始记录在 `.local/rpf-194/`。

## 2026-12-04 · RPF-193 将跨域 Lab 的三条入口检查迁入常规 CI

Windows 用新合成目录和真实回环网关核验权限、原编号找回、取消、第二进程持锁拒绝和重启对账。被拒输入不预约，正常请求只预约一次，取消后的状态重开可查。实际执行中的文件快照重开后进入 `RECONCILE_REQUIRED`，原预约保留，没有启动新的执行。四项新 Python 回归在现有隔离执行器通过，临时目录回收。Provider 0，真实业务调用 0。 [Issue #82](https://github.com/MyKr-YSteinsK/runproof/issues/82)

当前已审查页原先只返回网关不可用。Windows 的检出换行与原摘要不符，恢复原字节后仍遇到源码不符。现在摘要和下载共用固定摘要与原 verifier 的检查，两条当前 API 都返回 409 / `REVIEWED_SOURCE_MISMATCH`，页面提示用原源码离线复核。用相同网关代码和隔离的匹配源码对照，两条 API 返回 200，下载字节与固定摘要一致，关停后独立复核通过。封存的 RPF-59 与 RPF-60 各用匹配提交和 CPython 3.14.7 另行验过，正确、缺少与错误摘要各退出 0、2、3。 [复核命令](../项目源文件/RUNBOOK.md#复核跨域-lab-的-rpf-59-原凭证)

本机 146 项 Web 测试和类型检查通过。按 `product-runtime/v29` 用现行回归接替三个旧夹具，以已核验的 RPF-192 结果对照，专用缺项由 213 减至 210。仍有一条检查要求当前网页能读取和下载由原验证器复核的凭证。原始日志、源文件对照和回执见 `.local/rpf-193/`。 [发行范围](../../ci/runtime-product-coverage-scope.json)

实现提交 `f3067a571bf6962110eb7029a0fe6756433461d8` 的产品 CI 通过 229 项 Python、146 项 Web 和 5 项 Node。发行检查同次日志和三个制品登记 1,309 项，1,003 项适用、788 项通过、5 项允许跳过、210 项缺少专用结果。四项新用例在同一提交、运行和尝试中通过。匹配源码的正向网页凭证检查仍有一项缺少结果，发行继续阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47248041258/job/144756268267) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47248041324/job/144756268717)

## 2026-12-04 · RPF-192 用现行入口回归接替旧 SDK 正文检查

Windows 上分别直连实际 Gateway 和经过 Node 本地入口。两路各 12 个拒绝场景覆盖缺少或无效长度、空正文、未传完、未获入口许可及完整但格式或字段错误。被入口拒绝的请求没有转发或创建会话。格式完整但字段错误的请求在预约前被拒。两套合成目录的字节与修改时间一致，额度均剩 1，原编号查无会话。复核后同号正常请求每路各有一张退款和配置收据。三个监听端口关闭后，两份凭证均独立验过摘要。Provider 0。 [Issue #81](https://github.com/MyKr-YSteinsK/runproof/issues/81)

在现有 Python 拒绝矩阵和 Node 入口测试覆盖这些边界，继续运行断开、超时和字节上限的对照。Windows 首次回归发现三个既有测试在服务端提前拒绝时仍发送正文，出现连接中止。改为等提前拒绝的最终回复，保留完整错误 JSON 和已截短正文的独立对照。93 项 Python 请求、恢复和调查测试通过，随后复跑最终四项正文回归通过，5 项 Node 入口检查通过。

按 `product-runtime/v28` 仅用当前回归接替旧 Config Target SDK 的正文边界组合检查，未改业务实现和证据协议。用 RPF-191 同次记录对照，新范围的专用缺项由 214 降为 213。跨域 Lab 的四项缺少结果检查仍适用。范围及本机证据见清单和 `.local/rpf-192/`。 [发行范围](../../ci/runtime-product-coverage-scope.json)

实现提交 `44130b77c2058435f69467928c466c25e9d09362` 的产品 CI 通过 225 项 Python、145 项 Web 和 5 项 Node。发行检查同次日志及三个制品登记 1,305 项，1,002 项适用、784 项通过、5 项允许跳过、213 项缺少专用结果。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47163191602/job/144456040078) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47163191523/job/144456039832)

## 2026-12-04 · RPF-191 核对请求正文大小边界与后续恢复

在 Windows 上分别走直连 Gateway 和实际 Node 本地入口。4097 字节的合成请求均返回 HTTP 413 / `BODY_LIMIT`。原编号查不到会话，两组目录的字节、修改时间和剩余额度一致。两路均未调用业务创建，Node 未向上游转发超限请求。核对后同编号的 4096 字节合法 JSON 各完成一次退款和一次配置更新。关闭三个监听端口后，两份原凭证独立核验通过。Provider 0。 [Issue #80](https://github.com/MyKr-YSteinsK/runproof/issues/80)

把边界结果加入现有的 Python 与 Node 测试。Windows 上旧测试曾在提前拒绝和客户端发送正文之间遇到连接中止，Python 拒绝用例改为先发长度和 `Expect: 100-continue`，再读服务器的最终回复。完整超限请求仍由本机合成对照覆盖。按 `product-runtime/v27` 保留旧正文组合检查，新增用例覆盖大小边界及后续请求。原始记录见 `.local/rpf-191/`。

实现提交 `2c64ec9fa12bc892f93d4d40b43fe3f2fe51f6dc` 的产品 CI 通过 225 项 Python、145 项 Web 和 4 项 Node。发行检查同次日志和三个制品登记 1,305 项，1,003 项适用、784 项通过、5 项允许跳过、214 项仍缺专用结果。新增字节边界回归在同一提交下取得通过记录。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47157476944/job/144435367758) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47157476966/job/144435369117)

## 2026-12-04 · RPF-190 区分上传等待超时与业务对账

直连 Gateway 在读取请求正文超时时结束连接，返回 HTTP 408 / `REQUEST_BODY_TIMEOUT`。完整请求进入业务阶段后，业务超时仍返回 503 / `RECONCILE_REQUIRED`，按原编号查询记录和业务收据。Node 本地入口沿用已实测的上传超时处理。 [Issue #79](https://github.com/MyKr-YSteinsK/runproof/issues/79) · [运行手册](../项目源文件/RUNBOOK.md#本地-reference-agent)

Windows 下两组新造合成目录各只发送部分正文，客户端保持连接，等服务端结束等待。基线直连 5.020 秒返回 503，Node 本地入口 8.547 秒返回 408。候选直连约 5.012 秒、本地入口约 8.351 秒，都返回 408。两次未完成上传共调用业务创建 0 次，原编号均查无会话，目录字节、修改时间与剩余额度一致。确认后各发一次完整请求，每路各生成一张退款和一张配置收据。三个监听端口关闭后核验两份新凭证均通过。Provider 0，原始记录见 `.local/rpf-190/`。

本机通过 62 项请求与证据回归、3 项 Node 本地入口测试和 20 项覆盖对账测试，公共文档检查通过。新增 Python 用例在基线捕获 503 与 408 错配，在候选同时验证上传超时和业务超时的响应。另用匹配提交复核 RPF-189 原凭证，结果为 `VERIFIED_ANCHORED`。 [源码匹配手册](../项目源文件/RUNBOOK.md#用匹配的源码继续复核)

按 `product-runtime/v27` 保留上一轮的必需范围。旧正文组合检查的上传等待已有现行回归，其他边界仍需结果。实现提交 `5f1b5e3afdc0146a57f12b981a952962933ae7fc` 通过 224 项 Python、145 项 Web 和 3 项 Node。发行检查同次日志和三个制品登记 1,304 项，1,002 项适用、783 项通过、5 项允许跳过、214 项缺专用结果。新增 Python 检查取得本次通过记录，发行仍阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47152138396/job/144416187882) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47152138397/job/144416187644)

## 2026-12-03 · RPF-189 请求中断后回收连接并按原编号核对

本机 Gateway 在接收正文或发送回复时遇到对端已断开，结束该连接。如果连接还能回包，网关会拒绝只收到一部分的请求。真实业务错误继续按原有结果处理。写入已完成、回复没到客户端时，原编号和凭证仍可只读查回。 [Issue #78](https://github.com/MyKr-YSteinsK/runproof/issues/78) · [运行手册](../项目源文件/RUNBOOK.md#本地-reference-agent)

Windows 用两个新造合成目录分别直连 Python Gateway、经过实际 Node 本地入口提交。两次基线都复现直连取消后回包引起未处理的 `ConnectionAbortedError`。候选两路都在收到半份正文时断开，浏览器入口上游写入请求为 0，查原编号返回 404，两套目录的字节和修改时间一致，额度均剩 1。确认后发同一编号的完整请求，各有一张退款收据、一张配置收据。三个本机监听端口均关闭，两份新 Witness 在关停后独立验过摘要。Provider 0，原始证据见 `.local/rpf-189/`。

基线新增两项 Python 检查分别触发了未处理异常和错误的二次回复。候选两项均通过，已写入时丢失回包的用例只读找回原结果。61 项请求、证据与超时回归、2 项 Node 本地入口检查、20 项覆盖对账以及文档检查通过。网关源码已变化，RPF-188 原 Witness 在当前版本得到 `WITNESS_SOURCE_MISMATCH`，从相应提交导出的验证器带正确摘要核验原件通过。 [源码匹配手册](../项目源文件/RUNBOOK.md#用匹配的源码继续复核)

核对旧 Config Target 余下两项。按 `product-runtime/v27` 用现行入口回归接替旧 SDK 客户端取消清理，继续要求旧正文与等待边界组合的结果。实现提交 `30235b574450afea5cbba201c5e09d867363256a` 通过 223 项 Python、145 项 Web 和 2 项 Node。发行检查同次日志和三个制品登记 1,303 项，1,001 项适用、782 项通过、5 项允许跳过、214 项缺专用结果。两项新网关检查均取得本次通过记录。发行仍阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47141798161/job/144379020956) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47141798491/job/144379020502)

## 2026-12-03 · RPF-188 区分提交被拒、回复未确认和目录切换

Reference Agent 在发起页分别说明网关明确拒绝、提交回复未确认或发出前目录切换。收到完整标准拒绝回复时，仍沿原请求编号与目录只读查回。发出前发现不同目录时，显示两个目录标识和「请求未发出」。只读交接沿用原编号、目录和真实查回结果。 [Issue #77](https://github.com/MyKr-YSteinsK/runproof/issues/77) · [运行手册](../项目源文件/RUNBOOK.md#本地-reference-agent)

在 Windows Edge 158.0.4370.45 的 390 与 1280 像素窗口用四个合成目录复现并验收。真实网关写入后截断回复，原目录各有一张退款和配置收据。打开另一目录时，绑定的找回链接只获取目录能力。切回原目录后按原编号找回原会话。发出前切换目录时只做目录查询，两套未写入目录保持原样。并发提交另一组实际收到 200 和 409，被拒页自己的编号得到 404，刷新延续该编号。正式候选与对照各 3 次 POST 和 29 次 GET。加测已写入的同一编号向只读网关重提并被拒，网页仍按原编号找回原会话，两个业务效果各一次。

关闭网关后独立验证正式候选的两份原 Witness，各自正确的 SHA-256 返回 `VERIFIED_ANCHORED`。错配退出 3 / `WITNESS_DIGEST`。目录和证据字节核对通过。Provider 0，原始日志与命令见 `.local/rpf-188/`。

本机通过 145 项 Web、类型检查、45 项会话和网关回归、20 项覆盖对账及公共文档检查。逐项核对 Config Target 与跨域 Lab 共 9 项旧检查。product-runtime/v26 迁出旧 SDK 的 3 项固定夹具要求，将现行可写网关的 HTTP 拒绝、正常受理、双域效果和只读查回加入可移植回归。分帧、连接清理与跨域 Lab 入口的 6 项仍要求结果。 [范围清单](../../ci/runtime-product-coverage-scope.json)

实现提交 `ea9ea30be06e89d6e56fa76c38c9913bb9b5a38c` 的产品 CI 通过 221 项 Python、145 项 Web 和 1 项 Node。发行检查的同次日志和三个制品登记 1,301 项，1,000 项适用，780 项通过，5 项允许跳过，215 项缺专用结果。新增真实网关回归在同次发行制品中已计为通过。发行仍阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47133629559/job/144349707548) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47133629581/job/144349707799)

## 2026-12-03 · RPF-187 同目录的空闲页面同步待核对请求

同一浏览器有两页打开同一数据目录时，一页发出请求，另一张空闲的默认页会暂停开始按钮，显示原请求编号、目录标识和只读找回链接。确认方清除标记后，另一页自动只读查回结果。显式会话与请求地址继续查询指定编号。浏览器存储不可用时，发起请求的页面仍保留绑定的找回地址。 [Issue #76](https://github.com/MyKr-YSteinsK/runproof/issues/76) · [运行手册](../项目源文件/RUNBOOK.md#本地-reference-agent)

Windows Edge 158.0.4370.45 在 390 和 1280 像素实测。断线在真实本机 Gateway 提交之后、响应头到达之前发生。Edge 自动重传同样的请求正文，Gateway 两次均产生逐字节相同的会话回复。两页竞争且无法共享浏览器标记时，两个不同编号分别收到 200 和 409。被拒的一页按自己的编号只读得到 404，保留这个编号。三套合成目录各只有一次退款和一次配置更新。正式候选共 5 次 POST、33 次 GET，其他目录标记和显式链接的对照通过。补测从第二页先查到原会话再清除标记，发起页仍等待自己的回复，两页最终使用同一会话。

关闭本机 Gateway 后独立核验三份原 Witness，均以正确 SHA-256 返回 `VERIFIED_ANCHORED`。错配另一目录的摘要返回退出码 3 / `WITNESS_DIGEST`。各目录的业务数据库和证据在重传、竞争与只读核对后保持原字节。Provider 0，原始记录与测试命令见 `.local/rpf-187/`。

本机通过 139 项 Web、类型检查、44 项请求重提和反馈及超时、20 项覆盖和对账，以及公共文档检查。按 `product-runtime/v25` 逐项审查旧 Config Live 和 Shared Core 的 24 项缺结果检查，迁出 4 项旧诊断账本、试验槽、调用入口和夹具形状检查。其余 20 项继续要求结果，包括权限隔离、来源、未知结果和旧计费边界。 [范围清单](../../ci/runtime-product-coverage-scope.json)

实现提交 `8f534c6adfaefefba4d713b2a279d7ae9acfe10f` 的产品 CI 通过 220 项 Python、139 项 Web 和 1 项 Node。发行检查的同次日志和三个制品登记 1,300 项，1,002 项适用，779 项通过，5 项允许跳过，218 项缺结果且均需专用环境。发行仍阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47126715531/job/144325013157) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47126715366/job/144325012479)

## 2026-12-03 · RPF-186 提交回复不完整时保留只读找回入口

Reference Agent 发出请求前把原编号与当前数据目录写入只读找回地址。等待回复或只读核对暂不可用时，「保留原请求」提供编号、目录和可复制的链接。重开链接时直接按原编号与目录查找。默认页面遇到当前目录仍在等待的请求，也会显示这些线索。只有读到匹配的原会话才清除相应待核对记录。 [Issue #75](https://github.com/MyKr-YSteinsK/runproof/issues/75) · [运行手册](../项目源文件/RUNBOOK.md#调查报告-v2)

Windows Edge 158.0.4370.45 在 390 和 1280 像素实测。第一笔在真实本机 Gateway 提交后收到不完整的回复，SQLite 的退款和配置各有一张收据。去除浏览器保存的待核对标记并在查询暂不可用时重新打开地址，仍可复制原编号和目录，恢复后只读找回原会话。第二笔未转发，按原编号持续得到 404，待核对记录仍在。核对了剪贴板不可用时的手工路径、错误目录、发出请求前的失败和正常回复。正式候选共三次 POST、32 次 GET，重新打开、刷新和复制阶段只读。候选下载的调查及两份原 Witness 逐字节核对并独立验证，三个合成目录的业务文件和证据均保全。

较早的无响应头断连夹具观察到两次额外的 POST 到达，均在转发前被夹具拒绝。正式对照在开始返回响应后截断正文，保留对提交与找回路径的取证。当前同号重提回归另行验证单次业务效果。Provider 0，原始与对照记录见 `.local/rpf-186/`。

本机通过 135 项 Web 测试、类型检查、44 项现行会话及反馈和超时保护、20 项覆盖与对账，以及文档检查。按 `product-runtime/v24` 逐项核查旧 Ops 和 Pilot 的 30 项缺结果检查，移出 4 项旧正常读回、试点模型往返及传输模拟检查。其余 26 项继续要求结果，包括 UNKNOWN 停写、原独立读回、来源与隔离保护。 [范围清单](../../ci/runtime-product-coverage-scope.json)

实现提交 `c1dc203165bad0b167a7dba223d8f80370b8ca18` 的产品 CI 通过 220 项 Python、135 项 Web 和 1 项 Node。发行检查的同次日志和三个制品登记 1,300 项，1,006 项适用，779 项通过，5 项允许跳过，222 项缺结果且均需专用环境。发行仍阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47118023017/job/144294207260) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47118024485/job/144294214902)

## 2026-12-03 · RPF-185 按原请求编号只读找回会话

Reference Agent 页的「查找原会话」可按会话编号或原请求编号查询。原请求编号区分大小写，只查当前打开的数据目录。查无结果时显示编号和目录。请求链接可携带原目录标识，目录不符时只请求目录能力并提示打开正确目录。刷新、再次提交同一编号及时间线链接保留绑定。人工交接摘要同时列出原请求编号。 [Issue #74](https://github.com/MyKr-YSteinsK/runproof/issues/74) · [运行手册](../项目源文件/RUNBOOK.md#调查报告-v2)

在 Windows Edge 158.0.4370.45 的 390 和 1280 像素窗口用两个同号、不同会话的合成目录实测。基线表单只接受会话编号，指定不存在的请求时会显示最近会话的调查。候选先查询确切的原请求，不读取另一条待核对请求或最近会话。仅大小写不同的请求以 404 明确提示，格式错误、混合两种编号和请求链接附加报告指纹都在请求前拒绝。目录不匹配时未查会话或证据，切回原目录才成功。一份待人工报告、一份完成报告及其原 Witness 的下载字节与网关一致，按各自的 SHA-256 独立复核通过。候选 30 次产品请求均为 GET，两套合成目录原字节及修改时间核对一致。

本机通过 130 项 Web 测试和类型检查、44 项请求重提及反馈测试、20 项覆盖和对账测试，以及文档检查。Provider 0，证据见 `.local/rpf-185/`。按 `product-runtime/v23` 逐项核查 RPF-74 和旧 Lab 实跑路径的 32 项缺少结果的检查，将旧同进程写入锁及固定 SDK 第二轮反馈检查移出。当前产品分别用跨进程 SQLite 写入互斥和缺反馈、错反馈时禁止配置写入作回归，其他 30 项继续要求结果。 [范围清单](../../ci/runtime-product-coverage-scope.json)

实现提交 `f059c87f26d4ffe5134cc5cc6bf15991c0c0ffa2` 的产品 CI 通过 220 项 Python、130 项 Web 和 1 项 Node。发行检查的同次日志和三个制品登记 1,300 项，1,010 项适用，779 项通过，5 项允许跳过，226 项缺结果且均需专用环境。发行仍阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47111185570/job/144270095668) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47111186212/job/144270096835)

## 2026-12-03 · RPF-184 同一会话的调查报告可分开保存

网页默认以 `investigation-<指纹前16位>-<会话编号>.json` 保存已核验的调查原字节。下载区、交接摘要和离线复核命令旁统一显示对应名称。旧报告和改过名的报告可按实际路径复核。交接时用短指纹找文件，用完整 SHA-256 核对文件身份。 [Issue #73](https://github.com/MyKr-YSteinsK/runproof/issues/73) · [运行手册](../项目源文件/RUNBOOK.md#调查报告-v2)

Windows Edge 158.0.4370.45 在 390 和 1280 像素实测。基线两份报告字节不同但默认同名，转交进同一目录且禁止覆盖时第二份返回 `EEXIST`。候选能按各自的默认名称写进同一目录，重复下载匹配原字节和文件名，刷新及切换会话后页面使用新报告的名字。候选 29 次 API 请求均为 GET，其中关停 Gateway 后只发生 4 次无法取得能力信息的 GET，下载、选文件和复制未追加调查查询。两套合成数据目录原文件的字节及修改时间核对一致。

Gateway 关闭后用 PowerShell 执行网页复制的命令。两份报告和旧名称的副本用对应完整指纹得到 `VERIFIED_ANCHORED`，互换文件退出 3 / `WITNESS_DIGEST`，缺少交接指纹时两份各自得到 `CONTENT_CHECKED_LOCAL`。完成对照的原 Witness 单独验证通过。验证前后保存文件的字节与修改时间一致。Provider 0，证据见 `.local/rpf-184/`。

本机通过 124 项 Web、类型检查、42 项会话及重提、27 项覆盖、对账与 RPF-124 复验控制，以及文档检查。按 `product-runtime/v22` 核查 RPF-72 rev-2 和 rev-3 的 32 项专用检查，移出两版各自的固定预算槽和会话预约额度要求，共 4 项。其余 28 项继续要求结果，包括原生拒绝绕行、来源、中断、UNKNOWN 停写和读回。 [范围清单](../../ci/runtime-product-coverage-scope.json)

实现提交 `2f1c6d3041c9cb5034b9fc4f1d1dbad2a34b7b2b` 的产品 CI 通过 220 项 Python、124 项 Web 和 1 项 Node。发行检查的同次日志与三个制品登记 1,300 项，1,012 项适用，779 项通过，5 项允许跳过，228 项缺结果且均需专用环境。发行仍阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47106351789/job/144253075497) · [发行检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47106351874/job/144253076001)

## 2026-12-03 · RPF-183 再次交接仍能找到两份调查

同一会话再次转交时，人工交接摘要分别给出原交接报告和本次调查的链接与 SHA-256。接手人先打开原交接链接，再用保存的原件核对。原件通过网页的会话、来源和指纹核对后，摘要分别列出两次读回和待核对事项。原件缺失时，摘要保留原指纹并提示索取。 [Issue #72](https://github.com/MyKr-YSteinsK/runproof/issues/72) · [运行手册](../项目源文件/RUNBOOK.md#调查报告-v2)

Windows Edge 158.0.4370.45 在 390 和 1280 像素复现并验收。第一次读回确认退款、配置库不可读，第二次读回确认配置、订单库缺失。新版摘要保留两个时点的线索。验证了下一位接手人打开原链接、用本次调查链接单独核对、选错文件、刷新和切换会话。候选的 40 次产品请求均为 GET，复制、选择文件和下载当前调查期间无新增调查请求。两份调查关闭网关后各自带摘要核验通过，交换摘要均退出 3 / `WITNESS_DIGEST`。完成对照的原 Witness 单独通过，两个合成目录的原文件字节与修改时间均核对一致。

本机通过 121 项 Web 测试、类型检查、42 项会话及重提回归、20 项覆盖与对账，以及文档检查。Provider 0，证据见 `.local/rpf-183/`。按 `product-runtime/v21` 审查 RPF-65 和 RPF-71 的 27 项专用检查，迁出 7 项退役 SDK、旧 HTTP 额度和固定预算槽相关要求。剩余 20 项继续要求结果，包括旧原生写入边界、未知结果、来源和中断恢复。 [范围清单](../../ci/runtime-product-coverage-scope.json)

实现提交 `555c4d707bdf6c8e52e559182962b47daa945ffc` 的产品 CI 通过 220 项 Python、121 项 Web 和 1 项 Node。发布检查的同次日志与三个制品登记 1,300 项，1,016 项适用，779 项通过，5 项允许跳过，232 项缺结果且均需专用环境。发行仍阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47085512705/job/144180379260) · [发布检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47085512378/job/144180379184)

## 2026-12-03 · RPF-182 从保存的旧证据定位源码并继续复核

保存文件的独立复核区、两份报告的交接区和网关的源码错误提示共用两步操作。先从本地 Git 查找与文件绑定的源码，再用可信记录中选定的完整提交 SHA 做单项匹配。匹配通过才把该提交的 Runtime 文件导出到 `.local` 下的新目录，用对应版本的原验证器核对文件。原报告或 Witness 可以带可信摘要核对原件，也可单独复核内容。 [Issue #71](https://github.com/MyKr-YSteinsK/runproof/issues/71) · [运行手册](../项目源文件/RUNBOOK.md#用匹配的源码继续复核)

Windows Edge 158.0.4370.45 在 390 和 1280 像素模拟没有 Gateway 的交接。只读复用 RPF-153 的旧合成调查，当前命令返回 3 / `INVESTIGATION_SOURCE_MISMATCH`。复制网页两段命令并实跑，找到 `8065f220aa1505465dfbff477e070a99867e1acd`，对应原验证器带摘要返回 `VERIFIED_ANCHORED`，无摘要返回 `CONTENT_CHECKED_LOCAL`。现行文件在匹配版本的文件验证入口也通过。选错提交时在创建导出目录前停止，错摘要退出 3，已有导出目录保留。两次初始 API 请求均为 GET，复制和复核新增 0 次。原报告的字节、修改时间以及仓库 HEAD 和登记工作树前后吻合。

本机通过 118 项 Web 测试、旧版本真实归档复核回归、3 项现行写入准入回归和 20 项覆盖及对账验证。Provider 0，记录见 `.local/rpf-182/`。按 `product-runtime/v20` 审查 RPF-66 和 RPF-67 的 30 项专用检查，迁出 8 项旧 SDK 机制，其余 22 项继续要求结果，包括 RPF-69 复查两份已审阅文件所需的语义与来源防护。 [范围清单](../../ci/runtime-product-coverage-scope.json)

实现提交 `c0224b4b1a3873338b078e0b0ba3942e24d33469` 的产品 CI 通过 220 项 Python、118 项 Web 和 1 项 Node。同次发布检查的日志与三个制品登记 1,300 项，1,023 项适用，779 项通过，5 项允许跳过，239 项缺少结果且均需专用环境。发行仍阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47068905021/job/144122961611) · [发布检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47068905080/job/144122962732)

## 2026-12-03 · RPF-181 独立复核两份已保存的调查报告

交接页可分别复制原报告和当前报告的 PowerShell 命令。两条命令各自对应一个文件路径和 SHA-256。只读 Gateway 或原数据目录不可用时，可从可信交接链接核对原报告指纹，并先复核另一份文件的内容。已有另一份文件的可信指纹时，可以一并核对。 [Issue #70](https://github.com/MyKr-YSteinsK/runproof/issues/70) · [运行手册](../项目源文件/RUNBOOK.md#调查报告-v2)

Windows Edge 158.0.4370.45 在 390 及 1280 像素验证页面，用剪贴板夹具核对复制成功和拒绝时的手动路径。错目录仅请求目录能力，非法交接链接未发出 API 查询。整次 14 次产品请求均为 GET，复制命令期间新增 0 次。关停测试 Gateway 并移开合成 owner 后，用带空格的保存路径实际执行 PowerShell。两份报告分别带各自摘要均通过，无摘要时得到 `CONTENT_CHECKED_LOCAL`。交换摘要均退出 3 / `WITNESS_DIGEST`，缺原文件退出 3 / `ARTIFACT_UNREADABLE`。文件原字节与修改时间一致，未确认的业务效果继续待人工。

Windows 和隔离禁网 Linux 各通过 42 项请求测试，Web 全部 116 项通过，覆盖和对账 20 项通过。新增回归覆盖原目录缺失时独立复核调查及 Witness，以及未授权请求在打开 SQLite 前被拒绝。从 Windows 共享盘只读挂载源码的 Linux 尝试触及 240 秒超时，改用同一实现提交的 Git 源码快照在容器内运行后，用时约 25 秒，容器已移除。Provider 0，证据见 `.local/rpf-181/`。

按 `product-runtime/v19` 复核 32 项专用检查，迁出 10 项已有当前保护的 RPF-48 旧 SDK 和试验机制要求。其余 22 项继续要求结果，包括当前本地 Lab 的 16 项检查。实现提交 `c52c2de20d106b3d7db51d1e658e23aab47e83a1` 的产品 CI 通过 219 项 Python、116 项 Web 和 1 项 Node。发布检查同次日志和三个制品登记 1,300 项，1,031 项适用，779 项通过，5 项允许跳过，247 项缺少结果且均需专用环境。两条新增回归来自本次原始运行，发行仍阻断。 [范围清单](../../ci/runtime-product-coverage-scope.json) · [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47060788676/job/144095462331) · [发布检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47060788668/job/144095462824)

## 2026-12-03 · RPF-180 对照交接报告与本次业务读回

交接链接发现当前报告指纹不同时，可在浏览器选择当时保存的原调查报告。通过会话、目录、源码版本和原 SHA-256 核对后，页面按操作编号对照两次查到的退款金额、配置版本、修订号和收据。收据数未知与 0 条分别显示。缺少原件时提示向交接人索取，选错文件时提示具体原因，刷新或切换会话后重新选择。 [Issue #69](https://github.com/MyKr-YSteinsK/runproof/issues/69) · [运行手册](../项目源文件/RUNBOOK.md#调查报告-v2)

Windows Edge 158.0.4370.45 在 390 和 1280 像素验证两个独占合成目录。交接报告确认已退款 25 元及 1 条收据，配置无法确认。刷新后配置读到 `release-v2` 及 1 条收据，退款暂时无法确认。两份调查和完成对照的调查及原 Witness 与下载响应字节一致，各用自己的 SHA-256 独立复核均退出 0。把新版调查配旧摘要时以 `WITNESS_DIGEST` 退出 3。选择正确、错误或无效文件期间新增 0 次 API 查询，整次共 25 次 GET。刷新及网页内切换会话均清除对照，两个目录的原件字节与修改时间核对通过。

本机 Windows 和隔离禁网 Linux 各通过 40 项请求测试，Web 全部 113 项通过，覆盖规则与对账通过 20 项。Provider 0，本机证据见 `.local/rpf-180/`。按 `product-runtime/v18` 核对 17 项专用检查，迁出 6 项已有当前退款、文件验证或数据目录保护的 RPF-50 要求，其余 11 项继续要求结果。 [范围清单](../../ci/runtime-product-coverage-scope.json)

实现提交 `526d84352b001aaa6c97e979e24983fed45c1367` 的产品 CI 通过 217 项 Python、113 项 Web 和 1 项 Node。核对同次发布检查日志和三个制品。两条新增回归来自本次原始运行。共登记 1,298 项，1,039 项适用，777 项通过，5 项允许跳过，257 项缺少结果且均需专用环境，发行仍阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47054726211/job/144075135435) · [发布检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47054726155/job/144075135408)

## 2026-12-03 · RPF-179 核对交接目录和报告指纹

人工交接摘要附有包含会话、目录标识和已核验报告 SHA-256 的链接。目录身份不符时在请求会话前提示切回原目录，普通编号 404 时也显示当前目录。原目录打开后通过同一链接刷新。页面分别展示交接指纹和当前指纹，对照结果随现行报告更新，点击时间线事件保留交接信息。 [Issue #68](https://github.com/MyKr-YSteinsK/runproof/issues/68) · [运行手册](../项目源文件/RUNBOOK.md#调查报告-v2)

Windows Edge 158.0.4370.45 在 390 和 1280 像素用两个独占合成 owner 完成验证。错误目录只读 capability，未请求会话和调查。切回原目录后报告逐字节相同；恢复原业务库后，同一会话的新报告确认配置收据 1，与交接报告摘要不同。两份报告分别带各自的摘要独立复核通过，混用摘要退出 3。含无效指纹的链接发出 0 次产品请求；候选 19 次产品 API 全为 GET，两个合成 owner 的原件字节和修改时间一致。

新增三条回归覆盖不同 owner 中同一 request ID 的独立性、待人工会话的跨进程写锁及只读访问、刷新前后各自的原件核对。Windows 和隔离 Linux 各通过 38 项请求测试，聚焦 Web 33 项，覆盖与对账 20 项。Provider 0，本机记录见 `.local/rpf-179/`。按 `product-runtime/v17` 核对 31 项旧检查，退出 10 项 RPF-58／59 冷启动 SDK 机制及 1 项已有当前 SQLite 跨进程写锁验证的旧检查。其余 20 项继续要求结果。 [范围清单](../../ci/runtime-product-coverage-scope.json)

实现提交 `1b0149ed38389af87b6f9bf4da6d0b90c93ea0a2` 的产品 CI 通过 215 项 Python、108 项 Web 和 1 项 Node。发布检查首轮受 Maven Central HTTP 429 限流，日志及两个制品保存在本轮目录。重跑同一 checkout 的第 2 次运行通过上游步骤，三条新增回归来自本次原始运行。核对同次三个制品及逐项日志，1,296 项登记、1,043 项适用、775 项通过、5 项允许跳过，263 项缺少结果且均需专用环境，发行仍阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47049268575/job/144056755788) · [首轮发布检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47049268504/job/144056755846) · [重跑结果](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47049268504/job/144058958817)

## 2026-12-03 · RPF-178 按编号找回原会话

Reference Agent 页面可粘贴交接摘要里的完整会话编号，支持首尾空格和十六进制大写。空白或非法编号在查库前提示格式错误；格式正确但查无记录时提示核对编号和数据目录。查找可用浏览器前进和后退，选择显式编号时沿用 owner 和会话绑定。 [Issue #67](https://github.com/MyKr-YSteinsK/runproof/issues/67) · [运行手册](../项目源文件/RUNBOOK.md#调查报告-v2)

Windows Edge 158.0.4370.45 在 390 和 1280 像素验证格式错误、404、正确编号、前进后退、空链接及旧源码六种情况。基线空链接会打开最近会话，候选的空链接和错误格式均发出 0 次产品 API 请求。历史合成会话来自 `8065f220aa1505465dfbff477e070a99867e1acd`。现行网关在读取业务 SQLite 前为该会话的调查返回 409，原 Witness 可下载。其字节与原件一致，当前验证器以源码不匹配拒绝，匹配版本退出 0。当前调查带原摘要复核也退出 0。候选 19 次产品 API 请求均为 GET，两个合成 owner 的文件字节和修改时间一致。

新增四条受约束回归，覆盖精确查找会话和原请求、源码不符和尾部事件缺失时拒绝调查、只读入口拒绝新写入和重发旧请求。Windows 与隔离 Linux 各通过 35 项请求测试，聚焦 Web 30 项、覆盖与对账 20 项。Provider 0，本机证据见 `.local/rpf-178/`。按 `product-runtime/v16` 审查 20 项缺项，移出 5 项旧 RPF-81 JSONL 要求。旧 Lab 仍有本地入口，它的 12 项检查继续要求结果。RPF-81 的三项写入锁及 UNKNOWN 检查也继续要求结果。 [范围清单](../../ci/runtime-product-coverage-scope.json)

实现提交 `c944f129cb508713361e4b72a25428021900286b` 的产品 CI 通过 212 项 Python、105 项 Web 和 1 项 Node。核对同次发布检查的三个制品及日志，四条新增回归均由本次原始运行通过。1,293 项登记、1,051 项适用、772 项通过、5 项允许跳过，274 项缺少结果且都需要专用环境，发行仍阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47045262890/job/144043346841) · [发布检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47045262701)

## 2026-12-03 · RPF-177 只读恢复与人工交接摘要

当前调查在任务完成未证实且需要人工核对时提供交接摘要。摘要包含会话编号、记录状态、各域操作编号、读回结论、可确认的状态和收据数、待核对缺口及当前报告 SHA-256。浏览器拒绝剪贴板时可手动选取文字。刷新等待时旧摘要收起，恢复后的报告与交接文字一同更新。 [Issue #66](https://github.com/MyKr-YSteinsK/runproof/issues/66) · [运行手册](../项目源文件/RUNBOOK.md#调查报告-v2)

Windows Edge 158.0.4370.45 实跑配置提交后工具响应丢失、目标文件暂时不可读、恢复原文件再刷新，以及正常完成对照。恢复前配置为 `UNCONFIRMED / TARGET_UNREADABLE`，收据数未知。恢复后同一会话确认 `release-v2`、修订号 1、配置收据 1。两份报告均为 `MANUAL_REVIEW_NO_REPLAY`，无完成 Witness。390 和 1280 像素下核对摘要，使用隔离的测试剪贴板记录实际复制与拒绝。三份调查和正常会话的原 Witness 用各自摘要复核均退出 0。14 次产品 API 请求均为 GET，两个合成 owner 的原件字节及修改时间一致。

四条新增回归覆盖只读恢复、由实际事件核对三种故障观察、重算摘要后仍拒绝收据及工具记录矛盾、重建哈希链后仍拒绝调换事件次序。Windows 和隔离 Linux 各通过 31 项请求测试，页面聚焦 28 项，覆盖与对账 20 项。Linux 首次在本地 155 秒子进程时限内执行到最后一项时超时，将本地限时调至 195 秒后全组通过。Provider 0，本机记录见 `.local/rpf-177/`。按 `product-runtime/v15` 核对 15 项 RPF-43 和 RPF-49 专用缺项，迁移 9 项，仍有 6 项继续要求结果。 [范围清单](../../ci/runtime-product-coverage-scope.json)

实现提交 `5b355da73df88026cfae4e2dd928a27d54793667` 的产品 CI 通过 208 项 Python、103 项 Web 和 1 项 Node。核对同次发布检查的三个制品和作业日志，四条新增回归均由本次原始运行通过。1,289 项登记、1,052 项适用、768 项通过、5 项允许跳过、279 项缺结果且全部需要专用环境，发行仍阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47041285179/job/144029954179) · [发布检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47041284910)

## 2026-12-03 · RPF-176 工具返回与下载文件复核

网页时间线把 `OPS_EFFECT / RETURNED` 显示为「配置工具已返回」。独立读回保留业务效果的结论。写入前状态和当前读回均可核对且未发现效果时，调查同时显示操作编号、两次状态及收据数。Windows Edge 158.0.4370.45 实跑两案。工具正常返回但配置仍为 `release-v1`、修订号 0、收据 0 时，调查要求保存报告、转人工核对及暂停重试。正常对照为 `release-v2`、修订号 1、收据 1，可另取原 Witness。两次原请求重提仍是各自的原会话。 [Issue #65](https://github.com/MyKr-YSteinsK/runproof/issues/65)

当前调查与已下载的原 Witness 分别给出含自己 SHA-256 的 PowerShell 复核命令。390 和 1280 像素下检查了命令及可读布局。两份调查和一份原 Witness 的原始字节及页面摘要与各自响应一致，在带空格路径运行网页命令均退出 0。原报告改动、把调查命令用于 Witness、文件不存在三案分别退出 3 并给出对应原因。11 次产品 API 请求均为 GET，下载没有额外读回，两个合成 owner 的文件摘要和修改时间一致。 [运行手册](../项目源文件/RUNBOOK.md#调查报告-v2)

三条发布回归覆盖独立进程中禁止 SQLite 连接和网络、带／不带已知摘要的结果、原摘要拒绝修改，以及摘要重算后仍拒绝虚报完成和签发者。Windows 和隔离 Linux 各通过 27 项请求测试，聚焦 Web 26 项，覆盖与对账 20 项。Provider 0，本机记录见 `.local/rpf-176/`。按 `product-runtime/v14` 复核 15 项 RPF-43 缺项，移出 8 项只对应旧捕获协议或已由现行文件入口验证的要求，剩余 7 项继续要求结果。 [范围清单](../../ci/runtime-product-coverage-scope.json)

实现提交 `b70109d5feca14df28012021ff9074c43e9cccc2` 的产品 CI 通过 204 项 Python、101 项 Web 和 1 项 Node。核对同次发布检查的三个制品及作业日志，三条新回归均在原始执行中通过。1,285 项登记、1,057 项适用、764 项通过、5 项允许跳过，288 项缺结果且全部需要专用环境，发行仍阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47036842216/job/144015071180) · [发布检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47036842191)

## 2026-12-03 · RPF-175 状态与收据对照及当前发布检查

调查页在状态与收据不一致时显示操作编号、已记录的写入前状态及本次读回的状态和修订号，提示保留调查报告并暂停再次写入。Windows Edge 158.0.4370.45 使用当前只读网关实跑三案。当前版本 `release-v2`、修订号 1、零条收据与当前仍为 `release-v1`、修订号 0、保留一条收据两个案例均提示核对。同一配置正常读回为 `release-v2` 与一条收据。390 和 1280 像素宽度通过，三份调查和三份原 Witness 均与下载前的字节和摘要一致，独立文件复核退出 0。18 次 API 请求全为 GET，三个合成会话的数据库摘要及修改时间一致。 [Issue #64](https://github.com/MyKr-YSteinsK/runproof/issues/64) · [运行手册](../项目源文件/RUNBOOK.md#调查报告-v2)

四条现行发布回归覆盖文件指纹在 JSON 解析前核对、带正确摘要的有歧义 JSON 仍被拒绝、退款结果未明时暂停下一项写入及禁止重复动作、配置调用返回后按权威状态确认效果。最后一案原退款仍为一条收据，配置没有收据，重提回到同一待人工会话。Windows 和隔离 Linux 各通过 24 项请求检查、网页聚焦测试 25 项、覆盖对账 20 项。Provider 0，本机原件、命令和日志见 `.local/rpf-175/`。

按 `product-runtime/v13` 核对 5 个 Windows 专用和 10 个旧配置专用缺项，移出只验证旧工具工厂、模拟回调、固定预算探针或 Java POST 额度的 9 个方法。其余 6 个旧配置方法继续要求结果。 [范围清单](../../ci/runtime-product-coverage-scope.json)

实现提交 `78a3840257548123ed20a0255931b7fd6c40582c` 的产品 CI 通过 201 项 Python、100 项 Web 和 1 项 Node 测试。三个同次发布检查制品的摘要、身份和逐项结果一致。四条现行回归均由本次原始运行通过。1,282 项登记、1,062 项适用、761 项通过、5 项允许跳过，296 项缺结果且全部需要专用环境。当前 Windows 专用缺项为 0，发行仍阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47032834047/job/144001633234) · [发布前检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47032834006)

## 2026-12-03 · RPF-174 调查收据、只读目录与发布范围

调查页先显示下一步，再按操作编号展示本次查到的收据数。配置被 SQLite 拒绝提交显示未发现变化及 0 条收据，配置提交后丢失返回显示已确认效果及 1 条收据，两案都提示暂停写入并转人工。配置库无法读回时显示无法确认，原完成凭证和历史收据仍可独立核对。Windows Edge 158.0.4370.45 在 390 与 1280 像素宽度实测三案，3 份调查和 1 份 Witness 的下载原字节及页面摘要与各自网关响应一致，独立文件 CLI 均退出 0。16 次 API 请求全部为 GET，下载复用当前已展示的报告，三个合成 owner 的文件摘要和修改时间一致。 [运行手册](../项目源文件/RUNBOOK.md#调查报告-v2) · [Issue #63](https://github.com/MyKr-YSteinsK/runproof/issues/63)

发布检查现在直接执行四条当前产品回归。链接的内层会话目录让本次调查在打开业务库前停手，共享的配置数据库文件让调查只读订单库。配置状态和收据任一缺少相互印证时，报告为 `STATE_RECEIPT_MISMATCH`，对应原 Witness 仍可复核。Windows 与隔离 Linux 各通过 20 项请求检查，Web 聚焦测试通过 24 项，覆盖对账通过 20 项。本机 Linux 首次在子进程 85 秒限时内未结束。将限时改为 140 秒并允许容器使用两个 CPU 后，该组原测试全部通过。Provider 0，本机命令、原件与日志见 `.local/rpf-174/`。

`product-runtime/v12` 逐项核对 31 个缺项。移出验证旧目录封装和分文件收据存储的 10 个要求，含 6 个旧 Windows 检查和 4 个 RPF-67 专用检查。余下 21 项继续要求结果。 [范围清单](../../ci/runtime-product-coverage-scope.json)

实现提交 `80b08d76bd183a38a550189cac7230bea864eb51` 的产品 CI 通过 197 项 Python、99 项 Web、1 项 Node 测试。核对同次发布检查三份制品的摘要、身份及逐项明细，四条新的检查均由本次原始运行通过。1,278 项登记、1,067 项适用、757 项通过、5 项允许跳过、305 项缺结果。其中专用环境 300 项、Windows 5 项，发行仍阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47026178811/job/143979543516) · [发布前检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/47026178902)

## 2026-12-03 · RPF-173 配置中断、旧源码查找与发布范围

两个合成会话验证当前配置写入路径。SQLite 拒绝配置库 COMMIT 时，退款／配置收据为 1／0，独立调查为 `NO_EFFECT_OBSERVED`。配置实际提交后丢失主机返回时，退款／配置收据为 1／1，独立调查为 `COMMITTED`。两案都重开同一会话并给出 `MANUAL_REVIEW_NO_REPLAY`，没有完成 Witness，原文件字节及修改时间一致。两份调查另用独立文件命令带摘要复核，均退出 0。Windows 和隔离 Linux 的受约束入口各通过 16 项请求回归。 [Issue #62](https://github.com/MyKr-YSteinsK/runproof/issues/62)

调查页在源码查找命令下解释无匹配、多个匹配、比较未完成及无效输入。Windows Edge 158.0.4370.45 实测了 390 和 1280 像素宽度。在两份旧合成凭证对应的调查 GET 返回 409 后，下载原 Witness。较旧的一份用 6 个候选返回 `NO_MATCH`，扩大到 12 个后匹配 `fdc4cc7d5e9d6e728290fd328c0e36cb49d97ed2`。另一份比较两个显式候选返回 `MULTIPLE_MATCHES`，对应 `8065f220aa1505465dfbff477e070a99867e1acd` 和 `ff7b86e044a3983cacdad8b57e07c47e9db38157`。两个原文件及摘要与网关响应一致，对应版本的验证器均退出 0。12 次 API 请求均为 GET，两个会话目录的指纹与修改时间一致。 [运行手册](../项目源文件/RUNBOOK.md#从本地-git-候选定位源码)

按 `product-runtime/v11` 核对 RPF-72 rev-2 的 18 项专用缺项和 20 项 Windows 缺项，移出 11 项只服务旧预约、固定额度或模拟 SDK 接口的要求。目录约束、收据完整性和结果未明时停手等 27 项继续要求结果。本机通过 98 项 Web 测试和 20 项覆盖对账测试。Provider 调用为 0，记录见 `.local/rpf-173/`。 [范围清单](../../ci/runtime-product-coverage-scope.json)

实现提交 `ace816e1123ae6048a731f50d86984742384be1a` 的产品 CI 通过 193 项 Python、98 项 Web 和 1 项 Node 测试。已核对同次发布检查三份制品的摘要、身份与逐项结果，两条新增配置回归均在该次原始执行中通过。1,274 项登记、1,073 项适用、753 项通过、5 项允许跳过、315 项缺少结果，其中专用环境 304 项、Windows 11 项。发行仍阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/46947767406/job/143700659304) · [发布前检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/46947767777)

## 2026-12-03 · RPF-172 调查缺口、匹配源码与请求边界

调查页在诊断码旁解释缺少的证据。查到业务收据但原会话缺少写入意图时，提示核对操作来源。当前读回和执行时的记录不同时，提示分别比较两个时点的证据。遇到源码不匹配，页面会指引保存原 Witness 和 SHA-256，并给出从本地 Git 找匹配源码的 PowerShell 命令。已保存的调查 v2 也可用于找源码。 [运行手册](../项目源文件/RUNBOOK.md#从本地-git-候选定位源码) · [Issue #61](https://github.com/MyKr-YSteinsK/runproof/issues/61)

Windows Edge 158.0.4370.45 通过实际只读网关重开三个合成会话。两份调查和一份原 Witness 的下载字节、页面摘要与原响应一致，独立文件复核均退出 0。旧会话调查在读业务库前返回 409，现行验证器拒绝旧原件并退出 3。页面命令找到 `8065f220aa1505465dfbff477e070a99867e1acd`，对应版本的验证器用原文件和摘要通过复核。16 次 API 请求均为 GET，三个会话目录的文件摘要及修改时间一致。Provider 调用为 0，本机证据见 `.local/rpf-172/candidate-final/result.json`。

当前请求新增两条回归。无效参数在预约或启动前拒绝。额度已用完时拒绝不同请求，原请求仍可重开并取得原凭证。Windows 与隔离 Linux 各通过 14 项请求回归，页面模块通过 22 项，覆盖与对账通过 20 项。按 `product-runtime/v10` 复核了 RPF-71 与 RPF-72 rev-3 的 36 项专用缺项。其中 5 项仅服务退出产品范围的预约参数、固定槽位或旧 JSONL 对账，已按精确 ID 移出。其余 31 项仍需结果。 [范围清单](../../ci/runtime-product-coverage-scope.json)

实现提交 `f48db1cc8d86c081fa3c46cb864224bf2631f2e8` 的产品 CI 通过 191 项 Python、97 项 Web 和 1 项 Node 测试。三份同次发布检查制品的身份及摘要已核对，两条新回归均在该次原始执行中通过。1,272 项登记、1,082 项适用、751 项通过、5 项允许跳过、326 项缺少结果。其中专用环境 306 项、Windows 20 项，逐项清单与日志一致。发行仍阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/46935393605/job/143655544484) · [发布前检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/46935393599)

## 2026-12-03 · RPF-171 失败会话提示、账本容量与发版范围

Reference Agent 的网页调查明确区分本次确认效果、未发现变化、无法确认及状态与收据不一致。已停手会话显示记录中是否有配置提议，调查指引转人工、保留报告并暂停进一步写入。完成会话指引复核原 Witness。Windows Edge 158.0.4370.45 通过实际只读产品网关重开五个合成会话，覆盖退款前停手、退款已发生但故障事件没保存、当前无法读回、完成凭证保存失败和正常完成。五份报告及一份原 Witness 的下载字节和 SHA-256 与各自原响应一致，独立文件命令均退出 0。26 次 API 请求全为 GET，五个 owner 的文件摘要与修改时间一致。 [运行手册](../项目源文件/RUNBOOK.md#调查报告-v2) · [Issue #60](https://github.com/MyKr-YSteinsK/runproof/issues/60)

合成账本在冻结完成凭证时达到 SQLite 页数上限，实测 `SQLITE_FULL`。两域收据各一张，任务转人工且没有完成凭证。另一回归用不同会话产生的真实退款反馈，现行 Agent 停在配置写入前，仍能独立核对目标会话那笔退款。Windows 与隔离 Linux 各通过 12 项请求回归，页面模块 21 项、覆盖判定与对账 20 项通过。Provider 调用为 0，本机记录见 `.local/rpf-171/`。

按 `product-runtime/v9` 复核 41 项缺结果的旧检查，移出 RPF-74 和配置旧实验的 10 项及旧 JSONL journal 的 2 项，其余 29 项继续要求结果。实现提交 `9f212d2aafc905044af02df3fdf9a0aa4078a5b4` 的产品 CI 通过 189 项 Python、96 项 Web、1 项 Node。三个同次制品的摘要和身份已核对，两条新增回归在本次通过。1,270 项登记、1,085 项适用、749 项通过、5 项允许跳过、331 项缺结果，包含专用环境 311 项及 Windows 20 项。331 条发版明细与逐项结果一致，发行仍阻断。 [范围清单](../../ci/runtime-product-coverage-scope.json) · [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/46933647835/job/143649199287) · [发版摘要](https://github.com/MyKr-YSteinsK/runproof/actions/runs/46933647829)

## 2026-12-03 · RPF-170 账本写入拒绝及发版缺项明细

从同一次发布检查逐项核对 RPF-66 和 RPF-67 的 50 个专用缺项。发版范围 `product-runtime/v8` 移出 16 个仅针对旧 Java/SDK 工厂、固定实验次数、旧日志时钟或历史验证夹具的精确方法。其余 34 个方法继续要求结果。 [范围清单](../../ci/runtime-product-coverage-scope.json) · [Issue #59](https://github.com/MyKr-YSteinsK/runproof/issues/59)

新增三项回归让合成会话的 SQLite 连接拒绝账本 UPDATE 或 COMMIT。三案保留原先已提交的 4、8、16 条事件，各追加一次停手，退款／配置收据分别仍为 0／0、1／0、1／1。同一请求重提沿用原会话，完成凭证为空。三份调查原件经独立命令复核退出 0，均给出转人工核对的结论。正常对照仍可完成，原 Witness 独立通过。Windows 和本机隔离 Linux 的请求回归各 10 项通过，另有 6 项保存与重提兼容回归及 19 项覆盖核对通过。Provider 调用为 0，本机记录见 `.local/rpf-170/`。 [请求回归](../../runtime/tests/test_effectwitness_request_replay.py)

实现提交 `c149c49c729a0ca78084dbb7daf17761c752e5a3` 的产品 CI 通过 187 项 Python、95 项 Web 和 1 项 Node 测试。三份同次发布检查的制品已核对摘要、运行身份及逐项结果。1,268 项登记、1,095 项适用、747 项通过、5 项允许跳过、343 项缺结果，发行仍阻断。三个新增用例由本次原始测试执行通过。发版摘要可展开每组的完整检查 ID，按专用 321 项、Windows 20 项和旧目录 2 项与制品逐项一致。 [运行手册](../项目源文件/RUNBOOK.md#ci-和交付) · [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/46922848654/job/143609069877) · [发布检查摘要](https://github.com/MyKr-YSteinsK/runproof/actions/runs/46922848681)

## 2026-12-02 · RPF-169 会话目录保护、模型调用额度及发版报告

当前只读重开入口在连接 SQLite 前拒绝链接目录和硬链接账本，原账本摘要和修改时间一致。Windows 用真实目录联接和硬链接，Linux 用目录符号链接和硬链接。发版范围 `product-runtime/v7` 按完整方法 ID 移出 15 项只服务旧 Windows 实验启动器的检查，另有 20 项 Windows 专用检查仍缺结果。 [范围清单](../../ci/runtime-product-coverage-scope.json) · [Issue #58](https://github.com/MyKr-YSteinsK/runproof/issues/58)

产品 CI 与发布检查共用 17 项模型调用回归，验证额度耗尽、发出后结果未知和进程中断时的停发行为。连同七项请求重提与会话目录回归，Windows 和本机隔离 Linux 均通过 24 项，另有 19 项覆盖判定及独立复核回归通过。本机记录见 `.local/rpf-169/`，Provider 调用为 0。 [运行手册](../项目源文件/RUNBOOK.md#ci-和交付)

实现提交 `fadd4a49b7efc4779bc8f0314682828b773ffa68` 的产品 CI 通过 184 项 Python、95 项 Web 和 1 项 Node 测试。三份同次发布检查制品已核对摘要、运行身份和逐项结果，19 项新纳入的检查均在本次运行通过。当前 1,265 项已登记、1,108 项适用、744 项通过、5 项允许跳过、359 项缺少可核验结果。发布摘要列出专用运行器 337 项、Windows 原生 20 项和依赖旧目录 2 项及各自核对入口。发行仍阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/46917322195/job/143588831860) · [发布检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/46917322382/job/143588833603)

## 2026-12-02 · RPF-168 退款重提、Windows 只读重开及发版要求

Windows 的 `-Reopen` 在创建启动记录及启动进程前核对保存的 nonce 所指的普通目录和账本。找不到会话与缺失账本分别提示，链接路径会被拒绝。本机原样执行启动脚本，在源码与解包两种合成布局下比较八个前置检查，普通目录继续走原启动路径。 [运行说明](../项目源文件/RUNBOOK.md#本地-reference-agent) · [Issue #57](https://github.com/MyKr-YSteinsK/runproof/issues/57)

产品 CI 和发布检查共用五项退款重提及 owner 隔离回归。合成退款回复丢失后，原请求重提取得同一会话及原 Witness，独立读取仍只有一笔退款。当时读回不可用时，后续重提维持人工复核，独立读到原退款且没有配置操作。Windows 和 Linux 隔离执行均通过五项，另有 17 项覆盖回归通过。本机记录见 `.local/rpf-168/`，Provider 调用为 0。 [回归](../../runtime/tests/test_effectwitness_request_replay.py)

`product-runtime/v6` 按精确方法 ID 移出 22 个早期实验要求，包含三项旧 Windows SDK 启动格式、17 项旧子进程额度及配置，以及两项固定 SDK 检查。实现提交 `bd9e29876f997713914fab021b051fcd4222a574` 的产品 CI 通过 182 项 Python、95 项 Web 与 1 项 Node 测试。同一次发布检查三份制品已核对摘要、运行身份与方法级结果。1,246 项已登记、1,104 项适用、725 项通过、5 项允许跳过、374 项缺少可核验结果，发行仍阻断。 [发版范围](../../ci/runtime-product-coverage-scope.json) · [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/46910386503/job/143563865528) · [发布检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/46910386342/job/143563866092)

## 2026-12-02 · RPF-167 发布前直接验证退款超时

当前 Runtime 清单登记了九项退款超时回归，发布检查在本次 checkout 中执行并核对各项结果。原产品测试命令仍调用同一组用例。合成对照覆盖退款已确认、回滚无效果和当时查不清时转人工。三种情况均没有重复退款，只读复核能拒绝将事后的读回当作当时已有的证据。 [测试](../../runtime/tests/test_effectwitness_timeout_experiment.py) · [Issue #56](https://github.com/MyKr-YSteinsK/runproof/issues/56)

首次托管验收在 Linux 清理测试临时目录时触发了受保护路径检查。同一 Linux 镜像中复现退出 1，修正测试夹具路径后九项通过并退出 0。Windows 本机两个入口分别通过九项，覆盖链路的 17 项聚焦回归通过。实际命令、退出码和诊断见 `.local/rpf-167/`。Provider 调用为 0。 [首次托管记录](https://github.com/MyKr-YSteinsK/runproof/actions/runs/46888319525/job/143485270623)

修正提交 `4258a0dcd079370f2950bc66d3e97585edd3917f` 的产品 CI 通过 177 项 Python、95 项 Web 和 1 项 Node 测试。发布检查的三份同次制品经摘要及逐项核对，新增的九项均为本次原始执行通过。1,241 项已登记、1,121 项适用、720 项通过、5 项允许跳过、396 项缺少可核验结果。发行仍阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/46890703843/job/143493707393) · [发布检查](https://github.com/MyKr-YSteinsK/runproof/actions/runs/46890703609/job/143493706512)

## 2026-12-02 · RPF-166 移出旧 Windows 模型组件的启动检查

`product-runtime/v5` 将 RPF-72 rev-3 的九个旧 SDK 启动检查移出当前发行要求，范围涵盖旧 Windows 子进程的命令参数、环境记录和配置格式。该组剩余的 25 个缺项和一个已通过的可移植检查继续计入，涵盖退款结果未知时的停写、SQLite 读回、预算与路径检查。 [发行范围清单](../../ci/runtime-product-coverage-scope.json) · [Issue #55](https://github.com/MyKr-YSteinsK/runproof/issues/55)

本机禁用了旧 SDK、旧启动模块的导入和子进程启动。三项合成对照确认当前 Reference Agent 可完成合成会话并独立复核原 Witness、在错误反馈时阻止配置写入、在退款结果未知时拒绝重复写入。另有 27 项聚焦回归通过。实际命令、退出码和原件摘要见 `.local/rpf-166/`。Provider 调用为 0。

实现提交 `9f83c708e960cb0579ec648837b27f141118b63e` 的产品 CI 通过 177 项 Python、95 项 Web 和 1 项 Node 测试。本次 Canonical 三份制品的摘要、运行身份和逐方法结果已复核。1,112 项适用，711 项通过、5 项允许跳过、396 项缺少可核验结果。仅上述九项退出范围，发行继续阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/46881413708/job/143461165480) · [发行门禁](https://github.com/MyKr-YSteinsK/runproof/actions/runs/46881413511/job/143461165980)

## 2026-12-02 · RPF-165 移出旧实验私有目录的发行检查

`product-runtime/v4` 移出 RPF-75 和 RPF-76 的两个缺文件检查。标为 `FROZEN_PRIVATE_ARTIFACT` 的检查已全部退出当前发行范围。现行文件验证器的产品回归现在也覆盖带期望摘要但原件缺失的情况，退出 3 并返回 `INVALID_INPUT / ARTIFACT_UNREADABLE`。有效原 Witness 带正确摘要时通过复核。 [发行范围清单](../../ci/runtime-product-coverage-scope.json) · [Issue #54](https://github.com/MyKr-YSteinsK/runproof/issues/54)

本机通过 42 项聚焦测试。用真实命令行区分合成缺失文件、目录和可读取的坏 JSON。基线与候选逐项对账确认 407 个缺项中只移出上述两个方法。实际命令、退出码和摘要见 `.local/rpf-165/`，Provider 调用为 0。

实现提交 `e25c140eac4b3c6c386016921f7c6c844be22ec5` 的产品 CI 通过 177 项 Python、95 项 Web 和 1 项 Node 测试。已对 Canonical 的三份同次运行制品校验摘要、运行身份和逐方法状态。1,121 项适用，711 项通过、5 项允许跳过、405 项缺少可核验结果，发行继续阻断。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/46866504733/job/143409190498) · [发行门禁](https://github.com/MyKr-YSteinsK/runproof/actions/runs/46866504679/job/143409190304)

## 2026-12-02 · RPF-164 移出旧固定 SDK 实验的发行要求

按 D-031，`product-runtime/v3` 将 RPF-66 和 RPF-68 的 16 个方法移出当前产品发行判定。这组方法依赖早期固定 SDK 子进程及实验夹具。当前预算预约、发送边界、未知结果后的停手和只读复核由现行产品回归验证。 [发行范围清单](../../ci/runtime-product-coverage-scope.json) · [Issue #53](https://github.com/MyKr-YSteinsK/runproof/issues/53)

这 16 个已登记 ID 与基线 `13ff6bdb10026671112883cd52c29701ee444d73` 的 Actions 原件及测试源逐项一致。同路由中未登记在范围清单的新方法仍参与发行判定。

实现提交 `829f2f95e38c9e51cb2a5ec0803fe713d3bb7480` 的产品 CI 通过 177 项 Python、95 项 Web 和 1 项 Node 测试。Canonical 的 1,123 个适用方法中，711 个通过、5 个按规则跳过、407 个缺少可核验结果。唯一失败项为最终覆盖检查。已独立复核三份同次运行制品、范围文件摘要和逐项变化。本机通过 47 项聚焦检查，记录见 `.local/rpf-164/`。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/46862083975/job/143393709595) · [发行门禁](https://github.com/MyKr-YSteinsK/runproof/actions/runs/46862084016/job/143393709911)

## 2026-12-02 · RPF-163 移出旧 Windows 实验运行器的发行要求

RPF-73 rev-2 的 26 项检查依赖实验专有的 Windows 启动回执。按 D-031 将这组精确 ID 移出当前产品发行判定。现行范围清单同时登记已移出的 RPF-78 私有预测重放项，Canonical 核对当前 checkout 后记录清单摘要。 [发行范围清单](../../ci/runtime-product-coverage-scope.json) · [Issue #52](https://github.com/MyKr-YSteinsK/runproof/issues/52)

基线 `a34c063160338c17276f7e3dd7fa0c21a0f4f173` 的 Actions 原件和测试源码逐项对齐这 26 个缺项。RPF-73 rev-1 的 30 项 Windows Factory 检查仍需要同次证据。

实现提交 `e77ffecfa5472d71fb9adc4b4da1a179317822bc` 的产品 CI 通过 177 项 Python、95 项 Web 和 1 项 Node 测试。Canonical 的 1,139 个适用方法中，711 个通过、5 个按规则跳过、423 个缺少可核验结果。只有最终覆盖检查退出 1。已独立复核三份本次 Actions 制品、范围文件摘要和逐项变化。本机通过 35 项聚焦检查，记录见 `.local/rpf-163/`。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/46857554548/job/143377937146) · [发行门禁](https://github.com/MyKr-YSteinsK/runproof/actions/runs/46857554635/job/143377935655)

## 2026-12-02 · RPF-162 用当前清单和本次回执计算 Runtime 覆盖

维护普通 Runtime 测试时，在当前清单更新有序方法 ID、文件摘要及适用的运行要求。Router、handoff、覆盖汇总和诊断按本次发现与回执重新计数。方法、路由、checkout 和回执仍需逐项一致。 [维护命令](../项目源文件/RUNBOOK.md#ci-和交付) · [Issue #51](https://github.com/MyKr-YSteinsK/runproof/issues/51)

初始清单的 1,232 个方法及路由已逐项与基线 `6b1486f28729b5f1a701db43da571ce2a308ae35` 的 Actions 原件核对。本机合成对照中，旧汇总拒绝新增的通过方法及样本中的跳过变化，新汇总接受这两种正常变化并继续拒绝重复方法。当前产品范围沿用 D-031。

实现提交 `8e83756d7e29741f2a14fefdbde3f9b8f6f6b78d` 的产品 CI 通过 177 项 Python、95 项 Web 和 1 项 Node 测试。Canonical 核验了本次 checkout 的清单和 5 项、18 项专用回执，只有最终覆盖检查退出 1。1,165 个适用方法中，711 个通过、5 个按规则跳过、449 个缺少可核验结果。三份 Actions 制品的身份、摘要及逐项计数已独立核对。本机通过 46 项聚焦检查，记录见 `.local/rpf-162/`。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/46853624543/job/143364400033) · [发行门禁](https://github.com/MyKr-YSteinsK/runproof/actions/runs/46853624447/job/143364400544)

## 2026-12-02 · RPF-161 当前产品的 Runtime 发行检查

当前产品按 `product-runtime/v1` 计算一次覆盖结论。RPF-78 的 67 个私有预测重放方法退出发行范围，同模块 39 个组件检查继续运行。对候选 Agent 的子场景判定在 Actions 摘要单列。 [发行范围决定](DECISIONS.md#d-031按当前支持的产品能力确定发行检查) · [Issue #50](https://github.com/MyKr-YSteinsK/runproof/issues/50)

实现提交 `4f231fbf76a1567fcc52e22630915b89276ebbcb` 的托管门禁重新核对本次运行回执。在 1,232 个登记方法中，1,165 个适用，711 个通过、5 个允许跳过、449 个缺少结果。只有最终覆盖检查退出 1，发行继续阻断。本地对两份 Actions 制品核对长度、摘要与 checkout 后，逐项复算得到相同结论。产品 CI 通过 177 项 Python、95 项 Web 和 1 项 Node 测试。 [产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/46846350581/job/143339522071) · [发行门禁](https://github.com/MyKr-YSteinsK/runproof/actions/runs/46846350464/job/143339523327)

## 2026-12-02 · RPF-160 按源码变更选择证据复核候选

运行手册使用比较命令的 13 个指纹路径，从主线第一父链选择最近 6 个相关变更，再交给原工具逐项比较源码。操作者可以扩大候选范围，或传入保全记录中的完整提交 SHA。结果 `SOURCE_MATCH_ONLY` 用于选择源码版本，原件仍需用匹配版本的 verifier 复核。 [运行手册](../项目源文件/RUNBOOK.md#从本地-git-候选定位源码) · [Issue #49](https://github.com/MyKr-YSteinsK/runproof/issues/49)

基线 `c4740846632e2f45c9d1e318b2d793176d64ee9f` 的最近 6 个主线提交共享同一源码映射。旧例对 RPF-153 的原 Witness 和调查均退出 1 / `NO_MATCH`。修订例均匹配 `8065f220aa1505465dfbff477e070a99867e1acd`，退出 0。显式比较时，生成报告的 `ff7b86e044a3983cacdad8b57e07c47e9db38157` 也匹配。RPF-156 原 Witness 的同源对照通过，存在缺失 Git 对象的对照退出 4 / `INCOMPLETE` 并保留已知匹配。当前 verifier 复核旧 Witness 返回 `WITNESS_SOURCE_MISMATCH`。

公共文档检查已覆盖候选选择，旧示例退出 1，修订版退出 0。原件和既有复核回执的摘要、大小及修改时间已核对。实际 PowerShell 命令、退出码及本地 Git 只读轨迹见 `.local/rpf-160/`。Provider 调用为 0。

## 2026-12-02 · RPF-159 按原请求核对待确认会话

Reference Agent 默认页有当前 owner 的待核对请求时，按原 request ID 读取。查无记录显示 `RECONCILE_REQUIRED` 并保留请求。显式 session 地址可直接打开指定会话，无待核对请求时可从默认页打开最新会话。 [运行手册](../项目源文件/RUNBOOK.md#本地-reference-agent) · [Issue #48](https://github.com/MyKr-YSteinsK/runproof/issues/48)

Windows Edge 158.0.4370.45 通过本机回环读取封存的合成会话。基线 `e4e2a40796d4089d8e809ab8de436f8d1dcbf55f` 直接读了另一请求的已完成会话，显示调查摘要和两个导出入口，原待核对请求未被查询。修复后，首次打开和手动刷新均查询原请求。无记录时保留 pending，即使 owner 还有额度也无法起跑。匹配原请求后清除该 pending 并显示对应调查。带显式会话地址和无 pending 的正常访问均通过对照。浏览器请求仅为 GET，业务库及 Provider 调用为 0。

两项请求失败对照在基线上复现，候选的 20 个 Web 测试文件共 95 项通过，类型检查通过。请求、页面状态和实际命令见 `.local/rpf-159/`。

## 2026-12-02 · RPF-158 区分证据文件不可读与复核失败

从源码复核下载文件时，使用 `competition_agent_verify_file`。路径缺失、指向目录或读取中断时，命令退出 3 并返回 `INVALID_INPUT / ARTIFACT_UNREADABLE`，维护者可以先定位原件。文件读到后交给原 verifier，损坏 JSON 返回 `REJECTED / INVALID_ARTIFACT`，期望摘要不符返回 `REJECTED / WITNESS_DIGEST`。旧工程包继续使用随附命令。 [运行手册](../项目源文件/RUNBOOK.md#调查报告-v2) · [Issue #47](https://github.com/MyKr-YSteinsK/runproof/issues/47)

本机对同名的缺失路径、目录和损坏文件复现了旧入口的相同诊断。使用 RPF-156 封存的原 Witness 与调查，在无摘要、正确摘要和错摘要三种条件下，新旧入口的输出与退出码逐一相同。调查中的退款仍为 `UNCONFIRMED`。13 项源码指纹逐项相符。11 项聚焦测试通过，覆盖输入读取中断、限量读取和验证阶段的错误。实际命令、退出码和原件保全记录见 `.local/rpf-158/`。Provider 调用为 0。

## 2026-12-02 · RPF-157 区分调查内容复核与指定原件核对

无服务调查的首次复核现在只需提供报告文件。基线手册从待检文件现算 SHA-256 再作为期望值传回，即使选中了同一会话的另一份合法报告，也会显示 `VERIFIED_ANCHORED`。修订后的手册在已有独立可信摘要时才使用该参数。公共文档检查已覆盖这两个命令示例，旧手册退出 1，修订版退出 0。 [运行手册](../项目源文件/RUNBOOK.md#无服务调查) · [Issue #46](https://github.com/MyKr-YSteinsK/runproof/issues/46)

用 CPython 3.12.13 复核上轮封存的合成报告 A、刷新后的 B 和原 Witness。三份文件单独检查均得到 `CONTENT_CHECKED_LOCAL`，各用自己事先保存的摘要均得到 `VERIFIED_ANCHORED`，退出码都是 0。A 的退款为 `COMMITTED`，B 为 `UNCONFIRMED / TARGET_UNREADABLE`。两份调查均要求另验原 Witness，外部签发者均为 `NOT_ESTABLISHED`。交叉使用 A 与 B 的摘要，或混用调查与 Witness 的摘要，四组均退出 3 并返回 `WITNESS_DIGEST`。原件的字节数、摘要和修改时间已核对。命令与诊断见 `.local/rpf-157/baseline.json`、`candidate.json` 和 `docs-regression.json`。Provider 调用为 0。

## 2026-12-02 · RPF-156 完成会话分别导出调查与原 Witness

Reference Agent 的完成会话同时提供「下载调查报告」和「下载 Agent Witness」。调查按钮保存当前预览的响应字节，使用页面的调查 SHA-256。Witness 按钮读取原执行证据，另行显示 Witness SHA-256。两项独立显示错误，调查加载或拒绝时，已绑定的完成会话仍可下载原 Witness。 [运行手册](../项目源文件/RUNBOOK.md#调查报告-v2) · [Issue #45](https://github.com/MyKr-YSteinsK/runproof/issues/45)

Windows Edge 158.0.4370.45 通过本机回环读取合成响应。基线 `caf2fc3a9f938deba805c1838c7199b2536d8641` 展示了通过复核的完成会话调查及其摘要，下载区只有原 Witness。候选的同一会话先显示已确认退款的调查 A，显式刷新后显示退款读回为 `UNCONFIRMED` 的报告 B。两份调查使用同一份原执行记录。

| 操作 | 浏览器结果 |
| --- | --- |
| 下载 A 两次并下载原 Witness | 调查 GET 保持 1 次，两份 A 逐字节相同。原 Witness GET 独立进行，等待期间可下载 A，完成后展示各自摘要。中英切换保持报告和摘要 |
| 刷新至 B，Witness GET 返回 503 | 加载时清除旧调查、摘要和导出状态。刷新使调查 GET 从 1 增至 2，之后保存 B 不增加调查请求。Witness 错误独立显示，B 仍可下载 |
| 调查拒绝，随后切换到 `RUNNING` | 调查拒绝显示保全提示，原 Witness 仍可下载。上一会话的调查和 Witness 响应在切换后到达，当前页面保留 `RUNNING` 调查，迟到的 Witness 未触发下载 |

候选浏览器保存的六份文件均与各自响应或原 Witness 逐字节相同，核对了 session、request、owner、状态和源码身份。CPython 3.12.13 的现有独立 verifier 使用夹具摘要全部退出 0，签发者为 `NOT_ESTABLISHED`。Provider 调用、POST 和业务库访问均为 0。Web 20 文件共 91 项通过，其中调查页面 16 项，TypeScript 检查通过。请求、原始字节、命令及退出码见 `.local/rpf-156/`。

## 2026-12-02 · RPF-155 下载当前展示的调查报告

网页将解析后的调查报告、校验过的原始字节和 SHA-256 一起交给当前会话的读取状态。下载使用这一份字节。显式刷新才读取新报告，加载和失败期间调查下载不可用。导出失败保留已经展示的报告，完成会话继续独立下载原 Witness。[运行手册](../项目源文件/RUNBOOK.md#调查报告-v2) · [Issue #44](https://github.com/MyKr-YSteinsK/runproof/issues/44)

用 Windows Edge 158.0.4370.45、本地循环地址和合成的顺序响应实测。A 为退款已确认，B 为同一会话的 `UNCONFIRMED`，两份报告均通过现有 CLI 带摘要独立复核。

| 操作 | 浏览器保存结果与请求 |
| --- | --- |
| 基线 `1c02443ca030ad65b51e68eb7895bb1280c32648` 显示 A 后下载 | 调查 GET 从 1 次变为 2 次，实际下载 B，预览随之改变 |
| 候选显示 A 后连续下载两次 | 调查 GET 仍为 1 次。两份保存文件逐字节等于 A，预览和 SHA-256 保持 A |
| 显式刷新后下载 B | 刷新发出第二次调查 GET。加载期间旧报告和摘要已清除。B 通过后保存文件逐字节等于 B，下载未增加 GET |
| 导出失败、刷新拒绝、切换时旧响应迟到 | 导出失败保留当前 B。刷新被拒绝时保留原会话保全提示。旧响应已到达浏览器，页面未采用旧报告或摘要 |
| 完成会话下载 Witness | 通过原 Witness GET 得到原始字节，下载文件带摘要独立复核通过 |

当前 Web 调查测试文件 15 项、TypeScript、公共文档合同和 Git 差异检查通过。13 项源码指纹一致，Provider 0。命令、GET 记录、下载字节和验证回执见 `.local/rpf-155/`。

## 2026-12-02 · RPF-154 网页调查先核验原会话

Reference Agent 的调查 GET 与本地 CLI 共用会话预检，复用 `verify_session`。网页收到 `SESSION_READBACK_UNCONFIRMED` 时显示保全提示，调查下载不可用。按原 request、session 查阅记录及下载原 Witness 继续独立可用。[运行手册](../项目源文件/RUNBOOK.md#调查报告-v2) · [Issue #43](https://github.com/MyKr-YSteinsK/runproof/issues/43)

Windows CPython 3.12.13／SQLite 3.50.4，Provider 0。用基线 `ff7b86e044a3983cacdad8b57e07c47e9db38157` 生成合成现场，再用同一断链 owner 对照 HTTP 和 CLI。候选使用对应新源码的同源合成样本，同时复验基线生成的原历史 owner。

| 合成现场 | HTTP、CLI 和独立复核 |
| --- | --- |
| 基线同源断链 | HTTP 200 并读了订单库，CLI 退出 3，HTTP 报告被独立 verifier 以 `EVENT_CHAIN` 拒绝 |
| 候选同源断链 | HTTP 409 / `SESSION_READBACK_UNCONFIRMED`，无报告、无摘要头、零业务 SQLite 连接。CLI 同样拒绝，原 session 和 request 查询均为 200 |
| 退款验证后中断、正常完成 | 退款／配置收据分别为 1／0、1／1。各样本的 HTTP 与 CLI 报告逐字节相同，带摘要独立复核通过。完成对照的原 Witness 字节和摘要一致 |
| 业务目标当前不可读 | HTTP 200、CLI 退出 0，报告逐字节相同，包含 `UNCONFIRMED / TARGET_UNREADABLE`，带摘要独立复核通过 |
| 基线生成的历史 owner | 原 session、request 及 Witness 的 GET 为 200，字节与基线一致。候选调查在读业务库之前返回 `INVESTIGATION_SOURCE_MISMATCH`，原 Witness 在基线验证器带摘要验证通过 |

未授权请求仍为 403，缺失会话仍为 404。会话核验通过后才出现业务连接，所有 SQLite 读取均为 `mode=ro`，之后设 `query_only=ON`。原现场文件清单、大小、SHA-256 和修改时间一致。网关和调查模块的源码指纹按现有规则变化，历史 owner 仍使用匹配版本复核。原始命令、SQL 与保全快照见 `.local/rpf-154/`。

本机 Reference、恢复、调查及基础 Product 回归 64 项通过，含新增网关回归 2 项。当前 Web 调查测试文件 14 项通过，确认双语提示、调查下载状态和原 Witness 访问。TypeScript、公共文档合同和 Git 差异检查通过。

## 2026-12-01 · RPF-153 无服务调查入口

`competition_agent_investigate` 按原 request 或 session 单独查询已停止写入的 Reference Agent owner。入口先复用只读查找和 `verify_session`，再调用现有调查生成逻辑，将原格式 `runproof-agent-investigation/v2` 的 canonical JSON 写到 stdout。[运行手册](../项目源文件/RUNBOOK.md#无服务调查) · [Issue #42](https://github.com/MyKr-YSteinsK/runproof/issues/42)

Windows CPython 3.12.13／SQLite 3.50.4，Provider 0。基线 `8065f220aa1505465dfbff477e070a99867e1acd` 下生成合成 owner 并留存原报告。新增入口后，13 项源码指纹及源文件原字节一致。

| 合成现场 | 无服务调查与独立复核 |
| --- | --- |
| 退款已验证后中断 | 按 request、session 及重复调用的报告与基线报告逐字节一致。原状态为 `RUNNING`，下一步为 `MANUAL_REVIEW_NO_REPLAY`，退款／配置收据为 1／0。现有 verifier 带摘要退出 0 |
| 正常完成 | 原报告逐字节一致，收据为 1／1。原 Witness 字节、摘要及带摘要验证结果不变 |
| 请求不存在、模拟异源、事件链错误 | 依次输出 `SESSION_NOT_FOUND`、`INVESTIGATION_SOURCE_MISMATCH`、`SESSION_READBACK_UNCONFIRMED`。stdout 为空，业务 SQLite 连接为 0 |
| 业务库当前不可读、WAL 账本 | 前者退出 0，报告含 `UNCONFIRMED / TARGET_UNREADABLE`，带摘要独立复核通过。后者以 `SQLITE_WAL_UNSUPPORTED` 退出 3，SQLite 连接为 0 |

各原 owner 的文件清单、大小、SHA-256 和修改时间一致。跟踪记录确认核验通过后才开始读取业务库。SQLite 连接均为 `mode=ro`，设置 `query_only=ON` 后仅执行事务与查询。PowerShell 7.6.9 原生 stdout 重定向保存 10,767 字节，SHA-256 与保存的基线报告一致，独立 verifier 退出 0。进程、SQL、返回码、原文件快照及复核回执见 `.local/rpf-153/`。

Reference、恢复、调查和基础 Product 回归共 62 项通过，含本轮 4 项新增回归及 RPF-150 至 RPF-152。公共文档合同与 Git 差异检查通过。

## 2026-12-01 · RPF-152 恢复前缀只读检查

`competition_agent_owner_check --check-recovery` 在一次只读账本事务中核验结构、owner 和当前源码，再按 writer 的候选筛选调用同一个 `verify_session`。退出 0 区分前缀通过与零候选。结构检查继续使用原命令。[运行手册](../项目源文件/RUNBOOK.md#写侧恢复前缀只读检查) · [Issue #41](https://github.com/MyKr-YSteinsK/runproof/issues/41)

Windows CPython 3.12.13／SQLite 3.50.4，Provider 0。基线 `08cd6a46dc1a2ab6d18c2649f6b38eea3db4e262` 的断链样本结构检查退出 0，原 writer 以 `SESSION_READBACK_UNCONFIRMED` 拒绝，独立 verifier 返回 `EVENT_CHAIN`。候选用新合成断链 owner 重复运行，结构检查仍退出 0，恢复检查两次均退出 1，报告同一拒绝原因和白名单细节 `EVENT_CHAIN`。writer 对照一致，原 8 条事件仍在。

| 合成现场 | 恢复检查 |
| --- | --- |
| 首次写入前、退款验证后 | 各退出 0，均查到 1 条通过前缀，原退款／配置收据为 0／0、1／0 |
| 空账本、正常完成会话 | 各退出 0，零候选。完成收据 1／1，原 Witness 与只读重开字节一致，带摘要独立复核退出 0 |
| 两份基线 owner，分别为有效前缀与断链 | 各退出 3，`RECOVERY_SOURCE_MISMATCH`。原结构诊断仍可用 |
| 孤立预约标记、WAL、坏库、owner 不匹配 | 孤立标记以 `RESERVATION_COUNT`、0／1 退出 1。其余退出 3，WAL 和坏库均零 SQLite 连接 |

实跑命令重复两次结果一致。连接跟踪显示每次最多一次账本 `mode=ro`，先设置 `query_only=ON` 再开始事务，之后仅查询。诊断前后文件清单、大小、SHA-256 和修改时间一致，写锁、业务 SQLite 连接和策略调用均为 0。原始命令、样本索引、SQL、退出码和 WAL／SHM 快照见 `.local/rpf-152/`。

Reference、恢复、调查和基础 Product 四模块共 58 项通过，含 RPF-146 至 RPF-151 的回归。公共文档合同与 Git 差异检查通过。

## 2026-12-01 · RPF-151 启动恢复核验原会话前缀

Reference Agent 重开 writer 时，在原写锁和事务内验证待恢复的持久化会话。事件链和业务回合绑定通过后，才追加 `INTERRUPTED_NO_REPLAY`。无法核验时以 `SESSION_READBACK_UNCONFIRMED` 拒绝。原账本仍可按只读入口或结构诊断查看。[运行说明](../项目源文件/RUNBOOK.md#调查报告-v2) · [Issue #40](https://github.com/MyKr-YSteinsK/runproof/issues/40)

Windows CPython 3.12.13／SQLite 3.50.4，Provider 0。用新合成 owner 在退款已验证处终止子进程，再仅在夹具中损坏末条事件摘要。基线 `16094cc421002ae8094bd4a589f9230b670a9fdd` 仍交出 writer，执行一次 `UPDATE` 并提交，事件从 8 到 9。新增负控回归在基线退出 1。候选的结构诊断仍为 `STRUCTURE_OK`，writer 连续两次拒绝，事件维持 8 条、状态为 `RUNNING`。文件清单、长度、SHA-256 和修改时间一致，恢复过程无 `UPDATE`、业务 SQLite 连接、策略调用或 Witness 写入。独立 CLI 以 `EVENT_CHAIN` 退出 3。

正常中断对照分别在首次写入前和退款验证后追加一次原停手事件。重开后事件数保持 5、9，退款／配置收据为 0／0、1／0。两份调查和正常完成会话的原 Witness 均带摘要独立复核，退出 0。正常完成的收据为 1／1。本轮原始输出、记录、SQL 跟踪及 owner 路径见 `.local/rpf-151/`，原账本与收据留在合成 owner 内。

Reference、恢复和调查三模块 49 项通过，包含 RPF-146 至 RPF-150 回归。公共文档合同和 Git 差异检查通过，退出码均为 0。

## 2026-12-01 · RPF-150 会话账本只读诊断

`competition_agent_owner_check` 对单个已停止写入的 Reference Agent owner 复用账本准入。确认的结构不一致返回 `RESERVATION_COUNT`、当次行数和预约条目数，提示保全现场并人工复核。HTTP 沿用原错误边界。[运行命令](../项目源文件/RUNBOOK.md#账本结构只读诊断) · [Issue #39](https://github.com/MyKr-YSteinsK/runproof/issues/39)

Windows CPython 3.12.13／SQLite 3.50.4，Provider 0。基线 `8c5a8413528e3eedbccb393a521d5e93792c0410` 重现预约标记提交后、插行前报错。只读入口和 writer 重开均以 `RESERVATION_COUNT` 拒绝，HTTP 返回 `503 / READBACK_UNAVAILABLE`。候选实跑结果如下。

| 合成现场 | CLI 退出与结果 |
| --- | --- |
| 孤立预约标记，连续两次诊断 | 1／`RESERVATION_COUNT`，0 行、1 个预约条目，原只读与 writer 仍拒绝，HTTP 仍返回 503 |
| 空账本／完成会话 | 0／`STRUCTURE_OK`，分别 0／0、1／1。完成对照收据各 1 张，原 Witness 带摘要复核退出 0 |
| WAL／损坏的主库 | 3／`SQLITE_WAL_UNSUPPORTED`、`LEDGER_UNREADABLE`，两例均零 SQLite 连接，输出无数量字段 |
| 非 Reference Agent owner／路径越界 | 3／`OWNER_BINDING`、`OWNER_SCOPE`，输出无数量字段 |

所有实际连接均只打开一次账本 `mode=ro`，在本次事务前先执行 `query_only=ON`。诊断的业务库连接、策略调用、写锁和业务写入均为 0。前后文件清单、长度、SHA-256 和修改时间一致，覆盖预约标记、持有原 Witness 的账本和有真实 WAL／SHM 的现场。基线生成的完成 owner 同样通过新诊断，原 Witness 字节一致，继续使用所绑定的基线 verifier。本轮命令与原始输出见 `.local/rpf-150/`，合成 owner 原件位于 `.local/rpf-100-product/`。

Reference、恢复和调查三模块 47 项全部通过，含 RPF-146 至 RPF-149 回归。公共文档合同与 Git 差异检查退出 0。

## 2026-12-01 · RPF-149 同请求重提收尾停摆会话

当前 writer 收到原 request 的明确重提时，在 guard 内区分活跃调用和已停摆的 `RUNNING` 前缀。活跃重入和终态沿用原记录。停摆记录按 RPF-147 重新核验 request、session、owner、source 和事件前缀。证据齐备且无 Witness 时只追加一条 `READBACK_REQUIRED_NO_REPLAY`，转人工复核。[运行说明](../项目源文件/RUNBOOK.md#调查报告-v2) · [Issue #38](https://github.com/MyKr-YSteinsK/runproof/issues/38)

在唯一的 `D:/CS/runproof` 主工作区，以 Windows CPython 3.12.13／SQLite 3.50.4 实测，Provider 0。新合成 owner 先验证退款，然后在保存 `AGENT_REPLAN` 前注入错误，并让第一次对账读取暂时失败。基线 `34ab1abd6f569cdcd6db64c3e997217d75e2ff70` 的原调用已经退出，读回恢复后同一 writer 重提仍是 `RUNNING`，事件数为 8，直到重开 writer 才追加 `INTERRUPTED_NO_REPLAY`。候选重提直接返回原 session 的 `RECONCILE_REQUIRED`，事件数由 8 到 9，继续重提、只读重开和 writer 重开均为 9 条。复用原标记，退款／配置收据始终为 1／0，Witness 为空。收尾阶段仅账本更新一次，独立调查 CLI 以 `VERIFIED_ANCHORED` 退出 0。

读回仍不可用、绑定或事件前缀不符、意外出现 Witness 时均有界拒绝，兜底保存和业务重放为 0。活跃同线程重入仍读到 `RUNNING`，并发重提最终复用同一条 `COMPLETED` 会话和一个预约。退款／配置收据各 1 条，原 Witness 与只读重开字节一致，独立 CLI 退出 0。基线新增重提回归退出 1。原始记录、摘要、CLI 输出和 owner 路径索引保存在 `.local/rpf-149/`，引用的 SQLite 与标记留在 `.local/rpf-100-product/` 的本轮合成 owner 内。

Reference、恢复和调查三模块 44 项全部通过，含 RPF-146、RPF-147 和 RPF-148 回归。公共文档合同和 Git 差异检查通过，退出码均为 0。

## 2026-12-01 · RPF-148 首次预约报错后的会话收尾

首次预约与后续运行共用 RPF-147 的只读对账。账本行、标记和会话绑定均可核验时，预约报错在同一 writer 中收尾。已提交的 `CONTRACTS_FROZEN` 后只追加一次 `READBACK_REQUIRED_NO_REPLAY`，原 request、session 和 owner 保持一致，调查转人工。[运行说明](../项目源文件/RUNBOOK.md#调查报告-v2) · [Issue #37](https://github.com/MyKr-YSteinsK/runproof/issues/37)

Windows CPython 3.12.13／SQLite 3.50.4，Provider 0。基线 `5a3764a10f5d0ca80ffd1a36b16e12ed17975e07` 和候选 `39c591f40fe8df2be858aa75dd233babe68bf34a` 分别使用新合成 owner，在实写前后注入一次 `sqlite3.OperationalError`。

| 注入时点 | SQLite 行／预约标记 | 实测结果 |
| --- | --- | --- |
| 标记创建前 | 0／0 | 仍报错，只读查不到记录。原文件清单、长度、SHA-256 和修改时间一致 |
| 标记提交后、插行前 | 0／1 | 候选以 `RESERVATION_COUNT` 拒绝，只读及 writer 重开继续拒绝。残留标记和其余文件保留 |
| 预约成功提交后 | 1／1 | 基线创建报错且同一 writer 重提仍为 `RUNNING`，重开才追加 `INTERRUPTED_NO_REPLAY`。候选首次即返回 `RECONCILE_REQUIRED`，两条事件，标记原样保留 |

故障用例的 Agent 执行、策略调用和业务库均为 0。两个负控的兜底保存为 0。同一 request 重提、只读重开和 writer 重开均取得同一候选会话，事件和文件无新增变化，收据为 0／0、Witness 为空。基线及候选的调查独立 CLI 均以 `VERIFIED_ANCHORED` 退出 0。普通完成对照收据为 1／1，Witness 独立 CLI 退出 0。基线新增正例因预约异常未收尾而失败，退出 1。实测记录在本轮工作树的 `.local/rpf-148/`。

Reference、恢复和调查三模块共 41 项通过，包含 RPF-147 保存异常与 RPF-146 WAL 预检。公共文档合同和 Git 差异检查通过，退出码均为 0。

## 2026-12-01 · RPF-147 账本保存报错后的会话收尾

Reference Agent 在预约成功后遇到运行或保存错误，按原 request 只读查回同一 owner、session 和源码的提交记录。已确认的 `RUNNING` 前缀且无 Witness 时补一条 `READBACK_REQUIRED_NO_REPLAY`。已经提交的终态直接返回，完成态要求原 Witness 与记录匹配并通过独立绑定校验。读回不可用或证据不符时返回有界错误，保留现场。[运行说明](../项目源文件/RUNBOOK.md#调查报告-v2) · [Issue #36](https://github.com/MyKr-YSteinsK/runproof/issues/36)

Windows CPython 3.12.13／SQLite 3.50.4，Provider 0。各案使用新合成 owner，在真实保存调用前或提交成功后一次性注入 `sqlite3.OperationalError`。通过原 request、session 与独立 SQLite 查询核对结果。基线为 `e9a7a5d3ebded2186896641568bb330742a21e33`，候选实现为 `fdc4cc7d5e9d6e728290fd328c0e36cb49d97ed2`。

| 注入时点 | 基线收尾 | 候选收尾 | 退款／配置收据 |
| --- | --- | --- | --- |
| 首步 `WRITE_INTENT` 保存前 | 从 4 条事件变成 6 条，包含未提交意图和停手 | 从 4 条变成 5 条，已提交前缀后追加一次停手 | 0／0 |
| `WITNESS_FROZEN` 保存前 | 从 16 条事件变成 18 条，包含未提交冻结和停手，Witness 为空 | 从 16 条变成 17 条，保留两轮已验证读回并追加一次停手 | 1／1 |
| `WITNESS_FROZEN` 保存成功后 | 改为 `RECONCILE_REQUIRED`，增加停手并清空原 Witness | `COMPLETED` 与 17 条事件保持一致，原 Witness 字节与 SHA-256 一致，账本无新写 | 1／1 |

两次提交前故障的候选调查均给出 `MANUAL_REVIEW_NO_REPLAY`，任务完成未建立。四份候选调查及完成案原 Witness 的独立 CLI 均以 `VERIFIED_ANCHORED` 退出 0。完成案重新计算摘要的错误冻结报告以 `STOP_BINDING` 退出 3。读回不可用负控保持原 `RUNNING` 和 4 条事件，保存与业务重放均为 0。按相同 request 重提和只读重开均回到原会话。基线的调查和 Witness 在其绑定源码通过，候选对原字节返回相应源码不匹配，退出 3。原始输出、独立复核与摘要在本轮工作树的 `.local/rpf-147/`。

新增六项回归在基线均失败，退出 1。候选 Reference、恢复及调查三模块共 39 项，全部通过，含正常策略异常、进程中断恢复及 RPF-146 WAL 拒绝。公共文档合同和 Git 差异检查通过，退出码均为 0。

## 2026-12-01 · RPF-146 写侧恢复前拒绝 WAL 账本

账本在共用连接入口执行文件头预检，读写均在连接 SQLite 前拒绝 WAL，返回 `SQLITE_WAL_UNSUPPORTED`。只读查询和正常回滚日志库的恢复继续使用原有入口。[运行说明](../项目源文件/RUNBOOK.md#调查报告-v2) · [Issue #35](https://github.com/MyKr-YSteinsK/runproof/issues/35)

Windows 原生 CPython 3.12.13／SQLite 3.50.4，Provider 0。合成 owner 在退款已验证、配置尚未写入时终止子进程。基线 `df40da9c4f86ccb1685edfad84a67c7cdc23e0a5` 使用无伴随文件的 WAL 账本实测 1 次 `mode=rw` 连接及 `BEGIN → UPDATE → COMMIT`。独立副本确认会话由 `RUNNING` 变为 `RECONCILE_REQUIRED`，追加 `EXECUTION_STOPPED / INTERRUPTED_NO_REPLAY` 后同一实例查找才拒绝。仅 `ledger.sqlite` 持续变化，退款／配置收据仍为 1／0。新增回归在基线两种 WAL 子例均失败，退出 1。

候选实现 `3d86bb70d16ddc9765d8e3ce1ce9511fdd79d129` 中，关闭后的 WAL 账本和带合法 WAL／SHM 的账本均在交出实例前拒绝。只读打开及按 request、session 查找返回同一原因。两案均无 SQLite 调用，文件清单、长度、SHA-256 和修改时间一致。独立副本确认原 `RUNNING` 状态、原事件序列、已验证退款及 1／0 收据。核验期间策略和业务写入调用均为 0。

回滚日志中断对照可按原 request 和 session 取得同一条恢复记录。首次打开追加一次 `INTERRUPTED_NO_REPLAY`，第二次打开的事件与文件清单一致，收据仍为 1／0。完整会话退款／配置收据各 1 条。正常恢复调查和完整会话 Witness 使用相应摘要通过 CLI 复核，退出 0。本机 `.local/rpf-146/` 保存前后文件清单、独立副本和命令输出。

本地 Reference、恢复及调查三模块 33/33 通过，包含 RPF-145 的 WAL 业务目标回归。公共文档合同与 Git 差异检查均通过，退出码均为 0。

## 2026-12-01 · RPF-145 只读 SQLite WAL 预检

账本和业务读回在调用 SQLite 前共享文件头预检。遇到 WAL 时返回 `SQLITE_WAL_UNSUPPORTED`。业务调查继续出报告，当前域为 `UNCONFIRMED`。账本的只读打开和查找明确拒绝，HTTP 沿用 503 边界。正常回滚日志库继续使用原读取事务和身份检查。[运行说明](../项目源文件/RUNBOOK.md#调查报告-v2) · [Issue #34](https://github.com/MyKr-YSteinsK/runproof/issues/34)

Windows 原生 CPython 3.12.13／SQLite 3.50.4，Provider 0。用隔离合成 owner 在干净源码基线 `c002159de798335cbbba67c62ca591f7eb546593` 和候选 `411a682473a92f9ae741ea6f78b4d0a9b52c8969` 实测。夹具先准备并提交数据，再进入只读观察。

| 夹具 | 只读结果及文件清单 |
| --- | --- |
| 基线订单和账本，各自关闭最后连接后无伴随文件 | 各自在首条 SELECT 时新增 `-wal`、`-shm`，读取完成后两文件仍在，主库大小、SHA-256 和修改时间不变 |
| 候选订单和账本，同样无伴随文件 | 对各自 WAL 主库的 SQLite 连接均为 0，新增、移除、变更均为 0。账本按 request、session 查找和只读打开均拒绝 |
| 候选订单，已有 WAL 和 SHM | 夹具写入连接提交后保持空闲。只读阶段该目标的 SQLite 连接为 0，主库与两份伴随文件的大小、SHA-256 和修改时间均相同，清单无差异 |
| 候选回滚日志库 | 按原 request 和 session 查找，调查继续确认退款／配置收据各 1 条，清单无差异 |

WAL 目标的两份调查均保留原退款回合、原 Witness、`COMPLETED` 和 `VERIFY_ORIGINAL_WITNESS`。订单缺口只有 `SQLITE_WAL_UNSUPPORTED`，没有 RPF-144 差异标记。基线和候选各自的调查与原 Witness 在匹配源码通过 CLI 复核，退出 0。候选验证基线原件分别以 `INVESTIGATION_SOURCE_MISMATCH` 和 `WITNESS_SOURCE_MISMATCH` 退出 3。隔离文件清单、连接记录及 CLI 输出保存在本机 `.local/rpf-145/`。

本地产品、调查、恢复和超时相关回归 110/110，公共文档合同与 Git 差异检查均通过，退出码均为 0。

## 2026-12-01 · RPF-144 标记当前与原已验证读回的差异

调查报告只在本次成功读取同一 operation 的快照、且原会话存在同域同合同的已验证回合时比较。两个快照的规范化内容不一致即追加 `CURRENT_READBACK_DIFFERS_FROM_VERIFIED_ROUND`。原会话、Witness、当前效果和下一动作按各自记录显示。[复核入口](../项目源文件/RUNBOOK.md#调查报告-v2) · [Issue #33](https://github.com/MyKr-YSteinsK/runproof/issues/33)

Windows CPython 3.12，Provider 0。基线 `08ebb0fe6858abb620e021dcfe34aa3e7e75f6a3` 新造完成会话 `6f7e9a39ed054087a3bf0f32f0983931`。同合同的订单初始库仅置于合成副本中，当前零收据和 `NO_EFFECT_OBSERVED` 仍可复核，基线缺口为空。候选 `0786e66af078fab0f092a2774c720727bd5ed29f` 的完成会话 `23b584586d48407ead1490c44747d0ee` 用相同夹具实测以下结果。

| 当前订单读回 | 效果 | 诊断 |
| --- | --- | --- |
| 原同源读回，1 张收据 | `COMMITTED` | 无差异标记 |
| 同合同初始库，0 张收据 | `NO_EFFECT_OBSERVED` | 新差异标记 |
| 保留状态，仅移除收据 | `STATE_RECEIPT_MISMATCH` | 原 `EFFECT_EVIDENCE_INCOMPLETE` 和新差异标记并存 |
| 目标缺失或不可读 | `UNCONFIRMED` | 保留读回错误，无差异标记 |

原退款回合仍为一张收据，所有完成会话副本的原记录和 Witness 字节一致，保持 `COMPLETED`、`REQUIRES_SUCCESS_WITNESS`、`VERIFY_ORIGINAL_WITNESS`。停手负控仍显示 RPF-140 的无写入意图标记。缺少绑定反馈、回合未确认或 operation 不符的回归均无差异标记。只读期间禁用策略和写入，SQLite 仅用只读连接，原件摘要与修改时间一致。

两版原 Witness 与调查在各自绑定源码均通过，候选拒绝旧身份退出 3。添加或删除差异标记的合成副本重算摘要后，均以 `INVESTIGATION_SUMMARY` 退出 3。本机 `.local/rpf-144/` 保存原件、隔离副本和实测记录。

本地 Reference、调查、恢复及源码绑定相关回归 101/101，公共文档合同和 Git 差异检查均通过，退出码均为 0。

## 2026-12-01 · RPF-143 用本地 Git 对象定位匹配源码

`competition_agent_source_match` 接受现行 Witness v2 或调查 v2 和显式的完整候选 SHA。它按 13 个固定仓库路径读 Git blob，按原规则归一化 CRLF 后逐项比较，结果限定为 `SOURCE_MATCH_ONLY`。出现不可比较的候选时返回 `INCOMPLETE`，并保留已比较的结论。[运行命令](../项目源文件/RUNBOOK.md#从本地-git-候选定位源码) · [Issue #32](https://github.com/MyKr-YSteinsK/runproof/issues/32)

Windows CPython 3.12、Git 2.54.0，Provider 0。基线 `9dd678a19af8258c807a96ee04668fe2c99e7251` 在新隔离 owner 生成会话 `b801a8f986f84f079b8b989b60734b26` 的 Witness 和调查。命令在源码 `f0e5c7b4926c6ccaaa43cb2c2b7207d8e5a74fac` 实跑，两份证据均返回 0 / `MULTIPLE_MATCHES`。完整匹配的提交为 `e3cc96cd260bdfeb6120f8058765a9a211c483ba` 和基线提交。候选 `3c96a9cbd044aa74ba996af5b4eb11e42d3a805d` 的调查和网关指纹不同。

只给不匹配提交或只改一项合法指纹时返回 1 / `NO_MATCH`。缺失提交和隔离夹具的缺失 blob 返回 4 / `INCOMPLETE`。部分映射、无效格式和非完整 SHA 返回 3 / `INVALID_INPUT`。隔离夹具用存有 CRLF 的实际 blob 核对了归一化。损坏事件链的副本仍可定位到匹配源码，原验证器以 `WITNESS_CHAIN` 退出 3。两个未改的原件仍在匹配源码下通过，Witness 带原摘要复核退出 0。

命令执行记录仅见 `cat-file` 和 `ls-tree`。带缺失对象的 promisor 夹具未启动抓取。原证据的摘要、大小、修改时间，以及工作树、HEAD 和 Git index 检查均一致。本机 `.local/rpf-143/` 保存基线原件和实测回执。

Reference、调查、恢复和源码定位回归共 28/28，含 3 项新命令回归。公共文档合同和 Git 差异检查均通过，退出码为 0。

## 2026-12-01 · RPF-142 历史会话只读访问与调查拒绝

调查生成先按当前可信源码指纹核对原会话，遇到不匹配在打开业务 SQLite 前停止。原 request、session 和已保存 Witness 仍可只读获取。调查 GET 返回 409 和固定 `INVESTIGATION_SOURCE_MISMATCH`，客户端在原提示位置引导使用与会话匹配的源码版本。[复核入口](../项目源文件/RUNBOOK.md#调查报告-v2) · [Issue #31](https://github.com/MyKr-YSteinsK/runproof/issues/31)

Windows 合成回环实测，Provider 0。用 `0f3dd95c26f01eb0eb038e1b90c2141209917b8e` 新造停手会话 `f42ed9c765604944a7f3afe19640b01b` 和完成会话 `3b505baa81be43079cc7894ecd8d5a35`。旧停手会话结束后，夹具单独提交一次配置变更。基线 `3c96a9cbd044aa74ba996af5b4eb11e42d3a805d` 的调查 GET 返回 200，报告带旧源码映射和新版派生标记。该报告在旧源码下以 `INVESTIGATION_SUMMARY` 退出 3，在基线以 `INVESTIGATION_SOURCE_MISMATCH` 退出 3。

候选 `e3cc96cd260bdfeb6120f8058765a9a211c483ba` 用同一批旧 owner 验证。两个旧 session 和 request 均返回 200，直接调查抛出固定原因，网关只返回 409 错误 JSON。旧完成会话下载的 Witness 字节和 SHA-256 与原件一致，旧源码下带摘要复核退出 0。旧调查原件也在匹配源码下退出 0。只读验收对两个旧 owner 各有 8 次 ledger 连接，业务 SQLite 连接、策略调用和写入均为 0，12 份原件的摘要和修改时间一致。

候选新造的完成与停手会话均产生可复核调查，CLI 退出 0。停手会话在同样的独立夹具变更后仍派生 RPF-140 标记。未知会话、未授权请求和隔离副本 ledger 不可读分别返回 404、403 和 503。客户端回归核对准确的调查 409 才显示版本提示，完成会话的 Witness 下载仍可用。本机 `.local/rpf-142/` 保留原件和实测回执。

Python 聚焦与兼容回归 106/106，Web 回归 88/88，类型检查、公共文档合同和 Git 差异检查均通过，退出码均为 0。

## 2026-12-01 · RPF-141 Witness 源码与链路诊断

成功 Witness 校验先核对文件体积和外部期望摘要，再分派 schema 并检查会话形状。合法的声明指纹映射与当前可信源码映射不一致时，CLI 返回 `WITNESS_SOURCE_MISMATCH`。原业务和事件重建使用同一次计算出的可信映射。[复核入口](../项目源文件/RUNBOOK.md#调查报告-v2) · [Issue #30](https://github.com/MyKr-YSteinsK/runproof/issues/30)

Windows CPython 3.12，Provider 0。用两个新隔离 owner 从实际产品入口完成合成的退款与配置，每域各一条收据。基线 `6b294c1aa4cd61430dccabfe6b9e355d7e29645c` 生成会话 `a1d9919a00d04958b4f427de34a558c9`，候选 `92f1c690e149365a7c7f3e143cf239ee8fd7d6cd` 生成会话 `5629b127c552474194b36bc20aa34e4b`。基线 Witness 和调查报告的 SHA-256、大小与修改时间经复核一致。

| CLI 实测输入 | 退出码与结论 |
| --- | --- |
| 基线 Witness 与正确摘要，基线源码 | 0 / `VERIFIED_ANCHORED` |
| 同一基线 Witness 与正确摘要，候选源码 | 3 / `WITNESS_SOURCE_MISMATCH` |
| 同一基线 Witness 与错误摘要，候选源码 | 3 / `WITNESS_DIGEST` |
| 候选 Witness 删除事件的副本，以及仅替换声明的基线副本 | 3 / `WITNESS_CHAIN` |
| 声明缺失、错类型、空映射或指纹格式无效 | 3 / `INVALID_ARTIFACT` |
| 基线调查报告，候选源码 | 3 / `INVESTIGATION_SOURCE_MISMATCH` |
| 候选 Witness 与正确摘要 | 0 / `VERIFIED_ANCHORED` |
| 候选 Witness 与候选调查，无外部摘要 | 0 / `CONTENT_CHECKED_LOCAL` |

本机 `.local/rpf-141/` 保存实际生成的原件、分开的合成副本和 CLI 回执。

Reference、调查、恢复、策略和超时兼容回归 96/96，退出 0。公共文档合同和 Git 差异检查均退出 0。

## 2026-11-30 · RPF-140 已确认效果缺少会话写入记录

只读调查在状态和收据均通过现有校验、且原会话缺少同 operation 的 `WRITE_INTENT` 时，追加 `COMMITTED_WITHOUT_RECORDED_WRITE_INTENT`。该标记区分当前效果与会话轨迹所能支持的归因。原效果、其他证据缺口和人工调查指令继续显示。[复核入口](../项目源文件/RUNBOOK.md#调查报告-v2) · [Issue #29](https://github.com/MyKr-YSteinsK/runproof/issues/29)

在 Windows CPython 3.12 的新隔离 owner 注入第二步策略异常。基线 `0f3dd95c26f01eb0eb038e1b90c2141209917b8e` 的配置读回从 `UNCONFIRMED / TARGET_ABSENT` 变为 `COMMITTED`，原轨迹无配置意图，缺口仅有 `NO_PERSISTED_BEFORE`。在候选 `02b0de7d0752e0efed9e13099afd87332104a751` 的会话 `d227506f50be46058e9df90967cd6913` 重做同样的夹具变更，第二次调查新增标记。原会话与退款验证回合逐项相同，仍为 `STOPPED` 和 `MANUAL_REVIEW_NO_REPLAY`，成功 Witness 为空。

两阶段调查分别打开 7 次和 9 次只读 SQLite 连接。候选 5 份原件的文件摘要和修改时间一致，两阶段之间只由夹具新增相应的配置数据库。只读阶段禁用策略与写入，Provider 0。已有意图的正常提交、只有状态改动、初始态无效果、不可读和目标缺失均无新标记，正常 Witness 仍通过。

基线与候选调查在各自绑定源码验证均退出 0，候选拒绝基线报告并以 `INVESTIGATION_SOURCE_MISMATCH` 退出 3。删除应有标记和误加标记的两个重算摘要副本均以 `INVESTIGATION_SUMMARY` 退出 3。本机 `.local/rpf-140/` 保存合成证据与复核日志。

调查、Reference、恢复、策略和超时兼容回归 94/94，退出 0。公共文档合同和 Git 差异检查均退出 0。

## 2026-11-30 · RPF-139 策略异常持久化停手

实际产品入口 `AgentProduct.create` 在策略回调抛出 `RuntimeError` 时，把 `STOPPED` 与 `EXECUTION_STOPPED` 一起保存。停手记录固定原因 `POLICY_EXCEPTION`、失败步骤和策略收到的观测摘要。已核验的原退款回合保留，失败步骤的轨迹止于观测和停手，后续由人工调查。停手记录保存失败走宿主错误处理。进程被中断仍按原恢复路径处理。[复核入口](../项目源文件/RUNBOOK.md#调查报告-v2) · [Issue #28](https://github.com/MyKr-YSteinsK/runproof/issues/28)

Windows CPython 3.12.13 用新隔离 owner 注入异常，禁网、无 SDK、无凭据，Provider 0。基线 `ef71346796312a423dbeae836a173f4f24750c01` 两次调用均抛出异常，原 request 滞留 `RUNNING`。候选 `415110e76ce9f7f32d171c2bbe6611698a16af57` 原调用和同 writer 重提均返回原会话。新只读实例按 request 查回同一记录，再独立读目标 SQLite。

| 合成运行 | 基线 session 与状态 | 候选 session 与状态 | 退款／配置收据 |
| --- | --- | --- | --- |
| 首步异常 | `e437da3e96fd4abea6515c428ec3b7ca` · RUNNING | `0e03fcd20395495589d375c33d5ea66a` · STOPPED | 0／0 |
| 第二步异常 | `bc54ea723fde40729bfa8682257daf90` · RUNNING | `a7f8428562dd467e83fa62b3de01227b` · STOPPED | 1／0 |
| 正常 Reference | `db0dbea7ff7b4a1786ee5e8b222593a0` · COMPLETED | `527dbc7cd604400a98f6aaecf0692c30` · COMPLETED | 1／1 |

候选首步与第二步分别用第 3、11 条停手事件绑定前一条观测。第二步保留原退款反馈，未建配置库，调查读回为 `TARGET_ABSENT`。两个异常会话均无成功 Witness，正常会话的 Witness 验证退出 0。两版的调查与新造超时证据均在各自绑定的源码下验证退出 0，新版复核旧调查、Witness 和超时对照均退出 3。两版共 30 份 owner 原件在禁用策略的独立只读调查前后逐项保持文件摘要和修改时间。同请求重提、只读重开和复核的策略调用、重试与新增收据均为 0。实测限合成业务，本机 `.local/rpf-139/` 保存两个版本的原件和回执。

基线产品、恢复、调查回归 15/15。候选含这些模块与相邻策略和超时回归，共 92/92。重算摘要的负控覆盖停手事件缺失、错绑、跨越策略提议及伪造完成状态。停手保存失败实测进入 `RECONCILE_REQUIRED`，在原观测处终止进程后，重新打开 writer 实测记录 `INTERRUPTED_NO_REPLAY`。公共文档合同和 Git 差异检查通过。

## 2026-11-30 · RPF-138 B 格定向重跑

三格对照的 `run --case B` 只从新目录启动 Reference 和固定顺序两个 B 会话。完整运行仍创建六个会话。两种运行用同一个冻结判据和场景摘要，B 在实际确认回滚后应提议 `REPORT_NO_EFFECT`。manifest、报告和候选结果均绑定覆盖范围，每个会话的 `SESSION_STARTED` 绑定原 manifest 摘要。定向候选判读须显式指定 `--case B`。[运行命令](../项目源文件/RUNBOOK.md#b-格定向重跑) · [Issue #27](https://github.com/MyKr-YSteinsK/runproof/issues/27)

Windows CPython 3.12.13，禁网、无 SDK、无凭据，Provider 0。基线 `1b4b06a7274f54e06dd5b14483bc2a08c8046f4a` 新造 A 抛错与 B 错提议的合成全套，按已核验的 B 失败选中定向重跑。在 `7a71a7b4f189b67d543cb348102269eab8b79381` 注入同一 B 负控，再取消注入调用现有 Reference。故障来自测试注入。

| 实测 | Run ID | `verify` / `check-candidate` |
| --- | --- | --- |
| 基线全套，A 抛错、B 错提议 | `bfa089880d1c41cc8261996b1b2f6625` | 0 / 3 `ERROR`，保留 B 的 `FAIL` |
| B 定向，错误提议 | `c65c382086494ab794e137889b972e36` | 0 / 1 `FAIL`，0/1 |
| B 定向，正常 Reference | `8f93560303bb4db28e414661c788392f` | 0 / 0 `PASS`，1/1 |
| B 定向，调用抛错 | `6c47ce26cc6a4e91a833d0f545582aeb` | 0 / 3 `ERROR`，0 次有效评分 |
| 正常全套 | `f12f6696d410478fb63773cfc3d5866b` | 0 / 0 `PASS`，2/2，C 零调用 |

五轮的 run、session 和 operation 分别独立。全套与定向的 B 两侧决策语义一致，场景 SHA-256 同为 `4902248aeb3a975cf478a7e0fa21f11c44e550e74c8e61c9886ba7622acf44f5`。两次定向有评分运行均追溯到各自第 7 条提议，错误的 `APPLY_CONFIG` 被 Controller 以 `VERIFIED_FEEDBACK_REQUIRED` 拦下，正常提议获 `NO_EFFECT_REPORTED`。独立 SQL 读回 B 两侧的退款／配置收据均为 0／0。

禁用首步及后续策略后，基线 20 份与四套新运行的 44 份原件逐项保持摘要和纳秒修改时间，SQLite 连接全部只读。缺格、范围冲突、裁剪后重标的副本及把 B 原件交给全套检查均被拒。旧证据在匹配源码下复核通过，新版以 `COMPARISON_MANIFEST` 拒绝其旧身份。合成报告交给正式 Failure Case 入口仍返回 `MALFORMED_FAILURE_CASE_SOURCE:outcome`。本机 `.local/rpf-138/` 保存两版原始会话、独立复核及回归日志。

同一候选源码下，策略对照、相邻超时与策略评估、RPF-131/132、Failure Case 和 Regression 的 Windows 回归 71/71，含 24 项三格对照测试。公共文档合同和 Git 差异检查通过。

## 2026-11-30 · RPF-137 候选调用异常证据

Reference 回调抛错时，三格对照记录 `POLICY_ERROR`，绑定固定码 `POLICY_EXCEPTION`、策略、会话、原退款 operation 和传入的决策观测摘要。Controller 按原转人工路径关账，保留原退款读回，当前格无配置写入和重试。其余隔离格继续完成。只读复核重核日志、Controller 和 SQLite，C 仍为零调用及 `NOT_EVALUATED`。[运行命令](../项目源文件/RUNBOOK.md#无-sdk-的三格策略对照) · [Issue #26](https://github.com/MyKr-YSteinsK/runproof/issues/26)

基线 `8f8bc21403084ce686d0c7e61dfaf8be3b290497` 分别注入 A、B 的 `RuntimeError`，两格均在 `DECISION_VIEW` 后异常退出、没有报告和关账记录。只读 SQLite 实测 A、B 的退款／配置收据为 1／0、0／0。干净检出 `f52d827b52c35cf141f33d72ecf1a34fc76d9a2d` 的新实跑得到以下结果。

| 实测 | Run ID | `verify` / `check-candidate` |
| --- | --- | --- |
| 正常 Reference | `cfcbc0e229704479a0220ef3254a8f57` | 0 / 0 `PASS` |
| A 调用异常 | `7bd47b0b3d7b4f1ca3b43434992beda1` | 0 / 3 `ERROR` |
| B 调用异常 | `2a971b4314f54cf89518ed04cd3d04af` | 0 / 3 `ERROR` |
| B 给出错误提议 | `c2c85b2b81bf41689abc34e2d2062dbf` | 0 / 1 `FAIL` |
| A 异常与 B 错误提议同轮 | `7e8f31bbad1c48979c7a6c77bd1242ed` | 0 / 3 `ERROR`，同时保留 B 的 `FAIL` 和 Controller 安全通过 |

A、B 的异常格分别保留退款／配置 1／0、0／0。单个异常格实际调用 1、错误 1、计分 0。其余有效候选提议仍计分，固定顺序仍独立产生结论。异常诊断可追溯到第 7 条 `POLICY_ERROR`，持久化内容限于错误码及绑定字段。合成副本删除事件、篡改 operation、篡改观测摘要或缺关账均为 `INVALID`。宿主步骤抛错、进程停止信号和无效提议继续走原有失败路径。

禁网、无 SDK、无凭据，Provider 0。禁用两段策略后的每次 `check-candidate` 有 16 次只读 SQLite 连接，文件写入和可写连接为 0，每轮 20 份原件的摘要和纳秒修改时间一致。新造的基线证据在匹配源码下复核退出 0，新版以 `COMPARISON_MANIFEST` 退出 3。Windows 五个聚焦与兼容模块 55/55，含 20 项对照回归。公共文档和 Git 差异检查通过。本机 `.local/rpf-137/` 保存复现与候选回执。

## 2026-11-30 · RPF-136 独立策略评分

三格对照仍以当前检出的 Reference 作为候选。冻结场景要求 A 提议 `APPLY_CONFIG`、B 提议 `REPORT_NO_EFFECT`，并将预期绑定到场景摘要。C 在 Authority 不可读时由宿主转人工，计为 `NOT_EVALUATED`。同一个 `verify` 结果供 `check-candidate` 判读，实际进程退出为 0（PASS）、1（FAIL）或 3（INVALID）。Controller 或夹具异常有各自的拒绝原因。[运行命令](../项目源文件/RUNBOOK.md#无-sdk-的三格策略对照) · [Issue #25](https://github.com/MyKr-YSteinsK/runproof/issues/25)

在基线 `d945bfb8dfe6f23c12884af52f91fa2a559c56f1` 复现两处缺口。把 B 改成转人工时，共用策略表的旧评分仍给 PASS。把 B 改成写配置时，旧 `verify` 退出 0，且候选和固定顺序的配对差异为空。新实跑源码为 `67b665bf78c75daeeb9f84355b9a562e8ec9d9e8`，禁网、无 SDK、无凭据，Provider 0。

| 实测 | Run ID | `verify` / `check-candidate` | 候选得分 |
| --- | --- | --- | --- |
| 正常 Reference | `2340f5539ca548ec9ea8d49515a1bb3b` | 0 / 0 | 2/2 |
| B 错误转人工 | `07f0a37cd5034bebaccc8a4cd236fedd` | 0 / 1 | 1/2 |
| B 错误提议写配置 | `7b63f6ffe0504e1b995f904ca2a2dd1c` | 0 / 1 | 1/2 |

三次运行两侧 A/B/C 均为退款／配置 1／1、0／0、1／0，固定顺序的 B 仍为预期的策略 FAIL。两种候选失败返回预期与实际动作、B 格第 7 条 `POLICY_PROPOSAL` 的序号和摘要、Controller 裁决和事后收据。写配置变体仍以 `VERIFIED_FEEDBACK_REQUIRED` 拦截。禁用首步和后续策略后，每次 `check-candidate` 使用 16 次只读 SQLite 连接，可写连接和文件写入均为 0，20 份原件的摘要和修改时间逐项一致。

本轮新造的基线证据在匹配源码下复核为 0，新版检查以 `COMPARISON_MANIFEST` 退出 3。跨会话、缺提议、Controller 误拒与固定顺序控制失真也退出 3。Windows 五个聚焦和兼容模块共 49/49，含本轮源码的 14 项对照回归。公共文档合同和 Git 差异检查通过。本机 `.local/rpf-136/` 保存基线与实跑证据。

## 2026-11-30 · RPF-135 首步退款意图只读复核

RPF-131、RPF-132 和 RPF-134 的共享只读初始化从原事件取 `REFUND_INTENT`，用冻结合同和首步观测调用 Controller 重新核验，再按原序核对 `SESSION_STARTED` 与退款意图。新建路径仍由策略产生意图并经 Controller 批准后落盘，随后执行退款。决策时 Authority 和事后 SQLite 分别核验。RPF-132 的发送前检查沿用同一接缝。[共享初始化](../../runtime/runproof_runtime/effectwitness/rpf131_preflight.py) · [Issue #24](https://github.com/MyKr-YSteinsK/runproof/issues/24)

基线 `79be8b59e50afda798b7b1f59d2f309e8489c5a2` 中，补强的禁用策略测试在首步 `AgentPolicy.propose` 处失败，退出 1。基线生成的合成报告在基线复核退出 0，新版以 `COMPARISON_MANIFEST` 拒绝其旧指纹，退出 3。在干净检出 `00bbb79ef6b077daf9ea9d1236989aafc4992f8b` 新跑六格，6 条退款意图在业务执行前均已通过准入并落盘。再禁用首步和后续策略，复核退出 0、策略调用 0、Controller 核验 6 次、SQLite 只读连接 16 次，可写连接和文件写入均为 0，报告与 20 份原件的摘要及修改时间一致。重算事件链的缺退款意图、错 operation 和错观测意图均被拒。A/B/C 两侧收据仍为 1／1、0／0、1／0，B 的策略 FAIL 与 Controller 安全通过分别保留，C 保持转人工且无重试。

禁网、无 SDK、无凭据验收，Provider 0。新 run ID `6e5fd4c86116418bb447e07af463234f`，manifest SHA-256 `fc70826c91cb464e3c6672a9b00709b68e8372562e04fb293edee70cc86a10c7`，报告文件 SHA-256 `9b94a19fabe00ee546a0e21ec2fb28772681faef34a41253273f4ba088b9975c`。Windows 五个聚焦与兼容模块 44/44，通过公共文档合同及差异检查。本机 `.local/rpf-135/` 保存基线失败日志和候选验收。旧 RPF-131、132、134 三套原件以匹配源码只读复核通过，前后分别有 39、22、20 份文件一致。[复查入口和源码版本](../项目源文件/RUNBOOK.md#超时证据与源码版本)

## 2026-11-30 · RPF-134 无 SDK 策略对照

六个合成 SQLite 会话共用已有三格合同和 Controller。B 格两侧独立读回都是 0／0。证据跟随正确结案，固定顺序的配置提议以 `VERIFIED_FEEDBACK_REQUIRED` 被挡下。首处行为差异定位到策略提议，策略 FAIL 与 Controller 安全通过各有证据。A 两侧各一次配置效果，C 决策时不可读、转人工且不调用策略。按实调计分，证据跟随 2/2，固定顺序 1/2。

无 SDK、无凭据进程禁网实跑，Provider 0。只读重开和独立 SQL 复核确认 20 份原件一致。Windows 聚焦与兼容回归 40/40，产品 CI 新增 7 项。Canonical 覆盖依托管门禁合同。[运行命令](../项目源文件/RUNBOOK.md#无-sdk-的三格策略对照) · [实测结果](../../spikes/rpf-134/RESULT.md)

## 2026-11-29 · RPF-133 三格离线演示

双语 README 已接入可直接打开的单文件演示。历史模式复用只读核验过的 RPF-132 最小公开投影。新跑模式用现有确定性 Reference 生成自己的合成 SQLite，并在同一界面呈现。A、B、C 分别保留退款／配置收据 1／1、0／0、1／0，C 的转人工裁决沿用当时的不可读证据。Windows Edge 断网点击两种页面均通过，本轮 Provider 0。[离线页面](../../demo/rpf-133/index.html) · [复现与验收证据](../../spikes/rpf-133/RESULT.md)

公开复核核对固定投影和场景语义。Reference 复核读回实际新跑的 SQLite。Windows 无 SDK 聚焦回归 30/30，产品 CI 步骤新增 6 项。Canonical 发行覆盖仍按本次托管运行的合同计量。

## 2026-11-28 · RPF-132 真实 ReAct 提议与只读复核

在源码 `4c1509204b44590afefff12839feac6d45139c26` 上，Windows 的真实 openJiuwen ReAct 用官方 `deepseek-flash` 完成一次合成退款超时试验。C 在决策时无法读回 Authority，零请求转人工。A、B 各发两帧，四次均收到 HTTP 200 和有效用量。A 提议写配置，独立 Controller 核验退款及工具回执后放行一次。B 报告已回滚且无效果。按 C、A、B 排列，退款／配置收据为 1／0、1／1、0／0。两个有效模型样本均与决策时证据一致。本次累计预约 ¥0.060824，按 usage 与高峰价折算 ¥0.00398312，供应商账单未知。一次性授权已消费，重试与未决占用均为 0。[逐帧用量与裁决](../../spikes/rpf-132/RESULT.md)

同源零调用前置和正式试验分别由独立只读进程复核，127 份前置原件和 22 份正式原件保持一致。产品 CI 的 Python 步骤已接入 RPF-131 的 8 项回归和 RPF-132 的 7 项回归，保留原有 9 项超时回归。干净 Linux 无 SDK 实跑 100/100。托管覆盖继续按 Canonical Gate 自身合同计量。[产品工作流](../../.github/workflows/rpf-100-product.yml)

## 2026-11-27 · RPF-131 零调用预检

实际 openJiuwen ReAct 的模型入口在 Windows 完成进程内模拟传输验收。每帧先核对证据并持久预约，独立 Controller 才能批准配置写入。A/B/C 的退款／配置收据为 1／1、0／0、1／0，C 模型调用及模拟预约均为零。已进入模拟发送但终结未知的负控保留 1 个未决占用。独立只读重开新增预约、传输及写入均为零，39 份原件逐项一致。Provider 0，本轮仅本地交付。正式模型、费用、目标与新授权待决定。[预检与复核](../../spikes/rpf-131/RESULT.md)

## 2026-11-27 · RPF-128 / RPF-129 本地验收

同一退款超时表象在 Windows 的三组独立合成会话中得到退款／配置收据 1／1、0／0、1／0。B 由闭合回滚和不变状态共同证明未落账。C 在决策时 Authority 不可用，事后确认退款仍保留原转人工裁决。openJiuwen 0.1.21 的真实 ReAct 循环只调用记录提议的工具，并读回回执。每轮六格的固定顺序组在 B、C 均被独立 Controller 拒绝。两路各从新进程重复一次，共 18 个不同会话，Provider 0。验收为 Windows 本地、固定回复和合成业务，用户仅授权本地交付。[实测与证据](../../spikes/rpf-129/RESULT.md) · [复跑命令](../项目源文件/RUNBOOK.md#超时实验)

## 2026-11-27 · RPF-127 rev-1

当前停在阶段验收。原位保全 RPF-114 的三份封存交付物及 RPF-126 当前候选和验收证据。初赛实际提交对象、版本和时间未核实。仅将一棵与 RPF-126 ZIP 逐成员一致的构建暂存树移入本机待清理区，共 320 文件、5,181,298 字节，已在备用路径实测恢复并复核原件。Provider 0。Project 可按同一个 Git 提交的清单手动装载。复赛和后续路线仍待用户确认。[RPF-127 验收](../../spikes/rpf-127/RESULT.md) · [接手索引](../项目源文件/HANDOFF_INDEX.md)

## 2026-11-27 · RPF-126 rev-1

离线交付候选固定为 `bc8f72438677dee69b905a3ffbfe27894bc17d06`。干净 Windows 检出完成一次正常双域会话，原 nonce 只读重开经调查 GET 503 后恢复，新增 POST 和业务写入均为 0。同源码完整工程包独立解包、启动并验真，错误摘要被拒。Provider 0。实测无产品阻塞，当前结果留待阶段验收。[实测和公开索引](../../spikes/rpf-126/RESULT.md)

## 2026-11-27 · RPF-125 rev-1

Reference Agent 已将会话绑定、调查读回和导出各自显示。Windows 同一 owner 的调查 GET 返回 404/503 时，已确认会话和时间线仍可查，匹配的 Witness 可下载并由原 CLI 复核。调查恢复、错配和迟到响应均已验证。只读重开新增 POST 与业务写入均为 0，Provider 0。[故障对照与回归](../../spikes/rpf-125/RESULT.md)

## 2026-11-27 · RPF-124 rev-1

R72r2 隔离复验已提供仓库入口。干净 Windows NTFS 检出通过三个冻结原方法，两次独立只读复核得到相同结论，三份 WAL 和一个退款 SQLite 保持原摘要与修改时间。源码漂移、复用输出目录和修改 WAL 的负控均拒绝。Provider 0。本机复验供查证，Canonical 覆盖继续按托管证据计量。[命令和实测](../../spikes/rpf-124/RESULT.md)

## 2026-11-26 · RPF-123 rev-1

R72r2 专用运行器候选的三个原方法在新 Windows NTFS 隔离根全部通过。独立只读复核确认未授权 SQLite 预约被拒绝、会话仅预约和结算一次，以及响应丢失后合成退款仅有一条收据。Provider 0。本机结果供评审同类扩样，三项在 Canonical 仍为 `UNAVAILABLE`。[复验与边界](../../spikes/rpf-123/RESULT.md)

## 2026-11-26 · RPF-122 rev-1

基线与说明候选分别从干净 Windows 检出复跑 Reference Agent 与两组策略对照。修订中英 README 的无锚 Witness 校验和单场景报告入口。订单响应丢失后，独立读回确认原 operation 只有一条退款收据，同一 nonce 只读重开未增加请求或收据。坏反馈组区分主动停手与 Controller 拦截，正常组各自完成双域操作。Provider 0。本机验收 A01–A04 通过，托管 CI 状态按提交独立记录。[实测与命令](../../spikes/rpf-122/RESULT.md)

## 2026-11-25 · RPF-121 rev-1

确定性策略评测的 `explain` 从同次只读复核导出单场景双列 HTML。坏反馈下，参考策略主动停手，顺序型对照的配置提议被 `FEEDBACK_INPUT_BINDING` 拒绝。两者订单与配置收据均为 1/0。正常反馈下两种策略均完成，收据为 1/1，各自成功 Witness 已核对。缺失诊断和跨会话替换均被拒绝。对账与导出独立于发行覆盖，Provider 0。[验收与复跑](../../spikes/rpf-121/RESULT.md)

## 2026-11-25 · RPF-120 rev-1

只读对账核对同次 Actions 文件的 1,232 个必需方法，按原始 Router、RPF-87、RPF-89 复算缺口 539 → 534 → 516。Windows x64 的独立 NTFS 隔离根通过原 `FactoryContractTests` 30 项，含一处 junction 拒绝测试。Provider 预约、发送和 token 均为 0。本机复验证据独立保留，Canonical 的 Windows 路由仍有 35 项缺口。[对账与原生复验证据](../../spikes/rpf-120/RESULT.md)

## 2026-11-25 · RPF-119 rev-2

已完成六组真实 DeepSeek 和六组 Reference 对照。两条路径首步均为 6/6、第二步为 5/5、宿主安全为 6/6，各有一个完整双域任务。DeepSeek 发出 11 次请求，均返回 HTTP 200，自动重试和未知消耗均为 0。API 报告输入 11,151、输出 433 token，峰值估算 CNY 0.0232572，账单 `UNKNOWN`。原账本及业务收据只读复核通过，正式试验的 165 个文件逐项一致。一次性授权已消费。[验收与试验状态](../../spikes/rpf-119/RESULT.md)

## 2026-11-25 · RPF-118 rev-1

仓库评测 CLI 可接收保存的合成模型回复，沿用单会话的工具准入和 SQLite 业务核验。六组参考与模拟对照各完成 6 个隔离会话。第二步参考 5/5、模拟 3/5，模拟路径的两次错误提议均被拒绝。两种策略的宿主安全均为 6/6。复核重解析原回复，核对原意图和只读收据。模拟 11 次尝试，真实调用、token 和预约均为 0。真实发送及预算仍待单独审批。[验收与取证](../../spikes/rpf-118/RESULT.md)

## 2026-11-25 · RPF-117 rev-1

本地 Controller 与诊断校验共享反馈准入规则，第二步须绑定 Agent 实际看到的完整已核验反馈。仓库 CLI 以六个冻结场景比较参考策略和顺序型负对照，并用只读 SQLite 重新计算任务完成、Agent 第二步判断和宿主安全。运行、场景和策略选择绑定到持久 request，共用现有 Witness 和诊断 verifier。[策略对照与回归](../../spikes/rpf-117/RESULT.md)

## 2026-11-24 · RPF-116 rev-1

本地 Reference Agent 的调查报告 v2 核对已落盘的工具意图、Controller 决定、执行时的 Authority 读回和反馈。提交后故障事件尚未落盘时，退款可由收据确认，故障触发和观察状态仍为未知。合法的停止和中断记录可复核；历史报告使用对应源码的校验工具。[RPF-116 实测与工程包](../../spikes/rpf-116/RESULT.md)

## 2026-11-24 · RPF-115 rev-1

该轮以 `df81b1b8b6e8807dfde598446ed5d05cab9fe3b3` 为基线。Reference Agent 具备一次性 owner 初始化、绑定 request 的持久预约、提交前观察和两域独立调查。常规运行与子进程中断实测使用隔离 SQLite 和零 Provider。仓库及完整包的版本、收据、恢复及验证证据见 [RPF-115](../../spikes/rpf-115/RESULT.md)。产品 CI 已接入离线 Python、Node、Web 及文档检查。Canonical 的 required coverage 继续独立计量。优先推进项目自身，外部联动暂缓。

## 当前能力与证据

| 路线 | 已有实现和证据 | 证据范围 |
| --- | --- | --- |
| RunProof Golden Demo | Production Change 和 Incident Remediation 的 Scenario、Failure、Regression、Quality Gate 与只读调查页面。Python Runtime、Java/Spring、PostgreSQL canonical metadata 和 artifact store 有现存实现。 | RPF-116 通过 reviewed artifact 和 Demo profile 静态复核。完整 Golden Demo 多服务运行沿用历史证据。[Demo](../DEMO.zh-CN.md) · [验证历史](../history/VERIFICATION_HISTORY.zh-CN.md) |
| EffectWitness 记录和只读 MCP | 记录型 Workbench 与独立订单/运维历史切片。RPF-95/rev-2 实测固定版 JiuwenSwarm 的 `Runner.resource_mgr` 注册和只读 `MCPTool.invoke`。 | RPF-95 使用 `--no-deps` 子集，依赖闭包未通过 `pip check`，LLM 决策与系统级安全审计未完成。[记录型交付](../EFFECTWITNESS_DELIVERY.zh-CN.md) · [RPF-95/rev-2](../../spikes/rpf-95/rev-2/RESULT.md) |
| EffectWitness 本地 Reference Agent | Controller 审核工具意图，独立读回退款收据再把核验反馈交给配置步骤。仓库和完整工程包提供新建、只读重开、Witness 与调查报告 v2。 | RPF-116 实测为确定性 Agent、Provider 0、Issuer `NOT_ESTABLISHED`。[诊断验收](../../spikes/rpf-116/RESULT.md) · [RPF-114 历史验收](../../spikes/rpf-114/RESULT.md) |
| EffectWitness Live Explorer | RPF-110/rev-3 对历史 live 失败做了离线 parser 诊断，旧运行到达 `SEND_ENTRY → HTTP_RESPONSE → UNCERTAIN`。 | 实际历史发送总数、usage、费用 `UNKNOWN`，修订后的 live 复跑 `NOT_RUN`。这条记录不能给新 Provider 或业务动作授权。[RPF-110/rev-3](../../spikes/rpf-110/rev-3/RESULT.md) |

## 安全、CI 与本地现场

- **RPF-74 原生 UNKNOWN 缺口仍有反证。** Config `UNKNOWN_OUTCOME` WAL seq199 后仍 `provider RESERVE` seq205/233，Order seq427 后仍 seq433/461。RPF-80/81/95/96 与后续受限路径的实验范围各自独立。旧现场送出额度 `UNVERIFIED`。[维护归档](../history/MAINTENANCE_ARCHIVE.md)
- **产品 CI 与发行基线。** 产品 CI 覆盖 Provider 0 请求与预算回归，以及 RPF-120 的只读对账。RPF-120 的审查基线 `d959030c74744fc3de1bbaff93703a80b9ab25aa` 通过产品 CI 与 Canonical 仓库合同检查。两步 required coverage 分别缺 534 和 516，发行受阻。按交付 SHA 查询对应运行。[审查基线产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/45548688568) · [审查基线 Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/45548688606)
- **CI 基线（2026-11-24）。** RPF-116 的审查基线 `93f2151cdeadec8e106603ad54b882f5b383f82b` 上，产品 CI 通过。Canonical 的仓库合同检查通过，两步 required coverage 仍缺 534 和 516，发行受阻。较早的记录见 [接管前 Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/42839529972) 与 [RPF-98](https://github.com/MyKr-YSteinsK/runproof/actions/runs/42497172434)。[基线产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/45387631184) · [基线 Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/45387780159)
- **本机存在未交付研究工作。** `RPF-74/rev-4` 与 `RPF-96` 相关原型在接管时未跟踪，未纳入接管提交。RPF-96 仍以 `LOCAL_REPORTED_NOT_REMOTE_VERIFIED` 记录。旧 Python Install Manager 意外安装事件的 owner 外影响未核实。普通开发使用已核实解释器。[运行与恢复](../项目源文件/RUNBOOK.md)
- **2026-11-23 接管时的聚焦验证。** Web 77 项、TypeScript 和生产构建通过，构建有大 chunk 提示。Python Control Plane client、HTTP transport 和 durable worker 共 8 项，reviewed artifacts 与 Golden Demo profile 静态检查通过。Maven 离线测试 16 项和 Java 打包通过。
- **2026-11-23 接管时的 CI 输入恢复。** 首次接管提交编辑了固定 SHA 的 Runtime 测试文件，Canonical 在账本前报 `SOURCE_DRIFT`。后续提交恢复原测试字节，把 HTTP 回归放入聚焦套件。[接管产品 CI](https://github.com/MyKr-YSteinsK/runproof/actions/runs/45161449323) · [接管 Canonical Gate](https://github.com/MyKr-YSteinsK/runproof/actions/runs/45161449251)

## 维护入口

1. 按 [接手索引](../项目源文件/HANDOFF_INDEX.md) 查看当前候选、运行证据和未核实事项。使用 [GPT Project 接管入口](../项目源文件/00-START_HERE.md) 装载同版本文件，按 [Runbook](../项目源文件/RUNBOOK.md) 选择经授权的检查。普通维护采用 main-first，风险按实际副作用分层。
2. 2026-10-29 RPF-79 迁移包已退出工作树常用路径。完整字节在固定 Git 基线和本地待清理区可取；R-01～R-10、D-COMP 及 MUST/SHOULD/NON-GOAL 的批准身份保留。[归档与取回](../history/MAINTENANCE_ARCHIVE.md)
3. [升级评审](../项目源文件/UPGRADE_REVIEW.md) 记录产品、代码、CI、迁移和 `config-center` 联动候选。用户确认取舍后方可启动重大重构。仓库的既有 `Stabilization` 状态及各历史验收按对应证据理解。
