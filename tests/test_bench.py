"""Offline regression tests. No downloaded data, model, Java execution or network needed."""

import csv
import io
import json
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import Mock, patch

from bench import data, report
from bench.generate import generate, local_server, run_dir


class PublishedRun(unittest.TestCase):
    def setUp(self):
        self.rows = report.records()

    def test_headline(self):
        res = report.summarize(self.rows)
        self.assertEqual((res["tasks"], res["available_tests"]), (163, 94961))
        self.assertEqual(
            res["paired"], dict(both=112, qwen4=37, nemotron=3, neither=11)
        )
        self.assertEqual(res["original"], {"pass": 1, "fail": 156, "timeout": 6})
        self.assertEqual(
            res["qwen4"]["counts"], {"pass": 149, "fail": 13, "timeout": 1}
        )
        self.assertEqual(
            res["nemotron"]["counts"], {"pass": 115, "fail": 43, "compile_error": 5}
        )
        self.assertEqual(res["qwen4"]["tests_in_completed_suites"], 94785)
        self.assertEqual(res["nemotron"]["tests_in_completed_suites"], 91337)

    def test_controls(self):
        self.assertEqual(
            [r["name"] for r in self.rows if r["control"] == "pass"], ["split_words"]
        )
        res = report.summarize([r for r in self.rows if r["control"] != "pass"])
        self.assertEqual((res["tasks"], res["available_tests"]), (162, 94534))
        self.assertEqual([res[k]["counts"]["pass"] for k in report.MODELS], [148, 114])

    def test_examples(self):
        examples = {r["name"]: r for r in self.rows}
        m = examples["median"]
        self.assertEqual(m["qwen4"]["code"], m["nemotron"]["code"])
        for k in report.MODELS:
            self.assertEqual(m[k]["failed"], 376)
        self.assertEqual(examples["split_words"]["tests"], 427)
        self.assertEqual(report.outcome(examples["split_words"]), "both")

    def test_csv(self):
        dest = io.StringIO()
        report.write_csv(self.rows, dest)
        rows = list(csv.DictReader(io.StringIO(dest.getvalue())))
        self.assertEqual(len(rows), 163)
        self.assertEqual(Counter(r["passed_by"] for r in rows)["neither"], 11)
        self.assertEqual(
            next(r for r in rows if r["qwen4_status"] == "timeout")["qwen4_failed"], ""
        )
        self.assertEqual(
            next(r for r in rows if r["qwen4_status"] == "pass")["qwen4_failed"], "0"
        )


class Inputs(unittest.TestCase):
    def test_prompt(self):
        row = {
            "task_id": "median",
            "unit_tests": "private test",
            "fixed_code": "reference answer",
            "buggy_code": "class Input {}",
        }
        req = data.request_for(row)
        self.assertEqual(len(req["messages"]), 1)
        msg = req["messages"][0]["content"]
        self.assertTrue(msg.endswith(row["buggy_code"]))
        self.assertNotIn(row["unit_tests"], msg)
        self.assertNotIn(row["fixed_code"], msg)
        self.assertEqual((req["temperature"], req["max_tokens"]), (0, 1536))
        self.assertEqual(set(data.PROMPTS), set(data.REQUIREMENTS))
        self.assertEqual(set(data.REFERENCES), set(data.REQUIREMENTS))

    def test_corrupt_cache(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "sample"
            path.write_text("broken")
            with self.assertRaises(ValueError):
                data.fetch("unused", path, data.digest("correct"))

    def test_run_folder(self):
        for name in ("..", "/outside", "other/path", ".git", ""):
            with self.assertRaises(ValueError):
                run_dir(name)

    @patch("bench.generate.http.client.HTTPConnection")
    def test_only_loopback(self, connection):
        client = connection.return_value
        response = client.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps(
            {
                "model": "test",
                "choices": [{"message": {"content": "abc"}, "finish_reason": "stop"}],
                "usage": {"completion_tokens": 2},
            }
        ).encode()
        request = {"messages": [{"role": "user", "content": "test"}]}
        self.assertEqual(local_server(8080, "test")(request), ("abc", "stop", 2))
        connection.assert_called_once_with("127.0.0.1", 8080, timeout=210)
        self.assertEqual(
            client.request.call_args.args[:2], ("POST", "/v1/chat/completions")
        )
        with self.assertRaises(ValueError):
            local_server(8080, "different")(request)

    def test_resume_without_resampling(self):
        with (
            tempfile.TemporaryDirectory() as work,
            patch("bench.generate.ROOT", Path(work)),
            patch("bench.generate.local_server") as make,
        ):
            args = Mock(run="test", port=8080, mlx=None, model="test")
            rows = [dict(task_id="median", buggy_code="class Input {}")]
            make.return_value.return_value = ("class Input {}", "stop", 3)
            generate(rows, args)
            generate(rows, args)
            make.return_value.assert_called_once()
            args.model = "new"
            with self.assertRaises(ValueError):
                generate(rows, args)


@unittest.skipIf(
    sys.platform == "win32", "Java subprocess runner uses POSIX resource limits"
)
class JavaScoring(unittest.TestCase):
    def test_one_fence(self):
        from bench.java import extract

        block = chr(96) * 3
        self.assertEqual(
            extract(f"before\n{block}java\nclass A {{}}\n{block}\n"), "class A {}"
        )
        self.assertEqual(extract("   class A {}   "), "class A {}")
        ambiguous = f"{block}java\nA\n{block}\n{block}java\nB\n{block}"
        self.assertEqual(extract(ambiguous), ambiguous)

    def test_unsupported_source_is_not_run(self):
        from bench.java import evaluate

        task = {"task_id": "example", "unit_tests": "@org.junit.Test"}
        with patch("bench.java.invoke") as invoke:
            self.assertEqual(evaluate(task, "bad")["status"], "invalid_source")
            source = (
                "package humaneval.buggy; public class EXAMPLE { java.io.Reader r; }"
            )
            self.assertEqual(evaluate(task, source)["status"], "needs_review")
            invoke.assert_not_called()


if __name__ == "__main__":
    unittest.main()
