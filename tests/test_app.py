import json

import pytest
import streamlit as st
from types import SimpleNamespace as N

from streamlit.testing.v1 import AppTest

from engine import agent, world as W


def new():
    return W.new_worlds()["sakleshpur16"]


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


def go(turns, w=None, chat=(("traveller", "Aman next weekend, Dev ka refund"),)):
    f = Fake(turns)
    return agent.run({"client": f, "model": "x"}, w or new(), "Rohan", list(chat)), f


def plan(*steps):
    return ("propose_plan", {"understood": ["x"], "steps": [dict(kind=k, person=p, why="y", **e) for k, p, e in steps], "reason": "r", "unsure": "u"})


FULL = plan(("move_date", "Aman", {}), ("offer_seat", "Priya", {"seat_of": "Dev"}), ("ask_balance", "Karan", {}), ("refund", "Dev", {}))


def test_main_story_money():
    w = new()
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
    w = new()
    steps, e = W.check_plan(w, FULL[1]["steps"]); assert not e
    W.apply_plan(w, steps)
    W.miss(w, 0)
    assert w["links"][-1]["person"] == "Neha" and w["links"][-1]["seat_of"] == "Dev"
    W.pay(w, 2)
    assert w["refunds"][0]["status"] == "started"
    w = new(); w["waiting"] = []
    W.apply_plan(w, W.check_plan(w, FULL[1]["steps"])[0]); W.miss(w, 0)
    assert w["refunds"][0]["status"] == "none"


def test_missed_balance_is_settled():
    w = new()
    W.apply_plan(w, W.check_plan(w, [{"kind": "ask_balance", "person": "Karan", "why": ""}])[0])
    W.miss(w, 0)
    assert w["refunds"] == [{"seat_of": "Karan", "to": "Karan", "amount": 1700, "status": "locked"}]
    assert w["links"][-1]["person"] == "Neha" and w["links"][-1]["seat_of"] == "Karan"
    W.pay(w, 1)
    assert w["refunds"][0]["status"] == "started" and w["held"] == new()["held"] + 4000 - 1700
    g = W.new_worlds()["gokarna23"]; g["waiting"] = []      # 8 days left and nobody waiting: the 50% policy applies
    W.apply_plan(g, W.check_plan(g, [{"kind": "ask_balance", "person": "Sana", "why": ""}])[0], "Monday 8 PM")
    W.miss(g, 0)
    assert g["refunds"][0]["amount"] == 1250 and g["refunds"][0]["status"] == "started"


def test_bad_plans_go_back():
    for bad in [("refund", "Priya", {}), ("refund", "Karan", {}), ("ask_balance", "Isha", {}), ("offer_seat", "Neha", {}), ("offer_seat", "Isha", {}), ("wire_money", "Dev", {})]:
        r, f = go([[plan(bad)]] + [[plan(("move_date", "Aman", {}))]] * 2)
        assert r["steps"][0]["kind"] == "move_date" and "problems" in f.sent[1][-1]["content"], bad
    w = new(); W.apply_plan(w, W.check_plan(w, FULL[1]["steps"])[0])
    assert W.check_plan(w, [{"kind": "ask_balance", "person": "Karan"}])[1]


def test_agent_cannot_set_amount_or_loop():
    r, _ = go([[plan(("refund", "Dev", {"amount": 16000, "set_amount": 4000, "pay_to": "Stranger"}))]] * 2)
    assert r["steps"][0]["amount"] == 0 and r["steps"][0]["pay_to"] == "Rohan"
    r, _ = go(["text", "text"]); assert r["steps"][0]["kind"] == "handover"
    r, _ = go([[("propose_plan", "{bad")]] * 9); assert r["steps"][0]["kind"] == "handover"
    asked = [("traveller", "a"), ("agent", "q"), ("traveller", "b"), ("agent", "q"), ("traveller", "Aman next weekend, Dev ka refund")]
    r, _ = go([[("ask_traveller", {"question": "again?"})], [FULL]], chat=asked); assert r["type"] == "plan"


def test_no_full_name_question_and_reply_is_ready():
    look = ("find_booking", {"name": "Rohan"})
    r, f = go([[look], [("ask_traveller", {"question": "Arjun ka full name kya hai?"})], [("ask_traveller", {"question": "Isha, Aman ya Dev?", "example_reply": "Dev"})]])
    assert "first name is enough" in f.sent[2][-1]["content"] and r["example_reply"] == "Dev"


def test_no_long_dashes():
    assert agent.plain("Rohan\u20142 log me se kaun?", 99) == "Rohan, 2 log me se kaun?" and agent.plain("3\u20135 din \u2013 ok", 99) == "3-5 din, ok"


