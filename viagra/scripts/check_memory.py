#!/usr/bin/env python3
"""Read-only project-memory checks. Python 3.10+, standard library only."""

import argparse
import html
import json
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from urllib.parse import unquote, urlsplit


STATUSES = {"proposed", "accepted", "implemented", "rejected", "superseded", "archived"}
LESSON_STATUSES = {"active", "archived"}
WORKFLOW_MARKER = "<!-- project-memory-workflow -->"
CURRENT_RULE_RE = re.compile(r"现行规则|当前规则|\bcurrent(?: rule)?\s*[:：]", re.IGNORECASE)
RELATIONS = ("Supersedes", "Superseded-by")
SECTION_NAMES = {
    "Problem": ("问题",), "Decision": ("决策", "决定"), "Proposal": ("提案",),
    "Alternatives considered": ("备选方案", "考虑过的备选方案"), "Consequences": ("后果", "影响"),
    "Acceptance criteria": ("验收标准",), "Risks": ("风险",),
    "Symptom": ("现象", "症状"), "Cause": ("原因", "根因"), "Resolution": ("解决方法", "解决方案"),
}
FIELD_RE = re.compile(
    r"^(ID|Status|Created|Updated|Verified|Review-when|Scope|Evidence|Kind|Supersedes|Superseded-by|Archived):[ \t]*(.*)$",
    re.MULTILINE,
)


@dataclass
class Link:
    target: Path
    line: int
    column: int


@dataclass
class Issue:
    level: str
    code: str
    path: str
    line: int
    message: str


@dataclass
class Report:
    files: int = 0
    notes: int = 0
    issues: list[Issue] = field(default_factory=list)

    @property
    def errors(self):
        return [issue for issue in self.issues if issue.level == "error"]

    def add(self, code, path, message, line=1, level="error"):
        self.issues.append(Issue(level, code, str(path), line, message))


def visible_text(text, *, mask_inline_code=True):
    """Mask examples/comments, optionally retaining inline code values."""
    mask = lambda value: re.sub(r"[^\n]", " ", value)
    output, fence = [], None
    for line in text.splitlines(keepends=True):
        marker = re.match(r"^\s{0,3}(`{3,}|~{3,})(.*)$", line)
        if marker and fence is None:
            fence = (marker[1][0], len(marker[1]))
            output.append(mask(line))
        elif fence:
            output.append(mask(line))
            if marker and marker[1][0] == fence[0] and len(marker[1]) >= fence[1] and not marker[2].strip():
                fence = None
        else:
            output.append(re.sub(r"(`+).*?\1", lambda match: mask(match[0]), line) if mask_inline_code else line)
    return re.sub(r"<!--[\s\S]*?-->", lambda match: mask(match[0]), "".join(output))


def unformat_code(value):
    """Unwrap a value formatted entirely as inline code."""
    value = value.strip()
    match = re.fullmatch(r"(`+)(.*?)\1", value)
    return match[2].strip() if match else value


def destination_at(text, start):
    start += len(text[start:]) - len(text[start:].lstrip())
    if start >= len(text):
        return ""
    if text[start] == "<":
        end = text.find(">", start + 1)
        return text[start + 1:end] if end != -1 else ""
    end, depth = start, 0
    while end < len(text):
        char = text[end]
        if char == "\\" and end + 1 < len(text):
            end += 2
            continue
        if char.isspace() or (char == ")" and depth == 0):
            break
        depth += (char == "(") - (char == ")")
        end += 1
    return text[start:end]


def markdown_links(text):
    """Yield live destinations at usage offsets; None marks undefined references."""
    definition_re = re.compile(r"^ {0,3}\[((?:\\.|[^\]\\\n])+)\]:[ \t]*([^\n]*)", re.MULTILINE)
    normalize = lambda label: " ".join(label.casefold().split())
    definitions = {}
    for match in definition_re.finditer(text):
        target = destination_at(match[2], 0)
        if target:
            definitions.setdefault(normalize(match[1]), target)
    text = definition_re.sub(lambda match: " " * len(match[0]), text)
    for match in re.finditer(r"!?\[((?:\\.|[^\]\\])*)\](?:\[((?:\\.|[^\]\\])*)\])?", text):
        if match[2] is not None:
            yield definitions.get(normalize(match[2] or match[1])), match.start()
        elif text[match.end():match.end() + 1] == "(":
            target = destination_at(text, match.end() + 1)
            if target:
                yield target, match.start()
        else:
            label = normalize(match[1])
            if label in definitions:
                yield definitions[label], match.start()
    for match in re.finditer(r"\b(?:href|src)\s*=\s*['\"]([^'\"]+)['\"]", text, re.IGNORECASE):
        yield html.unescape(match[1]), match.start()


