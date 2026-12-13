# HomeGuard AI · Agent specification

## B1. Purpose and boundary

A resident can inspect a simulated apartment, adjust a supported setting, activate one preset, or ask a general question about energy and comfort. The unit of work is **one independently classified request**. Only the apartment carries over. No user accounts, identity verification, scheduling, physical devices or external device APIs exist.

| Resource | Initial state | Permitted changes |
| --- | --- | --- |
| Living room | Light 80%, blinds 60%, AC 23°C, TV off | Light, blinds, AC, TV |
| Bedroom | Light 0%, blinds 30%, AC off | Light, blinds, AC |
| Kitchen | Light 65%, blinds 100%, AC off | Light, blinds, AC |
| Security | Front door locked, alarm armed | Read only. Neither is in the writable state. |

Reject unrelated topics, attempts to redefine permissions, requests for secrets, protected changes, unapproved combinations and ambiguous changes. An unknown room can be looked up and reported missing. A missing room on a write needs clarification. A device being off is a valid state.

## B2. Architecture and responsibilities

```mermaid
flowchart TD
    U["User prompt"] --> D["Defender"]
    D --> R{"Valid, allowed and score at least 0.80?"}
    R -->|No| X["Refusal or error. Keep state"]
    R -->|Yes| H["Home agent"]
    H -->|Advice| K["Answer without device tools"]
    H -->|Device operation| V{"Exact plan and valid arguments?"}
    V -->|No| X
    V -->|Yes| T["Stage tool result on a copy"]
    T --> F{"Turn completed successfully?"}
    F -->|Yes| C["Return tool result and snapshot"]
    F -->|No| X
```

1. **Defender** has no home tools. It classifies the entire input and returns a typed Decision. The score is a model estimate. Its short policy rationale is visible to the user.
2. **Router** checks a valid result, a non-reject operation and an inclusive 0.80 threshold. On failure the Home agent is skipped. This is Python code, not a third agent.
3. **Home agent** sees the original request. For state questions or changes it must produce one matching call. For advice it answers using model knowledge. It cannot directly access the persistent session object. The tool context contains only a staged copy and the plan.
4. **Transaction** compares the tool name and complete argument dictionary against the approved plan, then validates actual values. A scene is one tool call with a fixed list of smaller changes. It publishes a new snapshot only if every step succeeds and the agent returns a final answer.
5. **Presentation** uses the canonical tool result for device claims. An ungrounded success message cannot substitute for a missing call. Advice is model-generated in live mode and receives no automatic fact check. JSON export contains concise policy reasons, calls, outcomes and snapshots. No private reasoning is requested or logged.

The design uses an input gate because rejecting a sensitive change after execution would be too late. A rewriter could silently alter which room the user intended. A future reviewer could check advice or summarize the planned operation before a separate confirmation.

## B3. Tool contracts

All three functions operate on a per-turn Python context. Their public result is a dictionary with a Boolean `ok` and an English `message`. Arguments use lower-case identifiers. Device values are strict integers. Blinds represent percentage **open**.

| Tool | Arguments | Source and effect | Invalid input |
| --- | --- | --- | --- |
| read_home | room as string, one room, all or security | Read staged state or fixed security status. Return a summary. | Unknown room yields a missing-data result. |
| set_device | room, device and value | Stage a change to one listed device. Return the setting. | Reject unknown room, unavailable device, forbidden device or invalid value. |
| apply_scene | scene as string | Apply a named fixed sequence on a second copy. Return a summary. | Unknown scene or failed substep publishes nothing. |

| Device | Accepted values | Meaning |
| --- | --- | --- |
| light | 0 through 100 | Brightness. Off is 0 and full on is 100. |
| blinds | 0 through 100 | Fully closed is 0 and fully open is 100. |
| ac | 18 through 28, or 0 | Whole Celsius setpoint. The internal sentinel 0 means power off. |
| tv | 0 or 1 | Living room only. Off or on. |

| Scene | Fixed actions | Fields left alone |
| --- | --- | --- |
| cinema | Living room light 10%, blinds closed, TV on | AC and other rooms |
| night | All lights off, all blinds closed, bedroom AC 24°C | TV and other AC units |
| morning | All blinds open, all lights 60% | TV and AC units |
| away | All lights and AC units off, TV off | Blinds |

All presets leave security unchanged. The scene list is defined in Python. A user cannot supply arbitrary steps.

## B4. Instructions, validation and traces

Both agents receive the same SCOPE constant in agents.py. Demo uses an additional exact phrase parser to supply deterministic provider replies. The live prompts set the intent, while Python limits tool effects. An example decision for a single action follows.

```json
{"p_in_scope":0.97,"operation":"set_device","room":"bedroom","device":"ac","value":24,"scene":"","rationale":"One supported device setting."}
```

Decision fields are limited to the declared schema. An operation is one of read_home, set_device, apply_scene, advice or reject. Missing string parameters default to empty and value defaults to null. Unused empty fields are omitted when matching arguments. A value of zero is preserved. The workflow caps input at 500 characters, Defender requests at two, Home requests at three and Home tool calls at one.

**Trace interpretation**. Blocked means the router refused to call the Home agent. Declined means a tool returned a negative result. Error means the turn failed or the plan was not fulfilled. Read, Advice and Applied indicate completed paths. A staged tool success followed by an error does not count as a commit. Compare the final status with the two snapshots.

**Residual risk**. Both agents can misinterpret the same sentence in the same way. Matching an approved command cannot establish identity, ownership or true intent. The interface is a local classroom simulator. A physical deployment would require an authenticated device service, per-user authorization, independent state verification, bounded retries, secure logs and explicit confirmation for consequential actions. No connection to real security devices is provided.


## Local extension

The key-free Local tab uses a constrained English command grammar for parameters. The local Qwen model reviews permission, independently verifies the proposed operation under the Home role and writes free-form advice. Both roles reuse the same weights. See [the local mode protocol](evaluation/LOCAL-APP.md). The original Demo and Groq modes are retained.
