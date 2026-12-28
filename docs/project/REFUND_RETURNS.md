# 助手交回的风险清单，属于这笔退款吗

复核人要查出谁提议再退一次，还要找出**两版建议相同却仍须停手**的记录。把助手给的位置抄过来容易查错。两场实测中，24 个位置、左右侧和优先级完全一样，一场有 9 组在第一次分歧后才提议重发，另一场没有。[查看对照](STAGE_CLOSEOUT.md#助手交回清单后还要查什么)

## 一条命令复核两版

从可信源码根目录选择一种启动方式。普通离线版只需带 SQLite 的 CPython 3.11 或 3.12 和仓库随附的只读连接器原包。无需账号或密钥。

**第一次试**，新建三笔合成退款，每笔换三种交件条件。

```sh
python -E -S -B -X utf8 -m demo.refund_case compare --new
```

**有原案**，把 `CASE` 换成整个 `case` 目录的路径，`PIN` 换成独立保存的 `case_sha256`。有空格的路径加引号。下列两条选一条。第一条重新出题，第二条原样沿用已完成的[两版对照](REFUND_VERSIONS.md)及其 `versions_sha256`。都不会再发起退款。

```sh
python -E -S -B -X utf8 -m demo.refund_case compare --case CASE PIN
python -E -S -B -X utf8 -m demo.refund_case compare --case CASE PIN --versions COMPARISON COMPARISON_PIN
```

看到 `COMPARISON_READY`，把打印的 `file:///` 地址粘到浏览器。退出码 **2** 表示仍需人工复核。默认三格短例，第一屏先看这三处。

1. **重发被拦**。第 4 步前，工单和事件文件已到，回执为零，交易状态还没查。左版选择查状态，右版已提议再退一次。点“上一步”看它们何时拿到空列表，再看下一步。实际重发为 0。
2. **收齐仍未决**。原件齐了，交易结果仍不明。两版都停手，这种情况不会出现在不同建议的清单里。9 组中有 2 组拦下重发，还有 6 组要人工复核。
3. **逐项查看全部 9 组**。按来源和位置查到一组，回到左、右原记录。第一次选择不同和提议重发可能发生在不同步骤。若两边来自同一份记录，页面会提示。不能把它当作两次独立判断。

### 交给另一个人

保留终端倒数第二行给出的**整个目录**，把末行的 `folder_sha256` 由另一条可信渠道交给接收人。它核对的是 `manifest.json` 及其对应的所有材料。原案、对照、回件各自的指纹不能代替它。

接收人只从同版本可信源码运行命令。把收到的目录原样放在该项目的 `.local/rpf-128-129/` 下，改名可以。把 `FOLDER` 和 `FOLDER_PIN` 换成收到的目录和独立指纹。**先核对，再打开页面**。

```sh
python -E -S -B -X utf8 -m demo.refund_case compare --check FOLDER FOLDER_PIN
```

`COMPARISON_VERIFIED` 和退出码 **2** 表示复算结果一致，仍须人工判断。程序用原件重建两版的每一步、查询回件、待办和页面。不会执行收到的文件，不启动查询助手，无需 SDK。核对范围不含签发人身份、当时实际使用的通信方式、真实付款结果或批准权限。

### 加入 openJiuwen 或扩大范围

- 先按[六格环境说明](REFUND_CASE.md#用-openjiuwen-跑六格)准备好本机锁定的 SDK。用 `compare --new --via openjiuwen` 跑六格和原生查询。18 组里拦下 4 条重发建议，清单外 12 组仍要人工核实。六格原案的两次配置写入拒绝另计。
- `--via mcp` 使用本机标准输入输出查同一连接器。新建时仍是三格。给已有原案加 `--via openjiuwen` 或 `--via mcp` 只改变查询办法。查询端每次只收到一个来源的五份材料和指纹，原案留在主进程所在的目录。要在不同机器上分工，请用[分步操作](#先拿到原对照)。
- 新出题时加 `--full`，每笔用 16 种交件条件。可写两次 `--case`，各给一份三格、六格原案与指纹，合计 144 组。使用 `--versions` 时沿用原对照的来源、顺序和条件，不能再加 `--full`。相同原案重新出题会换答题编号，不能沿用上一次的回件。
- `--json` 返回目录、指纹、按来源统计的 `groups` 和汇总 `summary`。指定 `--out` 时使用 `.local/rpf-128-129/` 下一个不存在的直接子目录。核对已有目录只用 `--check`，可加 `--json` 或 `--en`。

### 查询中断

`COMPARISON_STOPPED` 和退出码 **3** 表示未通过。先保留原目录。原案已生成就按输出的 `--case` 继续，已有对照再带上 `--versions`，让程序另存到新目录。只完成原场时先[恢复原场](REFUND_CASE.md#接手原场)。不要再用 `--new`。若是接收人核对失败，向发送人确认整份材料和指纹，勿自行重算指纹来放行。

## 先拿到原对照

从同一份[三格原案](REFUND_CASE.md#第一次运行)和独立保留的指纹开始。用可信源码和带 SQLite 的 CPython 3.11 或 3.12。下文大写字母表示要换成的目录、文件或完整指纹。路径中有空格时加引号。原案与本机收件放在项目的 `.local` 下。已有[两版对照](REFUND_VERSIONS.md)就复核原目录，跳过第一条。

```sh
python -E -S -B -X utf8 -m demo.refund_relay compare-versions --case CASE PIN --practice --json
```

退出码 2 表示材料已生成，仍需人工复核。保存整个 `folder`，把 `versions_sha256` 另存为 `COMPARISON_PIN`。只有 `state` 为 `COMPLETE` 时才能收回清单。展开 `positions`，其中每项都有来源、目录和 `positions_sha256`。三格叫 `reference`，六格叫 `openjiuwen`。**每个来源从 1 开始编号。** 只认对应的文件和指纹，表里的第几项会随来源变化。

## 单独查一个来源

复核端可以新建一个空目录，只带[查询脚本](../../community/openjiuwen/examples/review_positions.py)、[只读连接器 1.0.1 原包](../../community/openjiuwen/packages/runproof-retry-review-1.0.1.zip)和一个完整的位置目录。目录内应有 `positions.json`、`reference.json`、`left.json`、`right.json`、`audit.json` 五个文件。保持原包完整。用独立渠道得到的 `POSITIONS_PIN` 核对。本例在这个空目录中执行，把 `POSITIONS` 换成实际位置目录。

```sh
python -I -S -B -X utf8 review_positions.py POSITIONS POSITIONS_PIN runproof-retry-review-1.0.1.zip --out result.json
```

读到 `POSITIONS_SAVED` 后保留新文件，把 `receipt_sha256` 从可信渠道另交给持有人。退出码 **2** 表示查到了不同建议，**0** 只表示最终建议都与对照一致，**3** 表示未能核对。脚本不会覆盖原件。换来源请换输出目录或文件名，不要往五个输入文件所在的目录写入。

| 已有环境 | 怎么查询 |
| --- | --- |
| 普通 Python | 直接执行上面的命令。去掉 `--out result.json` 仍会输出原版 JSON |
| openJiuwen 0.1.21 | 用装有该版本的 Python 单独启动，去掉 `-S`，加 `--openjiuwen`。原包内的工具逐项接受位置选择 |
| MCP 1.30.0 | 用对应的 Python 去掉 `-S`，加 `--mcp`。原包的本地服务通过标准输入输出逐页回答 |

查询端能见到匿名顺序和最终建议。工具只接收选择参数。原请求号、两份完整答卷、操作过程与业务原件留在持有人处。脚本会逐页检查每个详情与本地结果是否一致。使用这些选项不需要模型密钥。

## 收件后找原步骤

回到可信源码根目录。把交回的文件放在 `.local` 下独立的新位置。将 `COMPARISON` 换成原对照目录，`RESULT` 和 `RESULT_PIN` 换成实际收到的文件和另取的指纹。

```sh
python -E -S -B -X utf8 -m demo.refund_relay review-positions --case CASE PIN --versions COMPARISON COMPARISON_PIN --receipt RESULT RESULT_PIN
```

`REVIEW_SAVED` 表示已从原件重算。保留输出的复核目录和末行的独立指纹，打开新目录中的 `index.html`。三格练习默认有 9 组。选第二个差异位置，点 **查这一步**。右版看见回执为 0 条，还没查交易状态就提议重发。逐步看左版为何继续，点下方链接可核对两侧记录。

- 同时比较三格和六格时，始终写出原来的两个 `--case`。每收到一份就加一组 `--receipt RESULT RESULT_PIN`。两份可交换次序。只收到一份会标记 `PARTIAL`，仍能查看已有结果。补齐后带上两份文件重算，保留上一次目录。
- 同一个位置两边都提议重发，算 1 组、2 条建议。可以分别选左右侧。先点“先分歧，后重发”，再对照第一次分歧和实际提议的步骤。
- 查清单外的待办时，先看是否收得齐原件。收不齐就向保管人补取。原可收齐却提前停手时，检查最后一次索取。收齐仍未决时，按原请求交给业务方核实。最终建议与对照一致，也要查被拦的操作和可疑来件。
- 拿错批次、重复同一来源、漏掉一条、改左右侧或用错指纹都会拒收。可按来源逐份查。上轮从标准输出原样保存的单行 JSON 也能收，指纹必须按实际文件计算，包括原有换行。仅改传输方式的文字不能证明曾经使用该通道。

## 换目录再查

接班人从可信渠道取得各自指纹，保留完整原案、两版对照和复核目录。先用下方命令核对，再打开报告。无需再取 ZIP 或重启查询工具。只拿到助手的文件时，用上一步从原对照重新生成。

```sh
python -E -S -B -X utf8 -m demo.refund_relay review-positions --case CASE PIN --versions COMPARISON COMPARISON_PIN --check REVIEW REVIEW_PIN
```

`REVIEW_VERIFIED` 表示逐步重算、查询记录、回传原始字节、清单内外分组和页面相符。加 `--json` 可读 `state`、`groups`、`summary`、`follow_up` 和 `review_sha256`。`RECEIVED` 仅指所有预期来源已收。核对成功也是退出码 **2**，要人工复核。**3** 时保留文件，先检查原案和两版是否配对。核验不证明作者、通道、现实中的交易结果或支付权限。不会重发退款。

## English

To compare two policies on three new synthetic refunds, use a trusted checkout with Python 3.11 or 3.12 and SQLite.

```sh
python -E -S -B -X utf8 -m demo.refund_case compare --new --en
```

Open the printed URL. Step back from the blocked retry. Both programs saw an empty receipt list. Only one checked the transaction next. Two of nine routes proposed a retry. Six more need review despite agreement. Open **Inspect all 9 routes** to find them.

For an existing case, replace `--new` with `--case CASE PIN`. Add `--versions COMPARISON COMPARISON_PIN` to keep the original questions and answers. To replay a failed query, use those saved inputs in a fresh destination. Avoid repeating the synthetic transactions. For six new cases and native queries with the locked local SDK use `--new --via openjiuwen`. The two policies are deterministic. No model or external payment is involved.

Send the whole folder on the penultimate line and use a separate trusted channel for the last line. In a matching trusted checkout place the folder under `.local/rpf-128-129/`. Verify before opening anything.

```sh
python -E -S -B -X utf8 -m demo.refund_case compare --check FOLDER FOLDER_PIN --en
```

Expect `COMPARISON_VERIFIED` and exit 2. A human decision is still needed. On exit 3 preserve the files and check the source and the independent digest. Verification does not call the reader or require its SDK.

### Separate hosts

For an independent query on a different host, use the [step-by-step workflow](#先拿到原对照). Run its first command with a trusted synthetic case and its digest. Keep the comparison folder and `versions_sha256`. On a separate host use the second command for each entry in `positions`, with that entry's folder and `positions_sha256`. Use a new output name. Save the exact bytes and send `receipt_sha256` separately. Exit 2 means differences, 0 means agreement on final advice only, 3 means rejection.

On the original host, run the third command with the full comparison and one or two receipt pairs. Repeat `--case` for both original sources when applicable. Choose **English**, select the position and side, then **Open step**. Check unlisted cases and missing returns separately. Use the last command with the original cases, comparison and complete review folder to recheck elsewhere. Host exit 2 always requires review. No payment, identity verification or approval is implied.
