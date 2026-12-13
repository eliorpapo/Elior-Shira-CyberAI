"""Exercise the Streamlit controls with a fresh session and no provider calls."""

from pathlib import Path
from streamlit.testing.v1 import AppTest

from demo import EXAMPLES
from tools import new_home


def test_example_picker_send_and_reset():
    ui = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15
    ).run()
    assert not ui.exception
    ui.selectbox[0].select(EXAMPLES[4]).run()
    assert ui.text_input[0].value == EXAMPLES[4]
    next(x for x in ui.button if x.label == "Send").click().run()
    assert not ui.exception
    assert ui.session_state["home"]["bedroom"]["ac"] == 24
    assert ui.session_state["history"][0]["status"] == "Applied"
    next(x for x in ui.button if x.label == "Reset home").click().run()
    assert not ui.exception
    assert ui.session_state["home"] == new_home() and not ui.session_state["history"]
    assert ui.text_input[0].value == EXAMPLES[0]
