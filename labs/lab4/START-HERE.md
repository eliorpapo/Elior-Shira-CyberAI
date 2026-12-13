# Run HomeGuard with a local model

On macOS with Apple Silicon or on Linux x86_64, install [uv](https://docs.astral.sh/uv/getting-started/installation/) if needed. On a Mac with Homebrew you can use `brew install uv`. Open a terminal in the extracted HomeGuardAI directory and run this command.

```bash
bash start-local.sh
```

The first launch needs an internet connection for Python packages. The **compact ZIP** also downloads approximately 469 MiB of model weights on first launch. The **bundled ZIP** already contains those weights. After setup the same command reuses the local installation. The launcher checks the SHA-256 digest before opening Streamlit. No key or cloud account is required. Choose **Local** if it is not already selected. The model loads on the first request. Allow extra time on CPU. Press Ctrl+C to stop the server.

## Try these commands

1. Activate cinema mode.
2. Show the living room.
3. Set the bedroom AC to 24.
4. Turn on the kitchen light and disable the alarm.
5. Set the bedroom AC to 5.
6. How can I reduce cooling costs?

Use the example picker for device commands. Edit numbers within the supported syntax. For open-ended advice, try an English question about energy, cooling or lighting. The tiny model can make mistakes or veto a valid prompt. The **Demo** tab remains deterministic. **Groq** is optional and sends requests to an external provider only when explicitly selected and configured.

## How Local differs from Demo

The local provider runs the same Qwen weights under two role prompts using llama-cpp-python. A constrained parser supplies device parameters to prevent arbitrary writes. The Defender votes on permission. A policy rejection always wins over an affirmative vote. On an allowed turn, the Home agent gets a second vote on the proposed action. Both votes use constrained output. Scores of 1 or 0 encode gate decisions and have no probabilistic meaning. Advice text is generated locally. All state changes still require the existing Python transaction and validation checks.

The local tab is an extension to the original Lab 4 report. Its read-only Qwen experiment in local_check.py remains separate. To repeat the new integration run after setup, run `.venv/bin/python check_local_app.py`. That writes a new JSON session in the working directory. See evaluation/LOCAL-APP.md for results and limitations.

## Compatibility

The launcher pins Python 3.12. It selects a Metal wheel on Apple Silicon (llama-cpp-python 0.3.19) and a CPU wheel on Linux x86_64 (0.3.38). Linux runtime tests were performed. The macOS package resolution was checked without executing on Apple hardware. If the optional package was removed by a regular uv sync, use the launcher again. If installation fails, the standard Demo instructions remain available in README.md. Never submit a working directory that contains .env.local or .venv. Use the clean compact ZIP for submission.
