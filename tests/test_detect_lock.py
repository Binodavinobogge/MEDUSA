import tempfile
import unittest
from pathlib import Path

from core.detect import acquire_single_instance, is_running


class SingleInstanceTests(unittest.TestCase):
    def test_second_collector_on_same_database_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "detect.sqlite3"
            first = acquire_single_instance(database)
            self.assertIsNotNone(first)
            self.assertIsNone(acquire_single_instance(database))
            first.close()

    def test_lock_is_released_when_the_first_one_ends(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "detect.sqlite3"
            first = acquire_single_instance(database)
            first.close()
            again = acquire_single_instance(database)
            self.assertIsNotNone(again)
            again.close()

    def test_different_databases_do_not_block_each_other(self):
        with tempfile.TemporaryDirectory() as folder:
            a = acquire_single_instance(Path(folder) / "a.sqlite3")
            b = acquire_single_instance(Path(folder) / "b.sqlite3")
            self.assertIsNotNone(a)
            self.assertIsNotNone(b)
            a.close()
            b.close()


class IsRunningTests(unittest.TestCase):
    def test_reports_the_lock_without_creating_files_or_disturbing_the_collector(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "detect.sqlite3"
            self.assertFalse(is_running(database))
            self.assertEqual(list(Path(folder).iterdir()), [])
            collector = acquire_single_instance(database)
            self.assertTrue(is_running(database))
            self.assertTrue(is_running(database))  # asking twice did not release it
            collector.close()
            self.assertFalse(is_running(database))


if __name__ == "__main__":
    unittest.main()
