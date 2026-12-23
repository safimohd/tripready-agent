"""TripReady Agent: keeps every seat paid and filled until the trip leaves."""
import html
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import streamlit as st

from engine import agent, world as W
from engine.ai import find_model

st.set_page_config(page_title="TripReady Agent", page_icon="🏕️", layout="wide")

LIVE_RUNS_PER_VISITOR = 25
LIVE_RUNS_TOTAL = 400      # protects the AI key if the link travels

st.html("""<style>
.block-container{max-width:1240px;padding-top:4.6rem}
.top{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap;margin-bottom:4px}
.top h1{font-size:2rem;line-height:1.1;margin:0;padding:0;color:#052761;letter-spacing:-.02em}
.top p{margin:6px 0 0;color:#4c5b6e}
.mode{font-size:.85rem;color:#4c5b6e}.mode b{color:#192839}
.trip{background:#052761;color:#fff;border-radius:14px;padding:18px 22px;margin:4px 0 8px}
.trip .row{display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap;align-items:baseline}
.trip .n{font-size:1.5rem;font-weight:700}.trip .s{color:#cfdcf5}
.seats{display:flex;flex-wrap:wrap;gap:7px;margin-top:14px}
.seat{border-radius:7px;padding:5px 11px;font-size:.88rem;font-weight:600;background:#dff3e6;color:#12532c}
.seat.owes{background:#ffe3b0;color:#5e3a00}.seat.hold{background:transparent;color:#fff;border:1.5px dashed #a9c3f2;padding:3.5px 9.5px}
.seat.open{background:#0a44a9;color:#e3ecfb}
.b{max-width:88%;width:fit-content;padding:9px 13px;border-radius:12px;margin:7px 0;line-height:1.45;overflow-wrap:anywhere}
.b.t{background:#f1f5fc}.b.a{background:#dff3e6;margin-left:auto}
.b small{display:block;font-weight:600;color:#4c5b6e;margin-bottom:1px}
.steps{display:flex;gap:6px;margin:2px 0 6px;flex-wrap:wrap}
.step{flex:1 1 120px;border-top:4px solid #d5deeb;padding-top:7px;font-size:.9rem;color:#4c5b6e}
.step.done{border-color:#2f7d4f;color:#192839}.step.now{border-color:#1364f1;color:#1364f1;font-weight:700}.step.stop{border-color:#b3331a;color:#b3331a;font-weight:700}
div[class*="st-key-open_"] button{justify-content:flex-start;text-align:left;padding:10px 14px}
div[class*="st-key-open_"] button>div{justify-content:flex-start;width:100%}
div[class*="st-key-open_"] button p{text-align:left;line-height:1.4}
.pay{background:#052761;color:#fff;border-radius:10px;padding:18px 20px}.pay .n{font-size:2.2rem;font-weight:700;margin:4px 0}
.trail{display:flex;justify-content:space-between;gap:14px;border-left:4px solid #a9c3f2;padding:3px 0 3px 12px;margin:9px 0;line-height:1.4}
.trail.in{border-color:#2f7d4f}.trail.out{border-color:#b3331a}.trail .money{white-space:nowrap}
.kpis{display:flex;flex-wrap:wrap;gap:12px 40px;margin:4px 0 10px}.kpi b{display:block;font-size:1.65rem;line-height:1.2;color:#052761;font-variant-numeric:tabular-nums}.kpi{color:#4c5b6e;font-size:.92rem}
.card{display:flex;justify-content:space-between;gap:14px;align-items:flex-start}.card h3{margin:0;padding:0;font-size:1.25rem;color:#052761}
.tag{border-radius:7px;padding:4px 10px;font-size:.85rem;font-weight:600;white-space:nowrap}.tag.ok{background:#dff3e6;color:#12532c}.tag.low{background:#ffe3b0;color:#5e3a00}.tag.off{background:#fbe0dc;color:#7d1a10}
.bar{position:relative;height:10px;border-radius:5px;background:#e3eaf5;margin:14px 0 6px}.bar i{display:block;height:100%;border-radius:5px;background:#1364f1}.bar u{position:absolute;top:-4px;width:3px;height:18px;background:#052761;border-radius:2px}
.facts{display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;font-size:.92rem;color:#4c5b6e}
.muted{color:#4c5b6e}.money{font-weight:700;font-variant-numeric:tabular-nums}
</style>""")

esc = lambda t: html.escape(str(t))


def inr(n):
    s = str(abs(int(n)))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while head:
            parts.insert(0, head[-2:])
            head = head[:-2]
        s = ",".join(parts) + "," + tail
    return "₹" + s


@st.cache_resource(show_spinner="Getting the agent ready...", ttl=3600)
def live_model():
    try:
        secrets = dict(st.secrets)
    except Exception:
        secrets = {}
    return find_model(secrets)


@st.cache_resource(ttl=86400)
def usage():
    return {"runs": 0}


S = st.session_state


def reset():
    for k in list(S.keys()):
        del S[k]
    S.view = "Trips"


def meet_agent():
    S.view = "Trips"


if "worlds" not in S:
    S.worlds, S.cases, S.runs, S.traces, S.trip = W.new_worlds(), {}, 0, [], None
worlds = S.worlds
w = worlds[S.trip or "sakleshpur16"]      # the trip that is open
ai, ai_notes = live_model()


def can_go_live():
    return ai and S.runs < LIVE_RUNS_PER_VISITOR and usage()["runs"] < LIVE_RUNS_TOTAL


