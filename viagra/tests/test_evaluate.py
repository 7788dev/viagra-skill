import tempfile
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from check_memory import validate_project
from evaluate import prepare, snapshot, verify


class EvaluationCases(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="viagra-eval-")
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name).resolve() / "case"

    def test_all_prepared_cases_have_valid_memory(self):
        for case in ("small-change", "repeat-check", "retrieve-decision"):
            with self.subTest(case=case):
                directory = self.directory.parent / case
                result = prepare(directory, case)
                self.assertTrue(Path(result["prompt"]).is_file())
                self.assertFalse(validate_project(Path(result["project"])).issues)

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