def local_target(source, destination):
    destination = html.unescape(re.sub(r"\\([() ])", r"\1", destination))
    if destination.startswith("//"):
        return None, "", False
    if re.match(r"^[A-Za-z]:[/\\]", destination):
        return None, "", True
    parts = urlsplit(destination.replace("\\", "/"))
    if parts.scheme:
        return None, "", parts.scheme.lower() == "file"
    path = unquote(parts.path)
    absolute = path.startswith("/") or bool(re.match(r"^[A-Za-z]:[/\\]", path))
    target = (source.parent / path).resolve() if path else source
    return target, unquote(parts.fragment), absolute


def anchors(text):
    result, counts = set(), {}
    for line in visible_text(text, mask_inline_code=False).splitlines():
        match = re.match(r"^ {0,3}#{1,6}\s+(.+?)(?:\s+#+)?$", line)
        if not match:
            continue
        title = html.unescape(re.sub(r"<[^>]+>", "", match[1])).lower().replace("`", "")
        title = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", title)
        slug = "".join(char for char in title if char in "-_ " or unicodedata.category(char)[0] in "LN")
        slug = slug.strip().replace(" ", "-")
        count = counts.get(slug, 0)
        counts[slug] = count + 1
        result.add(slug if count == 0 else f"{slug}-{count}")
    result.update(re.findall(r"\b(?:id|name)\s*=\s*['\"]([^'\"]+)['\"]", visible_text(text)))
    return result


def valid_date(value):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return False
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def validate_project(root, *, strict=False, extra_paths=()):
    root = Path(root).resolve()
    report = Report()
    if not root.is_dir():
        report.add("project-directory", root, "Project directory does not exist.")
        return report
    notes_dir = root / ".agents/notes"
    paths = {root / "AGENTS.md"} if (root / "AGENTS.md").is_file() else set()
    for directory in (notes_dir, root / ".agents/skills"):
        if directory.is_dir():
            paths.update(path for path in directory.rglob("*.md") if path.is_file())
    for item in extra_paths:
        path = Path(item).resolve()
        if not path.exists():
            report.add("extra-path", path, "Requested Markdown path does not exist.")
        elif path.is_dir():
            paths.update(child for child in path.rglob("*.md") if child.is_file())
        elif path.suffix.lower() == ".md":
            paths.add(path)
        else:
            report.add("extra-path", path, "Expected a Markdown file or directory.")
    documents, links = {}, {}
    for path in sorted(paths):
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError) as error:
            report.add("read-file", path, f"Cannot read UTF-8 Markdown: {error.reason if isinstance(error, UnicodeError) else error.strerror}.")
            continue
        documents[path] = text
        visible = visible_text(text)
        links[path] = []
        for destination, offset in markdown_links(visible):
            line = visible.count("\n", 0, offset) + 1
            if destination is None:
                report.add("undefined-reference", path, "Markdown reference link has no definition.", line)
                continue
            try:
                target, fragment, absolute = local_target(path, destination)
            except ValueError:
                report.add("invalid-link", path, "Invalid link destination.", line)
                continue
            if absolute:
                report.add("absolute-link", path, "Use a relative path for a local cross-file link.", line)
                continue
            if target is None:
                continue
            links[path].append(Link(target, line, offset - visible.rfind("\n", 0, offset) - 1))
            if not target.exists():
                report.add("broken-link", path, f"Local target does not exist: {destination}.", line)
            elif fragment and target.suffix.lower() == ".md":
                try:
                    target_text = documents.get(target) or target.read_text(encoding="utf-8-sig")
                    if fragment not in anchors(target_text):
                        report.add("broken-anchor", path, f"Markdown heading anchor does not exist: {destination}.", line)
                except (OSError, UnicodeError):
                    report.add("read-anchor", path, "Cannot read target to check its heading anchor.", line)
    report.files = len(documents)
    records = check_records(notes_dir, documents, report, strict)
    report.notes = len(records)
    decisions = {p: m for p, m in records.items() if not is_lesson(p, m)}
    check_replacements(decisions, report)
    check_navigation(root, documents, links, records, report, strict)
    return report


