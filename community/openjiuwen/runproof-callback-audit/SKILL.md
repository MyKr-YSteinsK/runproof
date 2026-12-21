---
name: runproof-callback-audit
description: 收到重复 webhook、退款回调或发货通知时，用脱敏清单排查重复投递、凭证复用和疑似重复执行。对照两次交班，核对补件变化，用原表复核他人的调查报告。离线运行，不批准补发。Audit webhook redelivery and verify receipt comparison reports.
license: Apache-2.0
metadata:
  version: "1.3.0"
---

# 收到两次通知，真的退了两次钱吗？

适合一个来源范围内每个业务事件应对应一笔独立执行凭证的流程。一次事件允许多次部分退款、多事件共用一笔结算、凭证会换号或无法独立查证时，先说明不满足前提，请维护者按业务规则核对。不代替查账，不写入或重放请求。

## 先用样例试一遍

在本技能目录用已安装的 CPython 3.12 运行，无需安装依赖。

```sh
python -I -S -B -X utf8 scripts/audit.py examples/callbacks.csv --summary zh-CN
```

示例退出 2。前两条通知共用一个凭证，不能据此说退了两笔。第 3、4 条出现两个不同凭证，应优先对账。第 5 条凭证未确认，第 5、6 条内容不同，第 6、7 条跨事件共用凭证。

标准输出是一份 JSON。可用 `--summary zh-CN` 或 `--summary en-US` 另外在标准错误输出行号说明。只需 JSON 时省略这两个参数。

## 使用自己的脱敏清单

1. 只接收维护者指定的本地 UTF-8 CSV。第一行固定为 `source,event,payload,receipt`。每条投递一行，保留原顺序和重复。四列分别为系统和租户的联合代号、事件代号、业务内容代号、从业务侧独立只读核对的执行凭证代号。相同值用相同代号，不同值不能合并。业务内容排除重发时间等传输字段。未确认凭证填 `?`。不要把通知号、HTTP 状态或 Agent 猜测当成执行凭证。
2. 代号只用英文字母、数字、点、下划线和短横线，以字母或数字开头，区分大小写，最长 64 个字符。最多 4096 条、1 MiB。先在本地替换个人信息和真实编号。命令末尾用一个参数传入指定路径。不要向外发送原件。
3. 单表只解读 CHECKED，双表只解读 COMPARED。rows 从 1 开始数数据记录。按原件位置报告，不复述编号。MULTIPLE_RECEIPTS 为疑似重复执行，REUSED_RECEIPT 为跨事件共用，PAYLOAD_CHANGED 为事件内容不一致，UNKNOWN 表示至少一条没有凭证。即使另一条有凭证仍须复核。REDELIVERY 仅提示同一事件出现多次，不能推定发送次数或执行结果。
4. 退出 2 时列出所有疑点及位置，先保留原件并暂停相关写入，要求维护者按原始事件只读对账。退出 3 为拒收，说明输入错误，不能当作零异常。退出 0 仅说明给定表内未发现需要人工核对的冲突或缺件。摘要用于重查同一份文件，不能证明来源、数据完整或允许重试。

## 怎么定位原件

行号从表头后的第 1 条通知算起，按输入原顺序查。只报告位置，不复述代号。

- 每个事件的 `receipt_groups` 按已确认凭证分组。例如 `[[1,5],[3]]` 表示第 1、5 条共用一张凭证，第 3 条指向另一张。先查两张凭证是否代表不同执行。
- `unknown_rows` 单独列出凭证未确认的行。不要把多个问号合成同一张凭证。出现内容变化时，按 `payload_groups` 逐组查原始业务内容。
- 报告顶层的 `shared_receipts` 每组只列一次跨事件共用同一张凭证的所有行。对照各事件的 `rows` 查归属，不跨来源合并。

## 对照补件前后

保留两份原件。先确认同一批通知、相同顺序和代号映射，依次传入旧表、新表。每份单独受上述大小限制。

```sh
python -I -S -B -X utf8 scripts/audit.py --compare examples/callbacks.csv examples/supplemented.csv --summary zh-CN
```

样例第 5 行补入另一张凭证，待查事件仍为 3 个。第 5、6 行不再缺凭证，却有了疑似重复执行的问题，原有内容差异和跨事件共用仍需核对。

- 核对 `before_sha256` 和 `after_sha256` 与分别保全的文件指纹。只允许把原有的 `?` 补为凭证，允许部分补齐或无变化。相同字段无法证明两条通知的个体身份或先后时间。
- 先列出 `filled_rows` 和仍未确认的 `unknown_rows`。逐个事件报告新增 `added_flags`、持续 `persisting_flags` 及消失 `cleared_flags` 的疑点。检查其他事件是否因凭证共用而受影响。退出 2 时继续暂停相关写入。
- 增删行、改变来源、事件、内容或已有凭证时返回 `INCOMPATIBLE` 和退出 3。按行数或首个不符位置核对原件及顺序。新增通知另做单表核对。无效输入返回 `INVALID` 和退出 3。两种情况都不能报告疑点已处理。

## 交接和复核双表报告

发送方只在用户要求保存时，指定一个不存在的新文件。成功时返回 `SAVED` 和 `report_sha256`。文件里是完整的 `COMPARED` 报告，终端返回的保存回执不能代替报告。已有文件不会被覆盖。

```sh
python -I -S -B -X utf8 scripts/audit.py --save-report examples/callbacks.csv examples/supplemented.csv report.json --summary zh-CN
```

接收方保留收到的文件，独立确认两份原表和顺序，直接运行下方只读命令。不要先生成一份同名文件。可在 `--summary` 前加 `--report-sha256` 和经可信渠道单独取得的 64 位十六进制指纹。

```sh
python -I -S -B -X utf8 scripts/audit.py --check-report examples/callbacks.csv examples/supplemented.csv report.json --summary zh-CN
```

- 只在 `MATCHED` 时报告内容吻合。样例仍有 3 个待查事件，退出 2，保持暂停写入。摘要中的疑点来自两份表的重算。没有疑点时退出 0，仍不批准重试。
- 报告限 4 MiB UTF-8 JSON。按字段、类型和数组顺序比较，允许空白和对象键顺序不同。只有 `pin_checked` 为真且核对成功时才能说报告文件指纹也吻合。内容一致不能证明签发者、清单完整性或真实执行次数。
- 退出 3 时拒收。先检查缺少的材料或文件指纹，再按提示核对首个不符字段和原表行号。行号来自重算，不能据此推定是谁改动了报告。原表指纹不同也可能是换行或编码变化，先找回对应版本。
