import subprocess
import sys
import unittest
from datetime import date
from pathlib import Path

from docs.tools import check_docs as docs

ROOT = Path(__file__).resolve().parents[1]


class DocsStructureTests(unittest.TestCase):
    def test_docs_structure(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "docs" / "tools" / "check_docs.py")],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_valid_dates_and_sequence(self):
        docs.check_sequence(["DEV-20240229-01", "DEV-20240229-02", "DEV-20240302-01"])
        for invalid in (
            "DEV-20250229-01",
            "DEV-20240228-01",
            "DEV-20240229-01",
            "DEV-20240229-03",
            "DEV-20240301-02",
            "DEV-20240301-00",
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                docs.check_sequence(["DEV-20240229-01", invalid])

    def test_table_requires_header_and_matching_width_outside_code_blocks(self):
        check = docs.check_tables
        self.assertIsNone(check(docs.INDEX, "| ID | Note |\n|:---|---:|\n| a | b\\|c |"))
        for table in ("| ID |", "| ID |\n| row |", "|---|\n|---|", "| ID |\n|---|---|"):
            with self.subTest(table=table):
                self.assertIsNotNone(check(docs.INDEX, table))


class NumberingTests(unittest.TestCase):
    def test_next_uses_local_date_without_modifying_documents(self):
        files = {p: p.read_text(encoding="utf-8") for p in docs.DOCS.rglob("*.md")}
        original = files.copy()
        body = docs.markdown_body(docs.CURRENT, files[docs.CURRENT])
        last = docs.log_ids(docs.CURRENT, body)[-1]
        ids = docs.validate(files, date.fromisoformat(last[4:12]))
        self.assertEqual(ids[0], f"{last[:13]}{int(last[13:]) + 1:02d}")
        self.assertEqual(
            [item.split("-")[0] for item in ids], ["DEV", "ADR", "LSN", "OPEN", "TODO"]
        )
        self.assertEqual(files, original)

    def test_daily_counter_and_clock_rollback(self):
        last = "DEV-20261231-99"
        self.assertEqual(docs.next_dev(last, date(2026, 12, 31)), "DEV-20261231-100")
        self.assertEqual(docs.next_dev(last, date(2027, 1, 1)), "DEV-20270101-01")
        with self.assertRaisesRegex(ValueError, "precedes"):
            docs.next_dev(last, date(2026, 12, 30))

    def test_closed_issues_and_archived_ids_stay_reserved(self):
        files = {
            docs.STATUS: "| TODO-05 | OPEN-02 |",
            docs.INDEX: "已完成TODO-99。",
            docs.ARCHIVE / "01-history.md": "OPEN-12 已关闭",
            docs.DEVLOG / "README.md": "TODO-123",
        }
        self.assertEqual(docs.issue_numbers(files), ["OPEN-13", "TODO-100"])

    def test_handbook_only_counts_ordered_anchored_rows(self):
        first = '| <a id="adr-01"></a>ADR-01 | see ADR-12 |\n'
        self.assertEqual(docs.handbook_next("ADR", first), "ADR-02")
        for row in (first, first.replace("01", "03"), "| ADR-02 | missing anchor |"):
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, "ADR-02"):
                docs.handbook_next("ADR", first + row)


