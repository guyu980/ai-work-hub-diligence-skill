from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / "ai-work-hub-diligence" / "scripts"
sys.path.insert(0, str(SCRIPTS))
from revisit_questions import check


class RevisitTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.project = self.root / "项目/Example"
        self.guide = self.write("输出文档/01_问题清单/2026-04-05_Draft.md", "换线标定工作要多久？\n")

    def write(self, relative, text):
        target = self.project / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
        return target

    def test_sources_and_questions_stay_separate(self):
        self.write("输出文档/01_问题清单/2026-03-24_旧提纲.md", "换线标定工作要多久？")
        self.write("输出文档/02_交流纪要/2026-03-25_纪要.md", "问，换线标定工作要多久？\n\n答，一天。")
        self.write("解析文本/2026-03-25_文字记录.md", "客户讲了换线标定工作。\n")
        self.write("输出文档/Example_项目判断与todo.md", "换线标定工作是关键成本。\n")
        out = check(self.project, self.guide)
        row = out["checks"][0]
        self.assertEqual(row["line"], 1)
        groups = row["candidates"]
        self.assertEqual([len(g) for g in groups.values()], [1, 1, 1, 1])
        self.assertEqual(groups["guide"][0]["date"], "2026-03-24")
        self.assertEqual(groups["minutes"][0]["following"]["line"], 3)
        self.assertEqual(groups["transcript"][0]["date"], "2026-03-25")
        self.assertNotIn("resolved", row)
        self.assertEqual(self.guide.read_text(), "换线标定工作要多久？\n")

    def test_empty_evidence_and_private_content(self):
        self.write("工作区/2026-01-01_文字记录.txt", "换线标定工作")
        path = self.write("原始资料/非访谈.txt", "换线标定工作")
        (path.parent / "transcript.md").symlink_to(path)
        self.write("解析文本/原始文字记录.md", "换线标定工作 password=example")
        self.write("解析文本/智能纪要_文字记录.md", "换线标定工作")
        row = check(self.project, self.guide)["checks"][0]
        self.assertFalse(any(row["candidates"].values()))
        with self.assertRaises(ValueError):
            check(self.project, path)

    def test_self_reference_audit_is_advisory(self):
        self.guide.unlink()
        self.project.joinpath("输出文档/01_问题清单").rmdir()
        self.project.joinpath("输出文档").rmdir()
        self.project.rmdir()
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / "init_historical_review.py"), "--workspace-root", str(self.root),
             "--project-name", "Example", "--sector", "Sample", "--outcome", "invested"],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        state = next((self.project / "输出文档").glob("*状态.json"))
        data = json.loads(state.read_text())
        data["source_refs"] = [data["running_judgment_path"]]
        state.write_text(json.dumps(data))
        audit = subprocess.run([sys.executable, str(SCRIPTS / "audit_workspace.py"),
                                "--workspace-root", str(self.root)], capture_output=True, text=True)
        self.assertEqual(audit.returncode, 0, audit.stdout)
        self.assertIn("only the project's own judgment", audit.stdout)
