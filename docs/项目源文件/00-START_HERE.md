# RunProof 项目接手

RunProof 的主开发工作在本机 Codex 的 `D:/CS/runproof`、`main`，远端为 `MyKr-YSteinsK/runproof` 的 `origin/main`。ChatGPT Project 保存参考资料和历史，需要时从同一 Git 提交更新。日常计划、实现、验收、普通快进交付和重大决定的沟通都在当前 Codex 对话。

## 先看什么

| 我想做什么 | 打开 |
| --- | --- |
| 用几分钟看懂作品 | [中文首页](../../README.zh-CN.md) · [自己试判六题](RUNBOOK.md#先做六题再核对建议) · [离线演示](../../demo/rpf-133/index.html) |
| 知道目前结果、能展示什么、还有什么待做 | [当前状态](../project/CURRENT_STATE.md) · [阶段报告](../project/STAGE_CLOSEOUT.md#按当时证据复核建议) · [参赛执行计划](UPGRADE_REVIEW.md#参赛执行计划) |
| 收到一笔操作的保存文件，核对业务有没有变化 | [保存证据接手](HANDOFF_INDEX.md#收到保存文件时) |
| 执行开发或找证据 | [AGENTS.md](../../AGENTS.md) · [Runbook](RUNBOOK.md) · [接手索引](HANDOFF_INDEX.md) |
| 核对产品目标、历史决定或联动取舍 | [产品合同](../project/PROJECT_BRIEF.md) · [决定](../project/DECISIONS.md) · [联动评审](UPGRADE_REVIEW.md) |

本机开工核对 Git 根、当前工作树、分支、已跟踪差异、未跟踪文件和实际远端 SHA。遇到分叉、重叠改动或额外工作树，报告具体冲突并停住受影响写入。授权交付后，检查唯一工作树和 HEAD、本地 main、实际远端 main 的完整 SHA。 [工作区规则](../../AGENTS.md)

本阶段压缩包在 `.local/rpf-289/runproof-closeout-20261210.zip`。包内 `START_HERE.md` 给出资料入口，`manifest.json` 可按成员核对字节和出处。工作区的 [证据索引](HANDOFF_INDEX.md#阶段资料与压缩包) 也能按手中材料定位核验命令。

## 同步 GPT Project

需要更新资料时，取同一已确认的 Git 提交。先把 [PROJECT_CONTEXT](PROJECT_CONTEXT.md)、[CURRENT_STATE](../project/CURRENT_STATE.md)、[阶段报告](../project/STAGE_CLOSEOUT.md)、[Runbook](RUNBOOK.md)、[接手索引](HANDOFF_INDEX.md) 和本页作为入口。按需补充产品合同、决定和评审，项目指令使用同一提交的 [PROJECT_INSTRUCTIONS](PROJECT_INSTRUCTIONS.md)。本机压缩包的资料和清单已记录文件版本。比对清单中的提交、路径和文件摘要。用户在 Project 内确认新版可读取后可移走同名旧附件。

接手说明可以直接使用这段话。

> 从 RunProof 仓库读 AGENTS、CURRENT_STATE 和阶段报告。先查当前 Git 提交及远端来源，再列出已经验证的能力、证据和待决定事项。本机目录、Git 工作树和原件的状态须由本机 Codex 实查。

仓库中的 [Codex 全局说明副本](全局指令/Codex全局AGENTS.md) 与 [ChatGPT 全局指令副本](全局指令/GPT全局自定义指令.txt) 可供对照。实际生效配置按相应环境核实。
