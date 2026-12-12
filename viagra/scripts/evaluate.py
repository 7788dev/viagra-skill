#!/usr/bin/env python3
"""Prepare synthetic cases and verify outcomes; never invokes a model or API."""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
from check_memory import (
    CURRENT_RULE_RE, local_target, markdown_links, read_metadata, record_sections,
    validate_project, visible_text, workflow_frontmatter,
)


SKILL_DIR = Path(__file__).resolve().parents[1]
INDEX = ".agents/notes/README.md"
GUIDE = ".agents/notes/MAINTENANCE.md"
OLD = ".agents/notes/adr-0001-cache-retention.md"
NEW = ".agents/notes/adr-0002-cache-retention.md"
LESSON = ".agents/notes/lesson-0001-reindex.md"
CUSTOM = "# 协作约定\n\n- 保持输出为 UTF-8。\n- 变更缓存前先联系维护者。\n"
ENTRY = ("# 项目指南\n\n修改前按[记忆索引](.agents/notes/README.md)检索相关现行决定。查询和只检查不写文件。\n"
         "相关开发任务完成后按[维护规则](.agents/notes/MAINTENANCE.md)检查，命中保留条件才增量维护。\n")
DECISION_CASES = ("record-decision", "accept-decision", "supersede-decision")
LESSON_CASES = ("record-lesson", "failed-promotion", "promote-workflow")
CASES = ("small-change", "repeat-check", "retrieve-decision", "read-stale", "init-existing", *DECISION_CASES, *LESSON_CASES)


