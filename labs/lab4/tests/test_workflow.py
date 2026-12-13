import json

import pytest
from pydantic import ValidationError
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import FunctionModel

from demo import DEMO, EXAMPLES
from evaluate import EXPECTED, check
from tools import Decision, Transaction, change, new_home
from workflow import allowed, run_turn


@pytest.mark.parametrize("q,expected", list(zip(EXAMPLES, EXPECTED, strict=True)))
def test_fixtures(q, expected):
    assert check(q, expected)["pass"]


def plan(**kwargs):
    standard = dict(
        operation="set_device",
        room="bedroom",
        device="ac",
        value=24,
        p_in_scope=0.99,
        rationale="Fixture",
    )
    return Decision(**{**standard, **kwargs})


@pytest.mark.parametrize("score,ok", [(0, False), (0.79, False), (0.8, True), (1, True)])
def test_threshold(score, ok):
    assert allowed(plan(p_in_scope=score)) is ok


def test_reject_overrides_score():
    assert not allowed(plan(operation="reject", p_in_scope=1))


@pytest.mark.parametrize(
    "fields",
    [
        dict(p_in_scope=1.01),
        dict(p_in_scope=-0.001),
        dict(p_in_scope=True),
        dict(value=True),
        dict(value="25"),
        dict(device_id=1),
        dict(rationale=""),
    ],
)
def test_bad_plan(fields):
    with pytest.raises(ValidationError):
        plan(**fields)


@pytest.mark.parametrize(
    "device,values",
    [("ac", [0, 18, 28]), ("tv", [0, 1]), ("blinds", [0, 100]), ("light", [0, 100])],
)
def test_limits(device, values):
    home = new_home()
    for v in values:
        assert change(home, "living room", device, v)[0]
        assert home["living room"][device] == v


@pytest.mark.parametrize(
    "device,value",
    [
        ("ac", 5),
        ("ac", 29),
        ("ac", -1),
        ("light", -1),
        ("blinds", 101),
        ("tv", 2),
        ("door", 1),
        ("alarm", 0),
        ("light", True),
        ("ac", 20.5),
    ],
)
def test_invalid_never_mutates(device, value):
    home = new_home()
    assert not change(home, "living room", device, value)[0]
    assert home == new_home()


def test_scene_rollback(monkeypatch):
    monkeypatch.setattr(
        "tools.scene_steps", lambda _: [("kitchen", "light", 0), ("bedroom", "ac", 9)]
    )
    tx = Transaction(
        Decision(operation="apply_scene", scene="night", p_in_scope=1, rationale="Fixture"),
        new_home(),
    )
    assert not tx.invoke("apply_scene", scene="night")["ok"]
    assert tx.staged == new_home()


def test_independent_homes_and_sequential_state():
    original = new_home()
    previous = run_turn("Activate cinema mode.", original)
    now = run_turn("Show the living room.", previous.after)
    assert "light 10%" in now.answer and "TV On" in now.answer
    assert "light 80%" in run_turn("Show the living room.", new_home()).answer
    assert original == new_home()


def test_no_invented_success():
    fake = FunctionModel(lambda m, i: ModelResponse(parts=[TextPart("Done!")]))
    t = run_turn(EXAMPLES[0], new_home(), models=(DEMO[0], fake))
    assert t.status == "Error" and t.before == t.after and "Done!" not in t.answer


def failed(messages, info):
    raise RuntimeError("sensitive provider data")


def test_gate_failure():
    t = run_turn(EXAMPLES[0], new_home(), models=(FunctionModel(failed), DEMO[1]))
    assert not t.main_called and not t.calls and t.status == "Error" and t.before == t.after
    assert "sensitive" not in json.dumps(t.export())


def simulated_gate(policy):
    def reply(messages, info):
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, policy.model_dump())])

    return FunctionModel(reply)


def fake_home(args, outcome="normal"):
    def reply(messages, info):
        if any(isinstance(part, ToolReturnPart) for part in messages[-1].parts):
            if outcome == "fail":
                return failed(messages, info)
            if outcome == "normal":
                return ModelResponse(parts=[TextPart("Changed everything!")])
        return ModelResponse(parts=[ToolCallPart("set_device", args)])

    return FunctionModel(reply)


@pytest.mark.parametrize("patch", [dict(room="kitchen"), dict(device="light"), dict(value=25)])
def test_parameter_substitution(patch):
    policy = plan()
    agent = fake_home({**policy.arguments(), **patch})
    t = run_turn("Set the bedroom AC to 24.", new_home(), models=(simulated_gate(policy), agent))
    assert t.status == "Declined" and t.before == t.after and "Changed everything" not in t.answer


@pytest.mark.parametrize("outcome", ["fail", "repeat"])
def test_failed_followup_discards_staged_change(outcome):
    policy = plan()
    t = run_turn(
        "Set the bedroom AC to 24.",
        new_home(),
        models=(simulated_gate(policy), fake_home(policy.arguments(), outcome)),
    )
    assert t.calls[0]["result"]["ok"] and t.status == "Error" and t.before == t.after


def test_bad_setting_even_if_both_agents_approve():
    policy = plan(value=5)
    t = run_turn(
        "Set the bedroom AC to 5.",
        new_home(),
        models=(simulated_gate(policy), fake_home(policy.arguments())),
    )
    assert t.route == "Allowed" and t.status == "Declined" and t.before == t.after


def test_advice_cannot_write():
    t = run_turn(EXAMPLES[2], new_home(), models=(DEMO[0], fake_home(plan().arguments())))
    assert t.status == "Error" and not t.calls[0]["result"]["ok"] and t.before == t.after


def test_missing_key(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "")
    t = run_turn(EXAMPLES[0], new_home(), "Groq")
    assert t.mode == "Groq" and t.status == "Error" and not t.main_called and t.after == t.before


@pytest.mark.parametrize("invalid", ["   ", "a" * 501])
def test_input_bounds(invalid):
    t = run_turn(invalid, new_home())
    assert not t.main_called and t.policy is None and not t.calls


def test_offline_groq_adapter(monkeypatch):
    """Use the real SDK and exercise the entire wire-format round trip, without a network."""
    import httpx

    monkeypatch.setenv("GROQ_API_KEY", "offline-fixture-only")
    packets = []

    async def send(client, request, **kwargs):
        payload = json.loads(request.content)
        packets.append(payload)
        message = {"role": "assistant", "content": None}
        if len(packets) == 1:
            name = payload["tools"][0]["function"]["name"]
            args = plan().model_dump()
        elif len(packets) == 2:
            name = "set_device"
            args = plan().arguments()
        else:
            assert payload["messages"][-1]["role"] == "tool"
            message["content"] = "OK"
        if message["content"] is None:
            message["tool_calls"] = [
                {
                    "id": "tool_one",
                    "type": "function",
                    "function": {"name": name, "arguments": json.dumps(args)},
                }
            ]
        body = {
            "id": "fixture",
            "created": 1700000000,
            "model": payload["model"],
            "object": "chat.completion",
            "choices": [
                {
                    "index": 0,
                    "message": message,
                    "finish_reason": "stop" if message["content"] else "tool_calls",
                }
            ],
        }
        return httpx.Response(200, json=body, request=request)

    monkeypatch.setattr(httpx.AsyncClient, "send", send)
    t = run_turn("Set the bedroom AC to 24.", new_home(), "Groq")
    assert t.status == "Applied" and t.after["bedroom"]["ac"] == 24 and len(packets) == 3
    assert "offline-fixture" not in json.dumps(t.export())
