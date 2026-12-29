# 六份同名文件，只能打开一份

[English](#english) · [已有归档登记](#已有归档登记) · [自己回答](#自己回答) · [换人复核](#换人复核) · [接入其他程序](../../community/openjiuwen/EVIDENCE_REPLY.md#先问再取)

店铺横幅原来是蓝色。把它改成绿色时，保存回执丢了。现在又是蓝色。**上一次保存失败了，还是后来有人又改过？** 保管人手上有六份名为 `snapshot.json` 的导出。能先问申请人两次，只能打开一份。

在可信源码根目录运行一次。需要带 SQLite 的 CPython 3.11 或 3.12。无需安装框架、设置密钥或启动服务。

```sh
python -E -S -B -X utf8 -m demo.clarify start
```

打开打印的文件地址。先点 **窗口** 看另一种问法，再点 **看渠道答复**。线上三份都在 A 窗口，问窗口分不出，问上午、下午还是晚间才有用。门店三份都在上午，反过来要问窗口。

第二次答复是下午。保管人取第 2 份，比对原登记和文件内容。原回执与版本历史都确认第 2 版改成绿色，第 3 版又改回蓝色。**第一次保存成功过。** 当前颜色单独回答不了这个问题。

## 已有归档登记

归档人在保存导出件时，记下了位置和文件指纹。现在只知道缺件的指纹，未必记得在哪个窗口办理。先试一次有登记的情况。

```sh
python -E -S -B -X utf8 -m demo.clarify start --lookup
```

在页面上选一份，再揭开登记。你的选择只供对照，不触发读取。保管人用申请上的指纹去查许可范围内的位置，唯一命中才取一份。再比对**申请、归档、实际文件**，最后回查版本历史。保管人这一环能免去提问，前提是归档时已经保存可核实的记录。没有这样的记录时，请按上面的提问流程判断能否继续，不要靠打开每个文件补建索引。

用刚才的原案目录 `DESK` 和原案 SHA-256 `PIN` 复试。每行单独运行，不会重新保存横幅。

```sh
python -E -S -B -X utf8 -m demo.clarify reuse DESK PIN --lookup --rotate 2
python -E -S -B -X utf8 -m demo.clarify reuse DESK PIN --lookup duplicate
python -E -S -B -X utf8 -m demo.clarify reuse DESK PIN --lookup --condition substituted
```

默认第 2 笔换序后排到第 6 行，仍能核实同一次保存。第二行故意让两处登记的指纹相同，第三行在定位后给错文件。这两次都要停，但只有最后一次打开了文件。另可把 `duplicate` 改为 `missing`（许可清单有一行缺登记）、`restricted`（原件在许可范围外）或 `absent`（登记里没有这个指纹）。这些是隔离的合成对照，均不改原案。查登记时不搭配提问次数或答复条件。

换成 `start --domain refund --lookup`。第 3 笔的三项指纹都相同，但在决定是否重发时仍查不到交易状态。**找对了哪一份文件和能否确认钱已退回，要分别回答。** 沿用[换人复核](#换人复核)的命令。若你只持有补件单，改用[保管人接口](../../community/openjiuwen/EVIDENCE_REPLY.md#按登记取一份)。

[九笔对照](STAGE_CLOSEOUT.md#归档时多记一项能少读几份)中人工按同一登记给出位置和自动查表的结果相同。openJiuwen 可复核申请、收件和业务，目录查找是保管人本地的精确比对。

## 自己回答

复制终端最后一条含 `reuse` 的命令。终端给你一张申请人提示，只有提交的答复才进入提问流程。按序号作答，或输入 `?` 表示不知道、`!` 表示拒绝、`0` 表示都不符合。拒绝后不会再问。不知道时仍可能改问另一项。答错指向别人的文件时，登记检查会把它挡下，不会再打开第二份。

沿用原目录和当时另存的完整摘要。下面的 `DESK` 和 `PIN` 分别替换为终端的原案目录和它的 SHA-256。含空格的路径要加引号。每次 `reuse` 是一次新的合成取件练习，沿用原业务记录。一次限读取件的上限不跨练习累计。

```sh
python -E -S -B -X utf8 -m demo.clarify reuse DESK PIN --turn 5 --rotate 2
python -E -S -B -X utf8 -m demo.clarify reuse DESK PIN --condition substituted
python -E -S -B -X utf8 -m demo.clarify reuse DESK PIN --condition refused
```

| 只改一项 | 观察结果 |
| --- | --- |
| `--turn 5` | 门店回答后改问窗口，B 窗口能分清第 5 份。再加 `--rotate 2` 把前两行移到末尾，取第 3 行，仍是同一份原件。 |
| `--limit 1` | 默认申请只剩一次机会，先问窗口。A 有四份，不取。 |
| `--limit 0` 或 `--condition identical` | 没有机会或没有可区分的线索。不问、不取。 |
| `--condition unavailable` | 渠道暂时不清楚。改问窗口，默认申请仍分不清。换第 5 笔可分清。 |
| `--condition refused` 或 `--condition conflict` | 明确拒绝或答复与目录冲突，均不取件。 |
| `--condition substituted` | 依线索能定位，但实际递来相邻一笔的文件。取一次，核验不符，原件仍缺。 |

## 如果换成退款

新建三笔本机合成退款时运行下列命令。默认查看第 3 笔。

```sh
python -E -S -B -X utf8 -m demo.clarify start --domain refund
```

**取件匹配，退出码仍为 2。** 第 3 笔缺的事件文件补齐了，但决策时查不到交易状态。事后回执不改变当时应转人工的结论。复制对应的 `reuse` 命令，去掉 `--condition interactive`，把 `--turn 3` 改成 `--turn 1` 或 `--turn 2`，分别核对已入账和已回滚。所有路径都不授权重发。

已有 [refund_case 的原案目录](REFUND_CASE.md) 和它的独立摘要时，直接导入，不必再建交易。三格或六格都可用。六格按 A、B、C 的跟随策略和 A、B、C 的固定顺序排列。

```sh
python -E -S -B -X utf8 -m demo.clarify start --case CASE CASE_PIN --turn 3
```

## 换人复核

1. 保存终端打印的两个 SHA-256。前一个固定原案目录中的登记，后一个固定本次记录。通过独立可信的渠道确认预期值。摘要本身无法证明是谁提供的材料。
2. 点 **下载取件记录**，得到原始 `report.json` 的完整字节。在接收人同一版本源码根下的 `.local/rpf-128-129/` 内建一个新目录，把下载件和完整的 `desk` 目录一起复制进去。退款原案必须保留在这个范围内。下载件没有业务原文，单独拿到它无法重查原件。 配置原案的每份 `case.json` 都登记了 `initial.txt` 与 `capture.txt`。只复制 JSON 会报 `MISSING_CASE_FILE`，需向原持有人取回完整目录，不能自行补写。
3. 在接收端用记录摘要 `REPORT_PIN` 复核。核对输出中的原案摘要也与第 1 步一致。想一起查页面时，把整个 `record` 目录交过去，命令中的文件名改成目录路径。不必重新运行 `start`。

```sh
python -E -S -B -X utf8 -m demo.clarify check RECORD.json REPORT_PIN --desk DESK
```

退出 0 表示核实了原业务结果。退出 2 表示记录有效，仍需人工核查。退出 3 表示输入或复核有问题，不能采用结论。若输入中断，保留原目录，按提示 `reuse`。每条命令都可加 `--en`。自动化用 `--json`，与英文输出和交互答题分开使用。

**如何计算读取次数。** 只有新建示例才会在隔离目录里创建合成业务。配置保存使用本机 SQLite 和 ConfigCenter 证据格式。归档标签是人为设置的练习线索。提问端只能看分类表和已经给出的答复。保管人在一次练习中最多按位置取一份，这一项记作 `candidate_reads`。受信程序另行核对原始业务材料。配置选件会查该笔原案，独立复算会查六笔和全部保管快照。退款比较必须核对全部三格或六格。`sources_checked` 统计这部分的原案数。打开 HTML 只回放保存的步骤。

## 问法之间的差距

假设申请对应表里某一行，所有回答完整、如实。把每行都当一次目标，数一数有多少行能靠答复被唯一定位。固定问法可提前从同一张表选最有利的组合。按回答调整时，先找出能分清最多行的问法，同分时优先缩小最难的一组，再比较全部情形所需的总提问次数，最后采用原列顺序。没有任何机会分清时停手。

| 最多问几次 | 六份固定问法 | 六份按回答调整 | 三份退款固定问法 | 三份退款按回答调整 |
| --- | --- | --- | --- | --- |
| 0 | 0/6 | 0/6 | 0/3 | 0/3 |
| 1 | 2/6 | 2/6 | 1/3 | 1/3 |
| 2 | 4/6 | 6/6 | 3/3 | 3/3 |

六份里最佳固定组合是窗口和时段。线上 A 窗口上午与门店 A 窗口上午仍然撞在一起。只有能依据渠道改换第二问时，才多分清两份。三份退款的两种问法没有差距。若六行线索完全相同，两种方法最多问两次也都只能得 0/6。以上是目录可区分性，不能据此估计真实取件成功率或模型能力。

## 如果把上午记成下午

在配置第 2 笔的 `reuse` 命令中使用 `--condition interactive`。依次选 1 和 1，故意把下午答成上午。会打开第 1 份，原登记拦住了它。这一次读取已经消耗，不能继续试第 2 份。

把每一行依次当成目标，每次只把一列换成同列另一种已有值。配置表得到 30 种变体，退款表得到 6 种。13 次改的是未被问到的列，仍然取对。23 次错在实际回答的字段，全部取错，均未被接纳。这里区分**打开错件**和**采用错件**。这些人为变体没有提供错误发生的真实概率。可以运行以下对照。

```sh
python -E -S -B -X utf8 -m unittest -v ci.test_evidence_reply.ReplyTests.test_clarify_a_misremembered_category_never_admits_the_wrong_file
```

## 用 openJiuwen 再核一次

按[已验证环境](REFUND_CASE.md#用-openjiuwen-跑六格)准备 0.1.21。给上面的 `check` 命令追加 `--sdk-python "已核对的虚拟环境中 python.exe 的绝对路径" --json`。核对输出里的 `sdk_calls`。普通 Python 和框架要复算出同一份记录。另加 `--fresh-tools` 可禁用本次核查内相同输入的离线工具结果复用。

openJiuwen 的 ReActAgent 用离线策略调度两个工具。`rp_evi_compare` 比较已有线索，`rp_evi_ask` 只发起当前获准的问题。外部控制程序逐轮核对步骤和答复，最后由保管人读文件，证据工具和业务调查再核实结果。全程不请求云端模型。SDK 审计单独保存，生成的记录可以在无 SDK 环境复查。

## English

From the trusted source root with CPython 3.11 or 3.12 and SQLite, run once.

```sh
python -E -S -B -X utf8 -m demo.clarify start --en
```

Open the printed URL. The banner is blue again. Did the attempt to save green fail? With six identical filenames and one permitted read, ask which channel handled the request. Online entries all use station A, so ask about time. Store entries all arrived in the morning, so ask about the station. Follow the recorded answers. The original receipt confirms green at version 2. Version 3 restored blue.

Run the printed `reuse` command to answer the questions yourself. Enter `?` for unknown, `!` to decline or `0` if no option fits. Replace `interactive` with `substituted` to test a file swap. There is no second read. The six-row exercise isolates 6 positions with adaptive questions and 4 with the best fixed pair under complete and accurate replies. Both policies separate all three in the refund example. These numbers describe synthetic tags.

Use `start --domain refund --en` for three fresh synthetic refunds or `start --case CASE CASE_PIN --en` to import an existing comparison without issuing a transaction. In case 3 the file matches, yet the original state was unknown. Keep the hold. Evidence found after the decision cannot change what was known then.

To recheck elsewhere, copy the downloaded JSON and the complete desk into a new directory under `.local/rpf-128-129/` in the same source revision. Run `python -E -S -B -X utf8 -m demo.clarify check RECORD.json REPORT_PIN --desk DESK --en`. Use the independently retained record digest and compare the printed desk digest to your copy. Supply the entire record directory to check the page too. Exit 0 confirms the original outcome, 2 calls for human review and 3 stops on invalid inputs or failed verification. The custodian handles at most one candidate per exercise. A separate reviewer checks the full inventory. No result authorizes a write.

### When a deposit index exists

Try `python -E -S -B -X utf8 -m demo.clarify start --lookup --en`. Make a guess, reveal the permitted location, then compare the request digest, the archive entry and the retrieved bytes. Your guess is local to the page. The custodian only retrieves a unique match and asks no questions. The host must already have the deposit records and an independent way to authenticate them.

Use `reuse DESK PIN --lookup duplicate --en` to see two matching locations and zero reads. Try `reuse DESK PIN --lookup --condition substituted --en` for one wrong read and no acceptance. Other controls are `missing` for an incomplete index, `restricted` for a record outside the grant and `absent` for an unlisted digest. With `start --domain refund --lookup --en`, case 3 stays on hold even when all three digests agree. Use the same `check` command above on a fresh copy. See the [custodian example](../../community/openjiuwen/EVIDENCE_REPLY.md#english) for use without a full case.
