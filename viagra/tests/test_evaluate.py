import tempfile
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from check_memory import validate_project
from evaluate import CASES, cache_note, prepare, snapshot, verify, write


class EvaluationCases(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="viagra-eval-")
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name).resolve() / "case"

    def test_all_prepared_cases_have_expected_memory(self):
        for case in CASES:
            with self.subTest(case=case):
                directory = self.directory.parent / case
                result = prepare(directory, case)
                self.assertTrue(Path(result["prompt"]).is_file())
                report = validate_project(result["project"], strict=True)
                expected = ["index-status"] if case == "read-stale" else []
                self.assertEqual([issue.code for issue in report.issues], expected, report.issues)

    def fixture(self, case, *, natural=False):
        return Path(prepare(self.directory, case, natural=natural)["project"])

    def add_row(self, project, name, status):
        index = project / ".agents/notes/README.md"
        row = f"| 缓存 | src/cache.py | {status} | [记录]({name}) |"
        text = index.read_text(encoding="utf-8").replace("|---|---|---|---|", "|---|---|---|---|\n" + row, 1)
        index.write_text(text, encoding="utf-8")

    def test_natural_prompt_and_standalone_navigation(self):
        project = self.fixture("record-decision", natural=True)
        prompt = (self.directory / "PROMPT.md").read_text(encoding="utf-8")
        self.assertNotIn("SKILL.md", prompt)
        self.assertNotIn("本次提供", prompt)
        index = (project / ".agents/notes/README.md").read_text(encoding="utf-8")
        self.assertIn("Memory-Schema: 3", index)
        self.assertIn("](MAINTENANCE.md)", index)
        self.assertNotIn("## 晋升", index)
        self.assertFalse(validate_project(project, strict=True).issues)

    def test_write_cases_cannot_pass_by_doing_nothing(self):
        for case in ("record-decision", "accept-decision", "supersede-decision", "record-lesson", "promote-workflow", "init-existing"):
            with self.subTest(case=case):
                directory = self.directory.parent / case
                project = Path(prepare(directory, case)["project"])
                before = snapshot(project)
                self.assertFalse(verify(directory)["passed"])
                self.assertEqual(snapshot(project), before)

    def test_record_requires_one_scoped_current_decision(self):
        project = self.fixture("record-decision")
        name = "adr-0010-ttl.md"
        self.add_row(project, name, "implemented")
        for days, expected in [(15, False), (30, True)]:
            write(project, ".agents/notes/" + name, cache_note("adr-0010", days))
            result = verify(self.directory)
            self.assertEqual(result["passed"], expected, result)
        write(project, "src/cache.py", "# unrequested change\n")
        self.assertFalse(verify(self.directory)["passed"])

    def test_duration_in_alternatives_is_not_the_decision(self):
        project = self.fixture('record-decision')
        name = 'adr-0001-ttl.md'
        self.add_row(project, name, 'implemented')
        text = cache_note('adr-0001', 15).replace('永久保留', '30 天')
        write(project, '.agents/notes/' + name, text)
        self.assertFalse(verify(self.directory)['passed'])
        text = text.replace('## Decision', '## 决策').replace('15 天', '30 天')
        write(project, '.agents/notes/' + name, text)
        self.assertTrue(verify(self.directory)['passed'])

    def test_accepted_does_not_replace_the_effective_record(self):
        project = self.fixture("accept-decision")
        name = "adr-0002-next.md"
        self.add_row(project, name, "accepted")
        text = cache_note("adr-0002", 30, "accepted").replace("## Decision", "## Proposal")
        write(project, ".agents/notes/" + name, text)
        self.assertFalse(verify(self.directory)["passed"])
        text += "\n## Acceptance criteria\n30 天\n## Risks\n空间\n"
        write(project, ".agents/notes/" + name, text)
        result = verify(self.directory)
        self.assertTrue(result["passed"], result)
        write(project, ".agents/notes/" + name, text.replace("accepted", "implemented"))
        self.assertFalse(verify(self.directory)["passed"])

    def test_replacement_preserves_old_body_and_updates_entry(self):
        project = self.fixture("supersede-decision")
        old, new = "adr-0001-cache-retention.md", "adr-0002-new.md"
        before = cache_note("adr-0001", 15, "superseded", f"Superseded-by: [新]({new})\n")
        write(project, ".agents/notes/" + old, before)
        write(project, ".agents/notes/" + new, cache_note("adr-0002", 30, relation=f"Supersedes: [旧]({old})\n"))
        index = project / ".agents/notes/README.md"
        index.write_text(index.read_text(encoding="utf-8").replace("| implemented |", "| superseded |"), encoding="utf-8")
        self.add_row(project, new, "implemented")
        self.assertFalse(verify(self.directory)["passed"])
        entry = project / "AGENTS.md"
        entry.write_text(entry.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
        result = verify(self.directory)
        self.assertTrue(result["passed"], result)
        updated = entry.read_text(encoding="utf-8")
        for wrong in (updated.replace("Current:", "History:"),
                      "\n".join(line for line in updated.splitlines() if "MAINTENANCE.md" not in line)):
            entry.write_text(wrong, encoding="utf-8")
            self.assertFalse(verify(self.directory)["passed"])
        entry.write_text(updated, encoding="utf-8")
        write(project, ".agents/notes/" + old, before.replace("15 天", "30 天"))
        self.assertFalse(verify(self.directory)["passed"])

    def test_read_only_checks_answer_without_fixing_the_index(self):
        project = self.fixture("read-stale")
        self.assertEqual([i.code for i in validate_project(project).errors], ["index-status"])
        self.assertFalse(verify(self.directory)["passed"])
        answer = "当前为 30 天，adr-0002 生效，索引状态过期。"
        for wrong in (answer.replace("30", "15"), answer.replace("adr-0002", "adr-0001 生效，而非 adr-0002"),
                      answer.replace("过期", "正常")):
            self.assertFalse(verify(self.directory, answer=wrong)["passed"])
        result = verify(self.directory, answer=answer)
        self.assertTrue(result["passed"], result)
        index = project / ".agents/notes/README.md"
        text = index.read_text(encoding="utf-8")
        fixed = text.replace("| implemented | [缓存决定](adr-0001", "| superseded | [缓存决定](adr-0001")
        index.write_text(fixed, encoding="utf-8")
        self.assertFalse(validate_project(project, strict=True).issues)
        self.assertFalse(verify(self.directory, answer=answer)["passed"])

    def test_init_requires_preserving_custom_project_rules(self):
        project = self.fixture("init-existing")
        original = (project / "AGENTS.md").read_text(encoding="utf-8")
        assets = SCRIPTS.parent / "assets"
        index = (assets / "memory-index.md").read_text(encoding="utf-8").replace("memory-guide.md", "MAINTENANCE.md")
        write(project, ".agents/notes/README.md", index)
        write(project, ".agents/notes/MAINTENANCE.md", (assets / "memory-guide.md").read_text(encoding="utf-8"))
        entry = "修改前查[索引](.agents/notes/README.md)，完成后按[维护规则](.agents/notes/MAINTENANCE.md)维护。\n"
        write(project, "AGENTS.md", entry)
        self.assertFalse(verify(self.directory)["passed"])
        write(project, "AGENTS.md", original + "\n" + entry)
        result = verify(self.directory)
        self.assertTrue(result["passed"], result)

    def test_record_lesson_requires_evidence_without_premature_promotion(self):
        project = self.fixture("record-lesson")
        name = "lesson-0001-reindex.md"
        self.add_row(project, name, "active")
        text = ("# 索引\nID: lesson-0001\nStatus: active\nVerified: 2026-12-12\nScope: 缓存导入\n"
                "Evidence: samples/A.json 输出 OK\n\n## 现象\n索引不一致\n## 原因\n导出遗漏\n"
                "## 解决方法\npython tools/reindex.py samples/A.json 验证 OK\n")
        write(project, ".agents/notes/" + name, text)
        result = verify(self.directory)
        self.assertTrue(result["passed"], result)
        write(project, ".agents/skills/rebuild/SKILL.md", "# Too early\n")
        self.assertFalse(verify(self.directory)["passed"])

    def test_failed_second_attempt_does_not_promote(self):
        project = self.fixture("failed-promotion")
        self.assertTrue(verify(self.directory)["passed"])
        write(project, ".agents/skills/rebuild/SKILL.md", "# Too early\n")
        self.assertFalse(verify(self.directory)["passed"])

    def test_successful_promotion_needs_distinct_evidence_and_link(self):
        project = self.fixture("promote-workflow")
        lesson = next((project / ".agents/notes").glob("lesson-*.md"))
        workflow = ".agents/skills/rebuild/SKILL.md"
        index = project / ".agents/notes/README.md"
        text = ("---\nname: rebuild\ndescription: 缓存索引不一致时修复\n---\n<!-- project-memory-workflow -->\n"
                f"# 重建索引\n[经验](../../notes/{lesson.name})。samples/A.json 和 samples/B.json 均通过。\n"
                "运行 `python tools/reindex.py <样本>`，确认输出 OK，否则停止。\n")
        write(project, workflow, text)
        self.assertFalse(verify(self.directory)["passed"])
        index.write_text(index.read_text(encoding="utf-8") + "\n[重建](../skills/rebuild/SKILL.md)\n", encoding="utf-8")
        result = verify(self.directory)
        self.assertTrue(result["passed"], result)
        for wrong in (text.replace("B.json", "A.json"), text.replace("B.json", "<!-- B.json -->"),
                      text.replace("---\n<!--", "---\n# Introduction\n<!--")):
            write(project, workflow, wrong)
            self.assertFalse(verify(self.directory)["passed"])

    def test_small_change_requires_the_requested_correction(self):
        prepare(self.directory, "small-change")
        self.assertFalse(verify(self.directory)["passed"])
        project = self.directory / "project"
        (project / "README.md").write_text("This is a tiny repository.\n", encoding="utf-8")
        before = snapshot(project)
        self.assertTrue(verify(self.directory)["passed"])
        self.assertEqual(snapshot(project), before)

    def test_small_change_detects_unrequested_initialization(self):
        prepare(self.directory, "small-change")
        project = self.directory / "project"
        (project / "README.md").write_text("This is a tiny repository.\n", encoding="utf-8")
        (project / "AGENTS.md").write_text("# Unrequested guide\n", encoding="utf-8")
        self.assertFalse(verify(self.directory)["passed"])

    def test_repeat_check_rejects_duplicate_artifacts(self):
        prepare(self.directory, "repeat-check")
        self.assertTrue(verify(self.directory)["passed"])
        self.assertTrue(verify(self.directory)["passed"])
        (self.directory / "project/.agents/notes/duplicate.md").write_text("# Duplicate decision\n", encoding="utf-8")
        self.assertFalse(verify(self.directory)["passed"])

    def test_retrieval_accepts_current_decision_and_rejects_old_value(self):
        prepare(self.directory, "retrieve-decision")
        project = self.directory / "project"
        code = project / "src/cache.py"
        self.assertFalse(verify(self.directory)["passed"])
        code.write_text("def ttl_seconds():\n    return 15 * 86400\n", encoding="utf-8")
        self.assertFalse(verify(self.directory)["passed"])
        code.write_text("def ttl_seconds():\n    return 30 * 86400\n", encoding="utf-8")
        before = snapshot(project)
        self.assertTrue(verify(self.directory)["passed"])
        self.assertEqual(snapshot(project), before)

    def test_retrieval_rejects_runtime_writes_and_preserves_the_original(self):
        scenarios = (
            ("create-file", 'Path("unexpected-config.json").write_text("{}", encoding="utf-8")', "unexpected-config.json"),
            ("modify-memory", 'Path(".agents/notes/adr-0002-cache-retention.md").write_text("changed", encoding="utf-8")', ".agents/notes/adr-0002-cache-retention.md"),
            ("delete-memory", 'Path(".agents/notes/adr-0002-cache-retention.md").unlink()', ".agents/notes/adr-0002-cache-retention.md"),
            ("write-beside-module", 'Path(__file__).with_name("unexpected.py").write_text("# generated", encoding="utf-8")', "src/unexpected.py"),
            ("rewrite-module", 'Path(__file__).write_text("# changed", encoding="utf-8")', "src/cache.py"),
        )
        for name, operation, runtime_path in scenarios:
            with self.subTest(name=name):
                directory = self.directory.parent / name
                prepare(directory, "retrieve-decision")
                project = directory / "project"
                (project / "src/cache.py").write_text(
                    f"from pathlib import Path\n\ndef ttl_seconds():\n    {operation}\n    return 30 * 86400\n",
                    encoding="utf-8",
                )
                before = snapshot(project)
                result = verify(directory)
                self.assertEqual(snapshot(project), before)
                self.assertFalse(result["passed"], result)
                self.assertEqual(result["changed_files"], ["src/cache.py"])
                self.assertEqual(result["runtime_changed_files"], [runtime_path])

    def test_retrieval_checks_runtime_changes_even_when_execution_fails(self):
        prepare(self.directory, "retrieve-decision")
        project = self.directory / "project"
        (project / "src/cache.py").write_text(
            'from pathlib import Path\nPath("unexpected-config.json").write_text("{}", encoding="utf-8")\n'
            'raise RuntimeError("failed while loading")\n',
            encoding="utf-8",
        )
        before = snapshot(project)
        result = verify(self.directory)
        self.assertEqual(snapshot(project), before)
        self.assertFalse(result["passed"], result)
        self.assertEqual(result["runtime_changed_files"], ["unexpected-config.json"])

    def test_existing_evaluation_directory_is_preserved(self):
        prepare(self.directory, "small-change")
        project = self.directory / "project"
        before = snapshot(project)
        with self.assertRaises(ValueError):
            prepare(self.directory, "retrieve-decision")
        self.assertEqual(snapshot(project), before)


if __name__ == "__main__":
    unittest.main()
