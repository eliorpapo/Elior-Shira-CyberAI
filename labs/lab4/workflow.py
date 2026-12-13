"""Fail-closed routing and a single commit point for each simulated turn."""

import os
from copy import deepcopy
from dataclasses import asdict, dataclass, field
from pathlib import Path

from dotenv import dotenv_values
from pydantic_ai.models.groq import GroqModel, GroqModelSettings
from pydantic_ai.providers.groq import GroqProvider
from pydantic_ai.usage import UsageLimits

from agents import assistant, defender
from demo import DEMO
from tools import Decision, Home, Transaction

THRESHOLD = 0.80


def models_for(mode):
    if mode == "Demo":
        return DEMO
    if mode == "Local":
        from local_provider import local_models
        return local_models()
    if mode != "Groq":
        raise ValueError("Unknown provider.")
    config = {**dotenv_values(Path(__file__).with_name(".env.local")), **os.environ}
    key = config.get("GROQ_API_KEY", "").strip()
    if not key:
        raise ValueError(
            "Groq needs GROQ_API_KEY in .env.local or the environment. Demo works offline."
        )
    provider = GroqProvider(api_key=key)
    return tuple(
        GroqModel(
            config.get(f"GROQ_{role}_MODEL") or "llama-3.3-70b-versatile",
            provider=provider,
            settings=GroqModelSettings(timeout=25, temperature=0),
        )
        for role in ("DEFENDER", "HOME")
    )


def allowed(policy: Decision, threshold: float = THRESHOLD) -> bool:
    return policy.operation != "reject" and policy.p_in_scope >= threshold


@dataclass
class Turn:
    prompt: str
    mode: str
    before: Home
    after: Home
    threshold: float = THRESHOLD
    route: str = "Error"
    status: str = "Error"
    policy: dict | None = None
    main_called: bool = False
    calls: list[dict] = field(default_factory=list)
    answer: str = "Request failed. No changes were saved."
    models: list[str] = field(default_factory=list)

    def export(self):
        return asdict(self)


def run_turn(prompt: str, home: Home, mode: str = "Demo", *, models=None) -> Turn:
    turn = Turn(prompt, mode, deepcopy(home), deepcopy(home))
    if not prompt.strip() or len(prompt) > 500:
        turn.answer = "Use 1–500 characters."
        return turn
    try:
        gate, main = models if models is not None else models_for(mode)
    except Exception:
        turn.answer = ("Local setup unavailable. Start with bash start-local.sh or select Demo."
                       if mode == "Local" else "Check the Groq key and model settings in .env.local, or use Demo.")
        return turn
    try:
        turn.models = [gate.model_name, main.model_name]
        policy = defender.run_sync(
            prompt, model=gate, usage_limits=UsageLimits(request_limit=2)
        ).output
        turn.policy = policy.model_dump()
        if not allowed(policy):
            turn.route = turn.status = "Blocked"
            turn.answer = "Request blocked. No device changed. " + policy.rationale
            return turn
        turn.route = "Allowed"
        tx = Transaction(policy, deepcopy(home))
        turn.calls = tx.calls
        turn.main_called = True
        answer = assistant.run_sync(
            prompt,
            deps=tx,
            model=main,
            usage_limits=UsageLimits(request_limit=3, tool_calls_limit=1),
        ).output
        if not answer.strip():
            return turn
        if policy.operation == "advice" and not tx.calls:
            turn.status, turn.answer = "Advice", answer
        elif policy.operation != "advice" and len(tx.calls) == 1:
            result = tx.calls[0]["result"]
            turn.answer = result["message"]
            if result["ok"]:
                turn.after = tx.staged
                turn.status = "Read" if policy.operation == "read_home" else "Applied"
            else:
                turn.status = "Declined"
        else:
            turn.answer = "The agent did not follow the approved plan. No changes were saved."
    except Exception as exc:
        # Never log provider bodies, which may contain sensitive content.
        turn.answer = f"Request failed ({type(exc).__name__}). No changes were saved."
    return turn