def count_run():
    S.runs += 1
    usage()["runs"] += 1


def think(world, sender, chat, live):
    """Live agent first. The saved example is a backup, and the screen always says which one it is.
    Touches no session state, so several messages can be read at the same time."""
    failed = False
    if live:
        try:
            try:
                meaning = agent.understand(ai, chat)
            except Exception as e:
                meaning = None
                print("translation error:", type(e).__name__)
            r = agent.run(ai, world, sender, chat, meaning)
            r["meaning"] = meaning
            return r
        except Exception as e:
            failed = True
            print("agent error:", type(e).__name__)
    r = agent.saved(world, sender, chat)
    if r:
        return r
    why = "The AI didn't answer just now, so nothing was decided. Please try again." if failed else \
          "Live AI is off, so only the saved example messages can be read. Nothing was decided."
    return {"type": "error", "why": why}


# ---------- Header ----------
mode = f"Live AI: <b>{esc(ai['model'])}</b>" if can_go_live() else "<b>Saved example</b>, live AI is off"
st.html(f"<div class='top'><div><h1>TripReady Agent</h1><p>The AI agent that keeps every seat paid and filled until the trip leaves.</p></div><div class='mode'>{mode}</div></div>")
if "view" not in S:
    S.view = "The problem"
view = st.segmented_control("View", ["The problem", "Trips", "Your rules", "Activity"], label_visibility="collapsed", key="view") or "The problem"


def problem():
    left, right = st.columns([5, 2], gap="large", vertical_alignment="center")
    left.video(str(Path(__file__).parent / "media" / "opening.mp4"))
    with right:
        st.html("<h3 style='margin:0 0 8px;padding:0'>Friday, 6:10 PM</h3>The trip leaves in 12 hours. Everything is ready. Then the messages start.<br><br><span class='muted'>30 seconds, best with sound.</span>")
        st.button("Open the dashboard", type="primary", on_click=meet_agent, width="stretch")


def trip_banner():
    paid, need = W.paid_count(w), w["rules"]["minimum"]
    seats = ""
    for n, p in w["people"].items():
        if p["status"] == "going":
            seats += f"<span class='seat {'owes' if p['owes'] else ''}'>{esc(n)}{' owes ' + inr(p['owes']) if p['owes'] else ''}</span>"
    for l in w["links"]:
        if l["status"] == "sent" and l["kind"] == "seat":
            seats += f"<span class='seat hold'>{esc(l['person'])}, link sent</span>"
    seats += "<span class='seat open'>Open seat</span>" * max(0, W.open_seats(w))
    gap = need - paid
    state = "Called off" if w["off"] else "Safe to run" if gap <= 0 else f"{gap} more needed to run"
    st.html(f"<div class='trip'><div class='row'><span class='n'>{esc(w['trip']['name'])}</span><span class='n'>{paid} paid, minimum {need}</span></div>"
            f"<div class='row s'><span>Leaves {w['trip']['leaves']}</span><span>{state}</span></div><div class='seats'>{seats}</div></div>")


def step_text(s):
    n, a = s["person"], inr(s["amount"])
    k = s["kind"]
    if k == "move_date":
        return f"Move {n} to {w['trip']['next_date']}", "No money moves"
    if k == "offer_seat":
        return f"Offer {n} " + (f"{s['seat_of']}'s seat" if s["seat_of"] else "an open seat"), f"{a} payment link"
    if k == "ask_balance":
        return f"Ask {n} for the balance", f"{a} payment link"
    if k == "refund":
        if s["wait_for"]:
            return f"Refund {n}" if s["pay_to"] == n else f"Refund {s['pay_to']} for {n}'s seat", f"{a}, only after {s['wait_for']} pays"
        return f"Take {n} off the trip", f"{a} refund to {s['pay_to']}" if s["amount"] else "No refund under your policy"
    return f"You reply to {n}", "The agent stops here"


def reply_after(steps, deadline):
    out = []
    for s in steps:
        n = s["person"]
        if s["kind"] == "move_date":
            out.append(f"{n} is moved to {w['trip']['next_date']}.")
        elif s["kind"] == "refund" and s["wait_for"]:
            out.append(f"{s['wait_for']} has a payment link for {n}'s seat until {deadline}. Once it's paid, {inr(s['amount'])} goes back to {s['pay_to']}.")
        elif s["kind"] == "refund":
            out.append(f"{n} is off the trip. " + (f"{inr(s['amount'])} goes back to {s['pay_to']}." if s["amount"] else "There is no refund this close to the trip."))
        elif s["kind"] == "handover":
            out.append("The organiser will reply to you personally.")
    return " ".join(out)


def refund_key(base, s):
    return f"{base}_r_{s['person']}_{bool(s['wait_for'])}"


