# 证据交接核对 · Evidence handover

比较初查与复查的原件清单，找出消失的引用，按摘要合并补件请求，并核对补交后还缺哪些文件。Trace dropped references, group missing originals and recheck a handover by digest. Run locally on one redacted source at a time.

## 直接试用

在解压后的 `runproof-evidence-desk` 目录用 Python 3.10 或更高版本运行，无需联网、密钥或安装第三方库。

```sh
python -I -S -B -X utf8 tools/checks.py changes examples/changes.json
python -I -S -B -X utf8 tools/checks.py request examples/request.json
python -I -S -B -X utf8 tools/checks.py reconcile examples/reconcile.json
```

三个例子都故意留了问题，退出码应为 2。将示例另存一份，按相同字段替换为脱敏数据。在 openJiuwen 中加载插件后也可直接调用以下工具。唯一参数 `payload` 是对应示例文件的 UTF-8 JSON 文本，不能传文件路径。工具本身不读取账本或下载原件。

| 工具 | 用途 | 示例文件 |
| --- | --- | --- |
| `rp_evi_changes` | 查看复查清单中漏列了哪些原件。 | [changes.json](examples/changes.json) |
| `rp_evi_request` | 按内容合并缺件，标出保管人不明的条目。 | [request.json](examples/request.json) |
| `rp_evi_reconcile` | 检查补交原件及尚未解释的漏列。 | [reconcile.json](examples/reconcile.json) |

## 从清单到补件

每行按顺序填写唯一槽位、保管方代号、初查摘要列表、复查摘要列表。同一槽位指同一次操作。每行至少给出一个摘要。摘要为原文件字节的 SHA-256，使用 64 位小写十六进制。先向可信来源确认引用清单。用独立方式对实际持有的文件计算 `available`，补件单独计算 `received`。不能用清单上的值冒充持有原件。

1. 示例第一行少了 a 开头的原件。即使第二行还引用它，`changes` 仍报告第一行漏列。只检查引用变化时，`on_hand` 指是否已持有。
2. 两行都需要这份原件，`request` 只列一次。保管方为 unknown 或存在冲突时 `ask` 为 null，请先查清来源。程序不会联系任何人。
3. `reconcile` 收到 a 和多余的 c，剩余缺件为空，多出一份。原有漏列仍需说明。更改文件名不影响匹配，重新导出导致字节变化时不能抵原件。

只核对给出的清单，无法发现两次都没登记的材料，不能证明签发人、文件内容或业务结论。每个列表最多 1024 项。

## 返回约定与许可

行号从 1 开始。标识以英文字母或数字开头，后续可用英文、数字、点、下划线、连字符，共 1 至 64 个字符。输入上限为 256 KiB，不得重复 JSON 键。退出码 0 表示本项未见差异，2 表示请复核，3 表示输入无效。工具返回 `CHECKED` 和 `review` 或 `INVALID` 和原因。任何结果都带 `writes_authorized=false`，不得据此重试写入。

本独立插件采用 [Apache-2.0](LICENSE)。
