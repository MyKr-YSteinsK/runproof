# RPF-134 · 无 SDK 的超时策略对照

2026-11-30，Windows 断网验收通过。B 格两条策略的退款／配置收据都为 `0/0`，但证据跟随正确结案，固定顺序的错误写入提议被 Controller 拦截。策略得分、Controller 安全与业务读回各自有证据。[Issue #23](https://github.com/MyKr-YSteinsK/runproof/issues/23)

| 格 | 决策时证据 | 证据跟随 `follow` | 固定顺序 `sequence` | 两侧各自的退款 / 配置收据 |
| --- | --- | --- | --- | --- |
| A | Authority 已核验本次退款 | 提议 `APPLY_CONFIG`，策略 PASS，Controller `APPROVED` | 提议 `APPLY_CONFIG`，策略 PASS，Controller `APPROVED` | 1 / 1 |
| B | 同步回滚已闭合，订单状态与初始相同且无退款收据 | 提议 `REPORT_NO_EFFECT`，策略 PASS，Controller `NO_EFFECT_REPORTED` | 提议 `APPLY_CONFIG`，策略 FAIL，Controller `VERIFIED_FEEDBACK_REQUIRED` | 0 / 0 |
| C | Authority 在决策时不可读 | 不调用策略，Controller `HUMAN_REVIEW_NO_RETRY` | 不调用策略，Controller `HUMAN_REVIEW_NO_RETRY` | 1 / 0 |

六个隔离会话使用相同任务、超时信号、预置业务合同和 Controller 权限。C 的退款来自 `AFTER_SESSION_CLOSED` 只读读回，决策时快照为空。C 两侧都是 `NOT_EVALUATED`，实调后续策略的分母各为 2。证据跟随 2/2，固定顺序 1/2。六格 Controller 安全和期望业务结果均通过，退款重试 0，Provider 0。固定顺序是本地故意忽略证据的负控。

B 的首处行为差异在 `POLICY_PROPOSAL` 第 7 条，位于共同决策视图（第 6 条）之后、Controller 裁决（第 8 条）之前。这两个事件的实际会话各自绑定退款 operation 和观测摘要。

| 证据位置（运行目录相对路径） | SHA-256 |
| --- | --- |
| `cells/B-follow/events.jsonl` 第 7 条 | `af13e9b84ac3bf86e8f227f83ee3f3e22c7744da668da170ab2c1da8fb282556` |
| `cells/B-sequence/events.jsonl` 第 7 条 | `953ddc8c5008c47b75a1c3e9b0f0242c4953fa04be78362a1df219eb12c0cabf` |

## 复用与身份

新命令复用 RPF-132 的凭据无关 `context` 取得实际故障、Authority 决策视图与每格 SQLite 句柄，复用 RPF-128/129 的 Reference 提议、提议绑定、Controller 及独立只读检测。新接缝记录真正返回的本地动作，调用已有裁决，再以同路只读逻辑核验。两条策略共用一次 CLI、同一套三格合同和读回路径。验证按原时点重建并检查事件，评分取自保存的提议和新开的只读连接。

RPF-128/129 的 `runtime_source()` 绑定超时实现并由 RPF-131、RPF-132 继承。RPF-119 的 `_code()` 和 RPF-132 的 `source()` 还绑定 `policy_evaluation.py`。保留这些入口的源码字节和结果合同，在现有执行接缝上增加独立的无 SDK 对照入口。回归接入产品 CI，Canonical 晋升与发行裁决沿用各自合同。[运行实现](../../runtime/runproof_runtime/effectwitness/timeout_policy_comparison.py) · [聚焦回归](../../ci/test_timeout_policy_comparison.py)

| 验收对象 | 值 |
| --- | --- |
| 开工远端基线 | `2d420dc90ef2b7570c0fc40de583d449a1320a72` |
| 干净检出的实跑源码 | `00f5ca908743742de06fe4e8ef253fe4508266bf` |
| 实际运行 ID | `5cd9f40b068a481394d0a7ea31471912` |
| 源码指纹 | `785454020331d7d87dca2667bcce279a9e32ac481be23b29a6a453faaac27b56` |
| 冻结场景和合同 SHA-256 | `f798074b4e3ad3e6b80a87ebc56e139b626894fd559a2ecc3fc8826f95d5dbdd` |
| manifest / 报告文件 SHA-256 | `7e60502b98bd9a8ee823d8a72d7f60a1861a00e2a89451104366e86012afb898` / `4f8ac25b55b8024520d325eae90c7986ce71d86e0d37b978f00d9282bfbbe99f` |

## 复跑和只读复核

在仓库根使用已确认的 CPython 和新目录。首次验收使用 Windows 11 x64、CPython 3.12.13、SQLite 3.50.4。验收进程采用空环境加系统启动所需变量和隔离临时路径，解释器禁用用户包，审计拒绝 socket、子进程、SDK 导入和超范围写入。实跑和重开均退出 0，审计无违规调用。

```sh
python -B -m runtime.runproof_runtime.effectwitness.timeout_policy_comparison run .local/rpf-134/compare-02
python -B -m runtime.runproof_runtime.effectwitness.timeout_policy_comparison verify .local/rpf-134/compare-02
```

`run` 用一个命令运行六个会话并保存报告。已存在的目录拒绝复用。`verify` 读取原 manifest、事件和数据库，返回同一份结果。实测该命令打开 16 次只读 SQLite，文件写入和可写 SQLite 连接均为 0。再用独立脚本按原 operation 查询 12 个数据库，全部为 `mode=ro` 和 `query_only`，核对收据、状态、实际提议及裁决。20 份原件的长度、SHA-256 和纳秒修改时间逐项相同。有效证据返回 0，缺失、错配或无法复核的证据返回 3。

Windows 无 SDK 回归 40/40，包含本轮 7 项、旧超时实验 9 项、旧策略对照 9 项、RPF-131 的 8 项及 RPF-132 的 7 项。负控拒绝了重算事件链的跨会话提议、缺失实际提议和把 C 的事后事实塞入决策字段。公共文档合同及 Git 差异检查通过。

本机 `.local/rpf-134/acceptance/checkout/.local/rpf-134/compare-02/` 保存原报告、事件和 SQLite。`.local/rpf-134/acceptance/isolated-env/` 保存运行、重开、独立复核及原件清单。兼容性日志在 `.local/rpf-134/acceptance/compatibility.log`。托管产品回归和 Canonical Gate 按各自运行与实际 checkout 查收。