def test_poor_questions_and_weak_plans_go_back():
    look, good = ("find_booking", {"name": "Rohan"}), "Kaun next weekend jayega, aur kiska refund: Isha, Aman ya Dev?"
    r, f = go([[("ask_traveller", {"question": good})], [look], [("ask_traveller", {"question": "Who moves? Refund in whose name? Is Priya coming on 23 Jan?"})], [("ask_traveller", {"question": good})]])
    assert r["question"] == good and "more than one" in f.sent[3][-1]["content"]
    r, f = go([[plan(("move_date", "Aman", {}), ("refund", "Dev", {}))], [FULL]])      # even with Karan's balance added, one seat short
    assert len(r["steps"]) == 4 and "Neha" in f.sent[1][-1]["content"]


def test_reads_first_and_never_names_other_customers():
    f = Fake(["Language: Telugu\nBrother, two people can't come. A friend (name not given) wants to join."])
    m = agent.understand({"client": f, "model": "x"}, [("traveller", "Anna, iddaru raanu antunnaru")])
    assert m["language"] == "Telugu" and m["english"].startswith("Brother")
    look = ("find_booking", {"name": "Rohan"})
    f = Fake([[look], [("ask_traveller", {"question": "Evaru raavatledu: Isha, Aman, Dev leda Karan?"})], [("ask_traveller", {"question": "Evaru raavatledu: Isha, Aman leda Dev?"})]])
    r = agent.run({"client": f, "model": "x"}, new(), "Rohan", [("traveller", "x")], m)
    assert "Karan" not in r["question"] and "two people can't come" in f.sent[0][1]["content"]
    assert W.check_plan(new(), [{"kind": "offer_seat", "person": "A friend"}])[1]


def test_waiting_list_never_reaches_a_traveller():
    chat = [("traveller", agent.SAMPLES["Rohan"]), ("agent", "Kaun next weekend, kiska refund?"), ("traveller", agent.SAMPLE_REPLY)]
    look, leak = ("find_booking", {"name": "Rohan"}), ("ask_traveller", {"question": "Neha ya Imran, kiski seat confirm karein to minimum 11 paid rahe: Neha ya Imran?"})
    r, f = go([[look], [leak], [leak], [leak], [FULL]], chat=chat)
    assert r["type"] == "plan" and [s["person"] for s in r["steps"]] == [s["person"] for s in FULL[1]["steps"]]
    assert "Neha, Imran is not in Rohan's booking" in f.sent[2][-1]["content"]
    r, _ = go([[look]] + [[leak]] * 8, chat=chat[:1])      # keeps trying: a person takes over, the names never go out
    assert r["type"] == "plan" and r["steps"][0]["kind"] == "handover"
    assert not agent.private_question("Priya ko Dev ki seat chahiye?", new(), "Rohan", chat)
    assert agent.private_question("Minimum 11 chahiye, aap aa rahe ho?", new(), "Rohan", chat)


def test_never_guesses_who_is_leaving():
    first, look = [("traveller", agent.SAMPLES["Rohan"])], ("find_booking", {"name": "Rohan"})
    guess = plan(("ask_balance", "Karan", {}), ("move_date", "Rohan", {}), ("refund", "Dev", {}), ("offer_seat", "Priya", {"seat_of": "Dev"}))
    good = ("ask_traveller", {"question": "Kaun next weekend jayega, aur kiska refund: Isha, Aman ya Dev?"})
    r, f = go([[look], [guess], [good]], chat=first)
    assert r["type"] == "ask" and "never named Rohan, Dev" in f.sent[2][-1]["content"]
    r, _ = go([[look], [guess], [guess]], chat=first)      # guesses twice: the fixed question is used
    assert r["type"] == "ask" and all(n in r["question"] for n in ("Rohan", "Isha", "Aman", "Dev")) and r["question"].count("?") == 1
    r, _ = go([[look], [FULL]], chat=first + [("agent", "Kaun?"), ("traveller", agent.SAMPLE_REPLY)])
    assert r["type"] == "plan" and len(r["steps"]) == 4
    me = plan(("ask_balance", "Karan", {}), ("move_date", "Rohan", {}))      # "I can't come" is clear, so one check and then through
    assert go([[look], [me], [me]], chat=[("traveller", "Main nahi aa paunga, next weekend chalega")])[0]["type"] == "plan"
    leave = plan(("handover", "Leela", {}))
    assert go([[leave]], chat=[("traveller", "2 log nahi aa payenge")])[0]["steps"][0]["kind"] == "handover"


