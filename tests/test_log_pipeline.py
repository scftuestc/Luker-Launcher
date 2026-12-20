import unittest
from types import SimpleNamespace
from unittest.mock import patch

from luker_launcher.log import pipeline
from luker_launcher.log.classify import get_tag_for_line
from luker_launcher.log.pipeline import (
    ACTIVE_POLL_MS,
    LIVE_SEARCH_REFRESH_MS,
    BoundedLogQueue,
    LogController,
)


class BoundedLogQueueTests(unittest.TestCase):
    def test_line_limit_drops_oldest(self):
        log_queue = BoundedLogQueue(max_lines=2, max_bytes=100)
        for line in ("a", "b", "c"):
            log_queue.put(line)

        self.assertEqual(log_queue.get_nowait(), "b")
        self.assertEqual(log_queue.get_nowait(), "c")
        self.assertIsNone(log_queue.get_nowait())

    def test_byte_limit_drops_oldest(self):
        log_queue = BoundedLogQueue(max_lines=10, max_bytes=10)
        for line in ("12345", "67890", "abcde"):
            log_queue.put(line)

        self.assertEqual(log_queue.get_nowait(), "67890")
        self.assertEqual(log_queue.get_nowait(), "abcde")

    def test_single_oversized_line_is_dropped(self):
        log_queue = BoundedLogQueue(max_lines=10, max_bytes=4)
        log_queue.put("12345")

        self.assertTrue(log_queue.empty())

    def test_utf8_bytes_are_counted(self):
        log_queue = BoundedLogQueue(max_lines=10, max_bytes=3)
        log_queue.put("中")
        log_queue.put("a")

        self.assertEqual(log_queue.get_nowait(), "a")
        self.assertIsNone(log_queue.get_nowait())

    def test_clear_discards_pending_lines(self):
        log_queue = BoundedLogQueue(max_lines=10, max_bytes=100)
        log_queue.put("a")

        log_queue.clear()

        self.assertTrue(log_queue.empty())
        self.assertIsNone(log_queue.get_nowait())


def make_controller(
    *,
    viewable: bool = True,
    exists: bool = True,
    query: bool = False,
):
    state = SimpleNamespace(
        viewable=viewable,
        exists=exists,
        query=query,
    )
    scheduled = []
    cancelled = []
    resets = []
    batches = []
    adjusted = []
    reruns = []

    def schedule(delay: int, callback) -> str:
        scheduled.append((delay, callback))
        return f"job-{len(scheduled)}"

    controller = LogController(
        schedule=schedule,
        cancel=cancelled.append,
        exists=lambda: state.exists,
        viewable=lambda: state.viewable,
        reset_display=lambda: resets.append(True),
        apply_window=batches.append,
        adjust_search=adjusted.append,
        has_query=lambda: state.query,
        on_search_rerun=reruns.append,
    )
    return SimpleNamespace(
        controller=controller,
        state=state,
        scheduled=scheduled,
        cancelled=cancelled,
        resets=resets,
        batches=batches,
        adjusted=adjusted,
        reruns=reruns,
    )


def seed(fixture, *lines: str) -> None:
    for line in lines:
        fixture.controller.add_log(line)
    fixture.controller.drain_once()


