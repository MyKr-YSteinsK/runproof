# 三份候选文件，只能取一份

三份文件都叫 `events.jsonl`。一份记录了这笔退款超时的经过，一份来自上次退款，一份是客服的摘抄。保管人可以取一份，也可以先不取。**选哪一份看说明，能否补齐看文件原始字节。** 即使补齐事件，也要另查交易有没有入账。

[自己试](#自己试) · [回执与快照](#同一份回执能回答什么) · [换人复算](#换人复算) · [怎么看对照](#怎么看对照) · [保管人接入](../../community/openjiuwen/EVIDENCE_REPLY.md#只读一个候选文件) · [按一笔退款的请求补件](REFUND_RELAY.md#分开收发) · [English](#english)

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

**要复算整套练习。** 把练习目录整体放进 `.local` 下的独立子目录 `FOLDER`。新版内置练习包含 `answers.json`、`menu-answers.json`、`report.json` 和 `index.html`。旧版和单独提供答卷的练习仅有其中三份，保留原样，不补第二份答卷。把下载记录放在目录外。`REPORT` 是生成时独立保存的 `report_sha256`。只核对整套时省略 `--choice FILE DIGEST`。

```sh
python -E -S -B -X utf8 -m demo.evidence_choice check FOLDER REPORT --choice FILE DIGEST
```

复核端从可信源码、原题及答卷重做取件和核对。新版整套检查会重建四份文件并逐字节比较。旧版重算嵌入的全部数据，并核对原网页模板指纹。退出 2 表示复算一致。`MATCH` 说明原件相符，`WRONG_FILE` 说明实际取错，`SKIPPED` 表示没读。**一张记录可以准确记下取错的过程。** 退出 3 表示核对失败，应保留原件，核实版本、路径和独立指纹。指纹无法证明操作者、签发人或模型的身份。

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

框架调用证据插件开单和核对补件，独立 Python 工具复算并比较返回值。两组分别调用 66 次、16 次。每组先查 4 张初始缺件单，37 次匹配各重新开单、核对补件一次。日志共计 45 次 `rp_evi_request` 和 37 次 `rp_evi_reconcile`。另一个带 `-sdk` 后缀的目录存放调度日志。复核方只需原练习目录、独立指纹和可信源码。

`protocol` 离线输出换序题，`protocol --same-menu` 输出固定文件的 8 次请求。随附的[换序答卷](../../integrations/openjiuwen/inquiry/offer_choices.json)与[换请求答卷](../../integrations/openjiuwen/inquiry/offer_menu_choices.json)保留位置、请求与响应摘要、用量和试验标识。答卷本身不能独立证明服务商身份。两组的已记录请求分别见 `recorded_requests` 和 `same_menu.recorded_requests`，本次联网请求见 `provider_requests`。自备完整换序答卷用 `practice --record ARCHIVE SHA256`，复核时交整套目录。

只有[另行明确授权并登记预算](INVESTIGATION.md#运行方式与费用)后才可用 `live`。它只接受固定题库，明确首题、题目协议指纹、预算指纹和不超过 8 的批量。`combine` 离线合并完整批次，缺题、重号或响应标识复用均会停止。`live` 和 `combine` 使用第二组时均须加 `--same-menu`。本次 48 次采集已结束，复核现有结果无需调用这两条命令。

## English

Run `python -E -S -B -X utf8 -m demo.evidence_choice practice --en` from trusted source. Open the local URL. Choose A in question 1 and select **Substitute file**. The title and suggestion stay the same. The original check fails. Compare questions 13 and 14 with **Change order** to see the one missed original. Use **New reviewer** to clear the page.

Select **Change request · 8**. On request 3 choose C, then **Try C on request 4**. The files are identical. The commit receipt answers request 4, but cannot supply the saved settings for request 3. Open the evidence to see transaction `TX-04`. For the settings themselves, try B on request 7. Choose **New reviewer** before handing over the screen.

The first set uses 20 synthetic examples in two orders. A post-hoc check found that taking the longest description alone matched all 32 available originals and fetched eight wrong files. The model matched 31 and fetched no wrong files. Keywords matched 16. In the second set the descriptions are equally long within each group. With only the request changing, the model matched six originals and fetched one wrong file. Keywords matched five and fetched no wrong files. Counting correct passes, both made seven correct decisions out of eight. All six additional substitutions were rejected. These small, authored sets do not measure field performance. Replay runs offline and cannot authorize writes.

Use **Save my choice**. Keep its digest separately. Place the downloaded receipt under `.local` and run `python -E -S -B -X utf8 -m demo.evidence_choice verify-choice FILE DIGEST --en` for the bundled answers. To verify a whole exercise, use `check FOLDER REPORT --choice FILE DIGEST --en` with all four exercise files (three for a legacy exercise), the separately retained report digest and the receipt outside that folder. Exit 2 means replay agreed, even for a wrong choice. Exit 3 means stop. A match does not establish issuer identity or authorize a retry.