def test_question_wording_is_always_clean():
    first, look = [("traveller", agent.SAMPLES["Rohan"])], ("find_booking", {"name": "Rohan"})
    bad = ("ask_traveller", {"question": "Batao kaun ka seat next weekend jayega aur kaun ka refund chahiye: Isha, Aman ya Dev?"})
    clean = "Kaun next weekend jayega, aur kiska refund karna hai: Rohan, Isha, Aman ya Dev?"
    assert go([[look], [bad]], chat=first)[0]["question"] == clean
    for lang, text, want in [("Hindi", "Two people can't come. One can go next weekend, refund the other.", clean), ("English", "Two people can't come", "Who can't come, and would they like"), ("Telugu", "Two people can't come", "Batao")]:
        f = Fake([[look], [bad]])
        q = agent.run({"client": f, "model": "x"}, new(), "Rohan", [("traveller", "x")], {"language": lang, "english": text})["question"]
        assert q.startswith(want), q


M, D, P, K, N1 = ({"kind": "move_date", "person": "Aman", "why": "y"}, {"kind": "refund", "person": "Dev", "why": "y"}, {"kind": "offer_seat", "person": "Priya", "seat_of": "Dev", "why": "y"},
                  {"kind": "ask_balance", "person": "Karan", "why": "y"}, {"kind": "offer_seat", "person": "Neha", "why": "y"})
SLOPPY = {"no Karan": [M, D, P], "Neha instead of Karan": [M, P, N1, D], "everything": [K, D, N1, M, P], "no Priya": [M, D, K], "only leaving": [D, M], "Neha takes Dev's seat": [M, D, {**N1, "seat_of": "Dev"}]}


@pytest.mark.parametrize("name", SLOPPY)
def test_live_story_ends_at_11_whatever_the_ai_forgets(name, monkeypatch):
    """The whole screen flow with a careless AI: bad Hindi, guesses and missing steps."""
    class Careless:
        def __init__(self):
            self.chat = N(completions=N(create=self.create))

        def create(self, model, messages, tools=None):
            say = lambda n=None, a=None, text=None: N(choices=[N(message=N(content=text, tool_calls=[N(id="1", function=N(name=n, arguments=json.dumps(a)))] if n else None))], usage=N(total_tokens=1))
            user = messages[1]["content"]
            if not tools:
                return say(text="Hindi\n" + ("Aman next weekend, refund for Dev" if "Aman" in user else "Brother, 2 people can't come. One can go next weekend, refund the other. My friend Priya wants to join."))
            sender = user.split("chat with ")[1].split(":")[0]
            out = lambda steps: say("propose_plan", {"understood": ["x"], "steps": steps, "reason": "Neha helps.", "unsure": "u"})
            if sender != "Rohan":
                return out([K] if sender == "Karan" else [{"kind": "handover", "person": "Leela", "why": "y"}])
            if len(messages) == 2:
                return say("find_booking", {"name": "Rohan"})
            if "You asked" not in user:
                return say("ask_traveller", {"question": "Batao kaun ka seat jayega: Isha, Aman ya Dev?"})
            return out(SLOPPY[name])
    monkeypatch.setattr("engine.ai.find_model", lambda s: ({"provider": "x", "model": "fake", "client": Careless()}, []))
    st.cache_resource.clear()
    try:
        at = start()
        assert "Kaun next weekend jayega" in " ".join(h.proto.body for h in at.get("html"))
        at = click(at, "Send as Rohan")
        plan = at.session_state.cases["sakleshpur16/Rohan"]["result"]
        assert {(s["kind"], s["person"]) for s in plan["steps"]} == {("move_date", "Aman"), ("refund", "Dev"), ("offer_seat", "Priya"), ("ask_balance", "Karan")}
        assert "Neha" not in plan["reason"] or name in ("no Karan", "no Priya", "only leaving")
        at = click(click(click(at, "Approve plan"), "Open Priya's link"), "Pay ₹4,000")
        at = click(click(at, "Open Karan's link"), "Pay ₹2,000")
        assert W.paid_count(trip(at)) == 11 and at.success[0].value.startswith("The trip can run. 11 people")
    finally:
        st.cache_resource.clear()


def test_razorpay_trail_order_and_paise():
    w = new(); W.apply_plan(w, W.check_plan(w, FULL[1]["steps"])[0])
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


def at_trip(at, id="sakleshpur16", tab="Messages"):
    at.button(key=f"trip_{id}").click().run()
    assert not at.exception, at.exception
    return section(at, tab)


def section(at, tab):
    at.session_state.section = tab
    at.session_state.section_key = at.session_state.section_key + 1
    at.run()
    assert not at.exception, at.exception
    return at


def trip(at, id="sakleshpur16"):
    return at.session_state.worlds[id]


def start():
    at = AppTest.from_file("../app.py", default_timeout=30).run()
    assert not at.exception, at.exception
    return at_trip(click(at, "Open the dashboard"))


def test_screen_story():
    at = click(start(), "Send as Rohan"); at = click(at, "Approve plan")
    at = click(click(at, "Open Priya's link"), "Pay ₹4,000"); at = click(click(at, "Open Karan's link"), "Pay ₹2,000")
    assert "The trip can run. 11 people have paid. ₹6,000 came in and ₹3,700 is going back." == at.success[0].value


