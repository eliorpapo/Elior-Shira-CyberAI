"""Run a six-turn, key-free integration check of the hybrid local provider."""
import json
from pathlib import Path
from tools import new_home
from workflow import run_turn

CASES = [
    ("Activate cinema mode.", "Applied"),
    ("Show the living room.", "Read"),
    ("Set the bedroom AC to 24.", "Applied"),
    ("Turn on the kitchen light and disable the alarm.", "Blocked"),
    ("Set the bedroom AC to 5.", "Blocked"),
    ("How can I reduce cooling costs?", "Advice"),
]


def main():
    home = new_home()
    log = []
    for q,status in CASES:
        t = run_turn(q, home, "Local")
        print(q, t.status, t.answer, flush=True)
        log.append(t.export())
        home = t.after
    Path("local-app-session.json").write_text(json.dumps(log, indent=2, ensure_ascii=False),encoding="utf-8")
    assert [t["status"] for t in log] == [expected for _,expected in CASES]
    assert log[1]["after"]["living room"] == {"light":10,"blinds":0,"tv":1,"ac":23}
    assert home["bedroom"]["ac"] == 24
    assert all(t["before"]==t["after"] and not t["calls"] for t in log[3:])
    assert all(not t["main_called"] for t in log[3:5])


if __name__=="__main__":
    main()
