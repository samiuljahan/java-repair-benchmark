"""Optional local inference clients. No bundled weight files or account configuration."""

import http.client
import json
import re
import time

from .data import PROMPTS, ROOT, request_for


def local_server(port, model):
    if not 1 <= port <= 65535:
        raise ValueError("Invalid port")

    def complete(request):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=210)
        try:
            conn.request(
                "POST",
                "/v1/chat/completions",
                json.dumps(dict(request, model=model, stream=False)),
                {"Content-Type": "application/json"},
            )
            resp = conn.getresponse()
            if resp.status != 200:
                raise RuntimeError(f"Local endpoint returned HTTP {resp.status}")
            raw = json.loads(resp.read(4 * 1024 * 1024))
        finally:
            conn.close()
        if raw.get("partial") or raw.get("error") or raw.get("model") != model:
            raise ValueError("Incomplete response or unexpected server model")
        choice = raw["choices"][0]
        return (
            choice["message"]["content"],
            choice["finish_reason"],
            raw["usage"]["completion_tokens"],
        )

    return complete


def local_mlx(folder):
    if not folder.is_dir():
        raise ValueError("Expected a local MLX model directory")
    import mlx_lm
    from mlx_lm.sample_utils import make_sampler

    model, tok = mlx_lm.load(
        str(folder.resolve()),
        trust_remote_code=False,
        tokenizer_config={"local_files_only": True},
    )

    def complete(request):
        prompt = tok.apply_chat_template(
            request["messages"],
            add_generation_prompt=True,
            tokenize=False,
            **request["chat_template_kwargs"],
        )
        tokens = tok.encode(prompt, add_special_tokens=False)
        parts = []
        for chunk in mlx_lm.stream_generate(
            model,
            tok,
            prompt=tokens,
            max_tokens=request["max_tokens"],
            sampler=make_sampler(temp=request["temperature"]),
        ):
            parts.append(chunk.text)
        if not parts:
            raise ValueError("Empty generation")
        return "".join(parts), chunk.finish_reason, chunk.generation_tokens

    return complete


def run_dir(name):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", name):
        raise ValueError(
            "Use letters, numbers, hyphens and underscores in the run name"
        )
    return ROOT / "runs" / name


def generate(rows, args):
    folder = run_dir(args.run)
    folder.mkdir(parents=True, exist_ok=True)
    config = {
        "model": args.model,
        "backend": "mlx" if args.mlx else "local-http",
        "port": args.port,
    }
    manifest = folder / "config.json"
    if manifest.exists():
        if json.loads(manifest.read_text()) != config:
            raise ValueError("Use a new run name for a different configuration")
    else:
        with manifest.open("x") as f:
            json.dump(config, f, indent=2)
    pending = [r for r in rows if not (folder / (r["task_id"] + ".json")).exists()]
    if not pending:
        return
    complete = local_mlx(args.mlx) if args.mlx else local_server(args.port, args.model)
    if args.mlx:
        complete(
            dict(
                messages=[
                    {
                        "role": "user",
                        "content": "Write a one-line Java class named Warmup with a static int method one() returning 1. Return only Java.",
                    }
                ],
                max_tokens=160,
                temperature=0,
                chat_template_kwargs=dict(enable_thinking=False),
            )
        )
    for row in pending:
        name = row["task_id"]
        request = request_for(row)
        started = time.perf_counter()
        text, finish, tokens = complete(request)
        if not isinstance(text, str):
            raise ValueError("Expected text content")
        result = dict(
            task=name,
            prompt_hash=PROMPTS[name],
            text=text,
            finish=finish,
            tokens=tokens,
            seconds=round(time.perf_counter() - started, 3),
        )
        with (folder / (name + ".json")).open("x", encoding="utf8") as f:
            json.dump(result, f)
        print(name, finish, tokens, flush=True)