def show_plan(sender, case, key):
    r = case["result"]
    with st.container(border=True):
        st.subheader("The agent's plan")
        if not r["live"]:
            st.caption("From the saved example, not live AI.")
        show_meaning(r)
        if r["understood"]:
            st.html("<b>What it understood</b><br>" + "<br>".join(esc(u) for u in r["understood"]))
        st.html("<b>What it suggests</b>")
        base = f"{w['trip']['id']}_{key}_{case['n']}"
        # Read the ticks first: dropping one step can change the money in another.
        ticked = [S.get(f"{base}_k{i}", True) for i in range(len(r["steps"]))]
        kept = [dict(s) for s, on in zip(r["steps"], ticked) if on]
        leaving = {s["person"] for s in kept if s["kind"] == "refund"}
        for s in kept:
            if s["seat_of"] not in leaving:
                s["seat_of"] = None
        kept = W.price_steps(w, kept)
        changed_fee = None
        for s in kept:
            field = refund_key(base, s)
            if s["kind"] == "refund" and field in S and S[field] != -s["amount"]:
                s["set_amount"] = S[field]
                if s["wait_for"]:
                    changed_fee = w["trip"]["price"] - S[field]
        rule_amount = {s["person"]: -s["amount"] for s in kept if s["kind"] == "refund"}
        kept = W.price_steps(w, kept)
        now = {(s["kind"], s["person"]): s for s in kept}
        for i, s in enumerate(r["steps"]):
            title, money = step_text(now.get((s["kind"], s["person"]), s))
            st.checkbox(f"**{title}**  \n{money}", value=True, key=f"{base}_k{i}", help=s["why"] or None)
        with st.expander("Change the refund or deadline"):
            deadline = st.selectbox("Payment links close at", [d for d, _ in w["deadlines"]], key=f"{base}_d")
            for s in kept:
                if s["kind"] == "refund":
                    st.number_input(f"Refund for {s['person']}'s seat (₹)", 0, w["people"][s["person"]]["paid"], rule_amount[s["person"]], 100, key=refund_key(base, s))
        if not kept:
            st.html("<span class='muted'>No steps selected.</span>")
        low, high = W.forecast(w, kept)
        if any(s["kind"] != "handover" for s in kept):
            need = w["rules"]["minimum"]
            if any(s["kind"] in ("offer_seat", "ask_balance") for s in kept) and w["waiting"]:
                st.caption("If someone misses the deadline, their seat is offered to the next person waiting. Money already paid goes back, minus the change fee, once the seat is filled.")
            st.html(f"<b>Paid people:</b> {W.paid_count(w)} now, {low} if nobody new pays, {high} if everyone does. You need {need}.")
        st.html(f"<b>Why</b><br>{esc(r['reason'])}" + (f"<br><br><b>Least sure about</b><br>{esc(r['unsure'])}" if r["unsure"] else ""))
        # Another approved plan may have changed the trip since this one was made. Then the agent plans again by itself.
        if W.check_plan(w, r["steps"])[1] and case.get("replanned") != case["n"]:
            case["replanned"] = case["n"] + 1
            st.warning("The trip changed after this plan was made, so the agent is planning again.")
            ask_agent(sender, case, case["chat"])
        stale = W.check_plan(w, kept)[1] if kept else []
        if stale:
            st.warning("This can't go ahead as it is. " + " ".join(stale))
        a, b = st.columns(2)
        if a.button("Approve plan", type="primary", width="stretch", disabled=not kept or bool(stale), key=f"{base}_ok"):
            before = len(w["links"])
            done = W.apply_plan(w, kept, deadline)
            case["links"] = list(range(before, len(w["links"])))
            w["log"].append(f"Organiser approved the plan for {sender}" + (f", removing {len(r['steps']) - len(kept)} step(s)." if len(kept) < len(r["steps"]) else "."))
            msg = reply_after(done, deadline)
            if msg:
                case["chat"].append(("agent", msg))
            elif any(s["kind"] == "ask_balance" for s in done):
                case["chat"].append(("agent", f"Here is your payment link. Please pay by {deadline} to keep the seat."))
            case["result"], case["done"], case["fee"] = None, True, changed_fee
            st.rerun()
        if b.button("Reject", width="stretch", key=f"{base}_no"):
            w["log"].append(f"Organiser rejected the plan for {sender}. Nothing was sent.")
            case["result"], case["done"], case["rejected"] = None, True, True
            st.rerun()
        show_trace(r)


def show_meaning(r):
    m = r.get("meaning")
    if m and m["language"].lower() != "english":
        st.html(f"<b>The last message in English</b><br>{esc(m['english'])}")


def show_trace(r):
    if r.get("trace"):
        with st.expander("What the agent checked"):
            for label, data in r["trace"]:
                st.html(f"<b>{esc(label)}</b>")
                st.json(data, expanded=False)
            if r["tokens"]:
                st.caption(f"{r['tokens']} AI tokens used for this step.")


STEPS = ["Message arrives", "Understand it", "Check the facts", "Make a plan", "You decide", "Money moves"]


def show_steps(now, stopped=False):
    """The same journey for every message. now = index of the current step, 6 when finished."""
    st.html("<div class='steps'>" + "".join(
        f"<div class='step {'done' if i < now else 'stop' if i == now and stopped else 'now' if i == now else ''}'>{'You said no' if i == now and stopped else name}</div>"
        for i, name in enumerate(STEPS)) + "</div>")


def step_of(case):
    r = case["result"]
    if r:
        return 1 if r["type"] == "ask" else 4
    if case.get("rejected"):
        return 4
    if case["done"]:
        return 5 if any(w["links"][i]["status"] == "sent" for i in case.get("links", [])) else 6
    return 0


def status_of(case):
    if case.get("rejected"):
        return "You said no"
    return {0: "New", 1: "Agent asked, waiting for reply", 4: "Plan ready for you", 5: "Waiting for payment", 6: "Done"}[step_of(case)]