def read_metadata(text, *, path=None, report=None):
    """Read the record header, keeping inline-code values but not examples."""
    visible = visible_text(text, mask_inline_code=False)
    header = re.split(r"^ {0,3}#{2,6}[ \t]+", visible, maxsplit=1, flags=re.MULTILINE)[0]
    metadata = {}
    for match in FIELD_RE.finditer(header):
        key, value = match[1], match[2].strip()
        if key in metadata and report is not None:
            report.add("duplicate-field", path, f"Duplicate metadata field: {key}.", header.count("\n", 0, match.start()) + 1)
        metadata[key] = value if key in RELATIONS else unformat_code(value)
    # Older records may carry a final archive stamp after the body.
    if metadata.get("Status") == "archived" and "Archived" not in metadata:
        stamp = re.search(r"^Archived:[ \t]*([^\n]+)\s*\Z", visible, re.MULTILINE)
        if stamp:
            metadata["Archived"] = unformat_code(stamp[1])
    return metadata


def is_lesson(path, metadata):
    return path.name.startswith("lesson-") or metadata.get("ID", "").startswith("lesson-")


def record_sections(text):
    """Return populated sections under canonical names, not example headings."""
    visible = visible_text(text, mask_inline_code=False)
    headings = list(re.finditer(r"^ {0,3}##[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$", visible, re.MULTILINE))
    sections = {}
    for i, heading in enumerate(headings):
        end = headings[i + 1].start() if i + 1 < len(headings) else len(text)
        # A fenced command can be the entire remedy. Only the delimiters are empty.
        body = re.sub(r"<!--[\s\S]*?-->", "", text[heading.end():end])
        body = re.sub(r"^ {0,3}(?:`{3,}|~{3,}).*$", "", body, flags=re.MULTILINE).strip()
        if body:
            sections[heading[1].strip().casefold()] = body
    return {name: sections[label] for name, aliases in SECTION_NAMES.items()
            for label in (name.casefold(), *aliases) if label in sections}


def check_sections(path, text, status, lesson, report):
    sections = record_sections(text)
    if lesson:
        required = ["Symptom", "Cause", "Resolution"]
    else:
        required = ["Problem", "Alternatives considered", "Consequences"]
        if status in {"proposed", "accepted"}:
            required += ["Proposal", "Acceptance criteria", "Risks"]
        elif status not in {"rejected", "archived"} or "Proposal" not in sections:
            required.append("Decision")
    missing = [name for name in required if name not in sections]
    if missing:
        report.add("missing-section", path, "Missing or empty sections: " + ", ".join(missing) + ".")


