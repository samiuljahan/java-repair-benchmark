"""Opt-in checks against the pinned data, including one extra regression test."""

import os
import re
import unittest

from bench.data import dataset, reference, request_for
from bench.report import records


@unittest.skipUnless(os.environ.get("BENCH_TEST_DATA") == "1", "run bench fetch first")
class DatasetIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = dataset()

    def test_dataset_control(self):
        self.assertEqual(len(self.rows), 163)
        self.assertTrue(
            all(
                r["buggy_code"].split("public class", 1)[1]
                == r["fixed_code"].split("public class", 1)[1]
                for r in self.rows
            )
        )
        for row in self.rows:
            self.assertIn("package humaneval.buggy;", reference(row["task_id"]))

    def test_all_inputs_in_split_words(self):
        row = next(r for r in self.rows if r["task_id"] == "split_words")
        inputs = re.findall(r'\.split_words\("((?:[^"\\]|\\.)*)"\)', row["unit_tests"])
        self.assertEqual(len(inputs), 427)
        self.assertTrue(all(" " in entry or "," in entry for entry in inputs))
        self.assertIn(
            'split_words("abcdef") == 3', request_for(row)["messages"][0]["content"]
        )

    @unittest.skipUnless(
        os.environ.get("BENCH_TEST_JAVA") == "1", "requires JDK 21 and macOS"
    )
    def test_specification_example_separately(self):
        from bench.java import evaluate

        row = next(r for r in self.rows if r["task_id"] == "split_words")
        saved = next(r for r in records() if r["name"] == "split_words")
        trial = dict(
            row,
            unit_tests="""package humaneval;
public class TEST_SPLIT_WORDS {
    @org.junit.Test public void noSeparator() {
        org.junit.Assert.assertArrayEquals(new String[]{"3"},
            humaneval.buggy.SPLIT_WORDS.split_words("abcdef"));
    }
}""",
        )
        for label, src, expected in [
            ("original", row["buggy_code"], "fail"),
            ("reference", reference("split_words"), "pass"),
            ("qwen4", saved["qwen4"]["code"], "pass"),
            ("nemotron", saved["nemotron"]["code"], "fail"),
        ]:
            with self.subTest(label=label):
                result = evaluate(trial, src)
                self.assertEqual(result["status"], expected, result)
