#!/usr/bin/env python3
"""Validate the two-class docs layout: handbook, devlog, archive, IDs, links, tables."""

from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
HANDBOOK = DOCS / "handbook"
DEVLOG = DOCS / "devlog"
ARCHIVE = DEVLOG / "archive"
STATUS = DEVLOG / "STATUS.md"
CURRENT = DEVLOG / "current.md"
INDEX = DEVLOG / "INDEX.md"

REGISTERS = {"ADR": HANDBOOK / "03-decisions.md", "LSN": HANDBOOK / "05-lessons.md"}
SNAPSHOT = ARCHIVE / "00-detailed-handbook-2026-11-14.md"
REQUIRED = [
    DOCS / "README.md",
    HANDBOOK / "README.md",
    *REGISTERS.values(),
    DEVLOG / "README.md",
    STATUS,
    CURRENT,
    INDEX,
    ARCHIVE / "README.md",
    SNAPSHOT,
]

DEV_RE = r"DEV-[0-9]{8}-[0-9]{2,}"


def archive_volumes(files: dict[Path, str]) -> list[tuple[Path, int]]:
    """The archive directory table owns the ordered volume list and declared counts."""
    rows = re.findall(
        r"^\| \[`([^`]+\.md)`\]\(\1\) \| [^|\n]+ \| ([0-9]+) 条",
        files[ARCHIVE / "README.md"],
        re.M,
    )
    volumes = [(ARCHIVE / name, int(count)) for name, count in rows]
    actual = {p for p in files if p.parent == ARCHIVE and p.name != "README.md" and p != SNAPSHOT}
    listed = {path for path, _ in volumes}
    if not volumes or listed != actual:
        diff = sorted(p.name for p in listed ^ actual)
        raise ValueError(f"archive/README.md: missing or unlisted volumes: {diff}")
    for number, (path, count) in enumerate(volumes, 1):
        if not path.name.startswith(f"{number:02d}-") or not count:
            raise ValueError(f"archive/README.md: expected volume {number:02d}, got {path.name}")
    return volumes


def log_ids(path: Path, text: str) -> list[str]:
    """Volumes 01 and 02 used level-three headings. Each entry owns one adjacent anchor."""
    levels = r"#{3,4}" if path.parent == ARCHIVE else "####"
    ids = []
    lines = text.splitlines()
    for number, line in enumerate(lines):
        if not re.match(r"^#+ DEV-", line):
            continue
        match = re.fullmatch(rf"{levels} ({DEV_RE}) \| .+", line)
        if not match:
            raise ValueError(f"{path.name}:{number + 1}: invalid DEV heading")
        dev_id = match[1]
        if not number or lines[number - 1] != f'<a id="{dev_id.lower()}"></a>':
            raise ValueError(f"{path.name}: missing or mismatched anchor for {dev_id}")
        ids.append(dev_id)
    if not ids or len(re.findall(r'<a id="dev-[0-9]', text)) != len(ids):
        raise ValueError(f"{path.name}: missing DEV entries or orphan anchors")
    return ids


def next_dev(previous: str, day: date) -> str:
    stamp = day.strftime("%Y%m%d")
    if stamp < previous[4:12]:
        raise ValueError(f"DEV date {stamp} precedes {previous}")
    number = int(previous[13:]) + 1 if previous[4:12] == stamp else 1
    return f"DEV-{stamp}-{number:02d}"


def check_sequence(ids: list[str]) -> None:
    previous = ""
    for dev_id in ids:
        try:
            day = date.fromisoformat(dev_id[4:12])
        except ValueError as exc:
            raise ValueError(f"invalid DEV date: {dev_id}") from exc
        expected = next_dev(previous, day)
        if dev_id != expected:
            raise ValueError(f"expected {expected}, got {dev_id}")
        previous = dev_id


def check_index(block: str, expected: list[tuple[str, str]], section: str) -> None:
    table = [line.strip() for line in block.splitlines() if line.lstrip().startswith("|")]
    if len(table) < 2 or not re.match(r"\| *DEV *\|", table[0]):
        raise ValueError(f"INDEX.md {section}: missing DEV table header")
    rows = table[2:]
    if len(rows) != len(expected):
        raise ValueError(f"INDEX.md {section}: expected {len(expected)} rows, found {len(rows)}")
    for row, entry in zip(rows, expected, strict=True):
        match = re.fullmatch(rf"\| *({DEV_RE}) *\| *\[[^\]]+\]\(([^)]+)\) *\| *\S.*\|", row)
        if not match or match.groups() != entry:
            raise ValueError(f"INDEX.md {section}: expected {entry}, got {row}")


def check_log(files: dict[Path, str]) -> str:
    current = files[CURRENT]
    marker = "新开发日志追加点"
    if current.count(marker) != 1 or not re.search(
        rf"^<!-- .*{marker}.*-->\Z", current.rstrip(), re.M
    ):
        raise ValueError("current.md: keep one append marker on the last non-empty line")

    archived: list[tuple[str, str]] = []
    for path, count in archive_volumes(files):
        ids = log_ids(path, files[path])
        if len(ids) != count:
            raise ValueError(f"{path.name}: {len(ids)} entries, expected {count}")
        archived.extend((i, f"archive/{path.name}#{i.lower()}") for i in ids)
    live = [(i, f"current.md#{i.lower()}") for i in log_ids(CURRENT, current)]
    check_sequence([i for i, _ in archived + live])

    latest, target = live[-1]
    summary = re.findall(r"^- \*\*最近完成\*\*.*$", files[STATUS], re.M)
    if len(summary) != 1 or f"[`{latest}`]({target})" not in summary[0]:
        raise ValueError(f"STATUS.md: 最近完成 must link to {latest}")

    index = files[INDEX]
    sections = re.split(r"^### (已归档条目|当前条目) *$", index, flags=re.M)
    if sections[1::2] != ["已归档条目", "当前条目"]:
        raise ValueError("INDEX.md: expected one archived and one current section")
    _, _, archive_block, _, current_block = sections
    check_index(archive_block, archived, "已归档条目")
    check_index(current_block.partition("\n## ")[0], live, "当前条目")
    return latest


