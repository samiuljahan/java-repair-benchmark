"""Summarize the recorded run without Java, inference, or network access."""

import csv
import json
from collections import Counter
from statistics import median

from .data import PUBLISHED, REQUIREMENTS

MODELS = ("qwen4", "nemotron")
OUTCOMES = {
    (True, True): "both",
    (True, False): "qwen4",
    (False, True): "nemotron",
    (False, False): "neither",
}


def records():
    rows = [
        json.loads(line)
        for line in (PUBLISHED / "answers.jsonl")
        .read_text(encoding="utf8")
        .splitlines()
    ]
    if len(rows) != 163 or [t["name"] for t in rows] != list(REQUIREMENTS):
        raise ValueError("Missing or reordered published results")
    for i, row in enumerate(rows, 1):
        if (
            row["id"] != i
            or row["tests"] < 1
            or row["control"] not in ("pass", "fail", "timeout")
        ):
            raise ValueError(f"Invalid controls on row {i}")
        for key in MODELS:
            result = row[key]
            if not result["code"] or result["status"] not in (
                "pass",
                "fail",
                "compile_error",
                "timeout",
            ):
                raise ValueError(f"Invalid answer on row {i}")
            if result["status"] == "fail" and not 1 <= result["failed"] <= row["tests"]:
                raise ValueError(f"Invalid failure count on row {i}")
    return rows


def outcome(row):
    return OUTCOMES[tuple(row[m]["status"] == "pass" for m in MODELS)]


def summarize(rows):
    report = {
        "tasks": len(rows),
        "available_tests": sum(t["tests"] for t in rows),
        "original": dict(Counter(t["control"] for t in rows)),
        "paired": dict(Counter(map(outcome, rows))),
    }
    for m in MODELS:
        counts = Counter(t[m]["status"] for t in rows)
        report[m] = {
            "counts": dict(counts),
            "pass_pct": round(100 * counts["pass"] / len(rows), 2),
            "median_seconds": round(median(t[m]["seconds"] for t in rows), 5),
            "output_tokens": sum(t[m]["tokens"] for t in rows),
            "tests_in_completed_suites": sum(
                t["tests"] for t in rows if t[m]["status"] in ("pass", "fail")
            ),
        }
    return report


def write_csv(rows, file):
    writer = csv.writer(file)
    metrics = ["status", "failed", "seconds", "tokens"]
    writer.writerow(
        [
            "problem",
            "available_tests",
            "original",
            "passed_by",
            *[f"{m}_{k}" for m in MODELS for k in metrics],
        ]
    )
    for r in rows:
        writer.writerow(
            [
                r["name"],
                r["tests"],
                r["control"],
                outcome(r),
                *[
                    0 if k == "failed" and r[m]["status"] == "pass" else r[m][k]
                    for m in MODELS
                    for k in metrics
                ],
            ]
        )