def get_case(key):
    return S.cases.setdefault(f"{w['trip']['id']}/{key}", {"past": [], "chat": [], "result": None, "done": False, "n": 0})


def ask_agent(sender, case, chat):
    live = bool(can_go_live())
    if live:
        count_run()
    with st.spinner("TripReady is reading the message and checking the facts..."):
        r = think(w, sender, chat, live)
    if r["type"] == "error":
        st.error(r["why"])
        return
    keep_result(sender, case, chat, r)
    st.rerun()


def keep_result(sender, case, chat, r):
    if case["done"]:
        case["past"] += case["chat"]
    if r["type"] == "ask":
        chat = chat + [("agent", r["question"])]
    case.update(chat=chat, result=r, done=False, fee=None, rejected=False, n=case["n"] + 1)
    S.traces.append((f"{sender}, {w['trip']['name']}", r))


def read_new_messages():
    """The agent starts as soon as messages arrive. Nobody has to press a button."""
    if not w["rules"]["on"] or w["off"]:
        return
    new = [m for m in w["messages"] if not get_case(m)["chat"] and not get_case(m).get("tried")]
    if not new:
        return
    live = []
    for _ in new:
        live.append(bool(can_go_live()))
        if live[-1]:
            count_run()
    with st.spinner(f"TripReady is reading {len(new)} new message{'s' if len(new) > 1 else ''}..."):
        with ThreadPoolExecutor(4) as pool:
            jobs = [pool.submit(think, w, m, [("traveller", agent.SAMPLES[m])], go) for m, go in zip(new, live)]
            results = [j.result() for j in jobs]
    for m, r in zip(new, results):
        case = get_case(m)
        case["tried"] = True
        if r["type"] != "error":
            keep_result(m, case, [("traveller", agent.SAMPLES[m])], r)
    st.rerun()


def open_item(name):
    S.open = name


def show_section(name):
    """Opens a section from code. A fresh widget key stops the browser's old choice from coming back."""
    S.section, S.section_key = name, S.get("section_key", 0) + 1


def go_trip(id, tab="Overview", item=None):
    S.trip = id
    show_section(tab)
    S.open = item or next(iter(worlds[id]["messages"]), "own") if id else None


def messages_left(t):
    """How many messages still need the organiser."""
    if t["off"]:
        return 0 if t["off"]["done"] else 1
    n = 0
    for m in t["messages"]:
        c = S.cases.get(f"{t['trip']['id']}/{m}")
        n += not (c and c["done"])
    return n


def tag_of(t):
    if t["off"]:
        return ("off", "Called off, settled" if t["off"]["done"] else "Called off")
    gap = t["rules"]["minimum"] - W.paid_count(t)
    return ("ok", "Safe to run") if gap <= 0 else ("low", f"{gap} more needed")


def kpis(items):
    st.html("<div class='kpis'>" + "".join(f"<div class='kpi'><b>{v}</b>{k}</div>" for k, v in items) + "</div>")


def waiting_refunds(t):
    return sum(r["amount"] for r in t["refunds"] if r["status"] == "locked")


def trips():
    if S.trip:
        trip_page()
        return
    every = list(worlds.values())
    st.html("<h3 style='margin:4px 0 6px;padding:0;color:#052761'>Your trips, Friday 15 January</h3>")
    kpis([("held for trips", inr(sum(t["held"] for t in every))), ("still to collect", inr(sum(W.owed(t) for t in every if not t["off"]))),
          ("refunds waiting", inr(sum(waiting_refunds(t) for t in every))), ("trips need you", sum(messages_left(t) > 0 for t in every))])
    cells = st.columns(2, gap="medium") + st.columns(2, gap="medium")
    for cell, t in zip(cells, every):
        info, paid, need = t["trip"], W.paid_count(t), t["rules"]["minimum"]
        kind, label = tag_of(t)
        new = messages_left(t)
        same = ". Same camp, second date" if any(x["next_world"] is t for x in every) else ""
        with cell.container(border=True):
            if t["off"]:
                done = t["off"]["done"]
                middle = ("<p style='margin:14px 0 6px'>" + ("Everyone has their new date, credit or refund." if done else f"{len(t['off']['replies'])} travellers replied. Each wants a new date, a credit or a refund.") + "</p>")
                facts = [f"{inr(t['held'])} held", "Settled" if done else "Needs your approval"]
            else:
                middle = f"<div class='bar'><i style='width:{100 * paid / info['seats']:.0f}%'></i><u style='left:{100 * need / info['seats']:.0f}%'></u></div>"
                facts = [f"{paid} paid of {info['seats']} seats, minimum {need}", f"{inr(W.owed(t))} to collect" if W.owed(t) else f"{inr(t['held'])} held"]
            st.html(f"<div class='card'><div><h3>{esc(info['name'])}</h3><span class='muted'>{info['date']}, {'was due to leave tomorrow' if t['off'] else 'leaves tomorrow' if info['days_left'] == 1 else 'in ' + str(info['days_left']) + ' days'}{same}</span></div>"
                    f"<span class='tag {kind}'>{label}</span></div>{middle}<div class='facts'><span>{facts[0]}</span><span>{facts[1]}</span></div>")
            text = "Open trip" if not new else "Review the replies" if t["off"] else f"Open trip, {new} new message{'s' if new > 1 else ''}"
            st.button(text, key=f"trip_{info['id']}", width="stretch", type="primary" if new else "secondary", on_click=go_trip,
                      args=(info["id"], "Messages" if t["off"] and new else "Overview"))


