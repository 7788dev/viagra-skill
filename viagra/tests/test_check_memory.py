import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from check_memory import validate_project


class MemoryChecks(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="viagra-check-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.records = []

    def write(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def note(self, identity="adr-0001", status="implemented", *, filename=None, extra=""):
        filename = filename or f"{identity}-example.md"
        path = self.write(
            ".agents/notes/" + filename,
            f"# Example decision\n\nID: {identity}\nStatus: {status}\nCreated: 2026-12-12\n"
            f"Scope: src/example\nEvidence: Synthetic confirmed test fixture.\n{extra}\n"
            "## Problem\n\nA test constraint.\n\n## Decision\n\nA verified test choice.\n\n"
            "## Alternatives considered\n\nNo other comparison is claimed.\n\n## Consequences\n\nA test consequence.\n",
        )
        self.records.append((path, status))
        rows = "\n".join(f"| Example | src/example | {state} | [record]({record.relative_to(self.root / '.agents/notes').as_posix()}) |" for record, state in self.records)
        self.write(".agents/notes/README.md", "# Notes\n\nMemory-Schema: 2\n\n| Topic | Scope | Status | Record |\n|---|---|---|---|\n" + rows + "\n")
        return path

    def codes(self, report):
        return {issue.code for issue in report.issues}

    def snapshot(self):
        return {path.relative_to(self.root).as_posix(): (path.read_bytes(), path.stat().st_mtime_ns) for path in self.root.rglob("*") if path.is_file()}

    def test_absent_memory_is_a_read_only_noop(self):
        self.write("README.md", "[Unrelated broken link](missing.md)\n")
        before = self.snapshot()
        report = validate_project(self.root)
        self.assertEqual(report.files, 0)
        self.assertFalse(report.errors)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.root / ".agents").exists())

    def test_valid_record_is_not_changed_by_repeated_checks(self):
        self.note()
        before = self.snapshot()
        for _ in range(2):
            report = validate_project(self.root)
            self.assertFalse(report.issues, report.issues)
        self.assertEqual(self.snapshot(), before)

    def test_inline_code_metadata_retains_its_values(self):
        path = self.note()
        text = path.read_text(encoding="utf-8")
        for plain, formatted in (
            ("ID: adr-0001", "ID: `adr-0001`"),
            ("Status: implemented", "Status: ``implemented``"),
            ("Created: 2026-12-12", "Created: `2026-12-12`"),
            ("Scope: src/example", "Scope: `src/cache.py`"),
            ("Evidence: Synthetic confirmed test fixture.", "Evidence: `[example](missing.md)`"),
        ):
            text = text.replace(plain, formatted)
        path.write_text(text + "\n```markdown\nScope: ignored\n```\n<!-- Status: proposed -->\n", encoding="utf-8")
        before = self.snapshot()
        report = validate_project(self.root)
        self.assertFalse(report.issues, report.issues)
        self.assertEqual(self.snapshot(), before)

    def test_inline_code_index_status_is_checked(self):
        self.note()
        guide = self.root / ".agents/notes/README.md"
        text = guide.read_text(encoding="utf-8").replace("| implemented |", "| `implemented` |")
        for header in ("Status", "`Status`"):
            with self.subTest(header=header):
                formatted = text.replace("| Status |", f"| {header} |")
                guide.write_text(formatted, encoding="utf-8")
                self.assertFalse(validate_project(self.root).issues)
                guide.write_text(formatted.replace("| `implemented` |", "| `proposed` |"), encoding="utf-8")
                issues = validate_project(self.root).errors
                self.assertEqual([issue.code for issue in issues], ["index-status"])
                self.assertEqual(issues[0].line, 7)

    def test_inline_reference_html_unicode_and_encoded_links(self):
        self.write("文档/配置 (v2).md", "# 配置\n\n## Use `cache`\n\n## Use `cache`\n")
        self.write("AGENTS.md", '[配置](<文档/配置 (v2).md#配置>)\n[缓存](文档/配置%20%28v2%29.md#use-cache-1)\n[来源][docs]\n[docs]: <文档/配置 (v2).md>\n<a href="文档/配置%20%28v2%29.md#use-cache">link</a>\n')
        self.assertFalse(validate_project(self.root).issues)

    def test_reference_index_links_are_checked_at_the_usage_line(self):
        self.note()
        for usage in ("[record][Cache Decision]", "[Cache Decision][]", "[Cache Decision]"):
            with self.subTest(usage=usage):
                text = (
                    "# Notes\n\n| Topic | Scope | Status | Record |\n|---|---|---|---|\n"
                    f"| Cache | src/cache.py | implemented | {usage} |\n\n"
                    "[  CACHE   decision  ]: adr-0001-example.md\n"
                )
                self.write(".agents/notes/README.md", text)
                self.assertFalse(validate_project(self.root).issues)
                self.write(".agents/notes/README.md", text.replace("| implemented |", "| proposed |"))
                issues = validate_project(self.root).errors
                self.assertEqual([issue.code for issue in issues], ["index-status"])
                self.assertEqual(issues[0].line, 5)

    def test_unused_reference_definitions_do_not_count_as_index_entries(self):
        self.note()
        self.write(
            ".agents/notes/README.md",
            '# Notes\n\n`[cache]`\n<!-- [record][cache] -->\n```markdown\n[cache][]\n```\n'
            '\n[cache]: adr-0001-example.md "[cache]"\n',
        )
        self.assertEqual(self.codes(validate_project(self.root)), {"missing-index"})

    def test_broken_reference_link_reports_its_usage_line(self):
        self.write("AGENTS.md", "# Rules\n\n[missing][doc]\n\n[doc]: missing.md\n")
        issues = validate_project(self.root).errors
        self.assertEqual([issue.code for issue in issues], ["broken-link"])
        self.assertEqual(issues[0].line, 3)

    def test_inline_link_takes_precedence_over_a_shortcut_reference(self):
        self.write("doc.md", "# Existing\n")
        self.write("AGENTS.md", "[doc](doc.md)\n\n[doc]: missing.md\n")
        self.assertFalse(validate_project(self.root).issues)

    def test_balanced_parentheses_in_link_paths(self):
        self.write("config(v2).md", "# Config\n")
        self.write("AGENTS.md", "[config](config(v2).md)\n")
        self.assertFalse(validate_project(self.root).issues)

    def test_broken_local_link_reports_its_line(self):
        self.write("AGENTS.md", "# Rules\n\n[missing](missing.md)\n")
        report = validate_project(self.root)
        self.assertIn("broken-link", self.codes(report))
        self.assertEqual(report.errors[0].line, 3)

    def test_undefined_reference_links_are_detected(self):
        self.write("AGENTS.md", "[missing][undefined]\n[also missing][]\n")
        report = validate_project(self.root)
        self.assertEqual(len(report.errors), 2)
        self.assertEqual(self.codes(report), {"undefined-reference"})

    def test_missing_markdown_anchor_is_detected(self):
        self.write("doc.md", "# Existing\n")
        self.write("AGENTS.md", "[wrong](doc.md#absent)\n")
        self.assertIn("broken-anchor", self.codes(validate_project(self.root)))

    def test_code_examples_and_comments_are_not_live_links_or_metadata(self):
        self.write("AGENTS.md", "`[example](missing.md)`\n<!-- [ignored](missing.md) -->\n```markdown\nID: adr-0001\n[template](missing.md)\n```\n")
        self.assertFalse(validate_project(self.root).issues)

    def test_remote_links_are_not_requested_and_absolute_local_links_fail(self):
        self.write("AGENTS.md", "[remote](https://invalid.example/no-network)\n[local](C:/outside.md)\n")
        report = validate_project(self.root)
        self.assertEqual(self.codes(report), {"absolute-link"})

    def test_duplicate_identity_is_detected(self):
        self.note(filename="adr-0001-first.md")
        self.note(filename="adr-0001-second.md")
        self.assertIn("duplicate-id", self.codes(validate_project(self.root)))

    def test_new_record_requires_metadata(self):
        self.write(".agents/notes/adr-0001-empty.md", "# Empty\n")
        self.assertIn("missing-metadata", self.codes(validate_project(self.root)))

    def test_metadata_is_scoped_to_record_headers(self):
        path = self.note()
        ordinary = "# Plan\n\n## A\nStatus: stable\n\n## B\nStatus: stable\n"
        self.write("AGENTS.md", ordinary + "\n[Index](.agents/notes/README.md)\n")
        self.write(".agents/notes/other.md", "Status: stable\n" + ordinary)
        path.write_text(path.read_text(encoding="utf-8") + "\nStatus: part of the discussion\n", encoding="utf-8")
        self.assertFalse(validate_project(self.root, strict=True).issues)
        path.write_text(path.read_text(encoding="utf-8").replace("ID:", "Status: proposed\nID:"), encoding="utf-8")
        self.assertIn("duplicate-field", self.codes(validate_project(self.root)))

    def test_examples_in_unrelated_notes_do_not_claim_an_identity(self):
        self.write('.agents/notes/guide.md', (
            '# Guide\nID: user-guide\nStatus: published\n\n## Sample\n'
            '```markdown\nID: adr-1234\n```\n<!--\nID: lesson-1234\n-->\n'
        ))
        self.write('.agents/notes/other.md', 'Status: ok\nStatus: ok\n\n## Section\nID: lesson-0001\n')
        report = validate_project(self.root, strict=True)
        self.assertEqual(report.notes, 0)
        self.assertFalse(report.issues, report.issues)

    def test_modern_filename_must_match_identity(self):
        self.note(filename="adr-0002-example.md")
        self.assertIn("id-filename", self.codes(validate_project(self.root)))

    def test_strict_checks_require_actual_body_content(self):
        path = self.note()
        metadata = path.read_text(encoding="utf-8").split("## Problem")[0]
        for body in ("", "## Problem\n\n## Decision\n<!-- missing -->\n## Alternatives considered\n## Consequences\n"):
            path.write_text(metadata + body, encoding="utf-8")
            self.assertIn("missing-section", self.codes(validate_project(self.root, strict=True)))
            self.assertFalse(validate_project(self.root).errors)

    def test_nonempty_code_section_counts_but_example_headings_do_not(self):
        path = self.note()
        self.write('AGENTS.md', '[Notes](.agents/notes/README.md)\n')
        text = path.read_text(encoding='utf-8').replace('A verified test choice.', '```text\nsetting = true\n```')
        path.write_text(text, encoding='utf-8')
        self.assertFalse(validate_project(self.root, strict=True).issues)
        for changed in (text.replace('setting = true', ''), text.replace('## Decision\n\n```text', '```text\n## Decision')):
            path.write_text(changed, encoding='utf-8')
            self.assertIn('missing-section', self.codes(validate_project(self.root, strict=True)))

    def test_pending_decision_is_not_a_successor(self):
        self.note(status="superseded", extra="Superseded-by: [new](adr-0002-example.md)\n")
        self.note("adr-0002", "accepted", extra="Supersedes: [old](adr-0001-example.md)\n")
        self.assertEqual(self.codes(validate_project(self.root)), {"unimplemented-successor"})

    def test_current_and_historical_links_in_agents(self):
        self.note(status="superseded", extra="Superseded-by: [new](adr-0002-example.md)\n")
        self.note("adr-0002", extra="Supersedes: [old](adr-0001-example.md)\n")
        link = "[缓存窗口](.agents/notes/adr-0001-example.md)"
        for prefix in ("Current: ", "缓存现行规则遵循"):
            self.write("AGENTS.md", "[索引](.agents/notes/README.md)\n" + prefix + link)
            self.assertEqual([i.code for i in validate_project(self.root).errors], ["stale-rule"])
        self.write("AGENTS.md", "[索引](.agents/notes/README.md)\n历史依据 " + link)
        self.assertFalse(validate_project(self.root).issues)
        self.write("AGENTS.md", "[索引](.agents/notes/README.md)\n" + link)
        self.assertEqual([(i.code, i.level) for i in validate_project(self.root).issues], [("stale-rule", "warning")])

    def test_only_primary_index_links_cover_records(self):
        self.note(status="superseded", extra="Superseded-by: [new](adr-0002-example.md)\n")
        self.note("adr-0002", extra="Supersedes: [old](adr-0001-example.md)\n")
        index = self.root / ".agents/notes/README.md"
        lines = index.read_text(encoding="utf-8").splitlines()
        lines[-2] = lines[-2][:-1] + "→ [current](adr-0002-example.md) |"
        index.write_text("\n".join(lines), encoding="utf-8")
        self.assertFalse(validate_project(self.root).issues)
        lines[-1] = "\nIn prose: [current](adr-0002-example.md)"
        index.write_text("\n".join(lines), encoding="utf-8")
        self.assertEqual(self.codes(validate_project(self.root)), {"missing-index"})

    def test_primary_column_ignores_scope_links_and_detects_duplicate_rows(self):
        self.note()
        self.note('adr-0002', status='proposed')
        row = '| 缓存 | [关联](adr-0002-example.md) | implemented | [本条](adr-0001-example.md) |\n'
        table = ('| 主题 | 范围 | 状态 | 记录 |\n|---|---|---|---|\n' + row +
                 '| 更新 | src | proposed | [提案](adr-0002-example.md) |\n')
        self.write('.agents/notes/README.md', table)
        self.assertFalse(validate_project(self.root).issues)
        self.write('.agents/notes/README.md', table + row)
        self.assertEqual([i.code for i in validate_project(self.root).errors], ['duplicate-index'])

    def test_strict_legacy_index_needs_entry_but_not_separate_guide(self):
        self.note()
        self.assertFalse(validate_project(self.root).issues)
        self.assertEqual(self.codes(validate_project(self.root, strict=True)), {'missing-entry'})
        self.write('AGENTS.md', '[Notes](.agents/notes/README.md)\n')
        self.assertFalse(validate_project(self.root, strict=True).issues)

    def test_schema_three_requires_reachable_navigation(self):
        self.write(".agents/notes/README.md", "# Notes\n\nMemory-Schema: 3\n")
        self.assertTrue({"missing-entry", "missing-guide"} <= self.codes(validate_project(self.root)))
        self.write(".agents/notes/MAINTENANCE.md", "# Rules\n")
        self.write(".agents/notes/README.md", "Memory-Schema: 3\n\n[Rules](MAINTENANCE.md)\n")
        self.write("AGENTS.md", "# Unrelated rules\n")
        self.assertIn("missing-entry", self.codes(validate_project(self.root)))
        entry = self.write("src/AGENTS.md", "[Notes](../.agents/notes/README.md)\n")
        self.assertFalse(validate_project(self.root, extra_paths=[entry]).issues)

    def test_workflow_entry_only_required_for_managed_skills(self):
        self.write(".agents/skills/third-party/SKILL.md", "# Unrelated\n")
        self.assertFalse(validate_project(self.root).issues)
        self.write(".agents/skills/cache/SKILL.md", "---\nname: cache\n---\n<!-- project-memory-workflow -->\n# Cache\n")
        self.assertIn("missing-workflow", self.codes(validate_project(self.root)))
        self.write(".agents/notes/README.md", "[Cache](../skills/cache/SKILL.md)\n")
        self.assertFalse(validate_project(self.root).issues)

    def test_workflow_marker_inside_an_example_is_not_an_opt_in(self):
        header = '---\nname: unrelated\ndescription: Examples\n---\n'
        marker = '<!-- project-memory-workflow -->\n'
        path = '.agents/skills/unrelated/SKILL.md'
        self.write(path, header + '# Example\n```markdown\n' + marker + '```\n')
        self.assertFalse(validate_project(self.root, strict=True).issues)
        self.write(path, header + '\n' + marker + '# Managed workflow\n')
        self.assertEqual(self.codes(validate_project(self.root)), {'missing-workflow'})

    def test_lessons_have_their_own_metadata_and_lifecycle(self):
        self.write("AGENTS.md", "[Notes](.agents/notes/README.md)\n")
        self.write(".agents/notes/README.md", "| Noise | src | active | [Lesson](lesson-0001-noise.md) |\n")
        content = ("# Noise\n\nID: lesson-0001\nStatus: active\nVerified: 2026-12-12\nScope: src\n"
                   "Evidence: Verified test output\nReview-when: upgrade\n\n## 现象\nNoise\n## 原因\nDrift\n## 解决方法\nReset\n")
        path = self.write(".agents/notes/lesson-0001-noise.md", content)
        self.assertFalse(validate_project(self.root, strict=True).issues)
        for old, new, code in (("active", "implemented", "invalid-status"), ("active", "archived", "archive-date"),
                               ("2026-12-12", "2026-02-30", "invalid-date"), ("Verified:", "Tested:", "missing-metadata")):
            path.write_text(content.replace(old, new), encoding="utf-8")
            self.assertIn(code, self.codes(validate_project(self.root)))

    def test_malformed_replacement_link_is_reported_without_crashing(self):
        self.note(status="superseded", extra="Superseded-by: [bad](https://[invalid)\n")
        self.assertIn("invalid-link", self.codes(validate_project(self.root)))

    def test_invalid_status_and_calendar_date_are_detected(self):
        path = self.note(status="unknown")
        path.write_text(path.read_text(encoding="utf-8").replace("2026-12-12", "2026-02-30"), encoding="utf-8")
        self.assertTrue({"invalid-status", "invalid-date"} <= self.codes(validate_project(self.root)))

    def test_archive_date_is_required(self):
        path = self.note(status="archived")
        self.assertIn("archive-date", self.codes(validate_project(self.root)))
        path.write_text(path.read_text(encoding="utf-8") + "\nArchived: 2026-12-12\n", encoding="utf-8")
        self.assertFalse(validate_project(self.root).issues)

    def test_valid_replacement_keeps_stable_paths_and_is_read_only(self):
        self.note(status="superseded", extra="Superseded-by: [new](adr-0002-example.md)\n")
        self.note("adr-0002", extra="Supersedes: [old](adr-0001-example.md)\n")
        before = self.snapshot()
        self.assertFalse(validate_project(self.root).issues)
        self.assertEqual(self.snapshot(), before)

    def test_archived_decision_can_keep_its_replacement_chain(self):
        self.note(status='archived', extra='Archived: 2026-12-12\nSuperseded-by: [new](adr-0002-example.md)\n')
        self.note('adr-0002', extra='Supersedes: [old](adr-0001-example.md)\n')
        self.write('AGENTS.md', '[Notes](.agents/notes/README.md)\nHistory: [old](.agents/notes/adr-0001-example.md)\n')
        self.assertFalse(validate_project(self.root, strict=True).issues)

    def test_replacement_requires_a_reciprocal_link(self):
        self.note(status="superseded", extra="Superseded-by: [new](adr-0002-example.md)\n")
        self.note("adr-0002")
        self.assertIn("replacement-backlink", self.codes(validate_project(self.root)))

    def test_code_example_is_not_a_replacement_link(self):
        self.note(status="superseded", extra="Superseded-by: `[new](adr-0002-example.md)`\n")
        self.note("adr-0002")
        self.assertIn("replacement-link", self.codes(validate_project(self.root)))

    def test_unimplemented_successor_cannot_replace_current_decision(self):
        self.note(status="superseded", extra="Superseded-by: [new](adr-0002-example.md)\n")
        self.note("adr-0002", "proposed", extra="Supersedes: [old](adr-0001-example.md)\n")
        self.assertIn("unimplemented-successor", self.codes(validate_project(self.root)))

    def test_replacement_cycle_is_detected(self):
        self.note(status="superseded", extra="Superseded-by: [new](adr-0002-example.md)\nSupersedes: [new](adr-0002-example.md)\n")
        self.note("adr-0002", "superseded", extra="Superseded-by: [old](adr-0001-example.md)\nSupersedes: [old](adr-0001-example.md)\n")
        self.assertIn("replacement-cycle", self.codes(validate_project(self.root)))

    def test_missing_index_entry_and_stale_index_status_are_detected(self):
        self.note()
        guide = self.root / ".agents/notes/README.md"
        guide.write_text("# No index\n", encoding="utf-8")
        self.assertIn("missing-index", self.codes(validate_project(self.root)))
        guide.write_text("| Example | src/example | proposed | [record](adr-0001-example.md) |\n", encoding="utf-8")
        self.assertIn("index-status", self.codes(validate_project(self.root)))

    def test_unknown_index_status_is_not_silently_accepted(self):
        self.note()
        guide = self.root / ".agents/notes/README.md"
        guide.write_text(guide.read_text(encoding="utf-8").replace("| implemented |", "| future |"), encoding="utf-8")
        self.assertIn("index-status", self.codes(validate_project(self.root)))

    def test_legacy_record_warns_by_default_and_fails_strict_checks(self):
        self.write(".agents/notes/implemented/architecture/2026-12-12-old.md", "# Old\n\nStatus: implemented\n")
        normal = validate_project(self.root)
        self.assertTrue(normal.issues)
        self.assertFalse(normal.errors)
        self.assertTrue(validate_project(self.root, strict=True).errors)

    def test_legacy_status_conflict_is_reported(self):
        self.write(".agents/notes/implemented/architecture/2026-12-12-old.md", "# Old\n\nStatus: proposed\n")
        self.assertIn("directory-status", self.codes(validate_project(self.root)))

    def test_identified_legacy_record_can_change_status_without_moving(self):
        self.note(status="superseded", filename="implemented/architecture/2026-12-12-old.md", extra="Superseded-by: [new](../../adr-0002-example.md)\n")
        self.note("adr-0002", extra="Supersedes: [old](implemented/architecture/2026-12-12-old.md)\n")
        self.assertFalse(validate_project(self.root).issues)

    def test_cli_returns_json_and_nonzero_status_without_writing(self):
        self.write("AGENTS.md", "[missing](missing.md)\n")
        before = self.snapshot()
        result = subprocess.run([sys.executable, "-B", str(SCRIPTS / "check_memory.py"), str(self.root), "--json"], capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)["issues"][0]["code"], "broken-link")
        self.assertEqual(self.snapshot(), before)


if __name__ == "__main__":
    unittest.main()