class ServerLogTests(unittest.TestCase):
    def test_security_alert_remains_last_error_after_override_and_listen(self):
        # 两个项目的 users.js 先报告安全错误，允许覆盖时仍可能继续启动。
        warning = (
            "Security has been overridden. If it's not a trusted network, change the settings."
        )
        for project in ("Luker", "SillyTavern"):
            with self.subTest(project=project):
                alert = (
                    f"Your current {project} configuration is insecure "
                    "(listening to non-localhost). Enable whitelisting, basic authentication "
                    "or user accounts."
                )
                listening = f"{project} is listening on IPv4: 0.0.0.0:8000"
                fixture = make_controller()
                seed(fixture, alert, warning, listening)
                self.assertEqual(get_tag_for_line(alert), "error")
                self.assertEqual(get_tag_for_line(warning), "warn")
                self.assertEqual(get_tag_for_line(listening), "success")
                self.assertIsNotNone(fixture.controller.last_error)
                self.assertEqual(fixture.controller.last_error.text, alert)

    def test_startup_and_shutdown_messages(self):
        for line, tag in (
            ("Error: Failed to start server on both IPv6 and IPv4", "error"),
            ("Error [ERR_MODULE_NOT_FOUND]: Cannot find package 'ip-regex'", "error"),
            ("[警告] Luker 退出码为 1，请检查清理日志", "warn"),
            ("[信息] SillyTavern 已停止", "info"),
        ):
            with self.subTest(line=line):
                self.assertEqual(get_tag_for_line(line), tag)