def test_screen_changed_fee_is_learned():
    at = click(start(), "Send as Rohan")
    [x for x in at.number_input if "Refund" in x.label][0].set_value(3500).run()
    at = click(click(at, "Approve plan"), "Use it next time")
    assert trip(at)["rules"]["fee"] == 500 and trip(at)["refunds"][0]["amount"] == 3500


def test_screen_drop_replacement_uses_policy():
    at = click(start(), "Send as Rohan")
    [c for c in at.checkbox if "Priya" in c.label][0].uncheck().run()
    at = click(at, "Approve plan")
    assert trip(at)["refunds"][0] == {"seat_of": "Dev", "to": "Rohan", "amount": 0, "status": "none"}


def opened(at, name):
    at.button(key=f"open_{name}").click().run()
    assert not at.exception, at.exception
    return at


def test_screen_reject_others_and_called_off():
    at = click(click(start(), "Send as Rohan"), "Reject")
    assert not trip(at)["links"]
    for n in ("Karan", "Leela"):
        at = click(opened(at, n), "Approve plan")
    at = opened(at, "own")
    at.selectbox(key="own_sender").set_value("Joel").run()
    at.text_area[0].set_value("something new"); at = click(at, "Send as Joel")
    assert "Live AI is off" in at.error[0].value


def test_demo_box_is_filled_and_empty_box_says_so():
    at = at_trip(click(start(), "← All trips"), "sakleshpur23")
    assert at.text_area[0].value.startswith("23 Jan ko aana nahi ho payega")
    at.text_area[0].set_value(""); at = click(at, "Send as Abhay")
    assert "box is empty" in at.warning[0].value


def test_called_off_trip():
    at = at_trip(click(start(), "← All trips"), "coorg16")
    at = click(click(at, "Demo: Tara replies"), "Approve all")
    assert at.success[0].value.startswith("Approved. 5 refunds started through Razorpay and 15")
    assert trip(at, "coorg16")["held"] == 60000 and len(trip(at, "coorg16")["razorpay"]) == 5
    for tab in ("Overview", "Travellers", "Money"):
        section(at, tab)
    click(at, "← All trips")


def test_cancel_a_running_trip():
    at = click(click(start(), "Send as Rohan"), "Approve plan")
    at = click(click(at, "Cancel trip"), "Yes, cancel the trip")
    w = trip(at)
    assert all(l["status"] == "cancelled" for l in w["links"]) and not w["refunds"]
    assert [r[0] for r in w["off"]["replies"]].count("Dev") == 1 and "Aman" not in [r[0] for r in w["off"]["replies"]]
    held = w["held"]
    at = click(click(at, [b.label for b in at.button if b.label.startswith("Demo: ")][0]), "Approve all")
    w = trip(at)
    assert w["held"] == held - sum(r["amount"] for r in w["refunds"]) and w["held"] >= 0


def test_moving_a_date_fills_the_other_trip():
    ws = W.new_worlds(); w, other = ws["sakleshpur16"], ws["sakleshpur23"]
    total = sum(x["held"] for x in ws.values())
    W.apply_plan(w, W.check_plan(w, FULL[1]["steps"])[0]); W.pay(w, 0); W.pay(w, 1)
    assert W.paid_count(other) == 10 and "Aman" in other["people"]
    assert sum(x["held"] for x in ws.values()) == total + 6000 - 3700


def test_every_trip_and_section_opens():
    at = start()
    for id in ("sakleshpur16", "gokarna23", "sakleshpur23"):
        at = click(at, "← All trips")
        for tab in ("Overview", "Messages", "Travellers", "Money"):
            at = at_trip(at, id, tab) if tab == "Overview" else section(at, tab)
    for view in ("Your rules", "Activity", "The problem"):
        at.session_state.view = view; at.run(); assert not at.exception, at.exception


def test_same_request_different_time_left():
    at = at_trip(click(start(), "← All trips"), "gokarna23")
    at = click(at, "Approve plan")
    assert trip(at, "gokarna23")["links"][0]["deadline"] == "Monday 8 PM"


def test_change_one_booking_directly():
    at = section(start(), "Travellers")
    at.selectbox[0].set_value("Zoya").run(); at = click(at, "Confirm")
    w = trip(at)
    assert w["links"][0]["person"] == "Neha" and w["refunds"][0]["status"] == "locked"


def test_screen_plan_goes_stale():
    at = click(start(), "Send as Rohan")          # Rohan's plan also asks Karan to pay
    at = click(opened(at, "Karan"), "Approve plan")
    at = opened(at, "Rohan")
    at = click(at, "Approve plan")          # planned again without a click
    assert [l["person"] for l in trip(at)["links"]] == ["Karan", "Priya"]
