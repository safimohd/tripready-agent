import json
from types import SimpleNamespace as N

from streamlit.testing.v1 import AppTest

from engine import agent, world as W


class Fake:
    """Plays back tool calls and records what the agent sent."""
    def __init__(self, turns):
        self.turns, self.sent = list(turns), []
        self.chat = N(completions=N(create=self.create))

    def create(self, **kw):
        self.sent.append(json.loads(json.dumps(kw["messages"])))
        t = self.turns.pop(0)
        calls = [N(id=str(i), function=N(name=n, arguments=a if isinstance(a, str) else json.dumps(a))) for i, (n, a) in enumerate(t)] if isinstance(t, list) else None
        return N(choices=[N(message=N(content=None if calls else t, tool_calls=calls))], usage=N(total_tokens=10))


def go(turns, w=None, chat=(("traveller", "hi"),)):
    f = Fake(turns)
    return agent.run({"client": f, "model": "x"}, w or W.new_world(), "Rohan", list(chat)), f


def plan(*steps):
    return ("propose_plan", {"understood": ["x"], "steps": [dict(kind=k, person=p, why="y", **e) for k, p, e in steps], "reason": "r", "unsure": "u"})


FULL = plan(("move_date", "Aman", {}), ("offer_seat", "Priya", {"seat_of": "Dev"}), ("ask_balance", "Karan", {}), ("refund", "Dev", {}))


def test_main_story_money():
    w = W.new_world()
    assert W.paid_count(w) == 11
    r, _ = go([[("find_booking", {"name": "rohan"}), ("get_trip", {})], [FULL]], w)
    assert r["type"] == "plan" and W.forecast(w, r["steps"]) == (9, 11)
    W.apply_plan(w, r["steps"])
    assert W.paid_count(w) == 9 and w["refunds"][0] == {"seat_of": "Dev", "to": "Rohan", "amount": 3700, "status": "locked"}
    W.pay(w, 1)
    assert w["refunds"][0]["status"] == "locked"      # Karan's money doesn't unlock Dev's refund
    W.pay(w, 0); W.pay(w, 0)
    assert W.paid_count(w) == 11 and w["refunds"][0]["status"] == "started"


def test_replacement_chain_and_nobody_pays():
    w = W.new_world()
    steps, e = W.check_plan(w, FULL[1]["steps"]); assert not e
    W.apply_plan(w, steps)
    W.miss(w, 0)
    assert w["links"][-1]["person"] == "Neha" and w["links"][-1]["seat_of"] == "Dev"
    W.pay(w, 2)
    assert w["refunds"][0]["status"] == "started"
    w = W.new_world(); w["waiting"] = []
    W.apply_plan(w, W.check_plan(w, FULL[1]["steps"])[0]); W.miss(w, 0)
    assert w["refunds"][0]["status"] == "none"


def test_bad_plans_go_back():
    for bad in [("refund", "Priya", {}), ("refund", "Karan", {}), ("ask_balance", "Isha", {}), ("offer_seat", "Neha", {}), ("offer_seat", "Isha", {}), ("wire_money", "Dev", {})]:
        r, f = go([[plan(bad)]] + [[plan(("move_date", "Aman", {}))]] * 2)
        assert r["steps"][0]["kind"] == "move_date" and "problems" in f.sent[1][-1]["content"], bad
    w = W.new_world(); W.apply_plan(w, W.check_plan(w, FULL[1]["steps"])[0])
    assert W.check_plan(w, [{"kind": "ask_balance", "person": "Karan"}])[1]


def test_agent_cannot_set_amount_or_loop():
    r, _ = go([[plan(("refund", "Dev", {"amount": 16000, "set_amount": 4000, "pay_to": "Stranger"}))]] * 2)
    assert r["steps"][0]["amount"] == 0 and r["steps"][0]["pay_to"] == "Rohan"
    r, _ = go(["text", "text"]); assert r["steps"][0]["kind"] == "handover"
    r, _ = go([[("propose_plan", "{bad")]] * 9); assert r["steps"][0]["kind"] == "handover"
    asked = [("traveller", "a"), ("agent", "q"), ("traveller", "b"), ("agent", "q"), ("traveller", "c")]
    r, _ = go([[("ask_traveller", {"question": "again?"})], [FULL]], chat=asked); assert r["type"] == "plan"


def test_poor_questions_and_weak_plans_go_back():
    look, good = ("find_booking", {"name": "Rohan"}), "Kaun next weekend jayega, aur kiska refund: Isha, Aman ya Dev?"
    r, f = go([[("ask_traveller", {"question": good})], [look], [("ask_traveller", {"question": "Who moves? Refund in whose name? Is Priya coming on 23 Jan?"})], [("ask_traveller", {"question": good})]])
    assert r["question"] == good and "more than one" in f.sent[3][-1]["content"]
    r, f = go([[plan(("move_date", "Aman", {}), ("refund", "Dev", {}), ("offer_seat", "Priya", {"seat_of": "Dev"}))], [FULL]])
    assert len(r["steps"]) == 4 and "Karan" in f.sent[1][-1]["content"]