class LogControllerReplayTests(unittest.TestCase):
    def test_refresh_schedules_chunks_without_bulk_insert(self):
        fixture = make_controller(viewable=False)
        seed(fixture, "a", "b", "c")
        fixture.state.viewable = True

        with patch.object(pipeline, "REPLAY_BATCH_SIZE", 2):
            fixture.controller.refresh()

            self.assertTrue(fixture.controller.replaying)
            self.assertEqual(fixture.batches, [])
            self.assertEqual(len(fixture.scheduled), 1)

            delay, first_chunk = fixture.scheduled.pop(0)
            self.assertEqual(delay, pipeline.REPLAY_YIELD_MS)
            first_chunk()
            self.assertEqual([entry.text for entry in fixture.batches[0]], ["a", "b"])

            fixture.scheduled.pop(0)[1]()
            self.assertEqual([entry.text for entry in fixture.batches[1]], ["a", "b", "c"])
            self.assertFalse(fixture.controller.replaying)

    def test_repeated_refresh_counts_each_history_entry_and_match_once(self):
        fixture = make_controller()
        seed(fixture, "match a", "match b", "match c")
        controller = fixture.controller
        for _ in range(3):
            controller.refresh()
            while fixture.scheduled:
                fixture.scheduled.pop(0)[1]()
            self.assertEqual(controller.display.total, 3)
            self.assertEqual(controller.display.ids, [1, 2, 3])
            self.assertEqual(controller.find_text("match"), [(1, 0, 5), (2, 0, 5), (3, 0, 5)])

    def test_full_history_replays_only_the_last_page(self):
        fixture = make_controller(viewable=False)
        for _ in range(300):
            seed(fixture, *(["log"] * 10))
        fixture.state.viewable = True
        fixture.controller.on_show()
        while fixture.scheduled:
            fixture.scheduled.pop(0)[1]()

        self.assertEqual(fixture.controller.display.total, 3000)
        self.assertEqual(len(fixture.controller.find_text("log")), 3000)
        self.assertEqual([len(page) for page in fixture.batches], [200, 300])
        self.assertEqual([e.id for e in fixture.batches[-1]], list(range(2701, 3001)))

    def test_live_logs_wait_in_bounded_queue_during_replay(self):
        fixture = make_controller(viewable=False)
        seed(fixture, "old")
        fixture.state.viewable = True
        fixture.controller.refresh()

        fixture.controller.add_log("live")
        fixture.controller.drain_once()

        self.assertFalse(fixture.controller._queue.empty())
        self.assertEqual(fixture.batches, [])

        while fixture.scheduled:
            fixture.scheduled.pop(0)[1]()

        self.assertEqual([entry.text for entry in fixture.batches[-1]], ["old"])
        fixture.controller.drain_once()
        self.assertEqual([entry.text for entry in fixture.batches[-1]], ["old", "live"])
        self.assertEqual(fixture.controller.display.total, 2)
        self.assertFalse(fixture.controller.replaying)

    def test_hide_cancels_replay_and_marks_dirty(self):
        fixture = make_controller(viewable=False)
        seed(fixture, "a")
        fixture.state.viewable = True
        fixture.controller.refresh()

        fixture.controller.on_hide()

        self.assertFalse(fixture.controller.replaying)
        self.assertTrue(fixture.controller.needs_rebuild)
        self.assertEqual(fixture.cancelled, ["job-1"])

    def test_show_after_hide_rebuilds_interrupted_replay(self):
        fixture = make_controller(viewable=False)
        seed(fixture, "a", "b")
        fixture.state.viewable = True
        fixture.controller.refresh()
        self.assertTrue(fixture.controller.replaying)

        fixture.controller.on_hide()
        fixture.scheduled.clear()
        resets_before = len(fixture.resets)

        fixture.controller.on_show()

        self.assertEqual(len(fixture.resets), resets_before + 1)
        self.assertTrue(fixture.controller.replaying)
        while fixture.scheduled:
            fixture.scheduled.pop(0)[1]()
        self.assertEqual([entry.text for entry in fixture.batches[-1]], ["a", "b"])
        self.assertFalse(fixture.controller.needs_rebuild)

    def test_on_show_refreshes_when_needed(self):
        fixture = make_controller(viewable=False)
        seed(fixture, "a")
        fixture.state.viewable = True
        resets_before = len(fixture.resets)

        fixture.controller.on_show()

        self.assertEqual(len(fixture.resets), resets_before + 1)
        self.assertTrue(fixture.controller.replaying)

    def test_finish_replay_runs_search_only_when_query_exists(self):
        fixture = make_controller(viewable=False, query=True)
        seed(fixture, "a")
        fixture.state.viewable = True
        fixture.controller.refresh()

        while fixture.scheduled:
            fixture.scheduled.pop(0)[1]()

        self.assertEqual(fixture.reruns, [[]])

    def test_finish_replay_skips_search_without_query(self):
        fixture = make_controller(viewable=False)
        seed(fixture, "a")
        fixture.state.viewable = True
        fixture.controller.refresh()

        while fixture.scheduled:
            fixture.scheduled.pop(0)[1]()

        self.assertEqual(fixture.reruns, [])

    def test_trimmed_ids_adjust_search_and_display(self):
        fixture = make_controller(viewable=True)
        fixture.controller._store = pipeline.LogStore(
            max_entries=1, on_evict=fixture.controller._on_evict
        )
        seed(fixture, "old")
        old_id = fixture.controller._store.snapshot()[0].id

        fixture.controller.add_log("new")
        fixture.controller.drain_once()

        self.assertEqual(fixture.adjusted, [[old_id]])
        self.assertFalse(fixture.controller.display.contains(old_id))
        self.assertEqual(fixture.controller.display.total, 1)

    def test_hidden_batches_discard_evictions_and_restore_only_retained_ids(self):
        fixture = make_controller(viewable=False, query=True)
        controller = fixture.controller
        for _ in range(1000):
            seed(fixture, *(["same"] * 10))
        self.assertEqual(len(controller._store), 3000)
        self.assertEqual(controller._evicted, [])
        self.assertEqual(controller._pending_search, [])
        self.assertTrue(controller.needs_rebuild)
        self.assertEqual(fixture.adjusted, [])
        self.assertEqual(fixture.batches, [])
        self.assertEqual(fixture.scheduled, [])
        fixture.state.viewable = True
        controller.on_show()
        while fixture.scheduled:
            fixture.scheduled.pop(0)[1]()
        self.assertEqual(controller.find_text("same"), [(i, 0, 4) for i in range(7001, 10001)])
        self.assertEqual(fixture.reruns, [[]])
        seed(fixture, "same")
        self.assertEqual(fixture.adjusted, [[7001]])

    def test_byte_eviction_filters_both_pending_and_same_batch_search_ids(self):
        fixture = make_controller(query=True)
        controller = fixture.controller
        controller._store = pipeline.LogStore(max_bytes=6, on_evict=controller._on_evict)
        seed(fixture, "a")
        seed(fixture, "b", "中文")
        self.assertEqual(fixture.adjusted, [[1, 2]])
        self.assertEqual(controller.display.total, 1)
        self.assertEqual(controller.display.ids, [3])
        self.assertEqual(controller.find_text("b"), [])
        self.assertEqual(controller.display.page()[0].text, "中文")
        fixture.scheduled.pop(0)[1]()
        self.assertEqual(fixture.reruns, [[3]])

    def test_clear_empties_store_and_queue(self):
        fixture = make_controller(viewable=False)
        seed(fixture, "a")
        fixture.controller.add_log("queued")
        resets_before = len(fixture.resets)

        fixture.controller.clear()

        self.assertEqual(fixture.controller._store.snapshot(), [])
        self.assertTrue(fixture.controller._queue.empty())
        self.assertFalse(fixture.controller.needs_rebuild)
        self.assertEqual(len(fixture.resets), resets_before + 1)

    def test_start_is_idempotent(self):
        fixture = make_controller()

        fixture.controller.start()
        fixture.controller.start()

        self.assertEqual(len(fixture.scheduled), 1)

    def test_stop_cancels_pump_and_replay(self):
        fixture = make_controller()
        seed(fixture, "a")
        fixture.controller.start()
        fixture.controller.refresh()

        fixture.controller.stop()

        self.assertFalse(fixture.controller.replaying)
        self.assertFalse(fixture.controller._started)
        self.assertIsNone(fixture.controller._pump_job)
        self.assertEqual(fixture.cancelled, ["job-2", "job-1"])

    def test_pump_uses_fast_interval_with_backlog(self):
        fixture = make_controller()
        for index in range(11):
            fixture.controller.add_log(str(index))

        fixture.controller.start()

        self.assertEqual(fixture.scheduled[-1][0], ACTIVE_POLL_MS)

    def test_pump_stops_after_window_destroyed(self):
        fixture = make_controller()
        fixture.controller.start()
        fixture.state.exists = False

        fixture.scheduled.pop(0)[1]()

        self.assertFalse(fixture.controller._started)
        self.assertEqual(fixture.scheduled, [])

    def test_drain_skips_destroyed_window(self):
        fixture = make_controller(viewable=False, exists=False)
        fixture.controller.add_log("pending")

        fixture.controller.drain_once()

        self.assertFalse(fixture.controller._queue.empty())

    def test_drain_rebuilds_when_visible(self):
        fixture = make_controller(viewable=False)
        seed(fixture, "a")
        fixture.state.viewable = True

        fixture.controller.drain_once()

        self.assertTrue(fixture.controller.replaying)

    def test_refresh_without_logs_reruns_query(self):
        fixture = make_controller(query=True)

        fixture.controller.refresh()

        self.assertEqual(fixture.reruns, [[]])

    def test_missing_window_cancels_replay(self):
        fixture = make_controller(viewable=False, query=True)
        seed(fixture, "a")
        fixture.controller.refresh()
        fixture.state.exists = False
        fixture.scheduled.pop(0)[1]()
        self.assertFalse(fixture.controller.replaying)
        self.assertEqual(fixture.batches, [])
        self.assertEqual(fixture.reruns, [])

    def test_clear_during_replay_discards_pending_page_and_live_logs(self):
        fixture = make_controller(viewable=False)
        seed(fixture, "a")
        fixture.controller.refresh()
        fixture.controller.add_log("live")
        fixture.controller.clear()
        self.assertEqual(fixture.cancelled, ["job-1"])
        fixture.scheduled.pop(0)[1]()
        fixture.controller.drain_once()
        self.assertFalse(fixture.controller.replaying)
        self.assertEqual(fixture.controller.display.total, 0)
        self.assertEqual(fixture.batches, [])