@st.dialog("Cancel this trip?")
def cancel_dialog():
    n = W.going_count(w) + sum(r["status"] == "locked" for r in w["refunds"])
    st.html(f"<b>{esc(w['trip']['name'])}, {w['trip']['date']}</b><br><br>{n} travellers will be asked to choose a new date, a credit or a full refund.<br>"
            f"You hold <b>{inr(w['held'])}</b> for this trip. That is the most you may have to return.<br><br>Open payment links will close. No refund starts until you approve it.")
    a, b = st.columns(2)
    if a.button("Yes, cancel the trip", type="primary", width="stretch"):
        W.call_off(w)
        for k in [k for k in S.cases if k.startswith(w["trip"]["id"] + "/")]:
            del S.cases[k]
        show_section("Messages")
        st.rerun()
    if b.button("Keep the trip", width="stretch"):
        st.rerun()




def trip_page():
    a, b, c = st.columns([2, 6, 2], vertical_alignment="center")
    a.button("← All trips", on_click=go_trip, args=(None,), width="stretch")
    if not w["off"] and c.button("Cancel trip", width="stretch"):
        cancel_dialog()
    if not (w["off"] and w["off"]["done"]):
        trip_banner()
    S.setdefault("section", "Overview")
    read_new_messages()
    tab = st.segmented_control("Trip section", ["Overview", "Messages", "Travellers", "Money"], label_visibility="collapsed", key=f"section_{S.get('section_key', 0)}", default=S.section,
                               format_func=lambda x: f"Messages ({messages_left(w)})" if x == "Messages" and messages_left(w) and not w["off"] else x) or "Overview"
    {"Overview": overview, "Messages": messages, "Travellers": travellers, "Money": lambda: payments(alone=True)}[tab]()


def overview():
    left, right = st.columns([5, 6], gap="large")
    paid, need, info = W.paid_count(w), w["rules"]["minimum"], w["trip"]
    with left:
        st.subheader("Where the trip stands")
        lines = []
        if w["off"]:
            lines.append("The trip is called off. " + ("Every traveller is settled." if w["off"]["done"] else f"{len(w['off']['replies'])} travellers have replied and are waiting for you."))
        else:
            lines.append(f"{paid} people have paid in full. " + ("That is enough to run the trip." if paid >= need else f"You need {need}, so the trip is {need - paid} short."))
            lines += [f"{n} still owes {inr(p['owes'])}." for n, p in w["people"].items() if p["owes"] and p["status"] == "going"]
            lines += [f"{l['person']} has a {inr(l['amount'])} link open until {l['deadline']}." for l in w["links"] if l["status"] == "sent"]
            if W.open_seats(w) > 0:
                lines.append(f"{W.open_seats(w)} seat{'s are' if W.open_seats(w) > 1 else ' is'} open" + (f", and {' and '.join(w['waiting'])} {'are' if len(w['waiting']) > 1 else 'is'} waiting." if w["waiting"] else "."))
        st.html("<br>".join(esc(x) for x in lines))
        kpis([("held for this trip", inr(w["held"])), ("still to collect", inr(0 if w["off"] else W.owed(w))), ("refunds waiting", inr(waiting_refunds(w)))])
    with right:
        st.subheader("Needs you")
        if w["off"]:
            if not w["off"]["done"]:
                st.html(f"<b>{len(w['off']['replies'])} replies to approve</b><br>Everyone wants a new date, a credit or a refund.")
                st.button("Review the replies", type="primary", on_click=go_trip, args=(info["id"], "Messages"))
            else:
                st.html("<span class='muted'>Nothing. This trip is settled.</span>")
            return
        todo = sorted((m for m in w["messages"] if not get_case(m)["done"]), key=lambda m: step_of(get_case(m)) != 4)
        for m in todo:
            r = get_case(m)["result"]
            if r and r["type"] == "plan":
                label, text = "Plan ready", "; ".join(step_text(x)[0] for x in r["steps"])
            elif r:
                label, text = "Waiting for a reply", "The agent asked: " + r["question"]
            else:
                label, text = "New message", agent.SAMPLES[m]
            x, y = st.columns([5, 2], vertical_alignment="center")
            x.html(f"<b>{esc(m)}: {label}</b><br><span class='muted'>{esc(text)}</span>")
            y.button("Review" if label == "Plan ready" else "Open", key=f"need_{m}", width="stretch", type="primary" if label == "Plan ready" else "secondary",
                     on_click=go_trip, args=(info["id"], "Messages", m))
        if not todo:
            st.html("<span class='muted'>Nothing is waiting. The agent reads new messages as they arrive.</span>")


