import tempfile
import unittest
from pathlib import Path

from core.detect import acquire_single_instance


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


if __name__ == "__main__":
    unittest.main()