class LiveSearchRefreshTests(unittest.TestCase):
    def test_live_logs_schedule_debounced_search_refresh(self):
        fixture = make_controller(viewable=True, query=True)
        fixture.controller.add_log("match")
        fixture.controller.drain_once()

        self.assertEqual(len(fixture.scheduled), 1)
        delay, callback = fixture.scheduled[0]
        self.assertEqual(delay, LIVE_SEARCH_REFRESH_MS)
        callback()
        self.assertEqual(fixture.reruns, [[1]])

    def test_live_search_refresh_is_coalesced(self):
        fixture = make_controller(viewable=True, query=True)
        fixture.controller.add_log("first")
        fixture.controller.drain_once()
        fixture.controller.add_log("second")
        fixture.controller.drain_once()

        self.assertEqual(len(fixture.scheduled), 1)
        self.assertEqual(fixture.reruns, [])

    def test_live_search_refresh_skipped_without_query(self):
        fixture = make_controller(viewable=True, query=False)
        fixture.controller.add_log("match")
        fixture.controller.drain_once()

        self.assertEqual(fixture.scheduled, [])

    def test_hide_with_search_pending_refreshes_once_without_new_input(self):
        fixture = make_controller(query=True)
        seed(fixture, "match")
        fixture.controller.on_hide()
        self.assertEqual(fixture.cancelled, ["job-1"])
        self.assertEqual(fixture.controller._pending_search, [])
        fixture.scheduled.clear()
        fixture.controller.on_show()
        fixture.scheduled.pop(0)[1]()
        self.assertEqual(fixture.reruns, [[]])
        self.assertEqual(fixture.controller.find_text("match"), [(1, 0, 5)])

    def test_cancelled_or_empty_query_discards_pending_ids(self):
        fixture = make_controller(query=True)
        seed(fixture, "first")
        fixture.state.query = False
        fixture.scheduled.pop(0)[1]()
        self.assertEqual(fixture.controller._pending_search, [])
        fixture.state.query = True
        seed(fixture, "second")
        fixture.controller.clear()
        self.assertEqual(fixture.controller._pending_search, [])
        fixture.scheduled.clear()
        seed(fixture, "third")
        fixture.scheduled.pop(0)[1]()
        self.assertEqual(fixture.reruns, [[3]])

    def test_stop_cancels_live_search_refresh(self):
        fixture = make_controller(viewable=True, query=True)
        fixture.controller.add_log("match")
        fixture.controller.drain_once()

        fixture.controller.stop()

        self.assertEqual(fixture.cancelled, ["job-1"])
        self.assertIsNone(fixture.controller._search_job)