class LogTests(unittest.TestCase):
    catalogue = docs.ARCHIVE / "README.md"
    first = docs.ARCHIVE / "01-first.md"

    def setUp(self):
        self.files = {
            self.catalogue: "| [`01-first.md`](01-first.md) | May | 1 条 |",
            self.first: '<a id="dev-20260501-01"></a>\n### DEV-20260501-01 | First',
            docs.CURRENT: (
                '<a id="dev-20260501-02"></a>\n#### DEV-20260501-02 | Second\n'
                '<a id="dev-20260501-03"></a>\n#### DEV-20260501-03 | Third\n'
                "<!-- 新开发日志追加点 -->"
            ),
            docs.INDEX: (
                "### 已归档条目\n| DEV | 主题 | 关联 |\n|---|---|---|\n"
                "| DEV-20260501-01 | [First](archive/01-first.md#dev-20260501-01) | — |\n"
                "### 当前条目\n| DEV | 主题 | 关联 |\n|---|---|---|\n"
                "| DEV-20260501-02 | [Second](current.md#dev-20260501-02) | — |\n"
                "| DEV-20260501-03 | [Third](current.md#dev-20260501-03) | — |"
            ),
            docs.STATUS: "- **最近完成**：[`DEV-20260501-03`](current.md#dev-20260501-03)",
        }

    def test_rotation_preserves_same_day_sequence_across_volumes(self):
        docs.check_log(self.files)
        second = docs.ARCHIVE / "02-second.md"
        self.files[self.catalogue] += "\n| [`02-second.md`](02-second.md) | May | 1 条 |"
        entries = self.files[docs.CURRENT].splitlines(keepends=True)
        self.files[second] = "".join(entries[:2])
        self.files[docs.CURRENT] = "".join(entries[2:])
        rows = self.files[docs.INDEX].splitlines()
        moved = rows.pop(-2).replace("current.md", "archive/02-second.md")
        rows.insert(rows.index("### 当前条目"), moved)
        self.files[docs.INDEX] = "\n".join(rows)
        docs.check_log(self.files)

    def test_duplicate_index_row_with_extra_spaces_is_rejected(self):
        row = self.files[docs.INDEX].splitlines()[-1]
        self.files[docs.INDEX] += "\n" + row.replace("| DEV-", "|   DEV-")
        with self.assertRaisesRegex(ValueError, "INDEX.md"):
            docs.check_log(self.files)

    def test_fenced_examples_are_not_entries_or_link_targets(self):
        example = (
            '```md\n<a id="dev-20260501-01"></a>\n#### DEV-20260501-01 | Example\n'
            "| example |\n[example](missing.md)\n```\n"
        )
        body = docs.markdown_body(docs.CURRENT, example + self.files[docs.CURRENT])
        docs.check_log({**self.files, docs.CURRENT: body})
        self.assertIsNone(docs.check_tables(docs.CURRENT, body))
        self.assertIsNone(docs.check_links(docs.CURRENT, body, {}))
        self.assertIsNotNone(
            docs.check_links(docs.CURRENT, "[example](#dev-20260501-01)", {docs.CURRENT: body})
        )
        with self.assertRaisesRegex(ValueError, "unbalanced"):
            docs.markdown_body(docs.CURRENT, "```md\nunclosed")

    def test_missing_or_unlisted_volume(self):
        with self.assertRaisesRegex(ValueError, "volumes"):
            docs.check_log({**self.files, self.catalogue: ""})
        del self.files[self.first]
        with self.assertRaisesRegex(ValueError, "volumes"):
            docs.check_log(self.files)

    def test_declared_count_must_match_volume_body(self):
        self.files[self.catalogue] = self.files[self.catalogue].replace("1 条", "2 条")
        with self.assertRaisesRegex(ValueError, "entries"):
            docs.check_log(self.files)

    def test_cross_volume_gap(self):
        self.files[docs.CURRENT] = self.files[docs.CURRENT].replace("20260501-02", "20260501-04")
        with self.assertRaisesRegex(ValueError, "expected DEV-20260501-02"):
            docs.check_log(self.files)

    def test_anchor_must_match_heading_and_have_no_orphans(self):
        current = self.files[docs.CURRENT]
        for bad in (
            current.replace("dev-20260501-02", "dev-20260501-03"),
            '<a id="dev-20260501-01"></a>\n' + current,
        ):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "anchor"):
                docs.check_log({**self.files, docs.CURRENT: bad})

    def test_index_link_to_another_real_entry(self):
        self.files[docs.INDEX] = self.files[docs.INDEX].replace(
            "#dev-20260501-02", "#dev-20260501-03"
        )
        with self.assertRaisesRegex(ValueError, "INDEX.md"):
            docs.check_log(self.files)

    def test_status_must_link_to_latest_entry(self):
        self.files[docs.STATUS] = self.files[docs.STATUS].replace("20260501-03", "20260501-02")
        with self.assertRaisesRegex(ValueError, "STATUS.md"):
            docs.check_log(self.files)

    def test_only_one_final_append_marker(self):
        for extra in ("\nmore", "\n<!-- 新开发日志追加点 -->"):
            with self.subTest(extra=extra), self.assertRaisesRegex(ValueError, "marker"):
                docs.check_log({**self.files, docs.CURRENT: self.files[docs.CURRENT] + extra})


if __name__ == "__main__":
    unittest.main()