def check_records(notes_dir, documents, report, strict):
    records, identities = {}, {}
    for path, text in documents.items():
        if not path.is_relative_to(notes_dir) or path.name.lower() in {"readme.md", "maintenance.md"}:
            continue
        legacy = [part for part in path.relative_to(notes_dir).parts[:-1] if part in STATUSES]
        named = path.name.startswith(("adr-", "lesson-"))
        if not (named or legacy or read_metadata(text).get("ID", "").startswith(("adr-", "lesson-"))):
            continue
        metadata = read_metadata(text, path=path, report=report)
        identity, status = metadata.get("ID"), metadata.get("Status")
        records[path] = metadata
        lesson = is_lesson(path, metadata)
        level = "error" if strict or named or not legacy else "warning"
        required = ("ID", "Status", "Verified" if lesson else "Created", "Scope", "Evidence")
        missing = [key for key in required if not metadata.get(key)]
        if missing:
            report.add("missing-metadata", path, "Missing fields: " + ", ".join(missing) + ".", level=level)
        if identity:
            prefix = "lesson" if lesson else "adr"
            if not re.fullmatch(prefix + r"-[0-9]{4,}", identity) or not identity.split("-")[-1].strip("0"):
                report.add("invalid-id", path, f"Expected a nonzero ID such as {prefix}-0001.")
            if named and not path.stem.startswith(identity + "-"):
                report.add("id-filename", path, "Record filename must start with its ID followed by a hyphen.")
            if identity in identities:
                report.add("duplicate-id", path, f"ID also used by {identities[identity].name}.")
            identities[identity] = path
        if status and status not in (LESSON_STATUSES if lesson else STATUSES):
            report.add("invalid-status", path, "Unknown record status.", level=level)
        for key in ("Created", "Updated", "Verified", "Archived"):
            if metadata.get(key) and not valid_date(metadata[key]):
                report.add("invalid-date", path, f"{key} must be a valid YYYY-MM-DD date.")
        if status == "archived" and not metadata.get("Archived"):
            report.add("archive-date", path, "Archived records need an Archived date.", level=level)
        if legacy and status and not identity and legacy[0] != status:
            report.add("directory-status", path, "Legacy lifecycle directory and Status disagree.")
        if lesson and any(key in metadata for key in RELATIONS):
            report.add("lesson-replacement", path, "Only decisions may declare replacement relationships.")
        if strict:
            check_sections(path, text, status, lesson, report)
    return records


def check_replacements(notes, report):
    relationships = {}
    for path, metadata in notes.items():
        relationships[path] = {}
        for key in RELATIONS:
            targets = []
            for destination, _ in markdown_links(visible_text(metadata.get(key, ""))):
                if destination is None:
                    continue
                try:
                    target, _, absolute = local_target(path, destination)
                except ValueError:  # Already reported by the document link check.
                    continue
                if target is not None and not absolute:
                    targets.append(target)
            relationships[path][key] = targets
            if key in metadata and not targets:
                report.add("replacement-link", path, f"{key} must link to a decision record.")
            for target in targets:
                if target not in notes:
                    report.add("replacement-target", path, f"{key} target is not a recognized decision record.")
        successors = relationships[path]["Superseded-by"]
        if (metadata.get("Status") == "superseded" or successors) and len(successors) != 1:
            report.add("replacement-count", path, "A superseded record needs exactly one successor.")
        if successors and metadata.get("Status") not in {"superseded", "archived"}:
            report.add("replacement-status", path, "Only superseded or archived records may declare Superseded-by.")
    for path, relation in relationships.items():
        for target in relation["Superseded-by"]:
            if target in notes:
                if notes[target].get("Status") not in {"implemented", "superseded", "archived"}:
                    report.add("unimplemented-successor", path, "A successor must have been implemented.")
                if path not in relationships[target]["Supersedes"]:
                    report.add("replacement-backlink", path, "Successor must link back with Supersedes.")
        for target in relation["Supersedes"]:
            if target in notes and path not in relationships[target]["Superseded-by"]:
                report.add("replacement-backlink", path, "Predecessor must link forward with Superseded-by.")
    done = set()
    for start in relationships:
        trail, current = set(), start
        while current not in done and current in relationships:
            if current in trail:
                report.add("replacement-cycle", current, "Replacement relationships form a cycle.")
                break
            trail.add(current)
            following = relationships[current]["Superseded-by"]
            if len(following) != 1:
                break
            current = following[0]
        done.update(trail)


