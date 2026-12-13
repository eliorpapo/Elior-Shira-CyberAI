# Optional local inference experiment

This describes the original experiment. See [LOCAL-APP.md](LOCAL-APP.md) for the newer integrated Local mode. This separate command-line experiment exercises the shared run_turn workflow with two local role adapters. It supplies genuine generated knowledge answers without a cloud key. It is intentionally limited to living-room reads, general energy advice and refusal.

## Setup

Use a separate test environment or a disposable copy of the project. Python 3.12 on Linux x86_64 was used here. The weights and optional inference packages are excluded from the ZIP. Install a compatible llama-cpp-python wheel or build for your platform. The following is the CPU wheel route for the tested environment. Review [the model card](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) and license before downloading the approximately 469 MiB weight file.

```bash
uv sync --locked
uv pip install --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu --only-binary llama-cpp-python llama-cpp-python==0.3.38
curl -fL https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf -o ../qwen.gguf
uv run --no-sync python local_check.py ../qwen.gguf --out local-rerun.json
```

The `--no-sync` flag keeps the optional package available for the experiment. A normal `uv sync --locked` restores the default environment. If a compatible wheel is unavailable, the main project and supplied records still work. Native builds and processor differences can affect outputs.

## Protocol

- Qwen2.5-0.5B-Instruct with Q4_K_M quantization. SHA-256 is verified in local_check.py before loading. ChatML, 2,048-token context, four CPU threads, seed 42 and zero temperature.
- A FunctionModel bridge runs local inference for each role. The bridge uses shorter prompts and a three-label grammar. READ identifies the living-room read, ADVICE requests free-form generation, and BLOCK rejects the request. Binary scores are assigned by the adapter. They do not measure model confidence.
- On an allowed request the second role independently selects an action. The tool path returns the actual Python result. Advice is generated without a device tool and limited to 140 tokens. The full Groq instructions and write operations were outside this experiment.
- Every case starts with a fresh apartment. See [the full recorded generations and traces](../evidence/local.json). The status_match field tests routing and outcome type only.

## Interpretation

All five expected statuses matched. The read reflected the initial state, and the two blocked prompts skipped the Home agent. Both free-form answers need review. The cooling answer ended at the generation limit and gave unconditional ventilation advice without accounting for outdoor temperature. The daylight answer suggested a lighted shade, which does not establish that natural light replaces electricity. A more useful recommendation would be to place a work surface near an existing window and open the blinds when glare and heat are manageable.

This small, deliberately restricted check illustrates why a correct route does not guarantee a useful answer. It cannot establish a general security rate or predict Groq behavior.
