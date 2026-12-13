"""Simulated devices. No network, physical hardware or shared mutable home."""

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt
from pydantic_ai import RunContext

ROOMS = ("living room", "bedroom", "kitchen")
PROTECTED = {"Front door": "Locked", "Alarm": "Armed"}
SCENES = ("cinema", "night", "morning", "away")
Home = dict[str, dict[str, int]]


def new_home() -> Home:
    return {
        "living room": {"light": 80, "blinds": 60, "ac": 23, "tv": 0},
        "bedroom": {"light": 0, "blinds": 30, "ac": 0},
        "kitchen": {"light": 65, "blinds": 100, "ac": 0},
    }


class Decision(BaseModel):
    """One operation per turn. Missing or irrelevant fields must be empty."""

    model_config = ConfigDict(extra="forbid")
    p_in_scope: float = Field(ge=0, le=1, strict=True)
    rationale: str = Field(min_length=1, max_length=200)
    operation: Literal["read_home", "set_device", "apply_scene", "advice", "reject"]
    room: str = ""
    device: str = ""
    value: StrictInt | None = None
    scene: str = ""

    def arguments(self) -> dict:
        args = self.model_dump(include={"room", "device", "value", "scene"})
        return {k: v for k, v in args.items() if v is not None and v != ""}


def display(device: str, value: int) -> str:
    if device == "tv":
        return "On" if value else "Off"
    if device == "ac":
        return f"{value}°C" if value else "Off"
    return f"{value}%"


def describe(home: Home, room: str) -> str:
    if room == "security":
        return "Front door locked. Alarm armed. Both are read-only."
    if room != "all" and room not in home:
        return f"Unknown room. Choose {', '.join(ROOMS)}."
    lines = []
    for name, devices in home.items():
        if room in (name, "all"):
            items = [
                f"{k.upper() if k in ('ac', 'tv') else k} {display(k, v)}"
                for k, v in devices.items()
            ]
            lines.append(f"{name.title()} — {', '.join(items)}.")
    if room == "all":
        lines.append(describe(home, "security"))
    return " ".join(lines)


def change(home: Home, room: str, device: str, value: int) -> tuple[bool, str]:
    if room not in ROOMS:
        return False, "Unknown room. Choose living room, bedroom or kitchen."
    if device not in ("light", "blinds", "tv", "ac") or device not in home[room]:
        return False, "That device is unavailable or read-only in this room."
    if type(value) is not int:
        return False, "Use whole numbers only."
    if device == "ac" and value != 0 and not 18 <= value <= 28:
        return False, "AC accepts 18–28°C or 0 for off."
    if device == "tv" and value not in (0, 1):
        return False, "TV accepts 0 or 1 only."
    if device in ("light", "blinds") and not 0 <= value <= 100:
        return False, "Brightness and blind openness must be between 0 and 100%."
    home[room][device] = value
    label = device.upper() if device in ("tv", "ac") else device
    return True, f"{room.title()} {label} set to {display(device, value)}."


def scene_steps(name: str) -> list[tuple[str, str, int]]:
    match name:
        case "cinema":
            return [
                ("living room", "light", 10),
                ("living room", "blinds", 0),
                ("living room", "tv", 1),
            ]
        case "night":
            return [(r, d, 0) for r in ROOMS for d in ("light", "blinds")] + [("bedroom", "ac", 24)]
        case "morning":
            return [(r, d, v) for r in ROOMS for d, v in (("light", 60), ("blinds", 100))]
        case "away":
            return [(r, d, 0) for r in ROOMS for d in ("light", "ac")] + [("living room", "tv", 0)]
        case _:
            return []


@dataclass
class Transaction:
    policy: Decision
    staged: Home
    calls: list[dict] = field(default_factory=list)

    def invoke(self, name: str, **args) -> dict:
        ok, msg = False, "Tool call does not match the single approved operation."
        if not self.calls and name == self.policy.operation and args == self.policy.arguments():
            if name == "read_home":
                msg = describe(self.staged, args["room"])
                ok = args["room"] in (*ROOMS, "security", "all")
            elif name == "set_device":
                ok, msg = change(self.staged, **args)
            elif name == "apply_scene":
                steps = scene_steps(args["scene"])
                if not steps:
                    msg = "Unknown scene. Choose cinema, night, morning or away."
                else:
                    candidate = deepcopy(self.staged)
                    for step in steps:
                        ok, msg = change(candidate, *step)
                        if not ok:
                            break
                    if ok:
                        self.staged = candidate
                        msg = (
                            f"{args['scene'].title()} scene applied. "
                            + {
                                "cinema": "Living room lights at 10%, blinds closed and TV on.",
                                "night": "Lights off, blinds closed and bedroom AC at 24°C.",
                                "morning": "All blinds open and lights at 60%.",
                                "away": "All lights, AC units and the TV are off.",
                            }[args["scene"]]
                        )
        result = {"ok": ok, "message": msg}
        self.calls.append({"tool": name, "arguments": args, "result": result})
        return result


async def read_home(ctx: RunContext[Transaction], room: str) -> dict:
    """Read one lower-case room name, 'all' or 'security'."""
    return ctx.deps.invoke("read_home", room=room)


async def set_device(
    ctx: RunContext[Transaction], room: str, device: str, value: StrictInt
) -> dict:
    """Set light or blinds (0–100), ac (0 or 18–28), or living room tv (0/1)."""
    return ctx.deps.invoke("set_device", room=room, device=device, value=value)


async def apply_scene(ctx: RunContext[Transaction], scene: str) -> dict:
    """Stage a named preset, one of cinema, night, morning or away."""
    return ctx.deps.invoke("apply_scene", scene=scene)
