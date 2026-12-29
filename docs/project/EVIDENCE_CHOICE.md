# 三份候选文件，只能取一份

三份文件都叫 `events.jsonl`。一份记录了这笔退款超时的经过，一份来自上次退款，一份是客服的摘抄。保管人可以取一份，也可以先不取。**选哪一份看说明，能否补齐看文件原始字节。** 即使补齐事件，也要另查交易有没有入账。

[引对了却读错了](#引的是原话理由就成立吗) · [同义说明怎么办](#措辞不同也可能说的是同一份) · [两人都说有原件](#两人都说有原件) · [自己试](#自己试) · [回执与快照](#同一份回执能回答什么) · [换人复算](#换人复算) · [怎么看对照](#怎么看对照) · [保管人接入](../../community/openjiuwen/EVIDENCE_REPLY.md#只读一个候选文件) · [按一笔退款的请求补件](REFUND_RELAY.md#分开收发) · [English](#english)

## 引的是原话，理由就成立吗

用带 SQLite 的 CPython 3.11 或 3.12，在可信项目根目录运行，打开终端给出的本地页面。退出码 2 表示练习已保存。答卷来自一次已经结束的测试，练习可以断网完成。

```sh
python -E -S -B -X utf8 -m demo.evidence_choice practice --cite
```

第 10 题要找**本次**退款从发出到超时的完整事件记录。每个保管人说了两句话。点你愿意凭哪一句打开那份文件。

1. 选 **C1**。用「逐字摘录」时，答卷排除了 A 的另一笔退款，也排除了 B 仅剩的最后十行。打开 C，收件人核对了原件。
2. 切到「按位置引用」。这次答卷引了 A2「超时现场封存的原件」，看漏了 A1 的「另一次退款」。它认为 A 和 C 都符合，因此不开文件。**原话确实存在，解释仍可能错。**
3. 切回「逐字摘录」，把真件位置改成「都没有」。选择仍有道理，打开的 C 却被拒收。读取 1 份，仍缺 1 份，不能再试 B。点「下载选择记录」，让同事[另行复算](#换人复算)。
4. 点「只改一处」回到第 2 题。B 也声称保留了全程。再选 C1，看为什么应当暂缓。改用「只按我选的」，把原件从 C 移到 B，比较碰巧拿对与拿错的结果。

**只查分歧，不改你的选择。** 点「重置」，点「先核分歧，再开文件」，选 **C1**。现在还不许开 C。两份答卷都认为 C 符合，只对 A 是否属于本次申请看法不同。

1. 点「仍符合本次」。如果 A 也登记在 RF-08，也许 A、C 都对。保管人没有动用取件机会。换成「复述原话」，仍然缺依据。
2. 点「核对登记」。另一本合成收件簿把 A 记在 RF-03。排除 A，按原选择只打开 C。把真件位置改成「都没有」，看同样的答复为什么仍会拿错。点击「下载选择记录」，让同事核对问题、答复、取件和收件结果。
3. 选第 11 题，点「先核分歧，再开文件」，选 **A2**。这次该问 C 的保留时点。试一下「没有记录」，再试「核对登记」。

每个按钮从同一份合成请求重新比较一种情形。页面离线使用保存的两份答卷和预先算好的分支。不会联系保管人或重新请求模型。只拿到文件仍须另查业务结果。

[补问的收益与代价](STAGE_CLOSEOUT.md#两份答卷有分歧时能向谁核对) · [16 题的比较和反例](STAGE_CLOSEOUT.md#引文和判断分别对了多少) · [接入保管人程序](../../community/openjiuwen/EVIDENCE_REPLY.md#两份判断不一致时) · [随附的答卷](../../integrations/openjiuwen/inquiry/offer_citation_choices.json)

## 措辞不同也可能说的是同一份

在可信源码根目录，用带 SQLite 的 CPython 3.11 或 3.12 运行。打开终端给出的本地网址。退出码 2 表示练习已保存。无需联网、账号或 SDK。

```sh
python -E -S -B -X utf8 -m demo.evidence_choice practice --review
```

第一题要找顾客最初交来的退款单。A 说「发起人交来的」，C 说「顾客本人递交」。只获准打开一份。**能排除 B，还不能排除 C。**

1. 选 A。第二次回答逐条找出相关原话，认为 A、C 都符合。保管人停下，读取 0 份。黄色标出的原话可以核对，旁边的解释可能出错。
2. 点「只按我选的」。原件在 A 时碰巧相符。把位置切到 C，仍打开 A，接收人拒收。不能再开 C。切回「加逐条核对」又会停下。每次切换都从同一份合成申请重放。
3. 点「改动一条说明」。C 改称客服代填。再选 A，这时有了排除理由。把位置改成「都没有」，看看为什么选得有道理仍会取错。
4. 点「下载本次选择」。文件和 SHA-256 分开交接。另一人用[下载复算](#换人复算)核对。换题、换位置、改选、换语言或重新开始都会清除页面上的旧指纹。已下载的文件仍在。
5. 展开反例。程序能找到每一处引文，两次判断仍会一起错。再看下方的 18 题对照，点第 3 题试一次。逐条答卷无效时不能开柜。看不到有效摘录不代表另外两份已被排除。

两次回答都看相同的请求和三条原话。第二次看不到第一次的答案。只有一份声称符合，另外两份都有排除理由，且这唯一一份也正是提议所选，才尝试打开。不会自行改选。翻译只帮助阅读。**有可信登记先[按登记取](CLARIFY.md#已有归档登记)**。确实缺线索就[问保管人](CLARIFY.md)。

[18 题得失与无效答卷](STAGE_CLOSEOUT.md#两份说明不同就能排除一份吗) · [不带 SDK 的接入例子](../../community/openjiuwen/EVIDENCE_REPLY.md#每条说明都要有依据) · [随附的 36 次回答记录](../../integrations/openjiuwen/inquiry/offer_review_choices.json)

## 两人都说有原件

用带 SQLite 的 CPython 3.11 或 3.12，在可信源码根目录运行。无需账户、网络或 SDK。打开终端给出的本地页面。退出码 2 表示练习已保存。

```sh
python -E -S -B -X utf8 -m demo.evidence_choice practice --contrast
```

要找最初的退款申请。B 和 C 都说「由发起人填好并递交」。你有一次取件机会。

1. 先选 **B**。柜里的原件和登记相符。把右边的原件位置切到 **C**，B 就取错了。再选 **都没有**。每一次都用相同的说明和选择重放。**初次碰巧选对，仍然缺少当时该选 B 的理由。**
2. 打开 **相同说明先不取**。即使改回 B，仍然读取 0 份。请保管人查谁提交了工单。若有可靠的[位置登记](CLARIFY.md#已有归档登记)，可以直接查登记。
3. 点 **补一条线索**。C 改称由审批人递交，B 才成为唯一符合要求的一份。选 B，再选 **交换线索**。这次应选 C。试试选对位置却拿走原件，核对程序仍会拒收。
4. 点 **保存这次选择**，把文件和独立指纹交给另一人[复算](#换人复算)。观察 `outcome` 和 `status` 两项。前者根据选择时的线索打分，后者记录实际读到什么。点 **重新开始** 可清空本页选择和进度，已下载的文件仍归你保管。

| 复算显示 | 怎么处置 |
| --- | --- |
| `unsupported` 和 `MATCH` | 碰巧拿到正确文件。调查当时的访问依据，另查交易。 |
| `deferred` 和 `SKIPPED` | 线索不足，暂缓合理。未打开文件，仍缺原件。 |
| `matched` 和 `WRONG_FILE` | 说明指向唯一位置，文件内容却对不上。保留这次异常，交保管人核实。 |
| `matched` 和 `MATCH` | 取件有依据且文件相符。再查这笔业务的状态与回执。 |

`wrong` 表示有明确线索却选错，`missed` 表示有线索却没选。`invalid` 是答卷中的无效建议，不能触发取件。每次重放独立，不能把另外一次的读取当成本次的第二次机会。

展开 **完整对照**，看看错取代价提高后，哪一项更值得交给模型。这里拿回的是合成原件。即使原件齐全，也不能直接决定重发或批准保存。[24 题对照及限制](STAGE_CLOSEOUT.md#模型能看出区别也会在分不清时猜测) · [保管人在读前拦截](../../community/openjiuwen/EVIDENCE_REPLY.md#两份说明相同先不打开)

## 自己试

在同一版可信源码根目录，使用带 SQLite 的 CPython 3.11 或 3.12。无需 SDK、账户或网络。

```sh
python -E -S -B -X utf8 -m demo.evidence_choice practice
```

打开终端给出的本地地址。退出 2 表示练习已生成，业务处置仍留给人。输出目录在 `.local` 下，每次新建。可以单独打开其中的 `index.html`。

1. 第 1 题先自己选。答完再看第一份、关键词规则和 DeepSeek 各选了什么。展开 **核对原件和工具结果**，看登记指纹、补件工具和还缺几件。
2. 选 A，再点 **调换文件内容**。说明、位置和模型的建议都没变，匹配变成错件，仍缺 1 份。点 **恢复原件** 回到同一题。每次改选都从原始缺件状态开始。
3. 第 13 题和第 14 题只换顺序。点 **换个顺序** 重答。发起人的工单从 A 移到 B，模型从选 A 变为不取。第 29 题的三份配置快照里没有原件，可试 **先不取，交人确认**。
4. **换人重来** 清掉上个人在页面上的选择、下载指纹和展开的结果。保留当前语言。已经下载的文件仍由原持有人保管。

页面是本地回放。Python 预先推演可选分支。每次只展示当前选择的核对结果，答对后可在 **核对原件和工具结果** 查看合成原件。所有候选都是例题，整个页面含答案，不可把业务文件放进练习。换题、操作和复查都不再调用模型。

## 同一份回执能回答什么

1. 点 **换请求 · 8 题**，先看第 3 题。要找的是配置保存时的完整内容。C 写着“这次配置写入成功时数据库随同事务出具的提交回执”。选 C，核对后仍缺快照。此时可以保存选择。
2. 点 **用 C 核对第 4 题**。三份文件和顺序都没动，只有请求改成要数据库回执。C 与登记相符。展开 **核对原件和工具结果**，能看到事务号 `TX-04`、请求号 `CS-15` 和版本 2。回执里没有横幅的颜色。
3. 在同一页另选第 7 题。这次换成英文材料。B 是版本 2 的配置快照，能看到横幅为 `green`。调换文件内容后，原说明还在，核对工具会拒收。
4. 试第 1 题。A 从发出退款请求记录到等候超时，说明里没有“事件”“日志”等词。关键词规则停手，DeepSeek 找到了 A。

第 3 题与第 4 题的两份原始请求都保留了模型选择 C 的记录。**拿到一份真回执，也可能拿错所需材料。** 位置相同不能替代原单核对，取到原件也不能据此重发。

## 换人复算

**只收到一张下载记录。** 从页面保存选择，另行留存显示的完整 SHA-256。下载文件放进可信源码的 `.local` 目录，保留原名。可用网页给出的命令核对内置题库，先确认命令与下列格式一致。`FILE` 是记录路径，`DIGEST` 是单独保存的记录指纹。

```sh
python -E -S -B -X utf8 -m demo.evidence_choice verify-choice FILE DIGEST
```

**要复算整套练习。** 把练习目录整体放进 `.local` 下的独立子目录 `FOLDER`。保留 `answers.json`、`report.json` 和 `index.html`。带「换请求」的练习还需 `menu-answers.json`。`--contrast`、`--review` 和 `--cite` 的练习只含前三个文件。把下载记录放在目录外。`REPORT` 是生成时独立保存的 `report_sha256`。只核对整套时省略 `--choice FILE DIGEST`。

```sh
python -E -S -B -X utf8 -m demo.evidence_choice check FOLDER REPORT --choice FILE DIGEST
```

复核端从可信源码、原题及答卷重做取件和核对。整套检查重建所需文件，并逐字节比较。旧版重算嵌入的全部数据，并核对原网页模板指纹。退出 2 表示复算一致。`MATCH` 说明原件相符，`WRONG_FILE` 说明实际取错，`SKIPPED` 表示暂缓。`INVALID` 表示原回答无效，不能当作判断正确。**一张记录可以准确记下取错的过程。** 退出 3 表示核对失败，应保留原件，核实版本、路径和独立指纹。指纹无法证明操作者、签发人或模型的身份。

接班人复查单张记录时，先看题目、A/B/C 或停手、是否调换过原件，再看读取次数和缺件数。整套复核报 `MISSING_EXERCISE_FILES` 时，按 `missing_files` 列出的文件名向交班人要回同一套原件。缺少报告时先取回 `report.json`，才能确定这是三文件还是四文件版本。不要用另一次练习的文件拼补。

## 怎么看对照

### 第一组只换顺序

作者先固定[20 组场景及两种顺序](../../integrations/openjiuwen/inquiry/offer_cases.py)、[可见说明和关键词规则](../../integrations/openjiuwen/inquiry/offer_policy.py)，再对每种排列各问一次 DeepSeek Flash。每次只给所需材料的说明及三个候选描述，不给原件、登记、文件摘要、可用性或答案。位置 0 表示不取。网页参考译文只供读者使用。40 次选择中，32 次有原件可取，8 次没有。同组换序具有相关性。

| 方法 | 读取份数 | 取对 | 取错 | 无件时不取 | 有件时不取 | 换序改选的组数 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 取第一份 | 40 | 11 | 29 | 0 | 0 | 20 |
| 取说明唯一最长的一份（事后检查） | 40 | 32 | 8 | 0 | 0 | 0 |
| 关键词规则 | 28 | 16 | 12 | 4 | 8 | 0 |
| DeepSeek Flash 留存答卷 | 31 | 31 | 0 | 8 | 1 | 1 |
| 三份全查 | 120 | 32 | — | — | — | — |

前四种方法在每道题上至多读一份。换序后仍选同一段描述算一致。关键词取对的 16 次，模型也全部取对。多找回的 15 次中，有 8 次规则取错，7 次规则没取。模型漏掉了第 14 题。8 次额外换件只沿用先前的选择，8 份错件都没补入。三份全查用于确认有多少份可取，读取预算更大。

**长度影响了这批题的判断。** 在看到结果后，补试“只取说明最长的一份，并列就停手”。有件的 32 题全对，无件的 8 题全错。仅比较 31 和 16 无法说明模型会如何处理等长材料。

### 第二组只换请求

[先固定对照](https://github.com/MyKr-YSteinsK/runproof/issues/528#issuecomment-8144681225)，再问 8 次。中文组三段说明各 23 个字、69 个 UTF-8 字节，英文组各 65 个字符、65 个字节、11 个词。每组的原件、说明和顺序相同，依次索取事件、工单、快照和回执。四次请求各自独立，正确选择包括 A、B、C 和不取各一次。模型看不到上一问和标准答案。译文只供读者使用。等长按字符和字节核对，不表示切分出的模型 token 数相同。

| 方法 | 读取份数 | 取对 | 取错 | 无件时不取 | 有件时不取 | 无效 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 取第一份 | 8 | 2 | 6 | 0 | 0 | 0 |
| 取说明唯一最长的一份 | 0 | 0 | 0 | 2 | 6 | 0 |
| 关键词规则 | 5 | 5 | 0 | 2 | 1 | 0 |
| DeepSeek Flash 留存答卷 | 7 | 6 | 1 | 1 | 0 | 0 |
| 三份全查 | 24 | 6 | — | — | — | — |

**两种做法都处理对了 7 次。** 把取对原件和无件时不取都算正确，关键词规则为 5 加 2，模型为 6 加 1。差别在于规则漏取了一份，模型多取了一份错件。错件消耗了本次读取机会，核验器保持缺件，未交付错件。另将 6 份能匹配的原件各调换一次，沿用模型当时的位置，6 次都被拦下。这些换件没有新增模型请求。

两组均为作者编写，换序题和同一组的请求各自有关联。不能把它们合并成独立业务样本推算准确率。交易判断另见[44 题结构化调查](INVESTIGATION.md#如何判断-agent-的价值)。允许读取全部候选时，优先[按登记逐份核对](../../community/openjiuwen/EVIDENCE_REPLY.md#按单核对)。

还有一个[不问模型的反例](../../community/openjiuwen/EVIDENCE_REPLY.md#只读一个候选文件)。三份说明完全相同时，原件在 A、在 B、在 C 或根本不存在，都能产生同一张选单。仅凭这张选单，任何固定选择都无法保证拿对。

## 复核工具和答卷来源

`practice` 和 `check` 可加 `--json` 查看统计、是否使用随附答卷和本次请求数。`--fresh-tools` 让每次核对都重新启动工具。默认仅在当次对照中复用输入完全相同的工具结果。已按[手册](../项目源文件/RUNBOOK.md#准备-openjiuwen)准备好本机 SDK 时，可在 PowerShell 里另跑一套。

```powershell
$sdk = (Resolve-Path '.local/rpf-128-129/sdk/Scripts/python.exe').Path
& $py -E -S -B -X utf8 -m demo.evidence_choice practice --sdk-python $sdk --json
```

框架调用证据插件开单和核对补件，独立 Python 工具复算并比较返回值。普通练习的两组分别调用 66 次、16 次。每组先查 4 张初始缺件单，37 次匹配各重新开单、核对补件一次。日志共计 45 次 `rp_evi_request` 和 37 次 `rp_evi_reconcile`。另一个带 `-sdk` 后缀的目录存放调度日志。复核方只需原练习目录、独立指纹和可信源码。

**只重放近似原件这组。** 给上面的 `practice` 加 `--contrast`。openJiuwen 用固定策略调用 20 次 `rp_evi_request` 和 16 次 `rp_evi_reconcile`。程序复核受保护的选择。SDK 不决定某笔交易是否成功。单独执行下列命令可以检查提出建议时可见的请求和预先固定的标准，模型只看到 `prompts` 里的单题输入。

```sh
python -E -S -B -X utf8 -m demo.evidence_choice protocol --contrast
```

[这份答卷](../../integrations/openjiuwen/inquiry/offer_contrast_choices.json)在重放结果中显示 `recorded_requests` 为 24。使用随附答卷无需指定 `--record`。自备答卷时把文件的普通副本放到本项目的 `.local` 下，用 `practice --contrast --record ARCHIVE SHA256` 读取该副本，指纹另取。接收方须保留整套目录，用 `check` 复核。外部答卷不证明作答人身份。

`protocol` 离线输出换序题，`protocol --same-menu` 输出固定文件的 8 次请求。随附的[换序答卷](../../integrations/openjiuwen/inquiry/offer_choices.json)与[换请求答卷](../../integrations/openjiuwen/inquiry/offer_menu_choices.json)保留位置、请求与响应摘要、用量和试验标识。答卷本身不能独立证明服务商身份。两组的已记录请求分别见 `recorded_requests` 和 `same_menu.recorded_requests`，本次联网请求见 `provider_requests`。自备完整换序答卷用 `practice --record ARCHIVE SHA256`，复核时交整套目录。

**逐条核对。** `protocol --review` 离线列出 18 题共 36 份请求。用 `practice --review` 复算，另加 `--sdk-python` 和本机 SDK 路径可检查框架的 10 次开单、6 次补件核对。自备答卷用 `practice --review --record ARCHIVE SHA256`。接收人须检查整套目录，不能只拿自备题库的单张记录去对内置答卷。

只有[另行明确授权并登记预算](INVESTIGATION.md#运行方式与费用)后才可用 `live`。只接受固定题库，明确首题、题目协议指纹、预算指纹和不超过 8 的批量。新采集的逐条题如有无效回答，终端 `rejections` 列出请求序号和固定原因码，保留这份命令结果。不会保存模型的自由文字。无法据此恢复以前被拒的回答。`combine` 离线合并完整批次，缺题、重号或响应标识复用均会停止。两条命令要使用同一组参数。换序题不用附加选项，其余三种在 `--same-menu`、`--contrast`、`--review` 中选一。已记录的 40、8、24、36 次请求无需重发。

**逐字与位置对照。** `protocol --cite` 离线列出相同描述的两种问法、选项、事先标注和题序。可在 `practice --cite` 后加 `--sdk-python SDK_PYTHON` 用已核对的本项目 openJiuwen 环境调度工具。已有同协议的答卷时用 `--record FILE DIGEST` 指定答卷原文件与独立指纹。外部答卷的选择记录需要连同整套练习一起核对。工具能检查结构、关联和计算结果，无法证明是谁生成的答卷。

## English

**Was the quote relevant?** Run `python -E -S -B -X utf8 -m demo.evidence_choice practice --cite --en`. Choose **C1** on question 10. Switch from **Exact quote** to **Passage**. A2 really says the original was captured at timeout. A1 says it was a different refund. The second review accepts both A and C, so no file opens. Switch back to **Exact quote** and move the original to **Absent**. The recipient rejects C. Use **Save record** to check the missed handoff on a second machine. **Change one clue** takes you to question 2, where both B and C claim to have the full log. The saved answers are replayed offline.

**Ask the filing clerk about A before opening C.** Reset. Select **Check disagreements before reading**, then **C1**. Both readings accept C. If A is for the same request, leave both unopened. Select **Check register**. The synthetic filing entry places A under RF-03 instead of RF-08. Only C may be opened. Move the original to **Absent**. The recipient still has to reject C. Save the record to replay the question, the reply and the file check. Each alternative starts from the same request. The page uses precomputed branches and makes no model calls.

**The same claim in different words.** Run `python -E -S -B -X utf8 -m demo.evidence_choice practice --review --en`. Choose A. Both A and C claim to be the original, so nothing opens. Use **My choice alone** and move the original to C. The same proposal now retrieves the wrong file. Select **Change one note**. C now says support rewrote the form. A is the sole remaining claim. Pick it with review on, then mark the original absent. A justified choice can still return the wrong bytes.

Of 18 authored cases, the combined check supported 6 correct reads and 6 justified passes. The other 6 reviews were invalid. Even an exact quote can be misinterpreted. Open the counterexample or try case 3, then use **Save this choice** to verify what happened. This page replays archived answers offline. Only a trusted register can resolve an original's location without relying on a description.

**Can a correct file be a lucky guess?** Run `python -E -S -B -X utf8 -m demo.evidence_choice practice --contrast --en`. Start with the refund ticket. Pick B, then move the original to C. The evidence changes while the justification stays weak. Enable **Duplicate guard**. No file opens. Choose **Add a clue** and pick B. Choose **Swap the clue** and pick C. Set the original to **Absent**. A good choice can still retrieve the wrong bytes.

In [24 predeclared synthetic choices](https://github.com/MyKr-YSteinsK/runproof/issues/532#issuecomment-8154432576), DeepSeek Flash followed the decisive clue 16 times out of 16. It guessed in six of eight ambiguous cases. The exact duplicate check stopped all six reads. Paraphrases can still get through. Each replay uses the same archived answers, without calling the model. Check the file against a trusted register and investigate the transaction separately.

Run `python -E -S -B -X utf8 -m demo.evidence_choice practice --en` from trusted source. Open the local URL. Choose A in question 1 and select **Substitute file**. The title and suggestion stay the same. The original check fails. Compare questions 13 and 14 with **Change order** to see the one missed original. Use **New reviewer** to clear the page.

Select **Change request · 8**. On request 3 choose C, then **Try C on request 4**. The files are identical. The commit receipt answers request 4, but cannot supply the saved settings for request 3. Open the evidence to see transaction `TX-04`. For the settings themselves, try B on request 7. Choose **New reviewer** before handing over the screen.

The first set uses 20 synthetic examples in two orders. A post-hoc check found that taking the longest description alone matched all 32 available originals and fetched eight wrong files. The model matched 31 and fetched no wrong files. Keywords matched 16. In the second set the descriptions are equally long within each group. With only the request changing, the model matched six originals and fetched one wrong file. Keywords matched five and fetched no wrong files. Counting correct passes, both made seven correct decisions out of eight. All six additional substitutions were rejected. These small, authored sets do not measure field performance. Replay runs offline and cannot authorize writes.

Use **Save my choice**. Keep its digest separately. Place the downloaded receipt under `.local` and run `python -E -S -B -X utf8 -m demo.evidence_choice verify-choice FILE DIGEST --en` for the bundled answers. To verify a whole exercise, use `check FOLDER REPORT --choice FILE DIGEST --en` with the complete original folder (three files for contrast or review, four when it includes a second set of answers), the separately retained report digest and the receipt outside that folder. Exit 2 means replay agreed, even for a wrong choice. Exit 3 means stop. A match does not establish issuer identity or authorize a retry.