def markdown_body(path: Path, text: str) -> str:
    """Exclude fenced examples from ID, link and table checks while keeping line numbers."""
    fence = ""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if fence:
            if line.strip().startswith(fence) and not line.strip().strip(fence[0]):
                fence = ""
        elif match := re.match(r"^ {0,3}(`{3,}|~{3,})", line):
            fence = match[1]
        else:
            continue
        lines[i] = "…"
    if fence:
        raise ValueError(f"{path.relative_to(ROOT)}: unbalanced code fences")
    return "\n".join(lines)


def check_tables(path: Path, text: str) -> str | None:
    for match in re.finditer(r"(?:^\|.*(?:\n|$))+", text, re.M):
        block = match[0].splitlines()
        separator = r"\|(?: *:?-{3,}:? *\|)+"
        line = text.count("\n", 0, match.start()) + 1
        if (
            len(block) < 2
            or not block[0].strip("| ")
            or re.fullmatch(separator, block[0])
            or not re.fullmatch(separator, block[1])
        ):
            return f"{path.relative_to(ROOT)}:{line}: invalid table header"
        if len({re.sub(r"\\.", "", row).count("|") for row in block}) != 1:
            return f"{path.relative_to(ROOT)}:{line}: table mismatch"
    return None


def check_links(path: Path, text: str, files: dict[Path, str]) -> str | None:
    for target in re.findall(r"\[[^\]]*\]\(([^)]+)\)", text):
        if target.startswith(("http://", "https://", "mailto:")):
            continue
        file_part, _, anchor = target.partition("#")
        target_path = path if not file_part else (path.parent / file_part).resolve()
        if not target_path.exists():
            return f"{path.relative_to(ROOT)}: missing file {target}"
        if anchor:
            content = files.get(target_path)
            if content is None:
                content = target_path.read_text(encoding="utf-8")
            if f'id="{anchor}"' not in content:
                return f"{path.relative_to(ROOT)}: missing anchor in {target}"
    return None


def handbook_next(kind: str, text: str) -> str:
    """ADR and LSN rows are append-only. Ignore citations outside the ID column."""
    rows = re.findall(r"^\| ([^|\n]+) \|", text, re.M)
    entries = [cell for cell in rows if f"{kind}-" in cell.upper()]
    if not entries:
        raise ValueError(f"missing {kind} entries")
    for number, cell in enumerate(entries, 1):
        expected = f"{kind}-{number:02d}"
        if cell != f'<a id="{expected.lower()}"></a>{expected}':
            raise ValueError(f"expected anchored {expected}, got {cell}")
    return f"{kind}-{len(entries) + 1:02d}"


def issue_numbers(files: dict[Path, str]) -> list[str]:
    """Closed items leave STATUS, but their numbers remain in the log and index."""
    highest = {"OPEN": 0, "TODO": 0}
    for path, text in files.items():
        if DEVLOG not in path.parents or path.name == "README.md":
            continue
        for kind, number in re.findall(r"\b(OPEN|TODO)-(\d{2,})\b", text, re.ASCII):
            highest[kind] = max(highest[kind], int(number))
    return [f"{kind}-{value + 1:02d}" for kind, value in highest.items()]


def validate(files: dict[Path, str], today: date | None = None) -> list[str]:
    """Validate the documents and optionally suggest IDs without writing any files."""
    errors = [f"missing required file: {p.relative_to(ROOT)}" for p in REQUIRED if p not in files]
    for old in [DOCS / "development-handbook.md", DOCS / "archive"]:
        if old.exists():
            errors.append(f"legacy path still exists: {old.relative_to(ROOT)}")
    if errors:
        raise ValueError("\n".join(errors))

    files = {path: markdown_body(path, text) for path, text in files.items()}
    latest = check_log(files)
    registers = [handbook_next(kind, files[path]) for kind, path in REGISTERS.items()]
    active = re.findall(r"^\| ((?:OPEN|TODO)-[0-9]+) \|", files[STATUS], re.M)
    if len(active) != len(set(active)):
        errors.append("STATUS.md: duplicate active OPEN/TODO ID")
    for path, text in files.items():
        for error in (check_tables(path, text), check_links(path, text, files)):
            if error:
                errors.append(error)
    if errors:
        raise ValueError("\n".join(errors))
    if today is None:
        return []
    return [next_dev(latest, today), *registers, *issue_numbers(files)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--next", action="store_true", help="show next IDs for the local date")
    args = parser.parse_args()
    files = {p: p.read_text(encoding="utf-8") for p in sorted(DOCS.rglob("*.md"))}
    try:
        ids = validate(files, date.today() if args.next else None)
    except ValueError as exc:
        print(f"ERROR: {exc}")
        return 1
    print("docs structure: OK")
    if ids:
        print("next:", *ids)
    return 0


if __name__ == "__main__":
    sys.exit(main())
