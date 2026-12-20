"""Pinned external inputs and the exact single-turn repair request."""

import hashlib
import json
import os
import tempfile
import urllib.request
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
ROOT = PACKAGE.parent
CACHE = ROOT / ".cache"
PUBLISHED = ROOT / "published"
DATASET_REV = "28c257b1e8e684a837215a250a8336ec6d8f56fa"
REFERENCE_REV = "b69f12b3f4d27c5c379977c712974f1a2506142d"
DATASET_URL = f"https://huggingface.co/datasets/barty/EvalRepair-Java/resolve/{DATASET_REV}/test/dataset.jsonl"
DATASET_HASH = "d7e3d39c806cd1a8d48869c3f3af5cc001ea54a204180b5589a186dba6d95fcd"
REFERENCE_URL = f"https://raw.githubusercontent.com/ASSERT-KTH/human-eval-java/{REFERENCE_REV}/src/main/java/humaneval/correct"
REQUIREMENTS = json.loads((PACKAGE / "requirements.json").read_text(encoding="utf8"))
REFERENCES = json.loads((PACKAGE / "references.json").read_text(encoding="utf8"))
PROMPTS = json.loads((PUBLISHED / "prompt-hashes.json").read_text(encoding="utf8"))


def digest(text):
    return hashlib.sha256(text.encode("utf8")).hexdigest()


def fetch(url, path, expected, download=False):
    """Cache resources atomically. Never accept stale or partial files."""
    if not path.exists():
        if not download:
            raise FileNotFoundError(
                f"Missing {path.name}. Run python -m bench fetch first."
            )
        path.parent.mkdir(exist_ok=True, parents=True)
        with urllib.request.urlopen(url, timeout=60) as response:
            raw = response.read(64 * 1024 * 1024 + 1)
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError(f"Unexpected download for {path.name}")
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            tmp.write(raw)
        os.replace(tmp.name, path)
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"Checksum mismatch for {path.name}")
    return path


def request_for(row):
    name = row["task_id"]
    content = (
        "Repair the following Java 21 class. "
        + REQUIREMENTS[name]
        + " Keep the package, class name and public method signatures. Make the smallest correct fix. "
        "Return only the entire corrected Java source file, including its package and imports. "
        "Do not include explanations, extra classes, tests or external dependencies.\n\n"
        + row["buggy_code"]
    )
    return dict(
        messages=[dict(role="user", content=content)],
        max_tokens=1536,
        temperature=0,
        chat_template_kwargs=dict(enable_thinking=False),
    )


def dataset(download=False):
    path = fetch(DATASET_URL, CACHE / "dataset.jsonl", DATASET_HASH, download)
    rows = [json.loads(line) for line in path.read_bytes().splitlines()]
    if len(rows) != 163 or [r["task_id"] for r in rows] != list(REQUIREMENTS):
        raise ValueError("Unexpected task list")
    for row in rows:
        key = row["task_id"]
        if digest(json.dumps(request_for(row), sort_keys=True)) != PROMPTS[key]:
            raise ValueError(f"Prompt drift for {key}")
    return rows


def reference(name, download=False):
    filename = name.upper() + ".java"
    path = fetch(
        f"{REFERENCE_URL}/{filename}",
        CACHE / "reference" / filename,
        REFERENCES[name],
        download,
    )
    source = path.read_text(encoding="utf8").replace(
        "package humaneval.correct;", "package humaneval.buggy;", 1
    )
    if name == "iscube":
        source = source.replace("boolean iscube(int a)", "boolean iscude(int a)")
    return source