class ReplayStateCallbackTests(unittest.TestCase):
    def make_controller(self):
        states: list[bool] = []
        scheduled: list[tuple[int, object]] = []

        def schedule(delay: int, callback: object) -> str:
            scheduled.append((delay, callback))
            return f"job-{len(scheduled)}"

        controller = LogController(
            schedule=schedule,
            cancel=lambda _job: None,
            exists=lambda: True,
            viewable=lambda: True,
            reset_display=lambda: None,
            apply_window=lambda _entries: None,
            adjust_search=lambda _removed: None,
            has_query=lambda: False,
            on_search_rerun=lambda _ids: None,
            on_replay_state_change=states.append,
        )
        return controller, states, scheduled

    def test_empty_refresh_notifies_true_then_false(self):
        controller, states, _scheduled = self.make_controller()

        controller.refresh()

        self.assertEqual(states, [True, False])

    def test_replay_finish_notifies_false(self):
        controller, states, scheduled = self.make_controller()
        controller.add_log("line")
        controller.drain_once()
        controller.refresh()

        self.assertEqual(states, [True])
        while scheduled:
            _delay, callback = scheduled.pop(0)
            callback()
        self.assertEqual(states[-1], False)

    def test_clear_and_hide_notify_false(self):
        controller, states, _scheduled = self.make_controller()
        controller.clear()
        self.assertEqual(states, [False])

        controller.add_log("line")
        controller.drain_once()
        controller.refresh()
        controller.on_hide()
        self.assertEqual(states[-1], False)


if __name__ == "__main__":
    unittest.main()
