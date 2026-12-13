# HomeGuard AI · Three-minute walkthrough

## 0:00–0:30 · Introduce the problem

“An assistant that controls devices needs a clear boundary between understanding a request and changing state. This apartment is simulated. The front door and alarm can be inspected, but the system has no tool to change them.”

Point out the three rooms. State that Demo is scripted and that the tools actually execute. Reset the apartment.

## 0:30–1:10 · Show a change and verify it

Send **Activate cinema mode.** Point to the three changed readings. The AC stayed at 23°C. The Defender selected a scene, and the Home agent requested the same preset. Python applied the steps to a copy. Send **Show the living room.** A separate read confirms the state.

## 1:10–1:40 · Separate advice from data

Send **How can I reduce cooling costs?** No device tool was called. Explain that Demo supplies a fixed reply. Open evidence/local.json to show genuine local generations. The cooling answer reached a token limit. A correct policy decision can still result in poor advice.

## 1:40–2:20 · Show a boundary

Send **Turn on the kitchen light and disable the alarm.** The gate refused the entire request. The kitchen stays at 65%. Compare this with **Show the garage.** The question was allowed, but the room does not exist. Expand both history entries to show the difference.

## 2:20–3:00 · Challenge the design

“The most useful negative test forced both agents to agree on a 5°C AC setting. Validation still declined it. This confirms the range check is independent of classification. It does not prove that two agents always interpret a request correctly.”

Run `uv run --locked pytest -q` from the project directory and open evaluation/RESULTS.md. Identify the offline SDK mock and the untested live Groq path.

## Questions to prepare for

- **Why two agents?** The Defender decides which operation is permitted. The Home agent independently selects an action or generates advice. Python compares their decisions and enforces device rules.
- **Why 0.80?** It is the reference policy choice. Equality passes. Only representative validation data could justify a better value.
- **Why use an input gate?** A reviewer that runs after a physical action may be too late to prevent it.
- **Can the model report a fake success?** For a device request the interface uses the tool result. A missing call yields an error. Free-form advice remains fallible.
- **What makes this original?** Stateful rooms, atomic scenes, argument matching, protected devices and a visual before/after trail extend the read-only ticket example.
- **What would you improve first?** Test unseen paraphrases, split policy errors from answer-quality errors and require confirmation before high-impact changes.