def travellers():
    names = {"going": "Going", "moved": "New date", "left": "Off the trip", "out": "Seat released", "credit": "Keeps a credit"}
    left, right = st.columns([6, 5], gap="large")
    with left:
        st.dataframe([{"Traveller": n, "Paid by": p["payer"], "Paid": inr(p["paid"]), "Owes": inr(p["owes"]) if p["owes"] else "", "Status": names[p["status"]]} for n, p in w["people"].items()],
                     hide_index=True, width="stretch", height=min(38 + 35 * len(w["people"]), 520))
        if w["waiting"]:
            st.html("<b>Waiting for a seat:</b> " + esc(", ".join(w["waiting"])))
    with right:
        if w["off"]:
            st.html("<span class='muted'>The trip is called off. Refunds are approved together under Messages.</span>")
            return
        st.subheader("Change one booking")
        going = [n for n, p in w["people"].items() if p["status"] == "going"]
        who = st.selectbox("Traveller", going, key=f"who_{w['trip']['id']}")
        owes = w["people"][who]["owes"]
        action = st.radio("What do you want to do?", ["Ask for the balance"] if owes else ["Refund", "Move to the next date"], key=f"act_{who}")
        steps = [{"kind": {"Refund": "refund", "Move to the next date": "move_date"}.get(action, "ask_balance"), "person": who, "why": ""}]
        if action == "Refund" and w["waiting"] and st.checkbox(f"Offer the seat to {w['waiting'][0]} first", value=True):
            steps.append({"kind": "offer_seat", "person": w["waiting"][0], "seat_of": who, "why": ""})
        steps, errors = W.check_plan(w, steps)
        for s in steps:
            title, money = step_text(s)
            st.html(f"<b>{esc(title)}</b><br>{esc(money)}")
        for e in errors:
            st.warning(e)
        if st.button("Confirm", type="primary", disabled=bool(errors) or not steps):
            W.apply_plan(w, steps)
            w["log"].append(f"Organiser changed {who}'s booking directly.")
            show_section("Money")
            st.rerun()


def messages():
    if w["off"]:
        off = w["off"]
        show_steps(0 if not off["rows"] else 6 if off["done"] else 1 if any(r["Choice"] == "Unclear" for r in off["rows"]) else 4)
        called_off()
        return
    if S.get("open") not in w["messages"] + ["own"]:
        S.open = next(iter(w["messages"]), "own")
    menu, body = st.columns([3, 10], gap="medium")
    with menu:
        items = [(n, n, agent.SAMPLES[n], status_of(get_case(n))) for n in w["messages"]]
        items.append(("own", "Demo: be a traveller", "Send any message you like", ""))
        for key, title, preview, status in items:
            short = preview if len(preview) < 34 else preview[:31].rsplit(" ", 1)[0].rstrip(".,") + "..."
            st.button(f"**{title}**  \n{short}" + (f"  \n*{status}*" if status else ""), key=f"open_{key}", width="stretch",
                      type="primary" if S.open == key else "secondary", on_click=open_item, args=(key,))
    with body:
        conversation()


def conversation():
    own = S.open == "own"
    if own:
        names = [n for n, p in w["people"].items() if p["status"] == "going"]
        S.own_sender = S.get("own_sender") if S.get("own_sender") in names else "Nikhil" if "Nikhil" in names else names[0]
    sender = S.own_sender if own else S.open
    key = f"own_{sender}" if own else sender
    case = get_case(key)
    show_steps(step_of(case), case.get("rejected", False))
    left, right = st.columns([5, 6], gap="medium")
    with left:
        if own:
            st.selectbox("Who is writing?", names, key="own_sender")
        waiting = not own and not case["chat"]
        bubbles = case["past"] + case["chat"] + ([("traveller", agent.SAMPLES[sender])] if waiting else [])
        st.html("".join(f"<div class='b {'t' if r == 'traveller' else 'a'}'><small>{esc(sender) if r == 'traveller' else 'TripReady'}</small>{esc(t)}</div>" for r, t in bubbles) or
                "<span class='muted'>Change this to anything a traveller might write. There is no prepared answer for it.</span>")
        if not w["rules"]["on"]:
            st.warning("The agent is paused. Turn it on in Your rules.")
        elif waiting:
            if st.button("Try again"):
                ask_agent(sender, case, [("traveller", agent.SAMPLES[sender])])
        elif not case["result"] or case["result"]["type"] == "ask":
            asking = bool(case["result"])
            default = ""
            if asking:      # a reply that fits the question, ready to send or edit
                first = sum(r == "agent" for r, _ in case["chat"]) == 1
                default = agent.SAMPLE_REPLY if key == "Rohan" and first and not case["past"] else case["result"].get("example_reply") or "Next date nahi chahiye, refund kar do please"
            if own and not case["past"] and not case["chat"]:      # real text, ready to send or change
                when = "Kal" if w["trip"]["days_left"] == 1 else w["trip"]["date"].split(" ", 1)[1] + " ko"
                default = f"{when} aana nahi ho payega. Mera cousin Arjun meri jagah aa sakta hai?"
            count = len(case["past"]) + len(case["chat"])
            with st.expander(f"Demo: play {sender}'s part", expanded=asking or own, icon="🎭"):
                st.caption(f"In real life, {sender} types this on WhatsApp and the agent picks it up." + (" A message is ready. Send it, or edit it first." if default else ""))
                with st.form(f"f_{key}_{count}", border=False):
                    text = st.text_area(f"{sender}'s message", default, max_chars=600, height=100, key=f"t_{key}_{count}",
                                        placeholder=f"Type what {sender} would write")
                    go = st.form_submit_button(f"Send as {sender}")
                if go and not text.strip():
                    st.warning("The box is empty. Type a message first.")
                if go and text.strip():
                    ask_agent(sender, case, ([] if case["done"] else case["chat"]) + [("traveller", text.strip())])
    with right:
        r = case["result"]
        if r and r["type"] == "plan":
            show_plan(sender, case, key)
        elif r and r["type"] == "ask":
            with st.container(border=True):
                st.subheader("The agent is waiting for a reply")
                st.html("Something important wasn't clear, so it asked on its own instead of guessing. You don't need to do anything. It will plan as soon as the reply arrives.")
                show_meaning(r)
                show_trace(r)
        elif case.get("rejected"):
            st.info("You said no to this plan. No message, link or refund was sent.")
        elif not case["done"]:
            st.html("<div style='padding-top:8px'><b>Every message takes the same path</b><br><br>The agent works out what the traveller wants. It checks the booking, payments and your rules. "
                    "Then it either asks one question or suggests a plan.<br><br>No link, refund or date change goes out until you approve.</div>")
        if case.get("fee") is not None:
            with st.container(border=True):
                st.html(f"<b>You used a {inr(case['fee'])} change fee instead of {inr(w['rules']['fee'])}.</b><br>Should the agent suggest this next time?")
                y, n = st.columns(2)
                if y.button("Use it next time", width="stretch"):
                    for t in worlds.values():
                        t["rules"]["fee"] = case["fee"]
                    w["log"].append(f"Organiser changed the change fee to Rs {case['fee']}.")
                    case["fee"] = None
                    st.rerun()
                if n.button("Only this once", width="stretch"):
                    case["fee"] = None
                    st.rerun()
        payments()


