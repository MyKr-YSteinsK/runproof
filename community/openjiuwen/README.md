# 给 openJiuwen 用户的五个离线工具

**先试重复回调核对。** 用户收到两条退款通知，要查明到底发生了几笔退款。把通知和独立取得的执行凭证按事件分组，同一凭证出现两次和两张不同凭证会得到不同的处置提示。全套示例只用合成数据，没有工具会发起退款或批准重试。

## 按需要取一个包

在 GitHub 打开链接后点 **Download raw file**。请先核对 [SHA-256 清单](SHA256SUMS) 和可信来源。三种技能解压后选**直接含 SKILL.md 的文件夹**，外面可能有同名目录。插件和连接器保留原 ZIP。不要把整个仓库或全部包作为一项资产上传。

| 包与类型 | 合适的场景 | 如何确认有效 |
| --- | --- | --- |
| [重复回调核对](packages/runproof-callback-audit.zip) · Skill | 收到重复退款、发货或支付通知 | 合成样例有 7 条记录、4 个事件。首组仅为重复投递，另外 3 组需人工。查看[输入格式](runproof-callback-audit/SKILL.md)。 |
| [技能投稿预检](packages/runproof-skill-preflight-1.0.0.zip) · 插件 | 开发者担心技能在本地能用却无法投稿 | 装备后让助手检查本地技能目录。能发现大写、下划线、目录名不一致及重复角色。[独立命令](runproof-skill-preflight/README.md)需要 PyYAML 6.x。 |
| [重试意见核对](packages/runproof-retry-audit.zip) · Skill | 两三份建议里多数人同意重试 | 在技能目录执行 `python -I -S -B -X utf8 scripts/example.py`。示例退出 2，第一笔的两票来自同一份文件。 |
| [撤去证据再问一次](packages/runproof-blind-review.zip) · Swarm Skill | 三位评审检查 Agent 是否照搬旧答案 | 同样执行 `python -I -S -B -X utf8 scripts/example.py`。4 笔中撤去 3 笔的读回，照搬者漏停 3 笔。真实练习要隔离上下文，用自备新题，别把示例答案交给答题者。 |
| [重试风险只读查询 1.0.1](packages/runproof-retry-review-1.0.1.zip) · MCP 连接器 | 只让助手按位置查询风险 | 按下方步骤检查。3 笔里 2 笔有重试建议。只接受队列查询和位置，原件变化后拒绝旧结果。 |

## 连接器选哪个版本

**投稿用 1.0.1**。先解压一份供本机使用，投稿保留原 ZIP。进入含 pyproject.toml 的内层目录，在可信目录中执行 `python -E -S -B -X utf8 -m runproof_retry_review --example --check` 预览合成队列。要从任意目录连接，请在专用的 CPython 3.12 环境准备 pip、setuptools 77 以上、mcp 1.30.0 及其依赖，再在该内层目录执行

```sh
python -I -m pip install --no-index --no-build-isolation --no-deps .
python -I -B -X utf8 -m runproof_retry_review --example --check
```

确认 WorkSwarm 启动连接器时能找到同一个 Python。停止使用前一版本后再启用新版。示例只运行本地模块，不需要填写任何业务密钥。连接自有文件前阅读包内 README 的原件和摘要要求。

[桌面版 1.0.0](packages/runproof-retry-review-1.0.0.zip) 保留给支持随包启动的 WorkSwarm 环境。**请勿上传此版**。Hub 的[入口校验差异](https://github.com/openJiuwen-ai/skillhub/issues/358)会把路径标记当作凭据。两个版本共用同一套核对代码和样本。整套下载含五个工具、六个 ZIP。

## 跑一遍回调样例

在含回调技能的 SKILL.md 的目录使用已安装的 CPython 3.12。无需安装 RunProof、配置服务或提供密钥。

```sh
python -I -S -B -X utf8 scripts/audit.py examples/callbacks.csv
```

退出 2 和 `CHECKED` 表示已检查且发现疑点。第 3、4 条记录有不同的凭证，优先查原始业务流水。第 5 条未确认，第 6、7 条还共用了凭证。一条已确认记录无法消除另一条的未知。退出 3 表示输入无效。即使退出 0 也只说明给定表内未发现这些疑点。

## 核对整套下载

在此目录使用可信来源的 [verify.py](verify.py)、清单和 packages 目录。第一条只校验和临时解包。第二条还执行示例及错误输入对照，需要已安装 PyYAML 6.x 的解释器。已在 Windows、CPython 3.12.13、PyYAML 6.0.4 验证。

```sh
python -I -S -B -X utf8 verify.py
python -I -B -X utf8 verify.py --run
```

三份技能经 Agentic Hub CLI 和 WorkSwarm 0.2.10 本地导入复核，蜂群类型显式指定。插件通过 WorkSwarm 加载与卸载，连接器对照了原生工具与本地进程调用。投稿预检只覆盖部分字段，最终以[官方发布指南](https://agentichub.openjiuwen.com/publish-guide)和审核结果为准。相关复现见 [蜂群识别](https://github.com/openJiuwen-ai/jiuwenswarm/issues/16366#issuecomment-7880456590) 和 [命名检查](https://github.com/openJiuwen-ai/jiuwenswarm/issues/16392)。

五个独立资产及其随包交付的自有代码采用各包内的 Apache-2.0 许可。仓库其他内容和第三方依赖不在这一授权内。可查阅[首批回执](https://github.com/MyKr-YSteinsK/runproof/issues/456)和[连接器兼容性检查及送审进度](https://github.com/MyKr-YSteinsK/runproof/issues/457)。
