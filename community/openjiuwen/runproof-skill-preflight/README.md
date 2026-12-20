# 技能投稿预检

给准备向 openJiuwen Agentic Hub 投稿的开发者。把插件装备给工作助手，输入“检查我的技能目录是否适合投稿”，提供一个本地目录。插件带一个 [检查技能](skills/check-skill-folder/SKILL.md)，只读取该目录的 SKILL.md，不安装、不执行被检查的代码，不联网上传。

用已有的 CPython 3.12 和 PyYAML 6.x 在插件根目录试跑。WorkSwarm 环境已经包含 PyYAML 时可直接使用该解释器。

```sh
python -I -B -X utf8 skills/check-skill-folder/scripts/check.py skills/check-skill-folder
```

预期检查自己得到 SKILL 和空的 issues。检查其他目录只需替换最后一个参数。输出是给作者的修改清单。对照 [官方发布指南](https://agentichub.openjiuwen.com/publish-guide)，投稿前再用官方工具校验完整包。目录名检查按网站选文件夹的方式执行，命名取网站和命令行共同接受的写法。只检查明确支持的字段，未检查内容质量、版本占用或平台策略。
