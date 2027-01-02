# Release notes · v1.0.0-rc.1

Group 11 · M7 · 30 December 2026 · Candidate for instructor review

## Freeze boundary

The approved [M6 tree](https://github.com/eliorpapo/Elior-Shira-CyberAI/tree/38c7cc508f492ec63e3d3474a3e1a2086d3b8ed1/final-project/m6) is the reference. RC1 is self-contained in a new directory. The candidate identifier is a local version label. Publication and a repository tag are separate actions.

- The feature order, fitted coefficients, scalers, detector thresholds, evidence mapper and simulation protocol remain fixed. The SHA-256 of `models/model.json` is `33140113c32a1a62115b7e3077de0989304d0306ccee62d300438b46aa45f1c5`. [Model lock](../models/lock.json) and [provenance](../provenance.json) retain upstream checks.
- The release manifest records SHA-256 digests for the source, model, tests, inputs, expected artifacts, draft and documentation. `python3 release.py` checks additions, missing files and byte changes. Its exclusions are the manifest itself, Git housekeeping, disposable environments, caches, local build products and five machine-specific verification logs. See [the exact list](../release.py). The inventory detects accidental drift. It is unsigned and requires a trusted source.
- Do not modify the lock to resolve a failure. Compare with the original delivery and restore the candidate in a fresh directory. Keep local analyst data separate. For an approved change create a new version, document the reason, regenerate affected artifacts, refresh the inventory and repeat all acceptance checks. Revert to the archived candidate if a gate fails. Never downgrade a database in place.

## Runtime interfaces

| Stage | Consumes | Produces |
|---|---|---|
| `workflow.read_input` | UTF-8 `events.csv` and `scenario-splits.csv` | Validated five-minute windows. Test runs only. |
| `workflow.assemble` | Windows and locked model | Features, scores, separate detector alerts, evidence mappings, one case per flagged window and a batch fingerprint. |
| `routing.routes` | Two Boolean flags per window plus IDs for integrity checks | Initial route, reason, policy version and all associated IDs. No truth labels or reviewer inputs. |
| `dashboard.render` | Window summaries, flagged evidence and history | Local live console, standalone scan or guided replay. Only the live console receives a session token. |
| `review.Ledger` | A decision with batch and window keys, current revision, alias, rationale and checked IDs | Append-only SQLite row with original snapshot, state change, UTC time and link to the previous record. |
| `routing.worklist` | Initial routes and validated decisions | Current status and outstanding tasks. Each request for evidence counts as open. |
| `route_audit.summarize` | Scores and counts from the evaluation CSV | Workload by route. Reference labels enter only after dispatch. |

### Input and output contract

Use the exact header fields in [events.csv](../examples/events.csv) and [scenario-splits.csv](../examples/scenario-splits.csv). Event identifiers are unique. Timestamps require an explicit offset or Z. Use fictional source and account IDs. Outcomes are `success` or `failure`. A missing failure reason is preserved as uncertainty. Only observed windows are created. New RC examples `rc-a` and `rc-b` are hand-authored classroom fixtures, excluded from all metrics.

`python3 run.py scan` publishes eight data or view files plus `checksums.json`. Line-delimited JSON separates `windows`, `alerts`, `mappings`, `cases` and `routes`. The bundle also contains `summary.json`, `worklist.json` and `review.html`. A demo adds `decisions.jsonl` after replaying and reopening the database. Outputs are staged before publication. Repeating identical output is safe. Different content in an existing directory fails closed.

### Transition rules

| Current state | Allowed choice | Result |
|---|---|---|
| Monitoring only | Escalate with cited evidence and rationale | Human review required |
| Human review required, awaiting evidence or resolved | Request evidence | Awaiting evidence, still open |
| Human review required, awaiting evidence or resolved | Challenge the assessment | Resolved with rationale |
| Human review required, awaiting evidence or resolved | Accept a proposal after checking every citation | Resolved with rationale |
| No alert | None | No case |

Revisions on resolved cases preserve the earlier decision. A request can be followed by a new decision on the same evidence. Importing corrected events creates a different batch, with no automatic transfer of prior judgments. An escalation is a local assignment for review, independent of the model and mapping. There is no outbound ticket, notification, live log collection or account control.

The local endpoint accepts `POST /decision` only with a matching host, origin and session token. An invalid action returns 400 and a stale revision returns 409. A new session should use an M7-specific database. M6 review rows lack the new transition fields. Keep prior databases with their originating versions. Refresh before exporting to include updates from another tab. The export is a snapshot of the visible batch and its current history, independent of the active filter.

## Known limits and release gates

Run [the full verification](reproduce.md), use the [demo script](demo.md), compare the route totals, and check the [feedback record](instructor-feedback.md). A changed detector or evidence rule, unexplained drop in the reproduced metrics, missing monitor cases, lost audit link, unsupported acceptance or broken restart blocks promotion to M8.

This is a single-machine prototype on synthetic data. Alias entry does not authenticate a user. Local database checksums do not secure a compromised machine. Inputs, reviewed events and exports stay on the local machine unless a person shares them. Do not commit live data. An instructor review, any requested changes and the final course delivery format remain open for M8.