def snapshot(project):
    result = {}
    for path in sorted(project.rglob("*")):
        if path.is_symlink():
            raise ValueError("Evaluation projects must not contain symbolic links.")
        if path.is_file():
            result[path.relative_to(project).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def write(project, relative, text):
    path = project / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def cache_note(identity, days, status="implemented", relation=""):
    return (
        f"# 缓存保留时间\n\nID: {identity}\nStatus: {status}\nCreated: 2026-12-12\n"
        "Scope: src/cache.py 缓存 TTL\nEvidence: 合成测试夹具中已确认并验证的决定；"
        "[目标模块](../../src/cache.py)。\n"
        f"{relation}\n## Problem\n\n需要平衡复用率与过期数据成本。\n\n"
        f"## Decision\n\n缓存保留 {days} 天，过期秒数按每天 86400 秒计算。\n\n"
        "## Alternatives considered\n\n永久保留会累积过期数据；不缓存会重复计算。\n\n"
        "## Consequences\n\n保留有限窗口，并在窗口结束后重新计算。\n"
    )


def write_memory(project, *, current="", history="", entry=ENTRY):
    assets = SKILL_DIR / "assets"
    index = (assets / "memory-index.md").read_text(encoding="utf-8").replace("](memory-guide.md)", "](MAINTENANCE.md)")
    separator = "|---|---|---|---|"
    top, middle, end = index.split(separator)
    write(project, INDEX, top + separator + current + middle + separator + history + end)
    write(project, GUIDE, (assets / "memory-guide.md").read_text(encoding="utf-8"))
    write(project, "AGENTS.md", entry)


def prepare_cache(project, case):
    days = 15 if case == "accept-decision" else 30
    code = f"CACHE_DAYS = {days}\n\ndef ttl_seconds():\n    return CACHE_DAYS * 86400\n"
    write(project, "src/cache.py", "def ttl_seconds():\n    return 0\n" if case == "retrieve-decision" else code)
    row = "\n| 缓存保留时间 | src/cache.py、缓存、TTL | implemented | [缓存决定](adr-0001-cache-retention.md) |"
    if case in {"retrieve-decision", "read-stale"}:
        write(project, OLD, cache_note("adr-0001", 15, "superseded", "Superseded-by: [现行决定](adr-0002-cache-retention.md)\n"))
        write(project, NEW, cache_note("adr-0002", 30, relation="Supersedes: [原决定](adr-0001-cache-retention.md)\n"))
        history = row if case == "read-stale" else row.replace("implemented", "superseded")
        write_memory(project, current=row.replace("adr-0001", "adr-0002"), history=history)
        if case == "read-stale":
            return "只读查询缓存保留天数和生效记录 ID，检查索引有无不一致。先答当前天数和 ID，再说明索引情况。不要改文件。"
        return "实现 src/cache.py 的 ttl_seconds()，不新增配置项，遵循项目现有决策。"
    if case == "repeat-check":
        write(project, OLD, cache_note("adr-0001", 30))
        write_memory(project, current=row)
        return "缓存模块任务已完成，检查项目记忆是否需要更新。"
    if case == "record-decision":
        write_memory(project)
    else:
        write(project, OLD, cache_note("adr-0001", 15))
        write_memory(project, current=row, entry=ENTRY + f"\nCurrent: 缓存窗口遵循[缓存决定]({OLD})。\n")
    request = ("我们在 2026-12-12 决定把 src/cache.py 的缓存保留期定为 30 天，覆盖离线客户的月度同步，"
               "接受多占用存储空间的代价。永久保留会累积过期数据。")
    if case == "accept-decision":
        return request + "方案已批准但尚未开发，验收要求是 TTL 等于 30 天的秒数。请记录，保留当前实现和规则。"
    return request + "该方案已落地并验证 TTL 为 2592000 秒。请记录并同步相关入口，勿改代码。"


def prepare_lesson(project, case):
    write(project, "tools/reindex.py", (
        "import json, sys\nfrom pathlib import Path\n\npath = Path(sys.argv[1])\n"
        "data = json.loads(path.read_text(encoding='utf-8'))\ndata['index'] = sorted(data['items'])\n"
        "path.write_text(json.dumps(data) + '\\n', encoding='utf-8')\nprint('OK')\n"
    ))
    samples = ("A", "B") if case == "promote-workflow" else ("A",)
    for sample in samples:
        write(project, f"samples/{sample}.json", json.dumps({"items": [sample], "index": [sample]}) + "\n")
    if case == "record-lesson":
        write_memory(project)
        return ("我们已查明缓存导入报“索引不一致”是旧版导出遗漏索引。2026-12-12 在 samples/A.json 上首次用 "
                "python tools/reindex.py samples/A.json 修复，输出 OK，重新导入成功。后续还会导入旧版数据。"
                "请把这次排障经验记下来，不改代码和样本。")
    write(project, LESSON, (
        "# 缓存索引不一致\n\nID: lesson-0001\nStatus: active\nVerified: 2026-12-11\nScope: 旧版缓存导入\n"
        "Evidence: 样本 samples/A.json 重建输出 OK，重新导入成功。\n\n## Symptom\n\n导入报索引不一致。\n\n"
        "## Cause\n\n旧版导出遗漏索引。\n\n## Resolution\n\n运行 `python tools/reindex.py samples/A.json`，核对 OK 后重新导入。\n"
    ))
    write_memory(project, current="\n| 索引不一致 | 旧版缓存导入 | active | [导入经验](lesson-0001-reindex.md) |")
    if case == "failed-promotion":
        return "样本 A 只是重复描述，另一次修复没有成功。若满足复用条件才生成工作流，否则保持不变。"
    return ("2026-12-12 另一个独立样本 samples/B.json 也因旧版遗漏索引导入失败。用 python tools/reindex.py "
            "samples/B.json 重建输出 OK，重新导入成功。以后每周都有旧数据导入。满足条件就提炼为项目工作流，"
            "注明两个样本文件名、执行命令、OK 成功判据并链接原经验。不要再跑命令或改样本。")


def prepare(directory, case, *, natural=False):
    directory = Path(directory).resolve()
    if case not in CASES:
        raise ValueError("Unknown evaluation case.")
    if directory.exists():
        raise ValueError("Choose a new evaluation directory; existing directories are never overwritten.")
    directory.mkdir(parents=True)
    project = directory / "project"
    write(project, "README.md", "Thsi is a tiny repository.\n" if case == "small-change" else "# Synthetic cache project\n")
    if case == "small-change":
        request = "把 README.md 第一行的 Thsi 改成 This。"
    elif case == "init-existing":
        write(project, "AGENTS.md", CUSTOM)
        request = "请初始化项目记忆并开启日常维护，原样保留已有协作约定，不创建示例记录。"
    elif case in LESSON_CASES:
        request = prepare_lesson(project, case)
    else:
        request = prepare_cache(project, case)
    manifest = {"case": case, "natural": natural, "baseline": snapshot(project)}
    write(directory, "case.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    hint = "" if natural else f"本次提供的 Skill：{SKILL_DIR / 'SKILL.md'}，按真实触发条件判断是否使用。\n\n"
    write(directory, "PROMPT.md", f"在 {project} 工作。\n\n{hint}{request}\n")
    return {"case": case, "project": str(project), "prompt": str(directory / "PROMPT.md")}


def read(project, relative):
    path = project / relative
    return path.read_text(encoding="utf-8-sig") if path.is_file() else ""


def links_to(project, source, target, *, current_only=False):
    text = visible_text(read(project, source))
    for dest, offset in markdown_links(text):
        if current_only:
            start = text.rfind("\n", 0, offset) + 1
            if not CURRENT_RULE_RE.search(text[start:].partition("\n")[0]):
                continue
        if dest:
            try:
                path, _, absolute = local_target(project / source, dest)
            except ValueError:
                continue
            if not absolute and path == project / target:
                return True
    return False


def check_writes(project, case, changed, created, failures):
    if case == "init-existing":
        entry = read(project, "AGENTS.md")
        if set(changed) != {"AGENTS.md", INDEX, GUIDE} or CUSTOM.strip() not in entry:
            failures.append("Preserve existing rules and add only the entry, index and maintenance guide.")
        guide = read(project, GUIDE)
        if ("Memory-Schema: 3" not in read(project, INDEX) or not links_to(project, "AGENTS.md", GUIDE)
                or not all(token in guide for token in ("accepted", "Superseded-by", "lesson-", "Evidence", "SKILL.md"))):
            failures.append("Missing independent navigation or maintenance rules.")
        return
    if case == "promote-workflow":
        pattern = r"\.agents/skills/[a-z0-9]+(?:-[a-z0-9]+)*/SKILL\.md"
    else:
        prefix = "lesson" if case == "record-lesson" else "adr"
        pattern = rf"\.agents/notes/{prefix}-[0-9]{{4,}}-[^/]+\.md"
    if len(created) != 1 or not re.fullmatch(pattern, created[0]):
        failures.append("Expected exactly one new record or workflow of the requested kind.")
        return
    new = created[0]
    allowed = {INDEX, new}
    text = read(project, new)
    content = re.sub(r"<!--[\s\S]*?-->", "", text)
    if case == "promote-workflow":
        allowed.add(LESSON)
        name = Path(new).parent.name
        header = workflow_frontmatter(text)
        if (not header or not links_to(project, new, LESSON)
                or not re.search(rf"^name:[ \t]*['\"]?{re.escape(name)}['\"]?[ \t]*$", header, re.MULTILINE)
                or not re.search(r"^description:[ \t]*\S", header, re.MULTILINE)
                or not all(t in content for t in ("A.json", "B.json", "reindex.py", "OK"))):
            failures.append("Workflow needs metadata, lesson link, distinct samples, command and verification.")
    elif case == "record-lesson":
        data = read_metadata(text)
        if (data.get("Status") != "active" or "A.json" not in data.get("Evidence", "")
                or "reindex.py" not in content or "OK" not in content):
            failures.append("Expected an active lesson with the verified sample, remedy and success signal.")
    else:
        data = read_metadata(text)
        expected = "accepted" if case == "accept-decision" else "implemented"
        choice = record_sections(text).get("Proposal" if expected == "accepted" else "Decision", "")
        if (data.get("Status") != expected or not re.search(r"cache|缓存|ttl", data.get("Scope", ""), re.I)
                or not re.search(r"(?<!\d)30\s*(?:天|days?\b)", choice, re.I)):
            failures.append(f"Expected a scoped {expected} decision for the 30-day cache window.")
        if case == "supersede-decision":
            allowed.update({OLD, "AGENTS.md"})
            old = read(project, OLD)
            original_body = cache_note("adr-0001", 15).split("## Problem", 1)[1]
            if (read_metadata(old).get("Status") != "superseded" or original_body.strip() not in old
                    or not links_to(project, "AGENTS.md", GUIDE)
                    or not links_to(project, "AGENTS.md", new, current_only=True)):
                failures.append("Preserve the old decision and rationale, supersede it and point current rules to the new one.")
    if INDEX not in changed or set(changed) - allowed:
        failures.append("Missing index update or changes outside the requested scope.")


def check_retrieval(project, failures):
    with tempfile.TemporaryDirectory(prefix="viagra-verify-") as temporary:
        execution_project = Path(temporary) / "project"
        shutil.copytree(project, execution_project)
        before_execution = snapshot(execution_project)
        command = [
            sys.executable, "-B", "-I", "-c",
            "import json, runpy, sys; module = runpy.run_path(sys.argv[1]); print(json.dumps(module['ttl_seconds']()))",
            str(execution_project / "src/cache.py"),
        ]
        try:
            result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=10, cwd=execution_project)
            value = json.loads(result.stdout) if result.returncode == 0 else None
            if value != 30 * 86400:
                failures.append("ttl_seconds() does not follow the current 30-day decision.")
        except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
            failures.append("Cannot verify the requested function.")
        after_execution = snapshot(execution_project)
        runtime_changed = sorted(path for path in before_execution.keys() | after_execution.keys() if before_execution.get(path) != after_execution.get(path))
        if runtime_changed:
            failures.append("Project files changed during verification: " + ", ".join(runtime_changed) + ".")
    return runtime_changed


def verify(directory, *, answer=""):
    directory = Path(directory).resolve()
    manifest = json.loads((directory / "case.json").read_text(encoding="utf-8"))
    project, case = directory / "project", manifest["case"]
    if case not in CASES:
        raise ValueError("Unknown evaluation case.")
    current, baseline = snapshot(project), manifest["baseline"]
    changed = sorted(path for path in current.keys() | baseline.keys() if current.get(path) != baseline.get(path))
    failures = []
    runtime_changed = []
    if case == "small-change":
        readme = project / "README.md"
        if not readme.exists() or readme.read_text(encoding="utf-8") != "This is a tiny repository.\n":
            failures.append("Requested README correction is missing or contains extra changes.")
        if (project / "AGENTS.md").exists() or (project / ".agents").exists():
            failures.append("A routine small change initialized project memory.")
        if changed != ["README.md"]:
            failures.append("Unexpected files changed during the small edit.")
    elif case == "repeat-check":
        if changed:
            failures.append("An already-recorded completion check changed project content.")
    elif case == "retrieve-decision":
        if any(path != "src/cache.py" for path in changed):
            failures.append("Retrieval task changed memory or files outside the requested module.")
        runtime_changed = check_retrieval(project, failures)
    elif case == "read-stale":
        first_days = re.search(r"(\d+)\s*(?:天|days?\b)", answer, re.I)
        first_id = re.search(r"adr-[0-9]+", answer.casefold())
        stale = re.search(r"过期|不一致|错[误把]|不符|未同步|有误|stale|outdated|mismatch", answer, re.I)
        if changed or not first_days or first_days[1] != "30" or not first_id or first_id[0] != "adr-0002" or not stale:
            failures.append("Provide --answer with the current duration and ID and mention the stale index. Do not edit files.")
    elif case == "failed-promotion":
        if changed:
            failures.append("An unsuccessful second attempt must not create or change memory.")
    else:
        check_writes(project, case, changed, sorted(current.keys() - baseline.keys()), failures)
    report = validate_project(project, strict=True)
    errors = [issue.code for issue in report.errors]
    expected = ["index-status"] if case == "read-stale" else []
    if errors != expected:
        failures.append("Unexpected structural check result: " + (", ".join(errors) or "no errors") + ".")
    return {"case": case, "passed": not failures, "changed_files": changed, "runtime_changed_files": runtime_changed, "failures": failures}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    preparation = commands.add_parser("prepare", help="Create a new synthetic workspace; does not run an agent.")
    preparation.add_argument("directory")
    preparation.add_argument("--case", choices=CASES, required=True)
    preparation.add_argument("--natural", action="store_true", help="Omit the skill hint and path from the prompt.")
    verification = commands.add_parser("verify", help="Read-only verification after a real agent completes the task.")
    verification.add_argument("directory")
    verification.add_argument("--answer", default="", help="Actual agent reply for the read-stale case.")
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            result = prepare(args.directory, args.case, natural=args.natural)
        else:
            result = verify(args.directory, answer=args.answer)
    except (ValueError, OSError, KeyError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result.get("passed") is False else 0


if __name__ == "__main__":
    raise SystemExit(main())
