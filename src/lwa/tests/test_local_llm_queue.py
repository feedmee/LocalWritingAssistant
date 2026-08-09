"""One local model process must serve every LWA feature in strict FIFO order."""

import threading
import time
import unittest

import local_llm_queue


class LocalLlmQueue(unittest.TestCase):
    def wait_for(self, predicate, timeout=2):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(0.005)
        self.fail("queue state did not arrive before the test deadline")

    def test_calls_run_one_at_a_time_in_arrival_order(self):
        queue = local_llm_queue.LocalLlmCoordinator()
        first_started = threading.Event()
        release_first = threading.Event()
        starts = []
        active = 0
        maximum_active = 0
        lock = threading.Lock()

        def operation(number):
            def run():
                nonlocal active, maximum_active
                with lock:
                    starts.append(number)
                    active += 1
                    maximum_active = max(maximum_active, active)
                if number == 1:
                    first_started.set()
                    release_first.wait(2)
                with lock:
                    active -= 1
                return number
            return run

        results = []
        threads = []
        for number in (1, 2, 3):
            thread = threading.Thread(
                target=lambda n=number: results.append(queue.run(operation(n)))
            )
            threads.append(thread)
            thread.start()
            if number == 1:
                self.assertTrue(first_started.wait(1))
            else:
                self.wait_for(lambda n=number: queue.pending_count() == n - 1)

        release_first.set()
        for thread in threads:
            thread.join(2)

        self.assertEqual(starts, [1, 2, 3])
        self.assertEqual(results, [1, 2, 3])
        self.assertEqual(maximum_active, 1)
        self.assertEqual(queue.pending_count(), 0)

    def test_a_cancelled_waiter_does_not_block_the_next_call(self):
        queue = local_llm_queue.LocalLlmCoordinator()
        first_started = threading.Event()
        release_first = threading.Event()
        cancel_second = threading.Event()
        calls = []
        failures = []

        def first():
            first_started.set()
            release_first.wait(2)
            calls.append("first")

        def second():
            try:
                queue.run(lambda: calls.append("second"),
                          should_stop=cancel_second.is_set)
            except local_llm_queue.Cancelled:
                failures.append("cancelled")

        one = threading.Thread(target=lambda: queue.run(first))
        two = threading.Thread(target=second)
        three = threading.Thread(target=lambda: queue.run(
            lambda: calls.append("third")
        ))
        one.start()
        self.assertTrue(first_started.wait(1))
        two.start()
        self.wait_for(lambda: queue.pending_count() == 1)
        three.start()
        self.wait_for(lambda: queue.pending_count() == 2)
        cancel_second.set()
        self.wait_for(lambda: queue.pending_count() == 1)
        release_first.set()
        for thread in (one, two, three):
            thread.join(2)

        self.assertEqual(failures, ["cancelled"])
        self.assertEqual(calls, ["first", "third"])


if __name__ == "__main__":
    unittest.main()
