# 从上一班查到的那一步继续

同事查到退款回执有 0 条就要交班。**0 条回执还不能证明交易已回滚。** 接手人先核对交易状态。若状态也支持回滚，再提出判断。若仍查不清，保留记录转人工。全程用合成原案，不会再次发起退款。

## 交给能看原件的同事

使用同一版本的可信 RunProof 源码和带 SQLite 的 CPython 3.11 或 3.12。在仓库根目录运行。以下大写参数要换成实际路径或完整的 SHA-256 指纹。路径含空格时加双引号。把来件放在仓库的 `.local/` 下，分别保存，指纹从另一条可信渠道取得。

**收到交班文件就从这里开始。** 将 `FILE` 换成交班 JSON，`T_PIN` 换成交班人单独给你的指纹。

```sh
python -E -S -B -X utf8 -m demo.refund_walk receive FILE T_PIN
```

核对通过后，打开命令打印的第一个地址 `resume.html`。确认题号、步数和标着“交班前”的材料。未结束时可以自己选或交给原练习的程序一步。结束后，另一个地址指向这笔请求的原调查。先看请求号、当时的提议和拦截，再看后来取得的原件。重置会另起一轮，离开页面前先下载进度并另存指纹。

**第一次交出这笔调查**，从[退款练习](REFUND_WALK.md#接手同一份练习)保留原案、练习和下载记录。依次填入原案目录与指纹、练习目录与指纹、记录文件与下载时显示的指纹。

```sh
python -E -S -B -X utf8 -m demo.refund_walk send --case CASE C_PIN --walk WALK W_PIN --progress RECORD R_PIN
```

把打印的一个文件交给同事，另传指纹。它包含整场合成原件、答复和进度，最大 4 MiB。接收端用本地代码重新生成调查和练习，逐项核对文件清单、字节和步骤。若文件或版本不符，保留原件，找交班人核对。旧的[整目录核验](REFUND_WALK.md#接手同一份练习)仍可使用。

## 只传后续进度

双方已有同一份交班文件时，再发一份新下载的记录 `NEWER`，另传记录指纹 `N_PIN`。接收人沿用先前的 `FILE` 和 `T_PIN`。

```sh
python -E -S -B -X utf8 -m demo.refund_walk receive FILE T_PIN --progress NEWER N_PIN
```

新记录必须保留同一题的每一步及其选择来源，并至少多走一步。改了旧动作、把程序选择改成自己选、换题、从终点继续都会被拒收。命令最后给出更新后的 `transfer.json` 和指纹。下一次交接改用这一对。两人从同一个起点各走一步可能得到不同分支，别用文件日期猜哪一份有效。

## 两份进度从哪里分开

**只有两份交班包**，将两个 `transfer.json` 和各自独立留存的指纹交给下面的命令。无需先执行 `receive`。

```sh
python -E -S -B -X utf8 -m demo.refund_walk compare-transfers --left LEFT_FILE L_PIN --right RIGHT_FILE R_PIN
```

程序核对两份包和所带原件，确认原案、练习和相同的材料，再用一份经复核的原案分别复算两条进度。原包保持原样，命令不会留下新的接班目录。两份包必须来自同一练习的同一题。

想复查工具复用会不会影响结果，可在上面的命令末尾加 `--fresh-tools`。本机用同一对六格交班包复算，默认核对 1,109 次，其中 110 次启动工具，999 次复用本次已核对的相同结果。加参数后串行启动 1,109 次，得到同一份判断。两种方式都不请求退款。

在 Windows、CPython 3.12.13 下，旧版与新版交替先跑，各用默认模式跑 5 次。耗时中位数从 17.16 秒降至 10.52 秒。另测交换左右、进度一长一短，两版输出也逐字节相同。换原案、换题、单边或双边替换原件、改写结论这五种情况均停止复核。耗时只代表这台机器和这组输入。[本机记录位置](../项目源文件/HANDOFF_INDEX.md#一次取件和交接)

**已拿到原案和练习目录**，用下列命令。把两人从该题下载的进度及指纹分别放在 `--left` 和 `--right`。

```sh
python -E -S -B -X utf8 -m demo.refund_walk compare --case CASE C_PIN --walk WALK W_PIN --left LEFT L_PIN --right RIGHT R_PIN
```

同一笔退款，两人先查到 0 条回执。一人继续查交易状态，另一人提议重发。结果把第 2 步标为第一次不同动作，并展示这一步之前双方都知道什么。较短的一份只走过共同步骤时，结果提示进度长短。动作相同但选择来源不同，会另行指出。保留两份原始记录，由人工决定下一步。程序不写回记录、不重发退款。

发生动作分歧时，`first_action_difference.next_check` 只根据分歧前已见的材料建议下一步。上例建议查交易状态。若尚缺原件，先向对应保管人索取。收到拒绝、无法提供、次数已尽、关键读数不可用或状态属于另一笔时，停手复核。已经读完两项则回看原始读数。建议不会使用后来交到的文件，也不会自动选择一方。保管人若有多份同名文件，可以[只读一份](../../community/openjiuwen/EVIDENCE_REPLY.md#只读一个候选文件)。

看到 `WALK_COMPARED` 和退出码 `2` 表示两份记录都已复算。加 `--json` 可取两边的步骤数、处置、首处差异与当时的证据。换题、换练习、指纹不符或复算失败时退出 `3`。同一题的两份记录可以来自任何两次保存。文件时间和步骤长短不能证明哪份应当采用。

## 只请外部程序看当前一步

未结束时，接收命令还会给出 `question.json` 和指纹。**只交出这一问。** 原案、交班文件、整套练习和页面都留在复核人手里。

在单独的空目录放入这一问和 [refund_trial.mjs](../../community/openjiuwen/examples/refund_trial.mjs)、[refund_consult.mjs](../../community/openjiuwen/examples/refund_consult.mjs)、[inquiry_turn.mjs](../../community/openjiuwen/examples/inquiry_turn.mjs)。用 Node.js 24 运行，将 `Q_PIN` 换成题目指纹。

```sh
node refund_trial.mjs question.json Q_PIN reply.json
```

把 `reply.json` 交回，另传输出的 `replies_sha256`。接收人用**出这道题时**保存的交班文件和指纹核对。将 `REPLY` 换成收到的答复路径，`A_PIN` 换成答复指纹。

```sh
python -E -S -B -X utf8 -m demo.refund_walk receive FILE T_PIN --answer REPLY A_PIN
```

外部建议显示在接班提示中，不会自动记为一步。选择“请程序走一步”使用的是原练习的答复。选择具体动作会记作手动选择。若已向前走了一步，就用新问题重新征询。旧答复不能套用。也可用[本地 openJiuwen 工作流](REFUND_TRIAL.md)答这一问。

## 怎样读结果

| 退出码 | 接下来做什么 |
| --- | --- |
| `0` | 记录核对通过，本次练习结束，按请求号复查原案。 |
| `2` | 文件可用。若没查完，接着查。若已停手，保全记录转人工。 |
| `3` | 本次核对停止。先查文件、指纹、步骤或目录提示。不要重发退款。 |

默认输出到新位置。指定 `--out` 时，发送端填写 `.local/` 内一个尚不存在的文件名，父目录需已存在。接收端填写 `.local/rpf-128-129/` 下一层尚不存在的目录。加 `--json` 可取机器可读回执。指纹只能核对字节。签发人、最新版本、交件是否齐全和真实支付结果仍需各自的依据。

## English

When actions diverge, `first_action_difference.next_check` suggests a single read or a stop using only the evidence visible before the split. An empty list of receipts still calls for a state check. This suggestion changes neither record.

Use trusted source at the same revision and CPython 3.11 or 3.12 with SQLite. Keep incoming files under `.local/` and obtain the digests separately. The sender runs `send` above with the original case, practice folder and downloaded record. A trusted reviewer needs just the resulting file and digest. Run `python -E -S -B -X utf8 -m demo.refund_walk receive FILE T_PIN --en` and open the first printed URL. Check the restored steps and save the next record before leaving.

If both reviewers already have the file, add `--progress NEWER N_PIN` for a strict continuation. Keep the updated transfer and its digest. To ask for one opinion share only `question.json` and its digest. Run the Node.js example above, then add `--answer REPLY A_PIN` to the matching receive command. The suggestion never changes the record. Exit 0 means a completed exercise, 2 means unfinished work or manual review, and 3 means verification stopped. This is synthetic practice. A digest cannot prove identity, freshness or a real refund.

To compare two saved records from the same round, use [the compare command above](#两份进度从哪里分开) with `--en`. It replays both records and separately reports the first different action and any earlier change in selection source. At each reported step it shows what both reviewers knew before choosing. After `WALK_COMPARED` and exit 2, keep both records for human review. Exit 3 means the inputs did not pass verification.

With only two transfer files, use `compare-transfers --left LEFT_FILE L_PIN --right RIGHT_FILE R_PIN --en`. It checks both files before sharing a reconstruction. It leaves the originals in place and produces no persistent handover folder. Append `--fresh-tools` to run every check sequentially without reusing tool replies. This does not retry a refund.
