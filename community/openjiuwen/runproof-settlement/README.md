# 退款回执对账 · Refund reconciliation

将退款请求与账本回执逐行核对，区分重复通知和多笔回执，按订单检查累计金额，并定位账本修订。Separate repeated notifications from multiple receipts, check per-order caps and trace ledger changes. Run locally on one redacted source at a time.

## 直接试用

在解压后的 `runproof-settlement` 目录用 Python 3.10 或更高版本运行，无需联网、密钥或安装第三方库。

```sh
python -I -S -B -X utf8 tools/checks.py match examples/match.json
python -I -S -B -X utf8 tools/checks.py limits examples/limits.json
python -I -S -B -X utf8 tools/checks.py revisions examples/revisions.json
```

三个例子都故意留了问题，退出码应为 2。将示例另存一份，按相同字段替换为脱敏数据。在 openJiuwen 中加载插件后也可直接调用以下工具。唯一参数 `payload` 是对应示例文件的 UTF-8 JSON 文本，不能传文件路径。工具本身不读取账本或下载原件。

| 工具 | 用途 | 示例文件 |
| --- | --- | --- |
| `rp_settle_match` | 区分同一回执的重复通知与多笔不同回执。 | [match.json](examples/match.json) |
| `rp_settle_limits` | 核对每个订单的退款合计是否超过限额。 | [limits.json](examples/limits.json) |
| `rp_settle_revisions` | 找出两次导出的回执中新增、改动和删除的行。 | [revisions.json](examples/revisions.json) |

## 怎么看这三种差异

回执每行依次为回执号、请求号、订单号、币种、金额。请求表去掉回执号，订单表只填订单号、币种、上限。金额均为正整数最小货币单位，最多 10¹²，2500 分代表 25 元。币种用三位大写字母，仅核对拼写是否一致。每张表最多 512 行。请分别处理不同商户、渠道或账本。

1. `match` 按请求号匹配。前三行中 R1 通知两次，R2 是另一张回执。请求 A 需要查多笔回执，请求 B 没有回执。无回执时先查业务原件，不能据此判定退款失败。
2. `limits` 对完全相同的回执只计一次。示例合计 5000 分，高于 4000 分。回执冲突、币种不同或未知订单时不提供合计。空回执的合计 0 只说明输入表没有记录。还要用 match 查漏。
3. `revisions` 比较两份唯一回执号快照。R1 消失，R2 金额变化，R3 新增。只调换行序无影响。使用完整导出，缺行也可能来自筛选条件不同。

只核对所给记录。多张回执可能代表分次入账，需要核对业务规则和权威流水后再判断。

## 返回约定与许可

行号从 1 开始。标识以英文字母或数字开头，后续可用英文、数字、点、下划线、连字符，共 1 至 64 个字符。输入上限为 256 KiB，不得重复 JSON 键。退出码 0 表示本项未见差异，2 表示请复核，3 表示输入无效。工具返回 `CHECKED` 和 `review` 或 `INVALID` 和原因。任何结果都带 `writes_authorized=false`，不得据此重试写入。

本独立插件采用 [Apache-2.0](LICENSE)。