def test_reads_first_and_never_names_other_customers():
    f = Fake(["Language: Telugu\nBrother, two people can't come. A friend (name not given) wants to join."])
    m = agent.understand({"client": f, "model": "x"}, [("traveller", "Anna, iddaru raanu antunnaru")])
    assert m["language"] == "Telugu" and m["english"].startswith("Brother")
    look = ("find_booking", {"name": "Rohan"})
    f = Fake([[look], [("ask_traveller", {"question": "Evaru raavatledu: Isha, Aman, Dev leda Karan?"})], [("ask_traveller", {"question": "Evaru raavatledu: Isha, Aman leda Dev?"})]])
    r = agent.run({"client": f, "model": "x"}, W.new_world(), "Rohan", [("traveller", "x")], m)
    assert "Karan" not in r["question"] and "two people can't come" in f.sent[0][1]["content"]
    assert W.check_plan(W.new_world(), [{"kind": "offer_seat", "person": "A friend"}])[1]


def test_razorpay_trail_order_and_paise():
    w = W.new_world(); W.apply_plan(w, W.check_plan(w, FULL[1]["steps"])[0])
    assert [e["feature"] for e in w["razorpay"]] == ["Payment Links"] * 2      # nothing refunded yet
    W.pay(w, 0)
    link, refund = w["razorpay"][0], w["razorpay"][-1]
    assert link["body"]["amount"] == 400000 and refund["body"]["amount"] == 370000 and refund["call"].startswith("POST /v1/payments/")
    from datetime import datetime, timezone, timedelta
    assert datetime.fromtimestamp(link["body"]["expire_by"], timezone(timedelta(hours=5, minutes=30))).strftime("%d %b %Y %H:%M") == "15 Jan 2027 20:00"


def click(at, label):
    b = [x for x in at.button if x.label == label]
    assert b, (label, [x.label for x in at.button])
    b[0].click().run(); assert not at.exception, at.exception
    return at


def start():
    at = AppTest.from_file("../app.py", default_timeout=30).run()
    assert not at.exception, at.exception
    return click(at, "Meet the agent")


def test_screen_story():
    at = click(start(), "Let the agent handle it"); at = click(at, "Send reply"); at = click(at, "Approve plan")
    at = click(click(at, "Open Priya's link"), "Pay ₹4,000"); at = click(click(at, "Open Karan's link"), "Pay ₹2,000")
    assert "The trip can run. 11 people have paid. ₹6,000 came in and ₹3,700 is going back." == at.success[0].value


def test_screen_changed_fee_is_learned():
    at = click(click(start(), "Let the agent handle it"), "Send reply")
    [x for x in at.number_input if "Refund" in x.label][0].set_value(3500).run()
    at = click(click(at, "Approve plan"), "Use it next time")
    assert at.session_state.w["rules"]["fee"] == 500 and at.session_state.w["refunds"][0]["amount"] == 3500


def test_screen_drop_replacement_uses_policy():
    at = click(click(start(), "Let the agent handle it"), "Send reply")
    [c for c in at.checkbox if "Priya" in c.label][0].uncheck().run()
    at = click(at, "Approve plan")
    assert at.session_state.w["refunds"][0] == {"seat_of": "Dev", "to": "Rohan", "amount": 0, "status": "none"}


def opened(at, name):
    at.button(key=f"open_{name}").click().run()
    assert not at.exception, at.exception
    return at


def test_screen_reject_others_and_called_off():
    at = click(click(click(start(), "Let the agent handle it"), "Send reply"), "Reject")
    assert not at.session_state.w["links"]
    for n in ("Karan", "Leela"):
        at = click(click(opened(at, n), "Let the agent handle it"), "Approve plan")
    at = opened(at, "own")
    at.selectbox(key="own_sender").set_value("Joel").run()
    at.text_area[0].set_value("something new"); at = click(at, "Send to the agent")
    assert "Live AI is off" in at.error[0].value
    at = click(click(click(opened(at, "Coorg"), "Let the agent handle it"), "Ask Tara"), "Approve all")
    assert at.success[0].value.startswith("Approved. 5 refunds started through Razorpay and 15")


def test_screen_plan_goes_stale():
    at = click(click(start(), "Let the agent handle it"), "Send reply")          # Rohan's plan also asks Karan to pay
    at = click(click(opened(at, "Karan"), "Let the agent handle it"), "Approve plan")
    at = opened(at, "Rohan")
    assert "trip changed" in at.warning[0].value and [b for b in at.button if b.label == "Approve plan"][0].disabled
    at = click(click(at, "Plan again"), "Approve plan")
    assert [l["person"] for l in at.session_state.w["links"]] == ["Karan", "Priya"]
