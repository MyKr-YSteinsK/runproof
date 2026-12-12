"""Independently validate and extract the exact competition package."""
import argparse
import ast
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import stat
import unittest
import zipfile

PACKAGE = "runtime/runproof_runtime/effectwitness/"
SCRIPTS = {"start.ps1", "stop.ps1", "verify-witness.ps1", "competition-server.cjs", "START_HERE.zh-CN.md"}
INIT = {"runtime/__init__.py", "runtime/runproof_runtime/__init__.py", PACKAGE + "__init__.py"}
MODULES = {"effect_oracle", "ops_oracle", "product_local_contracts", "product_local_gateway",
           "product_local_ports", "product_local_session", "product_local_verify", "rpf112_competition_gateway"}
MANIFEST = "bundle-manifest.json"
ORIGINAL_SCHEMA = "runproof-competition-bundle/v1"
FIXED_PORT_SCHEMA = "runproof-competition-bundle/v2"
CURRENT_SCHEMA = "runproof-competition-bundle/v3"
ORIGINAL = {PACKAGE + name + ".py" for name in MODULES}
FIXED_PORT = ORIGINAL | {PACKAGE + name + ".py" for name in (
    "competition_agent", "competition_agent_investigation", "competition_agent_session", "competition_agent_verify",
)} | {"runtime/runproof_runtime/models.py"}
CURRENT = FIXED_PORT | {PACKAGE + "local_demo_gateway.py"}
PROFILES = {ORIGINAL_SCHEMA: ORIGINAL, FIXED_PORT_SCHEMA: FIXED_PORT, CURRENT_SCHEMA: CURRENT}
REQUIRED = SCRIPTS | INIT | ORIGINAL | {"site/index.html", MANIFEST}
ASSET = re.compile(r"site/assets/[A-Za-z0-9_-]+\.(?:js|css|svg|png|webp|jpg|woff2)", re.ASCII)
PRIVATE = re.compile(rb"(?i)(?:[A-Z]:[/\\](?:Users|CS)[/\\]|sk-(?:proj-)?[a-z0-9_-]{32,}|sourceMappingURL\s*=)")


def digest(raw):
    return sha256(raw).hexdigest()


def read_members(archive):
    files = {}
    for entry in archive.infolist():
        name = entry.filename
        if (name not in REQUIRED and name not in CURRENT and not ASSET.fullmatch(name)) or name in files:
            raise ValueError("MEMBER_PATH")
        if (not stat.S_ISREG(entry.external_attr >> 16) or (entry.external_attr >> 16) & 0o111
                or entry.file_size > 4 * 1024 * 1024 or len(files) >= 64):
            raise ValueError("MEMBER_TYPE_OR_SIZE")
        files[name] = archive.read(entry)
    return files


def python_closure(files, schema):
    # Keep the original eight-file profile independently checkable. The shared
    # gateway imports an investigation verifier lazily in the current profile.
    allowed = PROFILES.get(schema) if isinstance(schema, str) else None
    if allowed is None:
        raise ValueError("BUNDLE_SCHEMA")
    if {name for name in files if name.endswith(".py")} != allowed | INIT:
        raise ValueError("PYTHON_INVENTORY")
    closure = set()
    pending = [PACKAGE + name + ".py" for name in ("rpf112_competition_gateway", "product_local_verify")]
    pending.extend(INIT)
    while pending:
        name = pending.pop()
        if name in closure:
            continue
        if name not in allowed and name not in INIT:
            raise ValueError("IMPORT_CLOSURE")
        if name in allowed and not files[name].strip():
            raise ValueError("IMPORT_CLOSURE")
        closure.add(name)
        for node in ast.walk(ast.parse(files[name])):
            if isinstance(node, ast.ImportFrom) and node.level:
                parts = name.split("/")[:-node.level]
                if not parts or not node.module:
                    raise ValueError("IMPORT_CLOSURE")
                pending.append("/".join(parts + node.module.split(".")) + ".py")
            elif isinstance(node, (ast.ImportFrom, ast.Import)):
                modules = [node.module] if isinstance(node, ast.ImportFrom) else [alias.name for alias in node.names]
                if any(module.split(".")[0] == "runtime" for module in modules):
                    raise ValueError("IMPORT_CLOSURE")
    closure -= INIT
    if closure != allowed:
        raise ValueError("IMPORT_CLOSURE")
    return closure


