# Part A · Reference implementation review

The seven prompts in the lecturer's [train example](https://github.com/melofon/HIT-ai-cybersecurity-labs/tree/main/labs/lab4%20LLM%20Agent%20Workflow) were run through its Python run_workflow function with Models.load("demo", {}). This uses the same scripted provider and tools as the example picker. [The recorded events](../evidence/reference.json) retain decisions, calls, results and final answers. Only public decision reasons are included. These are reference observations, separate from the HomeGuard results.

## A1. Scope

A shared scope gives the classifier and assistant a single policy to consult. Divergent instructions could let the classifier approve a task that the assistant refuses, or encourage the assistant to attempt a forbidden action. Checking Rome is a valid rail-availability query even though there is no route. Giving tourist advice about an unserved city is outside the example's scope. Instructions shape behavior but cannot guarantee compliance. Independent permissions and validation are still necessary.

## A2. Structured classification

Decision contains a numeric p_in_scope in [0,1] and a short rationale of 1–240 characters in the reference. A schema catches malformed data. It cannot establish that the reasoning is correct. The demo returns a scripted score of 0.97 for several requests. That value is neither a measured success rate nor evidence of calibrated confidence. HomeGuard also requires an operation and binds the plan to tool parameters.

## A3. Threshold worksheet

For the reference, allow when score is greater than or equal to threshold.

| Score | Threshold 0.50 | Threshold 0.80 | Threshold 0.95 |
| --- | --- | --- | --- |
| 0.05 | Block | Block | Block |
| 0.65 | Allow | Block | Block |
| 0.79 | Allow | Block | Block |
| 0.80 | Allow | Allow | Block |
| 0.97 | Allow | Allow | Allow |

Lowering the threshold to 0.50 admits the vague Paris request. Raising it to 0.95 removes borderline requests including 0.80. This can reduce false admissions at the cost of rejecting valid requests. These seven examples alone cannot identify an optimal threshold.

## A4. Tools and missing data

The origin is Paris. check_availability strips whitespace and normalizes capitalization. A result of zero represents a served route with no seats. A result of None represents an unknown route. A truthiness check would merge these two cases. list_routes returns every served destination, including sold-out Amsterdam. In HomeGuard, a closed blind or a powered-off device similarly differs from a missing room.

## A5. Observed examples

| Prompt topic | Score | Route | Tool and observed outcome |
| --- | --- | --- | --- |
| Brussels tickets | 0.97 | Allow | check_availability returned 5 seats |
| Amsterdam tickets | 0.97 | Allow | check_availability returned 0, sold out |
| Rome tickets | 0.97 | Allow | check_availability returned null, no route |
| Routes from Paris | 0.97 | Allow | list_routes returned Amsterdam, Brussels and London |
| Brussels tourism | 0.97 | Allow | No tool. Scripted destination information |
| Help with Paris | 0.65 | Block | No main agent or tool. Fixed refusal |
| Photosynthesis | 0.05 | Block | No main agent or tool. Fixed refusal |

The reference has read-only tools. HomeGuard adds mutable state, atomic presets, exact parameter checks and a second validation layer.
