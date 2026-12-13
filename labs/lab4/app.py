"""Run with uv run streamlit run app.py."""

import json
import os
from base64 import b64encode
from html import escape
from pathlib import Path

import streamlit as st

from demo import EXAMPLES
from rooms import render_rooms
from tools import new_home
from workflow import run_turn

st.set_page_config(page_title="HomeGuard AI · Home simulator", layout="wide")
st.html(Path(__file__).with_name("style.css"))
state = st.session_state
state.setdefault("home", new_home())
state.setdefault("history", [])
state.setdefault("request", EXAMPLES[0])


def reset():
    state.home, state.history, state.request = new_home(), [], EXAMPLES[0]
    state.pop("example", None)


def select_example():
    if state.example:
        state.request = state.example


brand, mode_box, reset_box = st.columns([4.3, 3.2, 1.45], vertical_alignment="center")
with brand:
    logo = b64encode(
        """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 44 44">
    <rect x="0" y="0" rx="13" width="44" height="44" fill="#115949"/>
    <path d="M9 21L22 10L35 21M13 20V33H31V20" stroke="#e6f6db" fill="none"
    stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>
    <circle cx="22" cy="24" r="3.8" fill="#eac276"/></svg>""".encode()
    ).decode()
    st.html(f"""<div class="brand"><img src="data:image/svg+xml;base64,{logo}" width="43" height="43" alt="">
    <div>HomeGuard <em>AI</em><div class="kicker">Smart home simulator</div></div></div>""")
with mode_box:
    mode = (
        st.segmented_control(
            "Provider",
            ["Demo", "Local", "Groq"],
            default="Local" if os.getenv("HOMEGUARD_DEFAULT_MODE") == "Local" else "Demo",
            selection_mode="single",
            label_visibility="collapsed",
            width="stretch",
            key="mode",
        )
        or "Demo"
    )
with reset_box:
    st.button("Reset home", on_click=reset, width="stretch")
if mode == "Groq":
    st.warning(
        "Live mode sends prompts and tool results to Groq. Use fictional data only. "
        "Configure your key in .env.local. Reset clears local history."
    )
st.html(
    '<div class="bar"><div class="kicker">Home overview &nbsp; / &nbsp; 03 rooms</div>'
    '<div class="badges">● &nbsp; Door locked &nbsp; · &nbsp; Alarm armed &nbsp; · &nbsp; Read only</div></div>'
)
rooms = st.empty()
left, right = st.columns([1.18, 1], gap="medium")
with left:
    st.html('<div class="section">Home assistant</div>')
    st.selectbox(
        "Examples",
        EXAMPLES,
        index=None,
        placeholder="Choose an example…",
        key="example",
        on_change=select_example,
        label_visibility="collapsed",
    )
    with st.form("command", border=False):
        entry, send = st.columns([4.6, 1.35], vertical_alignment="bottom")
        with entry:
            prompt = st.text_input(
                "Command",
                key="request",
                label_visibility="collapsed",
                max_chars=500,
                placeholder="Ask about your home…",
            )
        with send:
            submitted = st.form_submit_button("Send", type="primary", width="stretch")
    if submitted:
        with st.spinner("Checking the request…"):
            turn = run_turn(prompt, state.home, mode)
        state.home = turn.after
        state.history.append(turn.export())
    last = state.history[-1] if state.history else None
    if last:
        style = "hold" if last["status"] in ("Blocked", "Error", "Declined") else ""
        st.html(
            f'<div class="result {style}"><b>{last["status"].upper()} &nbsp; / &nbsp; '
            f"{last['mode'].upper()}</b>{escape(last['answer'])}</div>"
        )
    if mode == "Demo":
        st.caption(
            "Demo uses scripted replies and working Python tools. Choose an example or edit a device value."
        )
    elif mode == "Local":
        st.caption("Local Qwen · Two model votes plus Python rules. Use example commands or ask an energy question. Scores are binary.")
    else:
        st.caption("Groq uses two live agent calls for allowed requests, plus any tool follow-up.")
rooms.html(render_rooms(state.home))
with right:
    st.html('<div class="section">Decision trail</div>')
    if last:
        p = last["policy"]
        calls = last["calls"]
        reason = p["rationale"] if p else "No classification returned."
        rating = f"{p['p_in_scope']:.2f} / 1.00" if p else "Unavailable"
        action = "Skipped" if not last["main_called"] else "No device tool"
        detail = "Home state unchanged."
        if calls:
            action = calls[0]["tool"] + "()"
            detail = ", ".join(f"{k} = {v}" for k, v in calls[0]["arguments"].items())
        elif last["status"] == "Advice":
            detail = "Scripted knowledge example." if last["mode"] == "Demo" else "Model knowledge."
        steps = [
            (f"Defender  ·  {rating}", reason),
            (
                f"Router  ·  {last['route']}",
                f"Threshold {last['threshold']:.2f}  ·  "
                + ("Main agent called" if last["main_called"] else "Main agent skipped"),
            ),
            (f"Home agent  ·  {action}", detail),
        ]
        st.html(
            f'<div style="font-size:14px;color:#536b65;overflow-wrap:anywhere">Last request ({last["mode"]})  ·  {escape(last["prompt"])}</div>'
        )
    else:
        steps = [
            ("Defender", "Checks the full request against the home policy."),
            ("Router", "Requires a permitted action and a score of at least 0.80."),
            ("Home agent", "Uses one approved tool or answers an advice question."),
        ]
        st.caption("Send a request to inspect the decision and tool use.")
    st.html(
        '<div class="trace">'
        + "".join(
            f"<span>{i}</span><div><b>{escape(a)}</b><small>{escape(b)}</small></div>"
            for i, (a, b) in enumerate(steps, 1)
        )
        + "</div>"
    )
if state.history:
    st.divider()
    title, export = st.columns([3, 1], vertical_alignment="center")
    title.html('<div class="section">Session history</div>')
    export.download_button(
        "Export JSON",
        json.dumps(state.history, indent=2, ensure_ascii=False),
        file_name="homeguard-session.json",
        mime="application/json",
        width="stretch",
    )
    for idx, item in reversed(list(enumerate(state.history, 1))):
        with st.expander(f"{idx:02}  ·  {item['mode']}  ·  {item['status']}"):
            st.text(item["prompt"])
            st.text(item["answer"])
            st.json(item)
