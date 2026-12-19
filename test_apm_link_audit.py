import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPT = Path(__file__).resolve().with_name("apm_link_audit.py")


class AuditCLI(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "workspace"
        self.root.mkdir()

    def write(self, name, content="context"):
        target = self.root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return target

    def cli(self, *flags):
        return subprocess.run([sys.executable, str(SCRIPT), str(self.root), *flags],
                              text=True, encoding="utf-8", capture_output=True)

    def test_apm_reported_layout_and_repaired_control(self):
        context = "apm_modules/org/bu/.apm/context/bu-convention.context.md"
        same = "apm_modules/org/team/.apm/context/team-convention.context.md"
        self.write(context)
        self.write(same)
        original = ("[Team](../../" + same + ")\n"
                    "[BU](bu-convention.context.md#rules)\n")
        agent = self.write(".opencode/agents/team.agent.md", original)
        self.write(".github/agents/team.agent.md", original)
        self.write(".agents/skills/team/SKILL.md", "[BU](bu-convention.context.md)\n")
        result = self.cli("--json")
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual((report["files"], report["links"]), (3, 5))
        self.assertEqual(len(report["findings"]), 3)
        for row in report["findings"]:
            self.assertEqual(row["status"], "unique-context-match")
            self.assertEqual(row["candidates"], [context])
            self.assertTrue(row["suggested_target"].endswith(context + ("#rules" if row["line"] == 2 else "")))
        self.assertEqual(agent.read_text(encoding="utf-8"), original)
        for row in report["findings"]:
            doc = self.root / row["file"]
            self.write(row["file"], doc.read_text(encoding="utf-8").replace(row["target"], row["suggested_target"]))
        self.assertEqual(self.cli().returncode, 0)

    def test_distinguishes_ambiguous_missing_and_outside(self):
        self.write("apm_modules/org/one/.apm/context/shared.context.md")
        self.write("apm_modules/org/two/.apm/context/shared.context.md")
        self.write(".github/agents/demo.md",
                   "[A](shared.context.md)\n[B](no-file.md)\n[C](../../../outside.md)\n")
        result = self.cli("--json")
        findings = json.loads(result.stdout)["findings"]
        self.assertEqual(result.returncode, 1)
        self.assertEqual([r["status"] for r in findings],
                         ["ambiguous-context-match", "missing", "outside-workspace"])
        self.assertEqual(len(findings[0]["candidates"]), 2)
        self.assertNotIn("suggested_target", findings[0])

    def test_ignore_nonfile_examples_and_allow_encoded_paths(self):
        self.write(".agents/skills/demo/with space.md")
        self.write(".agents/skills/demo/SKILL.md", """[works](<with space.md>)
[again](with%20space.md "title")
[web](https://example.com/nope)
[anchor](#heading)
[network](//example.com/nope)
<!-- [comment](missing.md) -->
~~~md
[example](missing.md)
~~~
`[inline](missing.md)`
    [indented](missing.md)
""")
        result = self.cli("--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["links"], 2)

    def test_custom_scan_and_no_documents(self):
        self.write("installed/custom/a.md", "[broken](absent.md)")
        self.assertEqual(self.cli().returncode, 2)
        self.assertEqual(self.cli("--scan", "does-not-exist").returncode, 2)
        self.assertEqual(self.cli("--scan", "installed/custom").returncode, 1)
        self.assertEqual(self.cli("--scan", "..").returncode, 2)


if __name__ == "__main__":
    unittest.main()
