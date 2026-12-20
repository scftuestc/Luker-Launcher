import unittest

from luker_launcher.log.store import LogStore
from luker_launcher.log.window import (
    MAX_DISPLAY_BYTES,
    MAX_DISPLAY_ENTRIES,
    LogDisplayWindow,
    fold_long_log_text,
)


class StableIdTests(unittest.TestCase):
    def test_store_assigns_monotonic_ids_across_capacity_and_clear(self):
        store = LogStore(max_entries=2)
        first = store.append('first')
        second = store.append('second')
        third = store.append('third')
        store.clear()
        fourth = store.append('fourth')

        self.assertEqual([first.id, second.id, third.id, fourth.id], [1, 2, 3, 4])
        self.assertEqual([entry.id for entry in store.snapshot()], [4])

    def test_eviction_callback_reports_store_id(self):
        evicted = []
        store = LogStore(max_entries=1, on_evict=evicted.append)
        first = store.append('first')
        store.append('second')
        self.assertEqual(evicted, [first.id])


class DisplayWindowTests(unittest.TestCase):
    def setUp(self):
        self.evicted = []
        self.store = LogStore(on_evict=self.evicted.append)
        self.window = LogDisplayWindow()

    def add(self, count: int, prefix: str = 'line'):
        entries = [self.store.append(f'{prefix} {index}') for index in range(count)]
        self.window.append(entries, self.evicted)
        self.evicted.clear()
        return entries

    def test_store_capacity_drives_window_eviction(self):
        self.add(3000)
        # 首条虽已离开可见页，仍在历史索引中，直到下一条触发存储淘汰。
        self.assertNotIn(1, self.window.ids)
        self.assertTrue(self.window.contains(1))
        self.add(1, 'new')
        self.assertEqual(self.store.snapshot()[0].id, 2)
        self.assertFalse(self.window.contains(1))
        self.assertTrue(self.window.contains(2))
        self.assertEqual(self.window.total, 3000)
        self.assertEqual(len(self.window.ids), MAX_DISPLAY_ENTRIES)
        self.assertEqual(self.window.ids[-1], 3001)
        self.assertTrue(self.window.has_earlier)

    def test_display_byte_limit_is_applied_to_previews(self):
        self.window = LogDisplayWindow(max_entries=300, max_bytes=2048)
        self.add(30, '中文🙂' * 200)
        self.assertLessEqual(self.window.display_bytes, 2048)
        self.assertLess(len(self.window.ids), 30)
        self.assertTrue(self.window.ids)
        self.assertEqual(self.window.ids[-1], 30)

    def test_history_does_not_move_when_new_logs_arrive(self):
        self.add(400)
        anchor = self.window.ids[0]
        self.window.pause_follow()
        self.window.load_earlier()
        before = self.window.ids.copy()
        self.add(10, 'new')
        self.assertEqual(self.window.ids, before)
        self.assertEqual(self.window.pending, 70)
        self.assertIn(anchor, self.window.ids)
        self.window.show_latest()
        self.assertEqual(self.window.ids[-1], 410)
        self.assertEqual(self.window.pending, 0)

    def test_replay_keeps_ids_and_only_shows_latest_window(self):
        entries = self.add(600)
        self.window.replay(entries)
        self.assertEqual(len(self.window.ids), 300)
        self.assertEqual(self.window.ids[-1], 600)
        self.assertTrue(self.window.following)

    def test_center_locates_old_entry_and_bounds_window(self):
        entries = self.add(600)
        self.assertTrue(self.window.center(entries[0].id))
        self.assertIn(entries[0].id, self.window.ids)
        self.assertLessEqual(len(self.window.ids), 300)
        self.assertFalse(self.window.following)
        self.assertFalse(self.window.center(9999))

    def test_search_is_casefolded_and_incremental(self):
        self.add(3)
        self.add(1, 'Needle')
        self.assertEqual(self.window.search('needle'), [(4, 0, 6)])
        new = self.add(1, 'NEEDLE')
        self.assertEqual(self.window.matches([new[0].id], 'needle'), [(5, 0, 6)])
        self.assertEqual(self.window.matches([1, 2, 3], 'needle'), [])

    def test_last_folded_is_from_current_window(self):
        entries = self.add(400)
        self.window.center(entries[0].id)
        self.assertIsNone(self.window.last_folded())
        self.window.show_latest()
        self.assertIsNone(self.window.last_folded())
        self.add(1, '中文🙂' * 200)
        folded = self.window.last_folded()
        self.assertIsNotNone(folded)
        self.assertEqual(folded.id, 401)

    def test_casefold_expansion_preserves_original_offsets_and_lengths(self):
        self.add(1, 'Straße target')
        self.assertEqual(self.window.search('target'), [(1, 7, 6)])
        self.assertEqual(self.window.search('SS'), [(1, 4, 1)])
        self.assertEqual(self.window.matches([1], 'STRASSE'), [(1, 0, 6)])

    def test_center_keeps_target_inside_default_utf8_budget(self):
        entries = [self.store.append('🙂' * 512) for _ in range(600)]
        self.window.replay(entries)
        self.assertEqual(self.window.display_bytes, MAX_DISPLAY_BYTES)
        self.assertTrue(self.window.center(300))
        self.assertIn(300, self.window.ids)
        self.assertEqual(self.window.display_bytes, MAX_DISPLAY_BYTES)
        anchor = self.window.ids[0]
        self.assertTrue(self.window.load_earlier())
        self.assertIn(anchor, self.window.ids)
        self.assertLess(self.window.ids[0], anchor)
        self.assertLessEqual(self.window.display_bytes, MAX_DISPLAY_BYTES)

    def test_small_pages_keep_anchor_without_adding_overflow_entry(self):
        self.window = LogDisplayWindow(max_bytes=6)
        self.window.replay([self.store.append('中') for _ in range(8)])
        self.assertTrue(self.window.center(5))
        self.assertEqual(self.window.ids, [4, 5])
        for first in (3, 2, 1):
            self.assertTrue(self.window.load_earlier())
            self.assertEqual(self.window.ids, [first, first + 1])
            self.assertEqual(self.window.display_bytes, 6)
        self.assertFalse(self.window.load_earlier())

    def test_page_with_room_for_one_row_still_moves_back(self):
        for limits in (dict(max_bytes=3), dict(max_entries=1)):
            with self.subTest(limits=limits):
                window = LogDisplayWindow(**limits)
                store = LogStore()
                window.replay([store.append('中') for _ in range(3)])
                for target in (2, 1):
                    self.assertTrue(window.load_earlier())
                    self.assertEqual(window.ids, [target])
                self.assertFalse(window.load_earlier())

    def test_missing_or_oversized_target_preserves_current_page(self):
        window = LogDisplayWindow(max_bytes=3)
        window.replay([self.store.append('🙂'), self.store.append('abc')])
        self.assertFalse(window.center(1))
        self.assertFalse(window.center(99))
        self.assertEqual(window.ids, [2])
        self.assertTrue(window.following)

    def test_short_log_preview_is_unchanged(self):
        self.assertEqual(fold_long_log_text('中文 short'), ('中文 short', 8, False))
        self.assertEqual(MAX_DISPLAY_BYTES, 128 * 1024)

    def test_paused_page_can_return_to_latest_after_complete_eviction(self):
        self.store = LogStore(max_entries=2, on_evict=self.evicted.append)
        self.add(2)
        self.window.pause_follow()
        self.add(3, 'new')
        self.assertEqual(self.window.ids, [])
        self.assertEqual(self.window.pending, 2)
        self.assertEqual(self.window.search('new'), [(4, 0, 3), (5, 0, 3)])
        self.window.show_latest()
        self.assertEqual(self.window.ids, [4, 5])


if __name__ == '__main__':
    unittest.main()