@st.dialog("Payment page")
def checkout(i):
    """What the traveller sees after opening the link."""
    l = w["links"][i]
    what = "Remaining balance" if l["kind"] == "balance" else f"{l['seat_of']}'s seat" if l["seat_of"] else "One seat"
    st.html(f"<div class='pay'><div>{esc(w['trip']['name'])}</div><div class='n'>{inr(l['amount'])}</div><div>{esc(what)}, for {esc(l['person'])}. Open until {l['deadline']}.</div></div>")
    st.radio("Pay with", ["UPI", "Card", "Netbanking"], horizontal=True, key=f"method{i}")
    if st.button(f"Pay {inr(l['amount'])}", type="primary", width="stretch", key=f"pay{i}"):
        W.pay(w, i)
        st.rerun()
    st.caption("Demo page. In a real version, this is Razorpay's payment page. No money moves here.")


def money_trail():
    rows = ""
    for e in w["razorpay"]:
        paid = e["feature"] == "Payment received"
        amount = f"+ {inr(e['amount'])}" if paid else f"− {inr(e['amount'])}" if e["amount"] < 0 else inr(e["amount"]) if e["amount"] else ""
        rows += (f"<div class='trail {'in' if paid else 'out' if e['amount'] < 0 else ''}'><div><b>{esc(e['text'])}</b><br><span class='muted'>Razorpay {esc(e['feature'])}</span></div>"
                 f"<div class='money'>{amount}</div></div>")
    st.html(rows)


def payments(alone=False):
    if not w["razorpay"] and not w["refunds"]:
        if alone:
            st.html(f"<b>{inr(w['held'])}</b> is held for this trip.<br><span class='muted'>No new links, payments or refunds yet. They will appear here once you approve a plan.</span>")
        return
    with st.container(border=True):
        st.subheader("Money, through Razorpay")
        st.caption("Simulated. No real links, payments or refunds.")
        for i, l in enumerate(w["links"]):
            if l["status"] == "sent":
                st.html(f"<b>{esc(l['person'])}</b> has a {inr(l['amount'])} link, open until {l['deadline']}")
                a, b = st.columns(2)
                if a.button(f"Open {l['person']}'s link", key=f"p{i}", width="stretch", type="primary"):
                    checkout(i)
                if b.button("Deadline passes", key=f"m{i}", width="stretch"):
                    W.miss(w, i)
                    st.rerun()
        for r in w["refunds"]:
            if r["status"] == "locked":
                st.html(f"🔒 <b>{inr(r['amount'])} refund to {esc(r['to'])}</b> is locked until {esc(r['seat_of'])}'s seat is paid for")
            elif r["status"] == "none":
                st.html(f"<b>No refund for {esc(r['seat_of'])}'s seat</b> under your policy. Please message {esc(r['to'])} yourself.")
        if w["razorpay"]:
            st.html("<b>Money trail</b>")
            money_trail()
            calls = [e for e in w["razorpay"] if e["call"]]
            with st.expander("What Razorpay would send and receive"):
                for e in calls:
                    st.html(f"<b>{esc(e['call'])}</b><br>{esc(e['text'])}")
                    if e["body"]:
                        st.json(e["body"], expanded=False)
        if not w["off"] and not any(l["status"] == "sent" for l in w["links"]):
            got = sum(e["amount"] for e in w["razorpay"] if e["feature"] == "Payment received")
            back = sum(-e["amount"] for e in w["razorpay"] if e["feature"] == "Refunds")
            paid, need = W.paid_count(w), w["rules"]["minimum"]
            line = f"{paid} people have paid. {inr(got)} came in and {inr(back)} is going back."
            (st.success if paid >= need else st.warning)(("The trip can run. " if paid >= need else f"The trip is still {need - paid} short, so you decide if it runs. ") + line)