def verify_and_extract(archive_path, destination):
    raw = archive_path.read_bytes()
    sidecar = Path(str(archive_path) + ".sha256").read_text(encoding="ascii").split()
    if sidecar != [digest(raw), archive_path.name] or not 0 < len(raw) < 500_000_000:
        raise ValueError("ZIP_DIGEST")
    with zipfile.ZipFile(BytesIO(raw)) as archive:
        files = read_members(archive)
    if not REQUIRED <= files.keys() or not any(ASSET.fullmatch(name) for name in files):
        raise ValueError("MEMBERS_MISSING")
    manifest = json.loads(files[MANIFEST])
    if (not re.fullmatch("[0-9a-f]{40}", manifest["source_commit"]) or manifest["issuer"] != "NOT_ESTABLISHED"
            or manifest["release_eligible"] is not False
            or manifest["mode"] != ["CONTROLLED_LOCAL", "RULE_POLICY", "PROVIDER_0"]):
        raise ValueError("MANIFEST_BOUNDARY")
    declared = [(row["path"], row["bytes"], row["sha256"]) for row in manifest["members"]]
    actual = [(name, len(data), digest(data)) for name, data in files.items() if name != MANIFEST]
    if sorted(declared) != sorted(actual):
        raise ValueError("MEMBER_DIGEST")
    for name, data in files.items():
        if PRIVATE.search(data):
            raise ValueError("PRIVATE_DATA_MARKER: " + name)
    closure = python_closure(files, manifest.get("schema"))
    destination.mkdir(exist_ok=False)
    for name, data in files.items():
        output = destination / name
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("xb") as handle:
            handle.write(data)
        if digest(output.read_bytes()) != digest(data):
            raise ValueError("EXTRACT_DIGEST")
    return {"bytes": len(raw), "sha256": digest(raw), "members": len(files), "python_closure": len(closure)}


class BundleTests(unittest.TestCase):
    def current_files(self):
        root = Path(__file__).resolve().parents[1]
        return {name: (root / name).read_bytes() for name in CURRENT | INIT}

    def test_current_light_bundle_covers_gateway_and_parent_imports(self):
        files = self.current_files()
        self.assertEqual(python_closure(files, CURRENT_SCHEMA), CURRENT)
        for name in CURRENT - ORIGINAL:
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "PYTHON_INVENTORY"):
                python_closure({p: data for p, data in files.items() if p != name}, CURRENT_SCHEMA)

    def test_light_bundle_requires_its_own_exact_version(self):
        files = self.current_files()
        entry = PACKAGE + "rpf112_competition_gateway.py"
        previous = {name: files[name] for name in FIXED_PORT | INIT}
        previous[entry] = b"from .product_local_gateway import server_for"
        self.assertEqual(python_closure(previous, FIXED_PORT_SCHEMA), FIXED_PORT)
        with self.assertRaisesRegex(ValueError, "PYTHON_INVENTORY"):
            python_closure(files, FIXED_PORT_SCHEMA)
        old = {name: previous[name] for name in ORIGINAL | INIT}
        with self.assertRaisesRegex(ValueError, "IMPORT_CLOSURE"):
            python_closure(old, ORIGINAL_SCHEMA)
        # A v1 graph can neither drop an edge nor accept an extra v2 member.
        gateway = PACKAGE + "product_local_gateway.py"
        old[gateway] = b"from .product_local_session import Product\nfrom .product_local_verify import MAX_WITNESS"
        self.assertEqual(python_closure(old, ORIGINAL_SCHEMA), ORIGINAL)
        with self.assertRaisesRegex(ValueError, "PYTHON_INVENTORY"):
            python_closure(files, ORIGINAL_SCHEMA)
        with self.assertRaisesRegex(ValueError, "PYTHON_INVENTORY"):
            python_closure(old, CURRENT_SCHEMA)
        with self.assertRaisesRegex(ValueError, "BUNDLE_SCHEMA"):
            python_closure(files, "runproof-competition-bundle/v4")

    def test_light_bundle_rejects_missing_edges_and_unexpected_paths(self):
        files = self.current_files()
        gateway = PACKAGE + "product_local_gateway.py"
        entry = PACKAGE + "rpf112_competition_gateway.py"
        # Drop just the shared launch dependency, keeping the other thirteen reachable.
        with self.assertRaisesRegex(ValueError, "IMPORT_CLOSURE"):
            python_closure(files | {entry: b"from .product_local_gateway import server_for"}, CURRENT_SCHEMA)
        for edge in (b"", b"from ....outside import test", b"from .extra import test",
                     b"from . import extra", b"import runtime.outside"):
            change = (files[gateway] + b"\n" + edge) if edge else b""
            with self.subTest(edge=edge), self.assertRaisesRegex(ValueError, "IMPORT_CLOSURE"):
                python_closure(files | {gateway: change}, CURRENT_SCHEMA)

        with self.assertRaisesRegex(ValueError, "IMPORT_CLOSURE"):
            python_closure(files | {PACKAGE + "__init__.py": b"from .extra import foo"}, CURRENT_SCHEMA)

    def test_rejects_escape_and_unexpected_members(self):
        for name in ("../outside", "site/../index.html", ".local/token", "site/assets/bad.exe", "site/assets/a.js.map"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "MEMBER_PATH"):
                self.check_entry(name, stat.S_IFREG | 0o644)

    def test_rejects_symlink_and_executable(self):
        for mode in (stat.S_IFLNK | 0o777, stat.S_IFREG | 0o755):
            with self.subTest(mode=mode), self.assertRaisesRegex(ValueError, "MEMBER_TYPE_OR_SIZE"):
                self.check_entry("site/index.html", mode)

    def check_entry(self, name, mode):
        data = BytesIO()
        with zipfile.ZipFile(data, "w") as archive:
            entry = zipfile.ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = mode << 16
            archive.writestr(entry, "sample")
        with zipfile.ZipFile(data) as archive:
            read_members(archive)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify_and_extract(args.archive, args.destination)))
