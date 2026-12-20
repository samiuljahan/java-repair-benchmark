# Java Repair Benchmark

How much can I trust a fix when every test passes?

I ran Qwen4 and Nemotron locally on an M5 Pro MacBook Pro with 48 GB of unified memory. I gave each model the same 163 Java problems, one attempt per problem and no test feedback. This repository contains the evaluation code and the submitted Java answers behind the [interactive Hugging Face dashboard](https://huggingface.co/spaces/samiuljahan/java-repair-benchmark).

[![Java repair results and per-problem comparison](docs/dashboard.png)](https://huggingface.co/spaces/samiuljahan/java-repair-benchmark)

## Results

A problem counts once. A pass requires Java 21 compilation and every associated JUnit test to pass within the time limit.

| Local configuration | Passed | Failed suites | Compile errors | Timeouts |
| --- | ---: | ---: | ---: | ---: |
| Qwen4-35B-A3B · Q3_K_XL · Splash | 149 / 163 (91.4%) | 13 | 0 | 1 |
| Nemotron Labs Cascade 3 30B A3B · MLX 4-bit | 115 / 163 (70.6%) | 43 | 5 | 0 |

Both passed 112 problems. Qwen4 alone passed 37, Nemotron alone passed 3, and neither passed 11. The 94,961 tests are the total available. Completed suites accounted for 94,785 tests for Qwen4 and 91,337 for Nemotron.

## One example the tests missed

I ran the original code and a separate reference solution against each test suite. All 427 tests for **split_words** passed on the original code. Every input contained a space or a comma. None reached the fallback that counts lowercase letters at odd positions in the alphabet, starting with a at zero.

The prompt itself includes the example **abcdef**. Its expected count is 3 for b, d and f. I added a [separate regression test](tests/test_integration.py) using that example. Qwen4 and the reference pass it. The original and Nemotron return 0. Both answers still get credit under the supplied tests. I kept this observation separate from the scores.

The verified view excludes this one task. Qwen4 passed 148 of 162 and Nemotron passed 114 of 162. Another example is **median**, where both models produced identical code and failed 376 of 851 tests by choosing the wrong middle pair.

## Explore the results in under a minute

Use Python 3.12 and run the commands from the root of your clone. These commands work offline with the standard library and do not compile or execute any Java.

~~~sh
python3 -m bench report
python3 -m bench report --verified
python3 -m bench report --csv > results.csv
python3 -m unittest discover -s tests -v
~~~

The [saved results](published/answers.jsonl) contain one JSON record per problem. Each record includes the Java source, test outcomes, timings and output token counts. The [prompt requirements](bench/requirements.json) and [request hashes](published/prompt-hashes.json) let you check the exact input sent to both models.

## Replay one problem

The scorer runs on macOS with a JDK 21 and the system sandbox-exec tool. The first command below locates a registered JDK. If you use a separate Java installation, set JAVA_HOME to that JDK instead.

~~~sh
export JAVA_HOME="$(/usr/libexec/java_home -v 21)"
python3 -m bench fetch --task split_words
python3 -m bench prompt --task split_words
python3 -m bench replay --task split_words
~~~

Fetch downloads the pinned dataset, a reference file and required JARs, checking each file against its SHA-256 digest. The replay compiles and tests four programs separately. For split_words the expected output ends with “Matched 4 saved outcomes.” To run the complete set of 652 checks, omit the task filter.

~~~sh
python3 -m bench fetch
python3 -m bench replay
~~~

Replay exits with an error if an outcome, completed suite size or model failure count differs. Timings and timeouts can vary with machine load. Review code before running it. The macOS scorer restricts file access, process creation and network access, but these controls cannot guarantee safety for arbitrary code. Use a disposable environment for unfamiliar inputs.

## Reproduce the missing case

After fetching the full dataset and setting JAVA_HOME, the following command includes the separate **abcdef** check and verifies the reference files. This check runs outside the published suites. It never changes the recorded scores.

~~~sh
BENCH_TEST_DATA=1 BENCH_TEST_JAVA=1 python3 -m unittest discover -s tests -v
~~~

## Evaluate another local model

[Running a new experiment](docs/experiments.md) covers a local chat completions server and MLX on Apple Silicon. Generating answers and scoring them are separate steps. A new run writes to an ignored directory and leaves the published data unchanged.

## Scope and limitations

This run measures two specific local setups on public, single-file tasks. Quantization, runtime, tokenization and chat formatting differ. Training may have included these tasks. A passing test suite only covers the behavior it checks. The results cannot establish which model would do better on an unfamiliar repository.

See [method and controls](docs/method.md) for task selection, prompt construction, reference handling and runtime details.

## Sources and credit

- [EvalRepair-Java](https://huggingface.co/datasets/barty/EvalRepair-Java) supplies the buggy classes and tests. The dataset card lists an MIT license.
- [HumanEval-Java](https://github.com/ASSERT-KTH/human-eval-java) supplies the independent references. The code fetches the original files on demand.
- [OpenAI HumanEval](https://github.com/openai/human-eval) is the source of the underlying programming problems. Its [license notice](HUMANEVAL-LICENSE.txt) accompanies the examples.
- [Qwen4-35B-A3B](https://huggingface.co/Qwen/Qwen4-35B-A3B), [NVIDIA Nemotron Labs Cascade 3 30B A3B](https://huggingface.co/nvidia/Nemotron-Labs-Cascade-3-30B-A3B) and the [community MLX conversion](https://huggingface.co/dsif2012/Nemotron-Labs-Cascade-3-30B-A3B-MLX-4bit/tree/5f78366d500edf7a00582cafe0f4f72897dfa239) are linked for context. No model weights are included.
