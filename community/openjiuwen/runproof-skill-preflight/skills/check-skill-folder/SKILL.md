---
name: check-skill-folder
description: 在作者投稿前核对普通 Skill 或 Swarm Skill 目录的命名、角色和 YAML 头。适用于本地通过但上传时类型或名称不符的排查。Check a local Skill before submission.
license: Apache-2.0
---

# 先检查准备上传的那一层

1. 只在用户明确要检查自己指定的本地技能目录时使用。若只是询问发布流程，给出[官方指南](https://agentichub.openjiuwen.com/publish-guide)。没有目录时可用本技能自身作演练，标明仅为示例。不要读取压缩包、网址或个人配置。
2. 在本技能目录，用已经装有 PyYAML 6.x 的 CPython 3.12 执行 `python -I -B -X utf8 scripts/check.py "."`。实测时把最后的点替换为目标目录的绝对路径，以单个参数传入。缺依赖请说明，不能凭目测报告通过。
3. 只解释结果中的类型和 issues。退出 0 表示本次检查的字段通过，2 表示需要修改，3 表示无法可靠读取或解析。重名角色应由作者指定不同编号。没有作者确认，不改名、不安装、不执行目标内容、不发布。若名字变更，提醒作者一并检查工作流引用。
4. 例如 `MySkill` 建议改成 `my-skill` 并同步文件夹。两个角色都叫 `reviewer` 时先确认分工，再分别命名。保留原件，改完在新目录复查。明确说明仍需官方完整校验和平台审核。