def check_index(index, text, links, records, report, strict):
    """Only the primary record in a row owns its status. Follow-up links are navigation."""
    by_line, indexed = {}, set()
    for link in links:
        if link.target in records:
            by_line.setdefault(link.line, []).append(link)
    status_col = record_col = None
    masked_rows = visible_text(text).splitlines()
    for number, row in enumerate(visible_text(text, mask_inline_code=False).splitlines(), 1):
        separators = [m.start() for m in re.finditer(r"(?<!\\)\|", masked_rows[number - 1])]
        if not separators:
            status_col = record_col = None
            continue
        boundaries = [-1, *separators, len(row)]
        cells = [unformat_code(row[a+1:b]) for a, b in zip(boundaries, boundaries[1:])]
        headers = [i for i, value in enumerate(cells) if value.casefold() in {"status", "状态"}]
        if headers and number not in by_line:
            status_col = headers[0]
            record_col = next((i for i, value in enumerate(cells) if value.casefold() in {"record", "记录"}), None)
            continue
        if number not in by_line:
            continue
        if status_col is None:
            # Legacy tables without a header must still have a recognizable status cell.
            state = next((value for value in cells if value in STATUSES | LESSON_STATUSES), None)
            if state is None:
                continue
        else:
            state = cells[status_col] if status_col < len(cells) else ""
        candidates = [link for link in by_line[number] if record_col is None or
                      sum(pos < link.column for pos in separators) == record_col]
        if not candidates:
            continue
        target = min(candidates, key=lambda link: link.column).target
        if target in indexed:
            report.add("duplicate-index", index, "Record already has a primary index row.", number)
        indexed.add(target)
        expected = records[target].get("Status")
        if expected and state != expected:
            report.add("index-status", index, "Index status disagrees with the linked record.", number)
    for path, metadata in records.items():
        if path not in indexed:
            report.add("missing-index", path, "No primary index row for this record.",
                       level="error" if strict or metadata.get("ID") else "warning")


def workflow_frontmatter(text):
    """Only the first nonblank body line opts a skill into project memory."""
    header = re.match(r"---[ \t]*\n(.*?)^---[ \t]*\n", text, re.MULTILINE | re.DOTALL)
    if header and text[header.end():].lstrip().partition("\n")[0].rstrip() == WORKFLOW_MARKER:
        return header[1]
    return None


def check_navigation(root, documents, links, records, report, strict):
    index = root / ".agents/notes/README.md"
    guide = index.with_name("MAINTENANCE.md")
    text = documents.get(index, "")
    check_index(index, text, links.get(index, []), records, report, strict)
    targets = {link.target for link in links.get(index, [])}
    entries = [path for path in documents if path.name == "AGENTS.md" and path.is_relative_to(root)]
    schema3 = re.search(r"^Memory-Schema:[ \t]*3[ \t]*$", visible_text(text), re.MULTILINE)
    if schema3 and (guide not in documents or guide not in targets):
        report.add("missing-guide", index, "The index must link to MAINTENANCE.md.")
    if schema3 or (strict and (records or index in documents)):
        if not any(link.target == index for entry in entries for link in links[entry]):
            report.add("missing-entry", index, "Link the index from AGENTS.md. Include scoped guides with --markdown.")
    for path in entries:
        lines = visible_text(documents[path]).splitlines()
        for link in links[path]:
            record = records.get(link.target)
            if not record or record.get("Status") in {"implemented", "active"}:
                continue
            line = lines[link.line - 1]
            current = CURRENT_RULE_RE.search(line)
            if not current and re.search(r"历史|旧版|\b(?:history|historical)\b", line, re.IGNORECASE):
                continue
            report.add("stale-rule", path, f"Check reference to {link.target.name} ({record.get('Status')}).",
                       link.line, "error" if current else "warning")
    for path, content in documents.items():
        if path.name == "SKILL.md" and path.parent.parent == root / ".agents/skills" and path not in targets:
            if workflow_frontmatter(content) is not None:
                report.add("missing-workflow", path, "Managed workflow needs a link from the memory index.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", nargs="?", default=".", help="Project root; never initialized or modified.")
    parser.add_argument("--strict", action="store_true", help="Require complete record sections, metadata and project navigation.")
    parser.add_argument("--markdown", action="append", default=[], help="Also check a Markdown file/directory; may be repeated.")
    parser.add_argument("--json", action="store_true", help="Print machine-readable results.")
    args = parser.parse_args()
    report = validate_project(args.project, strict=args.strict, extra_paths=args.markdown)
    if args.json:
        print(json.dumps(asdict(report), ensure_ascii=False))
    else:
        for issue in report.issues:
            print(f"{issue.level.upper()} {issue.path}:{issue.line} [{issue.code}] {issue.message}")
        warnings = sum(issue.level == "warning" for issue in report.issues)
        print(f"Checked {report.files} Markdown files and {report.notes} memory records: {len(report.errors)} errors, {warnings} warnings.")
    return 1 if report.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
