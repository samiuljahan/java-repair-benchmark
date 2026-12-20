# Method and controls

[Dashboard](https://huggingface.co/spaces/samiuljahan/java-repair-benchmark) · [Results and quick start](../README.md)

## Inputs

The run used all 163 rows of the [EvalRepair-Java test split](https://huggingface.co/datasets/barty/EvalRepair-Java/tree/28c257b1e8e684a837215a250a8336ec6d8f56fa/test) in file order. Rows 1–20 came from the pilot. The next 143 followed the same request format. The pilot contributed 17 and 15 passes for Qwen4 and Nemotron respectively. The extension contributed 132 and 100.

Each user message combines a repair instruction, a [short task-specific requirement](../bench/requirements.json), instructions to preserve the Java API and the original class, including its comments. The requirements are additions for this experiment. Neither reference code nor JUnit source is appended. Examples in the original comments are visible. No tools, retries or test feedback are provided. Temperature is 0, thinking is requested off and the output limit is 1,536 tokens. Each backend renders its own chat template.

The prompt command reconstructs the request before the runtime adds its model name and template. The loader checks every request against the original job's SHA-256 value, calculated on the UTF-8 encoding of Python's JSON serialization with sorted keys. A matching hash verifies the input. It makes no claim about training data or deterministic inference.

## Controls and environment

All 163 supplied fixed_code fields matched buggy_code from the public class declaration onward in the pinned file. The run therefore used independent [reference classes](https://github.com/ASSERT-KTH/human-eval-java/tree/b69f12b3f4d27c5c379977c712974f1a2506142d/src/main/java/humaneval/correct). The reference package was aligned to the tests. For iscube, the reference method was renamed to match the existing iscude spelling. Inputs, model answers and tests were left intact. The scorer extracted a single Java fence if present and trimmed surrounding whitespace.

The reference programs passed all 163 suites. Of the original programs, 156 failed tests, six timed out and one already passed. The verified subset retains timeouts because the benchmark has a time limit.

Each candidate is compiled with its suite using Java 21, annotation processing off, JUnit 4.13.2 and Hamcrest Core 1.3. Every version of string_to_md5 gets JAXB API 2.3.1. Every version of do_algebra gets Nashorn 15.4 and ASM 7.3.1. Compiler and test processes each use a fresh restricted job directory shared only within that evaluation, a 384 MiB heap, two active processors, 22 seconds of soft CPU time and 30 seconds of wall time. The sandbox denies network access and process forks. Two reviewed source digests cover an unused Method import and an uncalled main method. Other flagged answers remain unscored pending review. Infrastructure errors abort evaluation.

## Reading the numbers

| Measure | Qwen4 | Nemotron |
| --- | ---: | ---: |
| Median answer time | 0.745 s | 1.813 s |
| Reported completion tokens | 42,221 | 33,165 |
| Compiled answers | 163 | 158 |
| Tests in completed suites | 94,785 | 91,337 |

Qwen4 ran through Splash with Q3_K_XL GGUF weights and DFlash2. The pilot used a new client per request. The extension used a separate local worker and reused its client. Nemotron ran in process through MLX-LM 0.32.2 with 4-bit weights. Request timing excludes loading, warm-up and Java scoring. Client overhead and tokenizers differ, so these numbers describe the installations.

The new local HTTP client is a portable alternative to the original machine-specific launcher. Replay uses the published Java submissions, including the five Nemotron compiler failures. It does not require either inference runtime. No single run can separate model quality from runtime, quantization, prompt sensitivity or prior exposure.

The follow-up question is whether a model leaves working code alone. That needs a separate experiment with passing inputs and a prompt that permits leaving the code unchanged.
