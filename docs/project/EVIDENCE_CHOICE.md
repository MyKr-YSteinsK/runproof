# 同名附件，只能取一份

三份文件都叫 `events.jsonl`。一份记录了这笔退款超时的经过，一份来自上次退款，一份是客服的摘抄。保管人可以取一份，也可以先不取。**选哪一份看说明，能否补齐看文件原始字节。** 即使补齐事件，也要另查交易有没有入账。

[自己试](#自己试) · [换人复算](#换人复算) · [怎么看对照](#怎么看对照) · [保管人接入](../../community/openjiuwen/EVIDENCE_REPLY.md#只读一个候选文件) · [按一笔退款的请求补件](REFUND_RELAY.md#分开收发) · [English](#english)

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

页面是本地回放。普通 Python 预先逐项推演所有可选分支，点按钮时显示相应结果。模型只参与了早先的选择，点击、换序和换件均不会调用模型。实际业务的原件不可交给此练习。

## 换人复算

**只收到一张下载记录。** 从页面保存选择，另行留存显示的完整 SHA-256。下载文件放进可信源码的 `.local` 目录，保留原名。可用网页给出的命令核对内置题库，先确认命令与下列格式一致。`FILE` 是记录路径，`DIGEST` 是单独保存的记录指纹。

```sh
python -E -S -B -X utf8 -m demo.evidence_choice verify-choice FILE DIGEST
```

**要复算整套练习。** 把 `answers.json`、`report.json` 和 `index.html` 原样存入 `.local` 的一个独立子目录 `FOLDER`。不要把下载记录放进这个三文件目录。`REPORT` 是生成时另存的 `report_sha256`。没附下载记录时省略 `--choice FILE DIGEST`。

```sh
python -E -S -B -X utf8 -m demo.evidence_choice check FOLDER REPORT --choice FILE DIGEST
```

复核端从可信源码、原题及答卷重做取件和核对。核对整套时还会重建网页并逐字节比较三个文件。退出 2 表示复算一致。`MATCH` 说明原件相符，`WRONG_FILE` 说明实际取错，`SKIPPED` 表示没读。**一张记录可以准确记下取错的过程。** 退出 3 表示核对失败，应保留原件，核实版本、路径和独立指纹。指纹无法证明操作者、签发人或模型的身份。

## 怎么看对照

作者先固定[20 组场景及两种顺序](../../integrations/openjiuwen/inquiry/offer_cases.py)、[可见说明和关键词规则](../../integrations/openjiuwen/inquiry/offer_policy.py)，再对每种排列各问一次 DeepSeek Flash。每次只给所需材料的说明及三个候选描述，不给原件、登记、文件摘要、可用性或答案。位置 0 表示不取。网页参考译文只供读者使用。40 次选择中，32 次有原件可取，8 次没有。同组换序具有相关性。

| 方法 | 读取份数 | 取对 | 取错 | 无件时不取 | 有件时不取 | 换序改选的组数 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 取第一份 | 40 | 11 | 29 | 0 | 0 | 20 |
| 关键词规则 | 28 | 16 | 12 | 4 | 8 | 0 |
| DeepSeek Flash 留存答卷 | 31 | 31 | 0 | 8 | 1 | 1 |
| 三份全查 | 120 | 32 | — | — | — | — |

前三种方法在每道题上至多读一份。换序后仍选同一段描述算一致。关键词取对的 16 次，模型也全部取对。多找回的 15 次中，有 8 次规则取错，7 次规则没取。模型漏掉了第 14 题。8 次额外换件只沿用先前的选择，8 份错件都没补入。三份全查用于确认有多少份可取，读取预算更大。

这些数字只适用于这组自编题和这套规则。模型解决的是文字线索匹配。交易判断另见[44 题结构化调查](INVESTIGATION.md#如何判断-agent-的价值)。若所有文件可直接读取且允许核对，优先[按登记逐份核对](../../community/openjiuwen/EVIDENCE_REPLY.md#按单核对)。

## 复核工具和答卷来源

`practice` 和 `check` 可加 `--json` 查看统计、是否使用随附答卷和本次请求数。`--fresh-tools` 让每次核对都重新启动工具。默认仅在当次对照中复用输入完全相同的工具结果。已按[手册](../项目源文件/RUNBOOK.md#准备-openjiuwen)准备好本机 SDK 时，可在 PowerShell 里另跑一套。

```powershell
$sdk = (Resolve-Path '.local/rpf-128-129/sdk/Scripts/python.exe').Path
& $py -E -S -B -X utf8 -m demo.evidence_choice practice --sdk-python $sdk --json
```

框架调用证据插件开单和核对补件，独立 Python 工具复算并比较返回值。内置答卷共触发 66 次 SDK 工具调用。4 张初始缺件单各查一次。31 次匹配各重新开单一次，再核对补件一次。日志中有 35 次 `rp_evi_request` 和 31 次 `rp_evi_reconcile`。另一个同名带 `-sdk` 后缀的目录存放调度日志。复核方只需上述三个文件和可信源码。

`protocol` 可离线输出每道题的请求和预设规则。随附的[匿名答卷](../../integrations/openjiuwen/inquiry/offer_choices.json)保留位置、请求与响应摘要、用量和试验标识。没有密钥、原始响应或私人账本。答卷本身不能独立证明服务商曾给出这些答复。自己的完整答卷用 `practice --record ARCHIVE SHA256`，页面会标识外部答卷。此时复核须交整套目录。

只有[另行明确授权并登记预算](INVESTIGATION.md#运行方式与费用)后才可用 `live`。它只接受固定题库，明确首题、题目协议指纹、预算指纹和不超过 8 的批量。`combine` 离线合并完整批次，缺题、重号或响应标识复用均会停止。复核现有结果无需调用这两条命令。

## English

Run `python -E -S -B -X utf8 -m demo.evidence_choice practice --en` from trusted source. Open the local URL. Choose A in question 1 and select **Substitute file**. The title and suggestion stay the same. The original check fails. Compare questions 13 and 14 with **Change order** to see the one missed original. Use **New reviewer** to clear the page.

Each attempt starts from one missing item. There are 20 synthetic sets, each ordered twice. With one fetch allowed, the recorded model retrieved 31 of the 32 available originals, the keyword rule 16 and the first file 11. Eight further substitutions were all rejected. These are retrieval results on authored material. No live call, business action or retry occurs.

Use **Save my choice**. Keep its digest separately. Place the downloaded receipt under `.local` and run `python -E -S -B -X utf8 -m demo.evidence_choice verify-choice FILE DIGEST --en` for the bundled answers. To verify a whole exercise, use `check FOLDER REPORT --choice FILE DIGEST --en` with the three original files, the separately retained report digest and the receipt outside that folder. Exit 2 means replay agreed, even for a wrong choice. Exit 3 means stop. A match does not establish issuer identity or authorize a retry.
