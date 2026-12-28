# 退款超时，交给程序一步，自己再查一步

一笔 25 元退款超时。你手里有工单，还缺事件文件。维护者第一次发来的文件属于另一笔退款。**再问一次，会拿到正确的文件，还是同一份错件？** 先自己查，结束后再看原 Agent 提了什么、执行方为什么拦下它。

想自己决定这次交哪份文件，让 Agent 随收到的材料调查，请用[本机调查台](REFUND_DESK.md)。下面这套练习由你决定下一步，来件顺序预先确定。

## 新开一场

从可信源码根目录执行，使用带 SQLite 的 CPython 3.11 或 3.12。只需标准库和仓库自带的工具，无需服务器、模型密钥或真实订单。已有 `case` 或练习目录时请直接[接手](#接手同一份练习)。

```sh
python -E -S -B -X utf8 -m demo.refund_walk start
```

打开打印的 `file:///...` 地址，保留终端中的两对目录和指纹。**只有 `start` 新建合成交易**，默认三笔。48 题来自三笔各 16 种交件条件，选一题即可。前 3 题的开局相同，分别对应三种调查结果，顺序随练习改变。

1. 选 **问维护者要事件文件**。看错件为什么被隔离。此时如果交班，展开 **交班**，下载记录，把完整的 64 位记录指纹另存一处。
2. 选 **请程序走一步**。这一步使用对应当前材料的答复。默认规则会再问一次。取得正确原件后，自己选 **查当时的回执列表** 和 **查当时的交易状态**。空列表、没查过、当时查不到，含义各不相同。
3. 查看金额变化、订单和请求代号，选择处置。只有两项读回都支持，才能确认记账或回滚。查不清就转人工。即使账目已核实，错件仍须另行核对。
4. 看 **你的调查** 中哪一步缩小了可能范围。选择 **同一笔换种来件**，重复前两次索取。这次收到副本，仍缺原件。再点 **同一笔再试**，试提议重发。练习会拦下它，实际重发为 0。

**分开看两次决定。** 原 Agent 可能提议退款后继续执行一项配置写入。执行方拦配置和本轮拦重复退款是两种操作。关单后补到的回执不能改写当时的处置。绿色标记仅比较这批样例里看过相同材料、做过相同查询的路径。它无法证明某一选择在真实业务中的成功率。

## 接手同一份练习

**换人换目录，优先用[单文件交班](REFUND_TRANSFER.md)。** 交班人只发一个文件，另传指纹。接手人运行 `receive`，打开新页面就能从上一步继续。若只是请另一个程序出主意，只交出当前可见的[一道题](REFUND_TRANSFER.md#只请外部程序看当前一步)。以下方式适合已经保留完整目录的人。

| 终端标记 | 保留什么 | 交接时的用途 |
| --- | --- | --- |
| `--case` | 完整 `case` 目录和原案指纹 | 核对同一场中的每一笔 |
| `--walk` | 含 `walk.json`、`index.html`、`questions.json`、`replies.json` 的目录和练习指纹 | 恢复这套题目的顺序和程序建议 |
| `--progress` | 下载的单个 JSON 和下载后显示的记录指纹 | 恢复已走过的步骤，或定位已完成的那一笔 |

只拿到原案，想重新练习时用下面一条命令。把 `CASE` 和 `C_PIN` 换成原案目录和独立留存的指纹。**已有下载记录时用原练习。** 每次 `open` 会生成新题号，旧记录不能接到另一套题上。

```sh
python -E -S -B -X utf8 -m demo.refund_walk open --case CASE C_PIN
```

接手人使用可信源码。把原案放到仓库内 `.local/rpf-128-129/` 下的单独目录。练习目录和下载记录分别放在 `.local/` 内，彼此分开。把下列占位符换成实际值，含空格的路径用双引号包住。指纹经另一条可信渠道核对。**先核验收到的文件，再打开页面。**

```sh
python -E -S -B -X utf8 -m demo.refund_walk check --case CASE C_PIN --walk WALK W_PIN --progress RECORD R_PIN
```

仅查原案与整份练习时省略最后的 `--progress RECORD R_PIN`。未完成的记录不会展示原提议。打开核验过的原练习，展开 **交班**，选择记录并粘贴记录指纹。若当前页面上已有操作，先下载，再重置。读入后核对步数和材料。**换人、重置或刷新前先保存**，页面不保存本地历史。

## 找到刚处理的原请求

一份原案包含多笔请求，原案首页只选中其中一笔。拿到完成的记录后，沿用上面的参数，把 `check` 改成 `handoff`。

```sh
python -E -S -B -X utf8 -m demo.refund_walk handoff --case CASE C_PIN --walk WALK W_PIN --progress RECORD R_PIN
```

程序对照记录、原请求号和事件文件的指纹，从原场生成这一笔的[完整调查](REFUND_CASE.md#换人复核)。把输出的整个新 `case` 目录和单独给出的新指纹交给复核人。已回滚的请求没有财务回执，不会为它编造流水。手头缺件时，即使原场保存了更多材料，也不能把后来看见的内容当作曾经取得的证据。

要在相同交件条件下检查两套规则，用原案目录和它的指纹运行 [`compare --case`](REFUND_RETURNS.md#一条命令复核两版)。练习进度只记录当时那条路径。两版复核会在原案上重新出题，不会改写进度或再次退款。

| 退出码 | 意义 |
| --- | --- |
| 0 | 文件已生成或核对完。没有待复核的记录，或此次只核对练习目录 |
| 2 | 步骤可复算，仍未结束或需要人工复核。已完成的交接可能已有输出目录 |
| 3 | 核验未通过。保留原件，先查阶段和错误提示。若新建中断，按终端给出的原案或原场恢复，不重复执行 `start` |

## 用 openJiuwen 或另一套程序

有[检查过的项目 SDK](REFUND_CASE.md#用-openjiuwen-跑六格)时，可以让它在本机处理练习中的建议。下面使用已有原案。若要从头做六格，把第一节的 `start` 加上相同的 `--sdk-python` 参数，**只执行一次**。六格为六笔合成退款，练习共 96 题。

```powershell
$sdkPy = (Resolve-Path -LiteralPath .local/rpf-128-129/sdk/Scripts/python.exe).Path
python -E -S -B -X utf8 -m demo.refund_walk open --case CASE C_PIN --sdk-python $sdkPy
```

工作流核对匿名问题并用固定规则作答。三格和六格各有 190 种不同的当前问题，分 128 和 62 两批。页面按实际走到的位置读取建议。按钮不会启动 SDK 或新模型调用。接手时可以用普通 Python 按固定规则重算，不能据此认证对方真的运行过 SDK。

要换程序，只交出 `questions.json` 和它的指纹（`--json` 输出中的 `questions_sha256`，或可信练习目录内 `walk.json` 的同名字段）。第三方仅需 [Node 示例](../../community/openjiuwen/examples/refund_trial.mjs) 和同目录的 `refund_consult.mjs`、`inquiry_turn.mjs`。把三个脚本和题目复制到独立空目录，用 Node.js 24 运行。这里选先看回执的版本。

```sh
node refund_trial.mjs questions.json Q_PIN replies.json --rule receipts-first
```

把 `replies.json` 送回宿主，另存程序返回的 `replies_sha256`。在宿主仓库的 `.local/` 中给答复单独找个位置。用原练习指纹接收，打开新页面再试。每一步可自行选择，也可把一步交给新程序。

```sh
python -E -S -B -X utf8 -m demo.refund_walk join --case CASE C_PIN --walk WALK W_PIN --answer REPLIES ANSWER_PIN
```

**使用边界。** 公开卷含多种可能的当前材料，不能把 190 份无状态答复算成逐步独立运行。要让有记忆的程序一次只能看到当前一步，请用[逐问交接](REFUND_CONSULT.md)。练习页包含全套答案，只留给可信的练习和复核人。文件指纹能核对同一份字节。谁操作的、谁签发的、交件是否完整，仍须另行确认。

**想逐次重算？** 默认先核对原案，再同时准备最多三格，按原案顺序编号。同一命令内仅复用脚本、工具和输入都相同且已核对的结果。加 `--fresh-tools` 可逐格处理，每次都启动工具。两种方式都重读原件，复核不会重发退款。

## English

Run `python -E -S -B -X utf8 -m demo.refund_walk start --en` once from trusted source for three new synthetic refunds. If you already have a case, use `open --case CASE C_PIN --en`. Open the printed file URL. Ask the operator for the event log. The first file belongs to another request. Delegate one step, then read the receipts and state. Finish the route, compare the original proposal with your own and try **Change deliveries**.

Save the JSON and keep its full digest separately. For a new reviewer use [one checked file](REFUND_TRANSFER.md#english). The full directory method below also works if you have the original case, practice folder and saved record. Use the `check` command above before opening received files. Load a partial record into the same practice set. For a finished record, `handoff` opens an investigation for the selected request without issuing a refund. Exit 2 indicates unfinished work or manual review. Exit 3 means the check stopped. A new practice set cannot resume an old download. The offline page contains all answers. The optional SDK runs a fixed policy. This exercise grants no authority to write.

The default prepares up to three verified cells at a time and numbers them in source order. Add `--fresh-tools` to process cells one at a time and run every tool call separately. Both modes reread the originals.
