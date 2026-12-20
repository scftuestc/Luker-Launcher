#!/usr/bin/env python3
"""Validate the two-class docs layout: handbook, devlog, archive, IDs, links, tables."""

from __future__ import annotations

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

SNAPSHOT = ARCHIVE / "00-detailed-handbook-2026-11-14.md"
REQUIRED = [
    DOCS / "README.md",
    HANDBOOK / "README.md",
    *sorted(HANDBOOK.glob("[0-9][0-9]-*.md")),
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
    rows = re.findall(rf"^\| ({DEV_RE}) \| \[[^\]\n]+\]\(([^)\n]+)\) \| .+ \|$", block, re.M)
    if len(rows) != len(expected) or len(rows) != block.count("\n| DEV-"):
        raise ValueError(f"INDEX.md {section}: expected {len(expected)} rows, found {len(rows)}")
    for row, entry in zip(rows, expected, strict=True):
        if row != entry:
            raise ValueError(f"INDEX.md {section}: expected {entry}, got {row}")


def check_log(files: dict[Path, str]) -> None:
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
    next_id = re.search(rf"\*\*下一条日志\*\*：`({DEV_RE})`", files[STATUS])
    if next_id is None:
        raise ValueError("STATUS.md next DEV ID missing")
    check_sequence([i for i, _ in archived + live] + [next_id[1]])

    index = files[INDEX]
    if index.count("### 已归档条目") != 1 or index.count("### 当前条目") != 1:
        raise ValueError("INDEX.md: expected one archived and one current section")
    before, _, after = index.partition("### 当前条目")
    check_index(before.partition("### 已归档条目")[2], archived, "已归档条目")
    check_index(after.partition("## 2.")[0], live, "当前条目")


def check_markdown(path: Path, text: str) -> str | None:
    lines = text.splitlines()
    if sum(1 for line in lines if line.startswith("```")) % 2:
        return f"{path.relative_to(ROOT)}: unbalanced code fences"
    in_fence = False
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            in_fence = not in_fence
            i += 1
            continue
        if not in_fence and line.startswith("|"):
            block = []
            while i < len(lines) and lines[i].startswith("|"):
                block.append(lines[i])
                i += 1
            separator = r"\|(?: *:?-{3,}:? *\|)+"
            if (
                len(block) < 2
                or not block[0].strip("| ")
                or re.fullmatch(separator, block[0])
                or not re.fullmatch(separator, block[1])
            ):
                return f"{path.relative_to(ROOT)}:{i - len(block) + 1}: invalid table header"
            if len({row.count("|") for row in block}) != 1:
                return f"{path.relative_to(ROOT)}: table mismatch at {block[0]!r}"
        else:
            i += 1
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


def check_registry(files: dict[Path, str]) -> list[str]:
    """Keep status-owned next IDs above every ID already used in the docs."""
    errors: list[str] = []
    used: dict[str, set[int]] = {kind: set() for kind in ("OPEN", "TODO")}
    readme = files[DEVLOG / "README.md"]
    for path, text in files.items():
        if path == DEVLOG / "README.md":
            continue
        for kind, number in re.findall(r"\b(OPEN|TODO)-(\d{2})\b", text):
            used[kind].add(int(number))
    for kind in used:
        match = re.search(rf"\| `{kind}-NN` \| `STATUS\.md` \| `{kind}-(\d{{2}})` \|", readme)
        if match is None:
            errors.append(f"{kind} next ID missing from devlog/README.md")
            continue
        next_number = int(match.group(1))
        expected = max(used[kind], default=0) + 1
        if next_number != expected:
            errors.append(f"next {kind} {next_number:02d} != {expected:02d}")
    return errors


def validate(files: dict[Path, str]) -> list[str]:
    errors = [f"missing required file: {p.relative_to(ROOT)}" for p in REQUIRED if p not in files]
    for old in [DOCS / "development-handbook.md", DOCS / "archive"]:
        if old.exists():
            errors.append(f"legacy path still exists: {old.relative_to(ROOT)}")
    if errors:
        return errors

    try:
        check_log(files)
    except ValueError as exc:
        errors.append(str(exc))
    errors.extend(check_registry(files))
    for path, text in files.items():
        for error in (check_markdown(path, text), check_links(path, text, files)):
            if error:
                errors.append(error)
    return errors


def main() -> int:
    files = {p: p.read_text(encoding="utf-8") for p in sorted(DOCS.rglob("*.md"))}
    errors = validate(files)
    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1
    print("docs structure: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
