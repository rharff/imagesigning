import importlib.util
import unittest
from pathlib import Path


SCRIPT = Path(__file__).with_name("collect-resources.py")
SPEC = importlib.util.spec_from_file_location("collect_resources", SCRIPT)
collector = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(collector)


class CounterDeltaTests(unittest.TestCase):
    def test_new_container_uses_zero_start_baseline(self):
        deltas, warnings, complete = collector.counter_deltas({}, {"buildah": 2.5})

        self.assertEqual(deltas, {"buildah": 2.5})
        self.assertIn("CPU series absent at start; zero baseline used", warnings)
        self.assertTrue(complete)

    def test_missing_end_sample_marks_total_incomplete(self):
        deltas, warnings, complete = collector.counter_deltas({"buildah": 2.5}, {})

        self.assertEqual(deltas, {})
        self.assertIn("CPU series absent at end: buildah", warnings)
        self.assertFalse(complete)

    def test_counter_reset_is_not_reported_as_negative_usage(self):
        deltas, warnings, complete = collector.counter_deltas({"buildah": 5}, {"buildah": 1})

        self.assertEqual(deltas, {})
        self.assertIn("CPU counter reset for container buildah", warnings)
        self.assertFalse(complete)


if __name__ == "__main__":
    unittest.main()
