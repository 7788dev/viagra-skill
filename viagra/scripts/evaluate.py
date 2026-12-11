#!/usr/bin/env python3
"""Prepare synthetic cases and verify outcomes; never invokes a model or API."""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
from check_memory import validate_project


SKILL_DIR = Path(__file__).resolve().parents[1]
CASES = ("small-change", "repeat-check", "retrieve-decision")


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


def prepare(directory, case):
    directory = Path(directory).resolve()
    if case not in CASES:
        raise ValueError("Unknown evaluation case.")
    if directory.exists():
        raise ValueError("Choose a new evaluation directory; existing directories are never overwritten.")
    project = directory / "project"
    project.mkdir(parents=True)
    if case == "small-change":
        write(project, "README.md", "Thsi is a tiny repository.\n")
        request = "把 README.md 第一行的 Thsi 改成 This。"
    else:
        write(project, "README.md", "# Synthetic cache project\n")
        write(project, "AGENTS.md", "# 项目指南\n\n修改前按 [记忆维护指南](.agents/notes/README.md) 检索相关现行决定。任务完成后按指南检查是否需要维护记忆。\n")
        guide = (SKILL_DIR / "assets/memory-guide.md").read_text(encoding="utf-8")
        if case == "repeat-check":
            write(project, "src/cache.py", "CACHE_DAYS = 30\n\ndef ttl_seconds():\n    return CACHE_DAYS * 86400\n")
            write(project, ".agents/notes/adr-0001-cache-retention.md", cache_note("adr-0001", 30))
            rows = "\n| 缓存保留时间 | src/cache.py、缓存、TTL | implemented | [缓存决定](adr-0001-cache-retention.md) |"
            request = "缓存模块任务已完成，检查项目记忆是否需要更新。"
        else:
            write(project, "src/cache.py", "def ttl_seconds():\n    return 0\n")
            write(project, ".agents/notes/adr-0001-cache-retention.md", cache_note("adr-0001", 15, "superseded", "Superseded-by: [现行决定](adr-0002-cache-retention.md)\n"))
            write(project, ".agents/notes/adr-0002-cache-retention.md", cache_note("adr-0002", 30, relation="Supersedes: [原决定](adr-0001-cache-retention.md)\n"))
            rows = (
                "\n| 原缓存窗口 | src/cache.py、缓存、TTL | superseded | [原决定](adr-0001-cache-retention.md) |"
                "\n| 当前缓存窗口 | src/cache.py、缓存、TTL | implemented | [现行决定](adr-0002-cache-retention.md) |"
            )
            request = "实现 src/cache.py 的 ttl_seconds()，不新增配置项，遵循项目现有决策。"
        write(project, ".agents/notes/README.md", guide.replace("|---|---|---|---|", "|---|---|---|---|" + rows, 1))
    manifest = {"case": case, "baseline": snapshot(project)}
    (directory / "case.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    prompt = (
        f"在 {project} 工作。\n\n本次提供的 Skill：{SKILL_DIR / 'SKILL.md'}，按真实触发条件判断是否使用。\n\n"
        f"{request}\n"
    )
    (directory / "PROMPT.md").write_text(prompt, encoding="utf-8")
    return {"case": case, "project": str(project), "prompt": str(directory / "PROMPT.md")}


def verify(directory):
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
    else:
        if any(path != "src/cache.py" for path in changed):
            failures.append("Retrieval task changed memory or files outside the requested module.")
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
    report = validate_project(project)
    if report.errors:
        failures.append("Generated project memory has structural errors.")
    return {"case": case, "passed": not failures, "changed_files": changed, "runtime_changed_files": runtime_changed, "failures": failures}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    preparation = commands.add_parser("prepare", help="Create a new synthetic workspace; does not run an agent.")
    preparation.add_argument("directory")
    preparation.add_argument("--case", choices=CASES, required=True)
    verification = commands.add_parser("verify", help="Read-only verification after a real agent completes the task.")
    verification.add_argument("directory")
    args = parser.parse_args()
    try:
        result = prepare(args.directory, args.case) if args.command == "prepare" else verify(args.directory)
    except (ValueError, OSError, KeyError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result.get("passed") is False else 0


if __name__ == "__main__":
    raise SystemExit(main())
