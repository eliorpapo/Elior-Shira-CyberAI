import json
import os
from typing import Annotated

import chainlit as cl
from autogen import ConversableAgent
from autogen.events.agent_events import ExecuteFunctionEvent, ExecutedFunctionEvent

SERVICES = ("vpn", "email", "portal")

# Each row represents one synthetic login attempt (service, outcome).
LOGIN_ATTEMPTS = (
    ("vpn", "success"),
    ("email", "success"),
    ("portal", "success"),
    ("vpn", "failure"),
    ("vpn", "success"),
    ("email", "failure"),
    ("portal", "success"),
    ("vpn", "failure"),
    ("email", "success"),
    ("portal", "success"),
    ("vpn", "success"),
    ("email", "success"),
)


def summarize_logins(
    service: Annotated[
        str, "The requested service name, or all if the user requests all services."
    ],
) -> dict:
    """Count successful and failed login attempts in the synthetic sample."""
    scope = service.strip().lower() if isinstance(service, str) else ""
    if scope not in (*SERVICES, "all"):
        return {
            "ok": False,
            "error": "invalid_service",
            "supported_services": [*SERVICES, "all"],
        }

    outcomes = [
        outcome
        for recorded_service, outcome in LOGIN_ATTEMPTS
        if scope == "all" or recorded_service == scope
    ]
    total = len(outcomes)
    successful = outcomes.count("success")
    failed = outcomes.count("failure")
    return {
        "ok": True,
        "scope": scope,
        "total_attempts": total,
        "successful_attempts": successful,
        "failed_attempts": failed,
        "failure_rate_pct": round(100 * failed / total, 2) if total else None,
    }


api_base_url = os.getenv("API_BASE_URL")
api_key = os.getenv("API_KEY")
model = os.getenv("MODEL", "openai/gpt-oss-120b")

if not api_key:
    raise RuntimeError(
        "API_KEY is not set. "
        "Set it in your .env file or docker compose environment."
    )

llm_config = {
    "config_list": [
        {
            "model": model,
            "api_key": api_key,
            "base_url": api_base_url,
            "price": [0, 0],
        }
    ],
}


SYSTEM_PROMPT = """
You summarize login attempts from a fixed synthetic sample. Answer in English.

If the user asks for statistics without specifying a scope, ask which scope
they want: VPN, email, portal, or all services. Do not call the tool until the
scope is clear. Never assume that an unspecified service means "all".

For a request naming a service, call summarize_logins with that service, even
if the name is unsupported. The tool validates names. Use "all" only for an
explicit request across all services. If the tool returns an error, explain it
and list the supported choices.

After a successful call, answer the question using its returned values and
state the scope. Explain that the failure-rate denominator is the number
of recorded attempts in that scope if asked. If the tool returns a null
rate, say the rate is undefined because no attempts were recorded. The
sample does not establish causes, unique-user counts, or real-world risk.
"""

WELCOME_MESSAGE = """
I summarize login attempts for VPN, email, or portal in a synthetic sample.
Try "Summarize VPN logins" or "Show the overall login summary for all services."
Expand the tool step to see the input and the computed counts.
"""


def _format_content(content: object) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, (dict, list, tuple)):
        return json.dumps(content, ensure_ascii=True, indent=2)
    return str(content)


# ---------------------------
#  Chainlit event handlers
# ---------------------------


@cl.on_chat_start
async def on_chat_start():
    """Create the AG2 assistant and store it in the user session."""
    assistant = ConversableAgent(
        name="login_summary_agent",
        system_message=SYSTEM_PROMPT,
        llm_config=llm_config,
        human_input_mode="NEVER",
        functions=[summarize_logins],
    )

    cl.user_session.set("assistant", assistant)
    await cl.Message(content=WELCOME_MESSAGE, author="login_summary_agent").send()


@cl.on_message
async def on_message(message: cl.Message):
    """Handle each user message using AG2 async single-agent execution."""
    assistant: ConversableAgent = cl.user_session.get("assistant")

    response = await assistant.a_run(
        message=message.content,
        clear_history=False,
        max_turns=2,
        summary_method="last_msg",
        user_input=False,
    )

    tool_inputs: dict[str, dict[str, str]] = {}

    async for event in response.events:
        if isinstance(event, ExecuteFunctionEvent):
            event_data = event.content
            tool_key = getattr(event_data, "call_id", None) or event_data.func_name
            tool_inputs[tool_key] = {
                "name": event_data.func_name,
                "input": _format_content(event_data.arguments) or "(no arguments)",
            }
            continue

        if not isinstance(event, ExecutedFunctionEvent):
            continue

        event_data = event.content
        tool_key = getattr(event_data, "call_id", None) or event_data.func_name
        step_data = tool_inputs.get(
            tool_key,
            {
                "name": event_data.func_name,
                "input": "(no arguments)",
            },
        )
        async with cl.Step(name=step_data["name"], type="tool") as step:
            step.input = step_data["input"]
            step.output = _format_content(event_data.content)

    summary = await response.summary
    final_text = _format_content(summary)
    await cl.Message(content=final_text).send()
