"""Exercise the public documentation checker with disposable handbook pages."""

from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest
from urllib.parse import quote


CHECK = runpy.run_path(str(Path(__file__).with_name("verify-public-docs.py")))["check_local_links"]


class PublicDocsTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.book = self.root / "核验 手册.md"
        self.book.write_text("# 核对 Agent 的建议？\n", encoding="utf-8")

    def check(self, text):
        errors = []
        (self.root / "README.md").write_text(text, encoding="utf-8")
        CHECK(self.root, "README.md", text, errors, {})
        return errors

    def test_file_and_section_failures_are_distinct(self):
        link = "[核对](核验%20手册.md#核对-agent-的建议)"
        self.assertEqual(self.check(link), [])
        self.assertEqual(self.check("[核对](" + quote(self.book.name + "#核对-agent-的建议", safe="#") + ")"), [])
        self.assertIn("local link target does not exist", self.check(link.replace("手册", "手册2"))[0])
        broken = link.replace("建议", "提议")
        errors = self.check("第一行\n" + broken)
        self.assertEqual(errors, ["README.md:2: Markdown section does not exist: 核验%20手册.md#核对-agent-的提议"])
        self.book.write_text("# 更名后的操作步骤", encoding="utf-8")
        self.assertIn("Markdown section does not exist", self.check(link)[0])

    def test_same_page_repeated_headings_and_number_collisions(self):
        page = """[第一处](#排查-mcp) [第二处](#排查-mcp-1) [第三处](#排查-mcp-2)
## 排查 MCP
### 排查 MCP-1
## 排查 `MCP` ##
"""
        self.assertEqual(self.check(page), [])
        self.assertIn("#排查-mcp-3", self.check(page + "[`MCP`](#排查-mcp-3)")[0])

    def test_code_examples_cannot_supply_a_missing_heading(self):
        examples = """`[示例](#示例)` [外站](https://example.org/#example)
~~~~markdown
## 示例
~~~
[示例](#示例)
~~~~
```python
# 示例
```
"""
        self.assertEqual(self.check(examples), [])
        self.assertIn("Markdown section does not exist", self.check(examples + "[核对](#示例)")[0])

    def test_heading_uses_displayed_terms_and_preserves_spaces_and_identifiers(self):
        page = "## _核对_  [Agent](#agent) 的 `request_id`！\n### Agent\n"
        self.assertEqual(self.check(page + "[跳转](#核对--agent-的-request_id)"), [])
        self.assertIn("Markdown section does not exist", self.check(page + "[跳转](#核对-agent-的-request_id)")[0])

    def test_encoded_path_must_stay_inside_the_repository(self):
        for path in ("../outside.md", "%2e%2e%2foutside.md"):
            with self.subTest(path=path):
                self.assertIn("escapes repository", self.check(f"[详情]({path}#section)")[0])


if __name__ == "__main__":
    unittest.main()
