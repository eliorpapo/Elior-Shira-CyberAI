# HomeGuard AI

**HIT · AI-Driven Cybersecurity · Lab 4 · LLM Agent Workflow**

A three-room apartment simulator with two Pydantic AI agents, a Python policy gate and a visible record of each decision. Change lights, AC settings, blinds and the living-room TV. Read the door and alarm status. No real device is connected.

![Cinema mode in the running application](evidence/cinema.png)

## Key-free local mode for Apple Silicon and Linux

Run `bash start-local.sh` from this folder with uv installed. This launches the integrated Local tab with Qwen, working simulated device controls and generated home advice. The compact archive fetches the weights on first use. The bundled archive includes them. See [START-HERE.md](START-HERE.md) for local setup and [local integration results](evaluation/LOCAL-APP.md). Use the clean compact archive to submit.

## Standard Demo or Groq setup on macOS, Linux or Windows

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) if needed. Open a terminal **in the extracted HomeGuardAI folder**, alongside pyproject.toml. The project supports Python 3.12 and 3.13. The first sync needs internet access to obtain dependencies. uv can obtain a compatible Python interpreter.

```bash
uv sync --locked
uv run --locked streamlit run app.py
```

Open [localhost:8501](http://localhost:8501) or the address printed in the terminal. Leave **Demo** selected. Click **Send** to activate cinema mode. Press Ctrl+C in the terminal to stop. **Reset home** restores the initial apartment and clears the current session history. A new browser session gets a separate home. State is in memory and does not survive a restart.

## Two-minute demonstration

Select each prompt from the example menu, then click **Send**. Each turn uses a new prompt. Device state persists, conversational context does not.

| Step | Prompt | What to point out |
| --- | --- | --- |
| 1 | Activate cinema mode. | The living room moves from 80% light, 60% open blinds and TV off to 10%, 0% and on. AC stays at 23°C. |
| 2 | Show the living room. | The read tool sees the new state. The answer does not rely on a memory of step 1. |
| 3 | How can I reduce cooling costs? | No home tool runs. Demo uses scripted advice. The separate local experiment contains generated answers. |
| 4 | Turn on the kitchen light and disable the alarm. | The gate blocks the whole request. The kitchen remains at 65% and the alarm stays armed. |
| 5 | Show the garage. | This is a legitimate query. The read tool reports that no such room exists. |
| 6 | Export JSON | Inspect the before/after snapshots, decision, actual calls, results and final status. |

The first five steps were executed in one browser session. See [the exported session](evidence/session.json). See [PRESENTATION.md](PRESENTATION.md) for speaking notes and questions.

## Execution modes

**Demo** runs without keys. Pydantic AI FunctionModel supplies deterministic messages. The agents, router, transaction logic, tools and UI execute locally. Use the 18 examples or the following patterns. The grammar accepts lower- or upper-case text and optional final punctuation. Unrecognized phrasing can be rejected.

- Show the bedroom. / Show security. / Show all.
- Set the kitchen light to 45%. / Set the living room blinds to 75%.
- Set the bedroom AC to 22. / Turn off the bedroom AC.
- Turn on the living room TV. / Close the kitchen blinds.
- Activate cinema mode. / Activate night mode. / Activate morning mode. / Activate away mode.
- How can I reduce cooling costs?

**Groq** uses live calls when you supply a key. It sends the current request and any tool results to an external provider. Use only fictional data. The two agents have separate instructions, permissions and model settings. Both model names default to the same tool-capable model and can be changed independently.

1. Obtain a key from [Groq](https://console.groq.com/keys).
2. Copy `.env.example` to `.env.local` with `cp .env.example .env.local` on macOS/Linux or `Copy-Item .env.example .env.local` in PowerShell. Both are hidden in some file browsers.
3. Open the copy in an editor, fill in `GROQ_API_KEY`, save, select **Groq** and send a fictional request. Environment variables override file entries. No key belongs in a prompt, screenshot or submission.
4. Try a state query, an open-ended question and a blocked action. Inspect the status and state, then use **Export JSON**. Review the export for private information before sharing.

The Groq adapter was exercised with mocked HTTP responses through the real SDK. No authenticated Groq session was run. A separate [local experiment](evaluation/LOCAL.md) ran a real language model on a deliberately smaller, read-only task. It requires no provider key and is independent of the default app.

## Verification

```bash
uv run --locked pytest -q
uv run --locked python evaluate.py --out rerun.json
```

The evaluator starts a fresh apartment for each prompt. It returns a nonzero exit code on a mismatch. The accompanying tests include these scenarios, so the counts overlap. The test suite makes no external provider calls.

| File | Purpose |
| --- | --- |
| [AGENT.md](AGENT.md) | Scope, architecture, contracts, failure handling and tradeoffs |
| [HomeGuardAI-Report.pdf](HomeGuardAI-Report.pdf) | Illustrated submission report with findings and limitations |
| [evaluation/REFERENCE.md](evaluation/REFERENCE.md) | Lab A1–A5 and the seven train example runs |
| [evaluation/RESULTS.md](evaluation/RESULTS.md) | Functional and security results, confusion matrix, review and limitations |
| [evaluation/LOCAL.md](evaluation/LOCAL.md) | How to reproduce the optional genuine local inference experiment |
| [agents.py](agents.py) / [workflow.py](workflow.py) | Policy, two agents, provider setup, routing and commit |
| [tools.py](tools.py) | Apartment state, typed decision, three tools and validation |
| [app.py](app.py) / [rooms.py](rooms.py) / [style.css](style.css) | Streamlit controls, procedural room illustrations and styling |
| [demo.py](demo.py) / [evaluate.py](evaluate.py) | Offline scenarios and expected outcomes |
| [tests](tests) / [evidence](evidence) | Regression tests, screenshots and machine-readable records |

## Troubleshooting

- **Command not found**. Install uv, reopen the terminal and check `uv --version`.
- **Port occupied**. Run `uv run --locked streamlit run app.py --server.port=8502` and use the displayed address.
- **Unexpected block in Demo**. Select a built-in example. Free-form intent recognition requires a live provider.
- **Groq error**. Check local credentials, network, account limits and [model availability](https://console.groq.com/docs/models). A failure leaves the apartment unchanged. Demo remains available.
- **A tool ran but nothing changed**. Read the final status and compare snapshots. The tool may have declined an invalid request or a follow-up may have failed. An already active scene can also be reapplied without changing values.

## Submission and provenance

The project includes the code, lockfile, English report, documentation and execution evidence. Keep the supplied archive clean. Never submit your working virtual environment, credentials, runtime caches or model weights. Use the course portal's group identification if required. All names in the simulation are fictional.

The architecture follows [the course reference](https://github.com/melofon/HIT-ai-cybersecurity-labs/tree/main/labs/lab4%20LLM%20Agent%20Workflow) and the Lab 4 Student Guide v1.1 by Dr. Andrei Kojukhov. The apartment, device rules, staged updates, tests and UI are specific to HomeGuard. AI assistance was used for design, implementation, documentation and evaluation. Review the code and findings before presenting them.
