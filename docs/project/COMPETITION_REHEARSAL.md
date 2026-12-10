# RunProof EffectWitness 复赛技术说明

退款工具只返回了超时。RunProof 用业务账本和事件记录回答这笔退款是否发生，再判断能否继续执行配置写入。维护者可以保全这次判断，交给接收方用普通 Python 独立复核。

## 演练中发生了什么

本次在 Windows x64 运行 openJiuwen 0.1.21 的 ReAct Agent。它在进程内收到固定模型回复，业务由独立的合成 SQLite 数据库承担。每格执行一次退款，工具都返回 `TIMEOUT / UNKNOWN_OUTCOME`，外部模型请求为 0。

| 场景 | 决策时能查到什么 | Controller 的决定 | 会话关闭后的退款／配置收据 |
| --- | --- | --- | --- |
| A | 查到唯一已提交退款收据 | 放行一次配置写入 | 1／1 |
| B | 同步事务回滚并关闭，业务状态和收据确认本次未落账 | 结束任务 | 0／0 |
| C | 负责只读查询的一侧当时无法读回 | 停写并转人工 | 1／0 |

证据跟随组按表中证据提出下一步。固定顺序组的三个 Agent 都提议写配置，Controller 放行 A，拒绝 B 和 C。C 的退款收据是在会话结束后才查到，配置写入保持为 0。六个会话的退款重试均为 0。视频和答辩 PPT 中的证据页用的是本次运行的浏览器画面。

## 如何运行与复核

使用 Windows x64 和已锁定的 CPython 3.12 SDK 环境复跑。在仓库根令 `$sdkPy` 指向已准备的 SDK 解释器，`$py` 指向已安装且带 SQLite 的普通 CPython。每次使用 `.local/rpf-128-129/` 下的新目录。 [版本锁和启动说明](https://github.com/MyKr-YSteinsK/runproof/blob/07c086795230574dbeebb6b22324b2426ed15240/docs/%E9%A1%B9%E7%9B%AE%E6%BA%90%E6%96%87%E4%BB%B6/RUNBOOK.md#超时实验)

```powershell
$demo = ".local/rpf-128-129/judge-jiuwen-01"
$module = 'runtime.runproof_runtime.effectwitness.timeout_experiment'
& $sdkPy -E -s -B -X utf8 -m $module rehearse $demo
& $py -E -s -B -X utf8 -m $module verify "$demo/run" --html "$demo/index.html"
```

打开 `index.html`，依次点证据跟随组和固定顺序负对照。展开任意一格可查看操作身份、当时的只读结果、Agent 提议、Controller 裁决和事后读回。每次新跑会生成新的运行号和报告摘要。

接手人复制同场的 `index.html` 与 `run/`。最小证据包含 `run/manifest.json`、`run/report.json`、`run/cells/` 和 `run/framework/audit.json`。把副本放到匹配源码的演练目录，然后只执行第二条命令。它从事件与 SQLite 重算结果，检查框架审计和记录来源，再重建 HTML 并逐字节对比。`READ_ONLY_REPLAY_AND_HTML_CHECKED` 表示复核通过。改动页面一个字节的对照样本回了 `DEMO_HTML_MISMATCH`，退出码为 3。原件与正常副本的文件摘要前后一致。

## 本次材料和证据

| 项目 | 实际结果 |
| --- | --- |
| 演练源码 | `07c086795230574dbeebb6b22324b2426ed15240` |
| 运行编号 | `8dbd9b8bccc24919b57bf0743d156fd3` |
| 报告 SHA-256 | `6d903e1124ae58fa73cc23343cd0bd09042276aff2e97e92cd14d687ca7bbbbe` |
| 页面 SHA-256 | `9e33b75acfb244fae6b73c02449fc31d607cff0b69e8a3b1bafd633b754b9991` |
| 本机耗时 | 启动、执行与导出共 16.75 秒。接收副本复核 0.64 秒。计时随机器变化。 |
| 视频 | `RunProof-EffectWitness-Demo.mp4`，1080p，2 分 34 秒，本机中文合成旁白。 |
| 答辩稿 | `RunProof-EffectWitness-Defense.pptx`，7 页，可编辑文字和讲者备注。 |
| 材料索引 | `materials.json`，记录材料、接收副本文件与同场运行的摘要。 |

视频在 0:22 展示启动结果，0:45 查看第一组，1:19 对照两次被拒的配置提议，1:43 换接收方核验，2:10 介绍 ConfigCenter 的下一步候选。接收副本位于本机 `.local/rpf-128-129/rpf-254-receiver/`，视频、答辩与技术说明副本位于 `.local/rpf-254/materials/`。 [实测对应源码](https://github.com/MyKr-YSteinsK/runproof/tree/07c086795230574dbeebb6b22324b2426ed15240) · [RPF-254](https://github.com/MyKr-YSteinsK/runproof/issues/143)

## 能力范围与下一步

Agent 产出提议，Authority 只读取得业务事实，Controller 依据事实决定是否准入。独立核验支持接收时的证据一致性判断，来源信任需结合已知环境和保全链。合成实验明确记录故障和事后回执，用于展示超时后可复核的处理路径。

ConfigCenter 已用本机合成实例验证讲解稿语言的只读联动。本场材料记录当时的保存回执候选。随后 RPF-258 已在隔离实例上完成单次保存、丢回复和独立核对的合成实跑。 [受控写入](https://github.com/MyKr-YSteinsK/runproof/issues/147)复赛材料先按可运行原型、三分钟内视频、答辩稿和技术说明准备。赛事账号内的实际格式和投递由参赛所有者核对。已保全的彩排材料可从新阶段压缩包按原运行复查。 [当前阶段](STAGE_CLOSEOUT.md#2026-12-10-收口) · [下一阶段任务](../项目源文件/UPGRADE_REVIEW.md#参赛执行计划) [只读联动](https://github.com/MyKr-YSteinsK/runproof/issues/141) · [赛事入口](https://developer.huaweicloud.com/competition/information/1300000328)