def called_off():
    o, info = w["off"], w["trip"]
    if o["done"]:
        rows = o["rows"]
    st.html(f"<h3 style='margin:8px 0 4px'>{len(o['replies'])} travellers have replied</h3><span class='muted'>The trip is called off. Everyone could choose a new date, a credit or a full refund. Unclear replies wait for an answer.</span>")
    if not o["rows"]:
        pairs = [(n, t) for n, t, _ in o["replies"]]
        if not w["rules"]["on"]:
            st.warning("The agent is paused. Turn it on in Your rules.")
            st.dataframe([{"Traveller": n, "Reply": t} for n, t in pairs], hide_index=True, width="stretch", height=320)
            return
        picks, o["live"] = [c for _, _, c in o["replies"]], False
        if can_go_live():
            count_run()
            with st.spinner(f"TripReady is reading {len(pairs)} replies..."):
                try:
                    picks, o["live"] = agent.sort_replies(ai, pairs), True
                except Exception as e:
                    print("sort error:", type(e).__name__)
        o["rows"] = [{"Traveller": n, "Reply": t, "Choice": c} for (n, t), c in zip(pairs, picks)]
        st.rerun()
    st.caption("Sorted by live AI." if o["live"] else "From the saved example, not live AI.")
    if o["done"]:
        st.dataframe(rows, hide_index=True, width="stretch", height=420)
    else:
        rows = st.data_editor(o["rows"], hide_index=True, width="stretch", height=420, disabled=["Traveller", "Reply"], key=f"ed_{info['id']}_{o['v']}",
                              column_config={"Choice": st.column_config.SelectboxColumn("Choice (you can change it)", options=W.CHOICES, required=True)})
    c = {k: sum(r["Choice"] == k for r in rows) for k in W.CHOICES}
    back = sum(w["people"][r["Traveller"]]["paid"] for r in rows if r["Choice"] == "Refund")
    total = sum(w["people"][r["Traveller"]]["paid"] for r in rows)
    st.html(f"<b>{c['New date']}</b> move date, <b>{c['Credit']}</b> keep a credit, <b>{c['Refund']}</b> get a refund. Money going back: <b>{inr(back)}</b> of {inr(total)}.")
    if o["done"]:
        st.success(f"Approved. {c['Refund']} refunds started through Razorpay and {c['New date'] + c['Credit']} travellers stay with you. Simulated.")
        return
    unclear = [r["Traveller"] for r in rows if r["Choice"] == "Unclear"]
    if unclear:
        st.warning(f"{', '.join(unclear)} didn't clearly choose, so the agent has asked again. You can approve once the answer arrives.")
        if st.button(f"Demo: {unclear[0] if len(unclear) == 1 else 'they'} repl{'ies' if len(unclear) == 1 else 'y'}", icon="🎭"):
            answer = {"Refund": "Refund kar do", "Credit": "Credit is fine", "New date": "New date please"}
            real = {n: ch if ch != "Unclear" else "Refund" for n, _, ch in o["replies"]}
            o["rows"] = [{**r, "Choice": real[r["Traveller"]], "Reply": r["Reply"] + " / Asked again: " + answer[real[r["Traveller"]]]} if r["Choice"] == "Unclear" else r for r in rows]
            o["v"] += 1
            st.rerun()
    if st.button("Approve all", type="primary", disabled=bool(unclear)):
        W.settle(w, rows)
        st.rerun()


def rules():
    a, b = st.columns(2, gap="large")
    with a:
        st.subheader("For all trips")
        on = st.toggle("The agent can read messages", w["rules"]["on"])
        fee = st.number_input("Change fee when a seat is refilled (₹)", 0, 4000, w["rules"]["fee"], 100)
        for t in worlds.values():
            t["rules"].update(on=on, fee=fee)
        st.subheader("Fully paid people needed")
        for t in worlds.values():
            if not t["off"]:
                t["rules"]["minimum"] = st.number_input(f"{t['trip']['name']}, {t['trip']['date']}", 1, t["trip"]["seats"], t["rules"]["minimum"], key=f"min_{t['trip']['id']}")
        st.html("<b>Your refund policy when a seat isn't refilled</b><br>7 days or more before: 50%<br>3 to 6 days before: 25%<br>Less than 3 days before: no refund")
    with b:
        st.subheader("The agent's limits")
        st.html("<b>It can</b><br>Read messages, look up bookings, ask up to two questions and suggest a plan.<br><br>"
                "<b>It can't</b><br>Send a payment link, move a date or refund anyone without your approval.<br>Choose an amount. Fixed rules calculate all money.<br>Refund someone who didn't pay. Money returns to the original payer.<br><br>"
                "<b>It hands over to you</b><br>Emergencies, disputes and anything it can't solve safely.")


def activity():
    st.subheader("What happened")
    log = [(t["trip"], line) for t in worlds.values() for line in t["log"]]
    if not log:
        st.html("<span class='muted'>Nothing yet. Approved plans, payments and refunds will be listed here.</span>")
    for t in worlds.values():
        if t["log"]:
            st.html(f"<b>{esc(t['trip']['name'])}, {t['trip']['date']}</b><br>" + "<br>".join(esc(x.replace("Rs ", "₹")) for x in t["log"]))
    if S.traces:
        st.subheader("How the agent worked")
        for sender, r in reversed(S.traces):
            st.html(f"<b>{esc(sender)}</b>: {'asked a question' if r['type'] == 'ask' else 'suggested ' + str(len(r['steps'])) + ' step(s)'}, {'live AI' if r['live'] else 'saved example'}")
            show_trace(r)


{"The problem": problem, "Trips": trips, "Your rules": rules, "Activity": activity}[view]()

st.divider()
x, y = st.columns([4, 1])
x.caption("Prototype. Travellers, trips and payments are made up. No real money or messages move. Not a Razorpay product.")
y.button("Start again", on_click=reset, width="stretch")
