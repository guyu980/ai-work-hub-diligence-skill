from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / "ai-work-hub-diligence" / "scripts"
sys.path.insert(0, str(SCRIPTS))
from revisit_questions import check, tokens, windows  # noqa: E402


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

    def test_original_anchor_survives_long_turn_and_spoken_quantity(self):
        self.guide.write_text("说的四万件，是累计验收还是每月要交的计划？")
        self.write("解析文本/2026-03-25_文字记录.md",
                   "这是我们的讨论。" * 68 + "这批交了4万件，返修的另算。")
        self.write("解析文本/2026-03-08_文字记录.md", "这里说的累计，是在谈计划。")
        checks = check(self.project, self.guide, limit=1)["checks"]
        item = checks[0]["candidates"]["transcript"][0]
        self.assertIn("4万件", item["excerpt"])
        self.assertGreater(item["offset"], 0)
        self.assertEqual(item["line"], 1)
        self.assertEqual(item["timing"], "earlier")
        self.assertNotIn("following", item)

    def test_ordinary_conversation_and_timestamps_are_weak_matches(self):
        self.write("解析文本/2026-02-03_文字记录.md",
                   "对，这个对客户可能多一些。\n主持人 00:09:52 客户上次交了。\n刚开始的时候。")
        group = check(self.project, focus=["刚开始的时候，客户可能每周要拿走52台设备吗？",
                                           "客户下单后，52台按什么标准交货？"])["checks"]
        self.assertTrue(all(not row["candidates"]["transcript"] for row in group))

    def test_amount_anchors_do_not_round_or_strip_leading_digits(self):
        self.assertIn("@2亿", tokens("两个亿"))
        self.assertIn("@2亿", tokens("2个亿"))
        for body in ("十二亿", "22亿", "2.3亿", "1.2亿", "1,002亿", "2万亿"):
            self.assertNotIn("@2亿", tokens(body))
        self.assertNotIn("@2万", tokens("2万亿"))

    def test_no_spurious_amount_at_excerpt_boundaries(self):
        for n in (179, 298):
            fragments = windows("说" * n + "12万亿" + "结束" * 200)
            self.assertFalse(any({"@2万", "@12万"} & tokens(text) for _, text in fragments))

    def test_shared_technical_term_can_anchor_a_long_question(self):
        self.write("解析文本/2026-02-03_文字记录.md", "烘烤温度是三十五度。")
        self.write("输出文档/02_交流纪要/2026-02-03_纪要.md", "烘烤要求边缘稳定。")
        focus = "能讲讲烘烤失败那次，从清洗到上料都改过什么？"
        groups = check(self.project, focus=[focus])["checks"][0]["candidates"]
        self.assertTrue(groups["transcript"])
        self.assertTrue(groups["minutes"])

    def test_later_material_and_overlapping_windows(self):
        self.write("输出文档/02_交流纪要/2026-05-08_复盘.md",
                   "继续听。" * 49 + "换线标定工作要多久？" + "继续听。" * 50)
        items = check(self.project, self.guide)["checks"][0]["candidates"]["minutes"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["timing"], "later")
        self.assertIn("换线标定", items[0]["excerpt"])

    def test_short_focus_and_actual_question_can_still_find_a_reply(self):
        self.write("解析文本/2026-02-03_文字记录.md", "烘烤到什么程度？\n温度稳定以后再等十分钟。")
        item = check(self.project, focus=["烘烤"])["checks"][0]["candidates"]["transcript"][0]
        self.assertEqual(item["following"]["line"], 2)

    def test_companion_notes_do_not_count_as_earlier_interviews(self):
        path = "输出文档/01_问题清单/"
        self.write(path + "材料导读.md", "换线标定工作要多久？")
        self.write(path + "Reading Notes.txt", "换线标定要两小时吗？")
        self.write(path + "阅读导读后的访谈提纲.md", "换线标定工作取决于哪道工序？")
        old = check(self.project, self.guide)["checks"][0]["candidates"]["guide"]
        self.assertEqual([r["path"] for r in old], [path + "阅读导读后的访谈提纲.md"])

    def test_metadata_between_turns_preserves_reply_coordinates(self):
        account = '<mention-user id="example-account"/>'
        clock = '<text color="gray">00:02:10</text>'
        body = ("烘烤到什么程度？\n\n" + account + " " + clock + "\n\n"
                "玻璃表面无水汽。" + account + "\n")
        p = self.write("解析文本/文字记录.md", body)
        result = check(self.project, focus=["烘烤"])
        rows = result["checks"][0]["candidates"]["transcript"]
        self.assertEqual(rows[0]["following"]["line"], 5)
        self.assertIn("无水汽", rows[0]["following"]["excerpt"])
        self.assertNotIn("example-account", json.dumps(result))
        self.assertEqual(p.read_text(), body)

    def test_do_not_bridge_omitted_content_or_strip_quoted_speech(self):
        body = ('烘烤状态是什么？\n> 引用旧稿\n无关的另一段。\n'
                '<text color="gray">烘烤日期如下。</text> <text color="gray">00:01:00</text>')
        self.write("解析文本/文字记录.md", body)
        rows = check(self.project, focus=["烘烤"])["checks"][0]["candidates"]["transcript"]
        self.assertEqual({r["line"] for r in rows}, {1, 4})
        self.assertFalse(any("following" in r for r in rows))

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
