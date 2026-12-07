import unittest

from core.detect import find_new_listeners


def row(local="127.0.0.1:18082", pid=17516, created=1796650905.5, process="python.exe",
        listening=True):
    return {"local": local, "pid": pid, "process_created": created, "process": process,
            "listening": listening}


class FindNewListenersTests(unittest.TestCase):
    def test_first_sight_is_new(self):
        new, state = find_new_listeners({}, [row()])
        self.assertEqual(len(new), 1)
        self.assertEqual(state, {("127.0.0.1:18082", 17516): 1796650905.5})

    def test_same_listener_again_is_not_new(self):
        _, state = find_new_listeners({}, [row()])
        new, _ = find_new_listeners(state, [row()])
        self.assertEqual(new, [])

    def test_losing_process_details_while_closing_is_not_a_new_listener(self):
        # The case seen on Windows: the same socket reappeared as 'Non disponibile'.
        _, state = find_new_listeners({}, [row()])
        closing = row(created=None, process="Non disponibile")
        new, state = find_new_listeners(state, [closing])
        self.assertEqual(new, [])
        self.assertEqual(state[("127.0.0.1:18082", 17516)], 1796650905.5)

    def test_unreadable_from_the_start_then_readable_is_not_new(self):
        _, state = find_new_listeners({}, [row(created=None)])
        new, state = find_new_listeners(state, [row(created=1796650905.5)])
        self.assertEqual(new, [])
        self.assertEqual(state[("127.0.0.1:18082", 17516)], 1796650905.5)

    def test_pid_reused_by_a_different_process_is_new(self):
        _, state = find_new_listeners({}, [row()])
        new, _ = find_new_listeners(state, [row(created=1796999999.0, process="other.exe")])
        self.assertEqual(len(new), 1)

    def test_listener_that_closed_and_returned_is_new_again(self):
        _, state = find_new_listeners({}, [row()])
        _, state = find_new_listeners(state, [])
        new, _ = find_new_listeners(state, [row()])
        self.assertEqual(len(new), 1)

    def test_non_listening_sockets_and_duplicates_are_ignored(self):
        new, state = find_new_listeners({}, [row(listening=False), row(), row()])
        self.assertEqual(len(new), 1)
        self.assertEqual(len(state), 1)

    def test_different_pid_same_address_is_new(self):
        _, state = find_new_listeners({}, [row()])
        new, _ = find_new_listeners(state, [row(pid=999)])
        self.assertEqual(len(new), 1)


if __name__ == "__main__":
    unittest.main()
