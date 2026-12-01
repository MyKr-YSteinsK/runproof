# RunProof 新对话恢复与 GPT Project 同步

RunProof 的唯一开发工作区是 `D:/CS/runproof` 的 `main`，唯一远端是 `MyKr-YSteinsK/runproof` 的 `main`。新对话从当前仓库状态恢复。发给 Codex 的任务必须指定这个目录，授权交付后核对本地和实际远端完整 SHA。此入口按 `MyKr-YSteinsK/ai-workflow-assets@f50e2b1682af21842a730f20c8533cbc3372a72f` 的项目孵化器 03–06 同步。

## 同步 GPT Project

1. 按导出清单核对完整 Git 提交与摘要，上传 [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md)、[CURRENT_STATE.md](../project/CURRENT_STATE.md)、[RUNBOOK.md](RUNBOOK.md)、[接手索引](HANDOFF_INDEX.md) 和本入口。从同一提交取文件。
2. 将同一提交的 [PROJECT_INSTRUCTIONS.md](PROJECT_INSTRUCTIONS.md) 全文粘贴进项目指令。此操作由用户在 RunProof Project 内执行。
3. 需要原始合同、决定、候选评审或报告时按清单补充附件。摘要一致的 [PROJECT_BRIEF.md](../project/PROJECT_BRIEF.md)、[DECISIONS.md](../project/DECISIONS.md)、[UPGRADE_REVIEW.md](UPGRADE_REVIEW.md) 和 [PORTFOLIO.md](PORTFOLIO.md) 可沿用。[RPF-126 验收](../../spikes/rpf-126/RESULT.md) 与 [RPF-127 收口](../../spikes/rpf-127/RESULT.md) 供追溯。最新验收由 [CURRENT_STATE.md](../project/CURRENT_STATE.md) 维护。
4. 在新对话核对入口、状态和 Runbook 的实际正文、来源提交及阶段验收状态。GitHub 正文可读时检查远端 `main`，并分开报告导出版本与当前远端版本。无法读取时使用用户指定的同提交附件，说明哪些事实尚未核实。确认新版可读后移除同名旧附件。

首条消息可直接复制：

> 接手 RunProof。请核对同一提交的附件和项目指令。能读 GitHub 时先查 MyKr-YSteinsK/runproof 的实际远端 main，再读该提交的 AGENTS.md、CURRENT_STATE.md 和 D-028，报告当前证据和限制。网页只能核实读得到的远端与附件，本机状态由 Codex 实查。此后每次 Plan、Issue、Codex Prompt 和验收都指定 D:\CS\runproof 的 main 作为唯一开发工作区，唯一远端是 origin/main。禁止另建分支、克隆或独立 Git worktree。开始前核对本地、实际远端和用户文件。授权交付用普通快进推送，并验证主目录 HEAD、本地 main、实际远端 main 为同一完整 SHA，且只登记一个工作树。结果不一致就列出缺口，不能报已同步。

## 从仓库恢复

| 用途 | 有效入口 |
| --- | --- |
| 执行权限与恢复 | 根 [AGENTS.md](../../AGENTS.md) |
| 产品目标与长期边界 | [PROJECT_BRIEF](../project/PROJECT_BRIEF.md) |
| 决定和批准身份 | [DECISIONS](../project/DECISIONS.md) |
| 实现、证据、风险 | [CURRENT_STATE](../project/CURRENT_STATE.md) |
| RPF-127 历史交接与证据边界 | [接手索引](HANDOFF_INDEX.md) |
| 历史合同与可恢复证据 | [维护归档](../history/MAINTENANCE_ARCHIVE.md) |
| 既有本机待清理记录 | [待清理清单](../delete/README.md) |

在目标工作区打开 Codex 可直接使用短 Prompt 继续。跨对话移交复杂任务时，获授权的公开 Plan 用目标仓库 Issue 正文，受限 Plan 用授权的私有或本地渠道。查看完整正文后执行。混合来源或多任务由同一 Codex 对话对齐来源、修订、依赖和运行资源。

账号级指令可独立核对或手动同步。仓库保留来自 `ai-workflow-assets@750c69673ccaeac9b5999f3b38b8ebc11abebc24` 的 [GPT 网页全局自定义指令](全局指令/GPT全局自定义指令.txt) 和 [Codex 全局 AGENTS](全局指令/Codex全局AGENTS.md) 副本。
