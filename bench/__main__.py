"""Command line entry point. The report and prompt paths never run generated code."""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from .data import PROMPTS, dataset, reference, request_for
from .generate import generate, run_dir
from .report import MODELS, records, summarize, write_csv


def run_score(rows, run=None):
    from .java import evaluate, extract, jdk

    jdk()
    index = {r["name"]: r for r in records()}
    counts = Counter()
    mismatches = []
    for r in rows:
        name = r["task_id"]
        if run is not None:
            answer = json.loads(
                (run_dir(run) / (name + ".json")).read_text(encoding="utf8")
            )
            if answer["task"] != name or answer["prompt_hash"] != PROMPTS[name]:
                raise ValueError(f"Prompt or task mismatch on {name}")
            if answer["finish"] != "stop":
                print(
                    json.dumps(
                        {
                            "task": name,
                            "status": "incomplete",
                            "finish": answer["finish"],
                        }
                    )
                )
                counts["incomplete"] += 1
                continue
            result = evaluate(r, extract(answer["text"]))
            counts[result["status"]] += 1
            print(json.dumps({"task": name, **result}), flush=True)
            continue
        saved = index[name]
        for key, source in [
            ("reference", reference(name)),
            ("original", r["buggy_code"]),
            *((k, saved[k]["code"]) for k in MODELS),
        ]:
            result = evaluate(r, source)
            expected = {"reference": "pass", "original": saved["control"]}.get(key)
            if key in MODELS:
                expected = saved[key]["status"]
            match = result["status"] == expected
            if expected in ("pass", "fail"):
                match = match and result.get("tests") == saved["tests"]
            if key in MODELS and expected == "fail":
                match = match and result.get("failures") == saved[key]["failed"]
            if not match:
                mismatches.append((name, key, expected, result["status"]))
            print(
                name, key, result["status"], "OK" if match else "MISMATCH", flush=True
            )
    if run is not None:
        print(json.dumps(dict(counts)), file=sys.stderr)
        if counts["needs_review"] or counts["incomplete"]:
            raise SystemExit("Resolve unscored cases before comparing runs")
    elif mismatches:
        raise SystemExit(f"Results differ from the published run: {mismatches}")
    else:
        print(f"Matched {len(rows) * 4} saved outcomes.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest="command", required=True)
    report = cmds.add_parser("report", help="Summarize the recorded benchmark offline")
    report.add_argument(
        "--verified", action="store_true", help="Exclude originals already passing"
    )
    report.add_argument("--csv", action="store_true")
    for name, help_text in [
        ("fetch", "Download pinned data, references and test libraries"),
        ("prompt", "Print one original request"),
        ("generate", "Collect model replies locally"),
        ("replay", "Compile and test saved sources and controls"),
        ("score", "Compile and test a new run"),
    ]:
        cmd = cmds.add_parser(name, help=help_text)
        cmd.add_argument("--task", metavar="NAME", required=name == "prompt")
        if name in ("score", "generate"):
            cmd.add_argument("--run", required=True)
        if name == "generate":
            cmd.add_argument("--model", required=True)
            backend = cmd.add_mutually_exclusive_group(required=True)
            backend.add_argument("--mlx", type=Path, help="Local MLX weights directory")
            backend.add_argument(
                "--port", type=int, help="Loopback chat completions server port"
            )
    args = parser.parse_args()
    if args.command == "report":
        items = records()
        if args.verified:
            items = [r for r in items if r["control"] != "pass"]
        if args.csv:
            write_csv(items, sys.stdout)
        else:
            print(json.dumps(summarize(items), indent=2))
        return
    rows = dataset(download=args.command == "fetch")
    if args.task:
        rows = [r for r in rows if r["task_id"] == args.task]
        if not rows:
            parser.error("Unknown task name")
    if args.command == "fetch":
        from concurrent.futures import ThreadPoolExecutor

        from .java import jar_file, jars

        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda r: reference(r["task_id"], True), rows))
        for rel, h in {
            k: v for r in rows for k, v in jars(r["task_id"]).items()
        }.items():
            jar_file(rel, h, True)
        print(
            f"Verified {len(rows)} reference files, test dependencies and all {len(PROMPTS)} request hashes."
        )
    elif args.command == "prompt":
        print(json.dumps(request_for(rows[0]), indent=2))
    elif args.command == "generate":
        generate(rows, args)
    else:
        run_score(rows, getattr(args, "run", None))


if __name__ == "__main__":
    main()
