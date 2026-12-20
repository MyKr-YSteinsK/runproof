# SPDX-License-Identifier: Apache-2.0
"""Read one Skill header. No installation, target imports, uploads or changes."""
import json
from pathlib import Path
import re
import sys

try:
    import yaml
except ImportError:
    print(json.dumps({"type": "UNKNOWN", "issues": ["需要 PyYAML 6.x"]}, ensure_ascii=False))
    sys.exit(3)


class Header(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        keys = [key.value for key, _ in node.value]
        if any(not isinstance(k, str) for k in keys) or len(set(keys)) != len(keys):
            raise ValueError
        return super().construct_mapping(node, deep)


def read_header(folder):
    path = folder / "SKILL.md"
    if folder.is_symlink() or path.is_symlink() or not path.is_file():
        raise ValueError
    with path.open("rb") as stream:
        data = stream.read(262145)
    if len(data) > 262144:
        raise ValueError
    lines = data.decode("utf-8-sig").splitlines()
    if not lines or lines[0] != "---":
        raise ValueError
    end = lines.index("---", 1)
    header = "\n".join(lines[1:end])
    if len(header) > 16384 or not any(line.strip() for line in lines[end + 1:]):
        raise ValueError
    for token in yaml.scan(header):
        if isinstance(token, (yaml.tokens.AnchorToken, yaml.tokens.AliasToken, yaml.tokens.TagToken)):
            raise ValueError
    meta = yaml.load(header, Loader=Header)
    if not isinstance(meta, dict):
        raise ValueError
    return meta


def check(folder):
    meta = read_header(folder)
    issues = []
    name = meta.get("name")
    if not isinstance(name, str) or len(name) > 64 or not re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", name):
        issues.append("name 应以小写字母开头，用小写字母、数字和单个短横线分段，最多 64 字符")
    if name != folder.name:
        issues.append("选择含 SKILL.md 且目录名与 name 一致的文件夹")
    desc = meta.get("description")
    if not isinstance(desc, str) or not 1 <= len(desc.strip()) <= 4096:
        issues.append("description 需要 1 到 4096 个非空白边界内的字符")
    kind = meta.get("kind", "skill")
    if kind == "skill" and "roles" not in meta:
        return "SKILL", issues
    if kind != "swarm-skill":
        issues.append("含角色的蜂群技能应明确写 kind: swarm-skill。其他类型不在检查范围")
    roles = meta.get("roles")
    if not isinstance(roles, list) or len(roles) < 2:
        issues.append("roles 需要至少两名角色")
    seen = set()
    for index, role in enumerate(roles if isinstance(roles, list) else [], 1):
        key = role.get("id") if isinstance(role, dict) else None
        if not isinstance(key, str) or not key.strip():
            issues.append(f"角色 {index} 需要非空字符串 id")
        elif key.strip() in seen:
            issues.append(f"角色 {index} 的 id 与前面的角色重复")
        else:
            seen.add(key.strip())
    return "SWARM" if kind == "swarm-skill" else "UNKNOWN", issues


if __name__ == "__main__":
    try:
        if len(sys.argv) != 2:
            raise ValueError
        folder = Path(sys.argv[1]).absolute()
        kind, issues = check(folder)
        code = 2 if issues else 0
    except (OSError, ValueError, yaml.YAMLError, RecursionError, OverflowError):
        kind, code = "UNKNOWN", 3
        issues = ["检查目录中的普通 SKILL.md、UTF-8、唯一 YAML 字段和正文。文件限 256 KiB，头部限 16384 字符，不支持锚点、别名或显式标签"]
    print(json.dumps({"type": kind, "issues": issues}, ensure_ascii=False))
    sys.exit(code)
