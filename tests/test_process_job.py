import unittest
from threading import Event
from unittest.mock import Mock, call, patch

from luker_launcher.process import job


class JobObjectTests(unittest.TestCase):
    def setUp(self):
        self.kernel32 = Mock()
        self.kernel32.CreateJobObjectW.return_value = 123
        self.kernel32.OpenProcess.return_value = 456
        self.enterContext(patch.object(job, "_kernel32", self.kernel32))
        self.enterContext(patch.object(job.ctypes, "get_last_error", return_value=5))
        self.process = Mock(pid=4242)

    def test_create_failure_returns_none(self):
        self.kernel32.CreateJobObjectW.return_value = 0
        self.assertIsNone(job.assign_to_job(self.process))
        self.kernel32.OpenProcess.assert_not_called()

    def test_set_information_failure_closes_handle(self):
        self.kernel32.SetInformationJobObject.return_value = 0
        self.assertIsNone(job.assign_to_job(self.process))
        self.kernel32.CloseHandle.assert_called_once_with(123)

    def test_open_process_failure_closes_job(self):
        self.kernel32.OpenProcess.return_value = 0
        self.assertIsNone(job.assign_to_job(self.process))
        self.kernel32.CloseHandle.assert_called_once_with(123)

    def test_assign_failure_closes_both_handles(self):
        self.kernel32.AssignProcessToJobObject.return_value = 0
        self.assertIsNone(job.assign_to_job(self.process))
        self.assertEqual(self.kernel32.CloseHandle.call_args_list, [call(456), call(123)])

    def test_watcher_start_failure_closes_job(self):
        with (
            patch.object(job.Thread, "start", side_effect=RuntimeError),
            self.assertRaises(RuntimeError),
        ):
            job.assign_to_job(self.process)
        self.assertEqual(self.kernel32.CloseHandle.call_args_list, [call(456), call(123)])

    def test_each_process_owns_job_until_exit(self):
        first_exit = Event()
        self.process.wait.side_effect = lambda: first_exit.wait(5)
        self.kernel32.CreateJobObjectW.side_effect = [123, 789]
        first = job.assign_to_job(self.process)
        try:
            self.kernel32.OpenProcess.assert_called_once_with(
                job.PROCESS_SET_QUOTA | job.PROCESS_TERMINATE, False, 4242
            )
            second = job.assign_to_job(Mock(pid=4243))
            second.join(2)
            self.assertFalse(second.is_alive())
            self.assertEqual(
                self.kernel32.CloseHandle.call_args_list, [call(456), call(456), call(789)]
            )
        finally:
            first_exit.set()
            first.join(2)
        self.kernel32.CloseHandle.assert_called_with(123)


if __name__ == "__main__":
    unittest.main()
