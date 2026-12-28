# 两版都看见空回执，哪一版会再退一次

有一笔退款超时了。左版先查回执，列表为空，于是查交易状态。右版看到空列表就建议再退一次。复核程序拦住了它。**两版回答以前那张试卷时，答案逐字节相同。** 旧题没有覆盖“只查过回执，尚未查状态”的时刻。

**在同一台电脑上看完两版、查回件、找原步骤**，用[一条命令复核两版](REFUND_RETURNS.md#一条命令复核两版)。已有 `versions` 目录时带上 `--versions` 和指纹即可原样复用。需要分别收取两份程序答复、按来源交接时用下文的分步命令。

## 先看两版选了什么

沿用[第一次运行](REFUND_CASE.md#第一次运行)留下的完整 `case` 目录和另存的 `case_sha256`。在可信源码根目录用带 SQLite 的 CPython 3.11 或 3.12 运行。把 `CASE` 和 `PIN` 换成这两项，路径含空格请加引号。不会重做退款，不用下载依赖或填写密钥。

```sh
python -E -S -B -X utf8 -m demo.refund_relay compare-versions --case CASE PIN --practice
```

看到 `VERSIONS_SAVED`，打开打印的本机地址。保存整个新目录，将最后一行的 `versions_sha256` 存在另一处。退出码 **2** 表示材料已生成或核对完，仍须人工复核。退出码 **3** 表示拒收，先检查原件和独立指纹。

1. 三格原场默认有 9 组条件。先看 B 格第 3 组。两版收齐了工单和事件文件。点第 1 步，两边都选择查回执。再看第 2 步，双方看见的回执数都是 0，状态都还没查。右版提议重发，被拦截。左版继续读取，才有材料确认这笔已回滚。**确认回滚也没有发起新退款的权限。**
2. 选“下一组”，展开“查看这组模拟的交件安排”。这次维护者先交错文件，后来才交对。两版再次走到空回执，另一次重发建议也被拦住。两个位置都来自同一格的不同交件条件。
3. 选“全部”再选 C 格。对照原案的决定和这次实际拿到的内容。当时查不到账，必须停手。后来收到的回执不能补进当时的可见材料。
4. 查某一步的题号，用“看这一版原记录”打开对应一侧。题号只在该侧该轮有效。相同信息可以只出一道题，也可以每次重出。对照会核对完整原卷、每轮补问和回答，再按同一来源、格子和交件条件对齐。

若要一次覆盖每格的 16 种交件条件，加 `--full`。有普通 Python 三格和 [openJiuwen 六格](REFUND_CASE.md#用-openjiuwen-跑六格)时，重复 `--case`，每种来源各一份。加 `--every-step` 可逐次出题。这两个选项都只用于 `--practice`。加 `--json` 可读取摘要、位置目录和独立指纹，`--en` 可切换终端语言。页面可直接选择 English。

## 换成已经收回的两份材料

先按[改变调查顺序](REFUND_TRIAL.md#调查顺序变了怎样接着问)分别取得两份完整的试卷或补问目录。也可以用下面三条命令做对照。把 `LEFT_FOLDER LEFT_PIN` 和 `RIGHT_FOLDER RIGHT_PIN` 换成前两条各自最后输出的目录和指纹。

```sh
python -E -S -B -X utf8 -m demo.refund_relay supplement --case CASE PIN --full --practice operator-first
python -E -S -B -X utf8 -m demo.refund_relay supplement --case CASE PIN --full --practice example-empty-retry
python -E -S -B -X utf8 -m demo.refund_relay compare-versions --case CASE PIN --left LEFT_FOLDER LEFT_PIN --right RIGHT_FOLDER RIGHT_PIN
```

在“先分歧，后重发”里看 B 格第 4 组。两边都缺两份文件，第 1 步只是找的人不同。到了第 4 步，左版查状态，右版建议重发。点“最早分歧”和“右版重发建议”可以来回核对。两次动作之间，两版分别收到了什么，比“有没有分歧”更有用。

| 看到的状态 | 能否交给复查助手 | 先做什么 |
| --- | --- | --- |
| `COMPLETE` | 可逐来源查询最后的提议 | 核对实际行动和拦截原因。两版都同意也可能一起错 |
| `WAITING` | 无整批清单 | 保留已出现的提议。用上一份目录接着补问，不把没答当作停手 |
| `CONFLICT` | 无整批清单 | 同样的可见信息得到矛盾选择。保留冲突的原件，该侧不再推演 |
| `NOT_ALL_PROPOSALS` | 无整批清单 | 至少有一条只做了不合适的查询，被程序终止。没有最终提议可供比较 |

这些测试适用于仅根据当下信息作答的固定规则。相同记录会明确标出，两份相同副本只提供一份证据。不能据此确认答题者身份，也不能把相同问题的一次回答算作多次模型调用。

## 换目录独立复核

接收方用同版本可信代码，按[原案接收规则](REFUND_CASE.md#换人复核)放好完整原案。将整个对照目录放在另一个新位置。请复核人从独立渠道收取两种指纹，先运行下面的命令，再查看页面。多来源时重复原来的全部 `--case`。

```sh
python -E -S -B -X utf8 -m demo.refund_relay compare-versions --case CASE PIN --check COMPARISON COMPARISON_PIN
```

`VERSIONS_VERIFIED` 表示从原案、两侧输入和逐轮回答重新得到了相同的对照记录、页面和查询清单。可以加 `--fresh-tools` 让每次相同验证输入也重新启动工具。核对时不改原件。仅有页面或未写完的目录无法作为交接凭据。双方使用同一个程序重新计算，仍需另行确认材料是谁提供的、是否已交齐。

## 只给助手查询位置

需要把结果交还原案持有人时，按[保存清单和接回风险位置](REFUND_RETURNS.md)使用 `--out`。两份来源单独核对，未交回的部分单列。

复核端先完成上一步。展开“从助手给出的位置回到原案”，核对来源、位置目录和指纹。每个来源单独从 1 开始，三格最多 48 组，六格最多 96 组。连接器每次最多接收 128 组，合计 144 组时必须分别查完。换来源或换一版记录，要重新打开清单。

**在复核方的机器上操作。** 从可信材料取一个完整的 `positions-1` 或 `positions-2` 目录，另取[查询示例](../../community/openjiuwen/examples/review_positions.py)和[重试风险连接器 1.0.1 原包](../../community/openjiuwen/packages/runproof-retry-review-1.0.1.zip)。这两个文件和目录可放在单独的工作目录，脚本不依赖其余 RunProof 源码。用刚才核对过的清单指纹替换 `POSITIONS_PIN`。不需要解压。

```sh
python -I -S -B -X utf8 review_positions.py positions-1 POSITIONS_PIN runproof-retry-review-1.0.1.zip
```

有受检的 `mcp==1.30.0` 环境时，用该环境的 Python 去掉 `-S` 并加 `--mcp`。脚本会启动本机只读工具，经标准输入输出逐页查询，逐条核对详情。没有模型调用。可用同一份清单与 [openJiuwen 工具](../../integrations/openjiuwen/retry_review.py)核对，示例用的是社区公开包的相同版本。

| 输出 | 含义 |
| --- | --- |
| `POSITIONS_CHECKED`，退出码 2 | 有建议与对照不符。保留本次的来源和位置编号，点页面下方对应编号回看原件 |
| `POSITIONS_CHECKED`，退出码 0 | 没发现最终建议与对照不同。仍要检查提前猜中、来件有疑点等情况 |
| `REJECTED`，退出码 3 | 检查独立指纹、五个文件、原包和运行环境。不要沿用旧编号 |

`retry_replies` 指出谁提议重发，`unsupported_replies` 指出谁的建议和对照不同。1 代表左版，2 代表右版。对照来自两种不同的取件策略在这组交件条件下能取得的原件和可核实的结论。拿不齐原件时，对照为停手。两边都提议再退一次时，工具仍会指出双方。

原案、两侧回答和五个查询文件都由复核端保管。给助手的是只读查询入口或必要的位置摘要。这个工具没有打开原案、重发退款或批准操作的入口。**清单只核对最后的建议。** 先猜对回滚也可能因为证据不全而被拦截，过程和人工复核范围以整份对照为准。

## English

For a complete local comparison and independent recheck, use the [single-command workflow](REFUND_RETURNS.md#english).

Keep the entire synthetic case and its independently saved digest. Run the first command above in a trusted checkout. Select **English** on the resulting offline page. In B, case 3, both policies read an empty receipt list. Select step 2. One checks the transaction state. The other proposes a retry, which is blocked. No refund was sent.

Use `--left FOLDER PIN --right FOLDER PIN` for two existing trials or follow-ups with the same sources and delivery conditions. Compare the first split with the retry step. To recheck elsewhere, copy the whole comparison and original cases, obtain their digests separately and use `--check COMPARISON COMPARISON_PIN`. Exit 2 means manual review, 3 means rejection.

Keep all files on the host. For a complete pair, the standalone script above can follow every page and item in the pinned connector. Run it once per source. Replies 1 and 2 mean left and right. An empty queue means the final advice agrees with the reference. Inspect early guesses, blocked actions and file quality separately. The exercise establishes neither identity nor permission to act. [Return the checked positions](REFUND_RETURNS.md#english) to the owner to find unlisted cases that still need review.
