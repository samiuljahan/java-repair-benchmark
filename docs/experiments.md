# Running a new experiment

Use Python 3.12 and run the commands from the repository root. Start with one task. Use a new run name whenever you change the weights, backend or sampling settings. Output goes in runs/ and stays separate from the frozen results. Run one generator per run at a time.

## Local HTTP server

Start a model in your own local server. The client sends the benchmark prompt only to 127.0.0.1 on the port you supply. Choose a local server that accepts unauthenticated OpenAI-compatible chat completions, returns the requested model ID and completion token count, and supports the request fields. Replace the example values with the server's actual port and model ID.

~~~sh
python3 -m bench fetch --task median
python3 -m bench prompt --task median
python3 -m bench generate --task median --run local-01 --port 8080 --model my-local-model
~~~

## MLX on Apple Silicon

Install the optional packages in a new environment and point the client at an existing local MLX model directory. The original Nemotron run used [these weights](https://huggingface.co/dsif2012/Nemotron-Labs-Cascade-3-30B-A3B-MLX-4bit/tree/5f78366d500edf7a00582cafe0f4f72897dfa239). The model ID here labels the local run. The path determines which weights are loaded. An initial Java warm-up is excluded from the timing.

~~~sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-mlx.txt
python -m bench fetch --task median
python -m bench generate --task median --run mlx-01 --mlx ./models/nemotron-mlx-4bit --model nemotron-mlx-4bit
~~~

## Score answers

Inspect the generated source before executing it. Scoring requires macOS, sandbox-exec and a Java 21 JDK. Use the same run name as generation.

~~~sh
export JAVA_HOME="$(/usr/libexec/java_home -v 21)"
python3 -m bench score --task median --run local-01
~~~

To run all tasks, omit the task filter on fetch, generate and score. Generation skips saved responses. The scorer checks the task name and prompt hash. It prints one JSON outcome per task to standard output and counts by outcome to standard error. Redirect standard output to a new file under runs/ to save the scores. An incomplete response or a source requiring review results in a nonzero exit. Separate these from compiled submissions that fail a test. Treat unexpected process errors as infrastructure failures.

The published report reads only the fixed records in published/. It never mixes new runs into the original comparison.
