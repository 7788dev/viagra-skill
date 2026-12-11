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


STATUSES = {"proposed", "implemented", "rejected", "superseded", "archived"}
REQUIRED = ("ID", "Status", "Created", "Scope", "Evidence")
FIELD_RE = re.compile(
    r"^(ID|Status|Created|Updated|Scope|Evidence|Kind|Supersedes|Superseded-by|Archived):[ \t]*(.*)$",
    re.MULTILINE,
)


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
    notes_dir, guide_path = root / ".agents/notes", root / ".agents/notes/README.md"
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
    documents, fields, links = {}, {}, {}
    for path in sorted(paths):
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError) as error:
            report.add("read-file", path, f"Cannot read UTF-8 Markdown: {error.reason if isinstance(error, UnicodeError) else error.strerror}.")
            continue
        documents[path] = text
        visible = visible_text(text, mask_inline_code=False)
        fields[path] = {}
        for match in FIELD_RE.finditer(visible):
            if match[1] in fields[path]:
                report.add("duplicate-field", path, f"Duplicate metadata field: {match[1]}.", visible.count("\n", 0, match.start()) + 1)
            value = match[2].strip()
            fields[path][match[1]] = value if match[1] in {"Supersedes", "Superseded-by"} else unformat_code(value)
        links[path] = []
        for destination, offset in markdown_links(visible_text(text)):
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
            links[path].append((target, line))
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
    notes = {}
    for path, metadata in fields.items():
        if not path.is_relative_to(notes_dir) or path.name.lower() == "readme.md":
            continue
        legacy_location = any(part in STATUSES for part in path.relative_to(notes_dir).parts[:-1])
        if metadata or path.name.startswith("adr-") or legacy_location:
            notes[path] = metadata
    report.notes = len(notes)
    identities = {}
    for path, metadata in notes.items():
        legacy_location = any(part in STATUSES for part in path.relative_to(notes_dir).parts[:-1])
        modern = strict or path.name.startswith("adr-") or (bool(metadata.get("ID")) and not legacy_location)
        missing = [key for key in REQUIRED if not metadata.get(key)]
        if missing:
            report.add("missing-metadata", path, "Missing fields: " + ", ".join(missing) + ".", level="error" if modern else "warning")
        identity = metadata.get("ID")
        if identity:
            if not re.fullmatch(r"adr-\d{4,}", identity) or int(identity[4:]) == 0:
                report.add("invalid-id", path, "Expected a nonzero ID such as adr-0001.")
            if identity in identities:
                report.add("duplicate-id", path, f"ID also used by {identities[identity].name}.")
            identities[identity] = path
        status = metadata.get("Status")
        if status and status not in STATUSES:
            report.add("invalid-status", path, "Unknown decision status.", level="error" if modern else "warning")
        for key in ("Created", "Updated", "Archived"):
            if metadata.get(key) and not valid_date(metadata[key]):
                report.add("invalid-date", path, f"{key} must be a valid YYYY-MM-DD date.")
        if status == "archived" and not metadata.get("Archived"):
            report.add("archive-date", path, "Archived records need an Archived date.", level="error" if modern else "warning")
        legacy_statuses = [part for part in path.relative_to(notes_dir).parts[:-1] if part in STATUSES]
        if legacy_statuses and status and not identity and legacy_statuses[0] != status:
            report.add("directory-status", path, "Legacy lifecycle directory and Status disagree.")
    relationships = {}
    for path, metadata in notes.items():
        relationships[path] = {}
        for key in ("Supersedes", "Superseded-by"):
            targets = []
            for destination, _ in markdown_links(visible_text(metadata.get(key, ""))):
                if destination is None:
                    continue
                target, _, absolute = local_target(path, destination)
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
                    report.add("unimplemented-successor", path, "A proposed or rejected successor cannot replace a current decision.")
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
    indexed = {target for target, _ in links.get(guide_path, [])}
    for path, metadata in notes.items():
        if path not in indexed:
            report.add("missing-index", path, "No link from the project notes guide.", level="error" if strict or metadata.get("ID") else "warning")
    if guide_path in documents:
        guide_lines = visible_text(documents[guide_path], mask_inline_code=False).splitlines()
        status_columns, status_column = {}, None
        for number, row in enumerate(guide_lines, 1):
            if not row.lstrip().startswith("|"):
                status_column = None
                continue
            cells = [unformat_code(cell) for cell in row.strip().strip("|").split("|")]
            headers = [index for index, cell in enumerate(cells) if cell.lower() in {"status", "状态"}]
            if headers:
                status_column = headers[0]
            elif status_column is not None and status_column < len(cells):
                status_columns[number] = cells[status_column]
        for target, line in links[guide_path]:
            if target in notes and guide_lines[line - 1].lstrip().startswith("|"):
                states = [unformat_code(cell) for cell in guide_lines[line - 1].strip().strip("|").split("|")]
                expected = notes[target].get("Status")
                mismatched = expected and ((line in status_columns and status_columns[line] != expected) or (line not in status_columns and any(state in STATUSES for state in states) and expected not in states))
                if mismatched:
                    report.add("index-status", guide_path, "Index status disagrees with the linked record.", line)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", nargs="?", default=".", help="Project root; never initialized or modified.")
    parser.add_argument("--strict", action="store_true", help="Require current metadata for legacy decision records too.")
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
        print(f"Checked {report.files} Markdown files and {report.notes} decision records: {len(report.errors)} errors, {warnings} warnings.")
    return 1 if report.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
