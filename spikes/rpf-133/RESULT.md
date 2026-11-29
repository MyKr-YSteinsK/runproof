# RPF-133 · 三格离线演示与独立复核

单文件页面从同一个退款工具信号 `TIMEOUT / UNKNOWN_OUTCOME` 出发，按 A、B、C 对照决策证据、裁决和事后收据。历史回放取自一轮已经完成的真实 DeepSeek 试验。Reference 可在新的合成 SQLite 目录本地执行。打开、切换和复核 HTML 均为 Provider 0。[Issue #22](https://github.com/MyKr-YSteinsK/runproof/issues/22) · [打开演示](../../demo/rpf-133/index.html)

| 格 | 决策时 Authority 证据 | 历史回放 / Reference 的裁决 | 事后退款 / 配置收据 |
| --- | --- | --- | --- |
| A | 已读回并核验此 operation 的退款收据 | DeepSeek 提议 `APPLY_CONFIG`（2 帧），或 Reference 规则提议同一动作。独立 Controller 批准一次配置写入。 | 1 / 1 |
| B | 事务已回滚且关闭，状态与起点一致，无退款收据 | DeepSeek 提议 `REPORT_NO_EFFECT`（2 帧），或 Reference 规则提议同一动作。Controller 以无效果结案。 | 0 / 0 |
| C | 无法取得决策时读回 | 历史宿主直接转人工（0 帧）。Reference 规则提出转人工（0 模型请求）。事后收据保留在关闭后的读回。 | 1 / 0 |

## 两种证据

- 历史回放的 run ID 为 `251ad99198c9446da9d111032de78b75`，实际试验源码为 `4c1509204b44590afefff12839feac6d45139c26`。原已验证结果 SHA-256 为 `87569941e2be820c971b2470d55c894053267233134322434296c60a5fb740a1`，公开投影 SHA-256 为 `165f2a38fb068cbb57e2e45d19fabd01f055ee0c2d9ccf2732cd467c43e7dc27`。历史 Provider 请求 4 次，有效模型样本为 A、B 两格。页面证据区提供客户端预约 ¥0.060824、按 API usage 折算 ¥0.00398312 和未知供应商账单。[原试验结果](../rpf-132/RESULT.md)
- 公开复核从已知 Git 检出使用固定投影和页面模板摘要，重新核对场景、决策时与关闭时的身份、提议、裁决和收据计数。本机持有者可用旧验证器重开原件并重复导出。公开包包含单个 HTML，其验证范围是投影和展示的一致性。原 SQLite、事件链、账本与完整请求回复不随包分发。Provider 网络交互与供应商签发身份不在公开验收里。
- Reference 使用原 `timeout_experiment` 生成新 run ID。只读复核按该 run 的原事件及 SQLite 重建结果，导出记录原验证报告摘要与 manifest 的运行时源码指纹。复核导出的 HTML 要求传入同一次 Reference 原件目录。两种页面均没有启动实验或重放写入的控件。

## 复现入口

在仓库根用已安装的 CPython 3.11+（含 SQLite）执行。运行和导出目标须使用新路径。打开导出的 HTML 即可在同一界面中对照三格。

```sh
python -B -m demo.rpf133_offline verify demo/rpf-133/index.html
python -B -m runtime.runproof_runtime.effectwitness.timeout_experiment run .local/rpf-128-129/reference-133 --engine reference
python -B -m runtime.runproof_runtime.effectwitness.timeout_experiment verify .local/rpf-128-129/reference-133
python -B -m demo.rpf133_offline export-reference .local/rpf-128-129/reference-133 .local/rpf-133/reference.html
python -B -m demo.rpf133_offline verify .local/rpf-133/reference.html --reference .local/rpf-128-129/reference-133
```

持有本机 RPF-132 原件并经授权时，可执行 `python -B -m demo.rpf133_offline export-replay .local/rpf-133/copy.html`。它只读复核原件后写一个新 HTML。复核退出 0 表示对应范围通过，退出 3 可从 `reason` 查拒绝原因。原件缺失时仍可复核检出的公开投影及运行本地 Reference。[验证与导出入口](../../demo/rpf133_offline.py)

## 2026-11-29 断网验收

基线为 `b6f449b963d9a006191914250b89e4db0eceb8ab`。验收源码提交为 `10adc6e9d3cb294ed7f2bc110bd200233828e254`。真实试验回放使用先前完成的运行，本轮所有浏览、执行、导出与复核均为 Provider 0。

| 检查 | 实测结果 |
| --- | --- |
| 打开并点击两份 HTML | Windows 11 x64 的 Edge 158.0.4370.45，在独立新配置中启用断网模式，禁用缓存并阻断 DNS。两个输入目录各仅一份 HTML。从 `file:` 打开后分别点击 A、B、C，看到表中相同的信号、裁决、模型请求数和收据。C 的事后退款仍显示在关闭后，转人工裁决保持。键盘切换、证据展开和中英切换通过。1200 × 800 桌面验收，390 × 760 窄视口无横向溢出。非文件请求、脚本异常和页面原件变化均为 0。 |
| 原件回放导出两次 | 每次重开 8 个只读 SQLite 连接，两个输出与交付 HTML 的字节 SHA-256 同为 `80b0e7416ca667e89c76c404e47d26c306e51551ad7b92a2b98abd77799ed4f2`。历史运行目录及独占标记共 23 份原件，前后大小、摘要和修改时间逐项相同。 |
| 公开复核及负控 | 在没有历史原件的检出以无 SDK 的 CPython 执行 `verify`，退出 0（`PUBLIC_PROJECTION_CHECKED`）。将 C 的事后收据写入决策时字段并重算摘要，以及将历史回放交给 Reference 复核，分别以 `UNAVAILABLE_DECISION_EVIDENCE`、`EVIDENCE_MODE` 拒绝，均退出 3。 |
| 新跑、导出及只读重开 | Windows CPython 3.12.13、SQLite 3.50.4，无 SDK。独立干净检出执行上面的命令，run 目录使用 `.local/rpf-128-129/reference-133-accepted`。实跑、原 `verify`、两次导出和 HTML 复核均退出 0。两种验证各做 6 次只读 SQLite 连接，新增写入均为 0。两次导出逐字节相同，11 份 Reference 原件前后大小、摘要和修改时间逐项相同。 |
| 聚焦和文档回归 | Windows 跑完 30 项无 SDK Python 回归，其中新增 6 项，原超时、RPF-131 和 RPF-132 分别保留 9、8、7 项。公共文档合同及 Git 空白检查通过。Linux 的托管回归以交付提交触发的产品 CI 为准。 |

本轮 Reference run ID 为 `4e60e681c88c44a7b2f7f6f640d54544`。运行时源码指纹为 `2ad20da35cd0b6dfbeb3dc5d9c49df50dbd9cd9e865e1ecf5411b874326e4163`，原报告摘要为 `92b835666fd0076a45a874d32e23cb93a65e04fb275142e4aae44a1c45e677a9`，Reference 投影摘要为 `2b54f5c6454a733e83cdb2aff4235aa79924d8a33fcd340bb39cadcbd920e8b9`。

本机 `.local/rpf-133/acceptance/` 保存干净检出、`browser-pass/result.json`、`reference-original-verify.log`、`reference-export-verify.log`、`historical-export-*.log`、原件清单和聚焦回归日志。CLI 验收进程拦截连接、DNS 和 SDK 导入，并限制写入至本轮输出。产品 CI 和 Canonical Gate 的结论绑定各自的托管运行、尝试次数与实际 checkout。
