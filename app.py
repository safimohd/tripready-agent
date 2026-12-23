"""TripReady Agent: keeps every seat paid and filled until the trip leaves."""
import html
from pathlib import Path

import streamlit as st

from engine import agent, world as W
from engine.ai import find_model

st.set_page_config(page_title="TripReady Agent", page_icon="🏕️", layout="wide")

LIVE_RUNS_PER_VISITOR = 25
LIVE_RUNS_TOTAL = 400      # protects the AI key if the link travels

st.html("""<style>
.block-container{max-width:1120px;padding-top:4.6rem}
.top{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap;margin-bottom:4px}
.top h1{font-size:2rem;line-height:1.1;margin:0;padding:0;color:#2f2f73;letter-spacing:-.02em}
.top p{margin:6px 0 0;color:#55556e}
.mode{font-size:.85rem;color:#55556e}.mode b{color:#1d1d33}
.trip{background:#2f2f73;color:#fff;border-radius:14px;padding:18px 22px;margin:4px 0 8px}
.trip .row{display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap;align-items:baseline}
.trip .n{font-size:1.5rem;font-weight:700}.trip .s{color:#d5d5ee}
.seats{display:flex;flex-wrap:wrap;gap:7px;margin-top:14px}
.seat{border-radius:7px;padding:5px 11px;font-size:.88rem;font-weight:600;background:#dff3e6;color:#12532c}
.seat.owes{background:#ffe3b0;color:#5e3a00}.seat.hold{background:transparent;color:#fff;border:1.5px dashed #b9b9e6;padding:3.5px 9.5px}
.seat.open{background:#46468c;color:#e3e3f6}
.b{max-width:88%;width:fit-content;padding:9px 13px;border-radius:12px;margin:7px 0;line-height:1.45;overflow-wrap:anywhere}
.b.t{background:#f1f1f8}.b.a{background:#dff3e6;margin-left:auto}
.b small{display:block;font-weight:600;color:#55556e;margin-bottom:1px}
.muted{color:#55556e}.money{font-weight:700;font-variant-numeric:tabular-nums}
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
    S.view = "Friday evening"


def meet_agent():
    S.view = "Friday evening"


if "w" not in S:
    S.w, S.cases, S.runs, S.traces, S.off = W.new_world(), {}, 0, [], None
w = S.w
ai, ai_notes = live_model()


def can_go_live():
    return ai and S.runs < LIVE_RUNS_PER_VISITOR and usage()["runs"] < LIVE_RUNS_TOTAL


def count_run():
    S.runs += 1
    usage()["runs"] += 1


def think(sender, chat):
    """Live agent first. The saved example is a backup, and the screen always says which one it is."""
    failed = False
    if can_go_live():
        count_run()
        try:
            try:
                meaning = agent.understand(ai, chat)
            except Exception as e:
                meaning = None
                print("translation error:", type(e).__name__)
            r = agent.run(ai, w, sender, chat, meaning)
            r["meaning"] = meaning
            return r
        except Exception as e:
            failed = True
            print("agent error:", type(e).__name__)
    r = agent.saved(w, sender, chat)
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
view = st.segmented_control("View", ["The problem", "Friday evening", "Trip called off", "Your rules", "Activity"], label_visibility="collapsed", key="view") or "The problem"


def problem():
    left, right = st.columns([5, 2], gap="large", vertical_alignment="center")
    left.video(str(Path(__file__).parent / "media" / "opening.mp4"))
    with right:
        st.html("<h3 style='margin:0 0 8px;padding:0'>Friday, 6:10 PM</h3>The trip leaves in 12 hours. Everything is ready. Then the messages start.<br><br><span class='muted'>30 seconds, best with sound.</span>")
        st.button("Meet the agent", type="primary", on_click=meet_agent, width="stretch")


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
    state = "Safe to run" if gap <= 0 else f"{gap} more needed to run"
    st.html(f"<div class='trip'><div class='row'><span class='n'>{W.TRIP['name']}</span><span class='n'>{paid} paid, minimum {need}</span></div>"
            f"<div class='row s'><span>Leaves {W.TRIP['leaves']}</span><span>{state}</span></div><div class='seats'>{seats}</div></div>")


def step_text(s):
    n, a = s["person"], inr(s["amount"])
    k = s["kind"]
    if k == "move_date":
        return f"Move {n} to {W.NEXT_DATE}", "No money moves"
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
            out.append(f"{n} is moved to {W.NEXT_DATE}.")
        elif s["kind"] == "refund" and s["wait_for"]:
            out.append(f"{s['wait_for']} has a payment link for {n}'s seat until {deadline}. Once it's paid, {inr(s['amount'])} goes back to {s['pay_to']}.")
        elif s["kind"] == "refund":
            out.append(f"{n} is off the trip. " + (f"{inr(s['amount'])} goes back to {s['pay_to']}." if s["amount"] else "There is no refund this close to the trip."))
        elif s["kind"] == "handover":
            out.append("The organiser will reply to you personally.")
    return " ".join(out)


def refund_key(base, s):
    return f"{base}_r_{s['person']}_{bool(s['wait_for'])}"


def show_plan(sender, case):
    r = case["result"]
    with st.container(border=True):
        st.subheader("The agent's plan")
        if not r["live"]:
            st.caption("From the saved example, not live AI.")
        show_meaning(r)
        if r["understood"]:
            st.html("<b>What it understood</b><br>" + "<br>".join(esc(u) for u in r["understood"]))
        st.html("<b>What it suggests</b>")
        base = f"{sender}_{case['n']}"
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
            key = refund_key(base, s)
            if s["kind"] == "refund" and key in S and S[key] != -s["amount"]:
                s["set_amount"] = S[key]
                if s["wait_for"]:
                    changed_fee = W.PRICE - S[key]
        rule_amount = {s["person"]: -s["amount"] for s in kept if s["kind"] == "refund"}
        kept = W.price_steps(w, kept)
        now = {(s["kind"], s["person"]): s for s in kept}
        for i, s in enumerate(r["steps"]):
            title, money = step_text(now.get((s["kind"], s["person"]), s))
            st.checkbox(f"**{title}**  \n{money}", value=True, key=f"{base}_k{i}", help=s["why"] or None)
        with st.expander("Change the refund or deadline"):
            deadline = st.selectbox("Payment links close at", ["8 PM", "7 PM", "9 PM", "10 PM"], key=f"{base}_d")
            for s in kept:
                if s["kind"] == "refund":
                    st.number_input(f"Refund for {s['person']}'s seat (₹)", 0, w["people"][s["person"]]["paid"], rule_amount[s["person"]], 100, key=refund_key(base, s))
        if not kept:
            st.html("<span class='muted'>No steps selected.</span>")
        low, high = W.forecast(w, kept)
        if any(s["kind"] != "handover" for s in kept):
            need = w["rules"]["minimum"]
            st.html(f"<b>Paid people:</b> {W.paid_count(w)} now, {low} if nobody new pays, {high} if everyone does. You need {need}.")
        st.html(f"<b>Why</b><br>{esc(r['reason'])}" + (f"<br><br><b>Least sure about</b><br>{esc(r['unsure'])}" if r["unsure"] else ""))
        a, b = st.columns(2)
        if a.button("Approve plan", type="primary", width="stretch", disabled=not kept, key=f"{sender}_ok"):
            done = W.apply_plan(w, kept, deadline)
            w["log"].append(f"Organiser approved the plan for {sender}" + (f", removing {len(r['steps']) - len(kept)} step(s)." if len(kept) < len(r["steps"]) else "."))
            msg = reply_after(done, deadline)
            if msg:
                case["chat"].append(("agent", msg))
            elif any(s["kind"] == "ask_balance" for s in done):
                case["chat"].append(("agent", f"Here is your payment link. Please pay by {deadline} to keep the seat."))
            case["result"], case["done"], case["fee"] = None, True, changed_fee
            st.rerun()
        if b.button("Reject", width="stretch", key=f"{sender}_no"):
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


def friday():
    trip_banner()
    left, right = st.columns([5, 6], gap="large")
    with left:
        names = [n for n, p in w["people"].items() if p["status"] == "going" or n in S.cases]
        order = [n for n in agent.SAMPLES if n in names] + [n for n in names if n not in agent.SAMPLES]
        sender = st.selectbox("Message from", order, key="sender")
        case = S.cases.setdefault(sender, {"chat": [], "result": None, "done": False, "n": 0})
        st.html("".join(f"<div class='b {'t' if r == 'traveller' else 'a'}'><small>{esc(sender) if r == 'traveller' else 'TripReady'}</small>{esc(t)}</div>" for r, t in case["chat"]) or
                "<span class='muted'>Send the message below, or write your own. Hindi, English or a mix all work with live AI.</span>")
        if not w["rules"]["on"]:
            st.warning("The agent is paused. Turn it on in Your rules.")
        elif not case["result"] or case["result"]["type"] == "ask":
            asking = bool(case["result"])
            default = agent.SAMPLES.get(sender, "") if not case["chat"] else agent.SAMPLE_REPLY if asking and sender == "Rohan" else ""
            with st.form(f"f_{sender}_{len(case['chat'])}", border=False):
                text = st.text_area("Reply as " + sender if asking else "WhatsApp message", default, max_chars=600, height=110, key=f"t_{sender}_{len(case['chat'])}")
                go = st.form_submit_button("Send reply" if asking else "Send to the agent", type="primary")
            if go and text.strip():
                history = [] if case["done"] else case["chat"]
                chat = history + [("traveller", text.strip())]
                with st.spinner("Reading, checking the booking, then planning..."):
                    r = think(sender, chat)
                if r["type"] == "error":
                    st.error(r["why"])
                else:
                    if r["type"] == "ask":
                        chat = chat + [("agent", r["question"])]
                    case.update(chat=chat, result=r, done=False, fee=None, rejected=False, n=case["n"] + 1)
                    S.traces.append((sender, r))
                    st.rerun()
    with right:
        r = case["result"]
        if r and r["type"] == "plan":
            show_plan(sender, case)
        elif r and r["type"] == "ask":
            with st.container(border=True):
                st.subheader("The agent needs one answer")
                st.html("It couldn't tell something important from the message, so it asked instead of guessing. Reply on the left to continue.")
                show_meaning(r)
                show_trace(r)
        elif case.get("rejected"):
            st.info("You rejected this plan. No message, link or refund was sent.")
        elif not w["links"] and not case["done"]:
            st.html("<div style='padding-top:28px'><b>It's Friday evening. The trip leaves at 6 AM.</b><br><br>You need 11 fully paid people, and you have exactly 11. Then a message arrives.<br><br>"
                    "The agent will read it, check the booking and either ask a question or suggest a plan. Nothing happens until you approve.</div>")
        if case.get("fee") is not None:
            with st.container(border=True):
                st.html(f"<b>You used a {inr(case['fee'])} change fee instead of {inr(w['rules']['fee'])}.</b><br>Should the agent suggest this next time?")
                y, n = st.columns(2)
                if y.button("Use it next time", width="stretch"):
                    w["rules"]["fee"] = case["fee"]
                    w["log"].append(f"Organiser changed the change fee to Rs {case['fee']}.")
                    case["fee"] = None
                    st.rerun()
                if n.button("Only this once", width="stretch"):
                    case["fee"] = None
                    st.rerun()
        payments()


def payments():
    if not w["links"] and not w["refunds"]:
        return
    with st.container(border=True):
        st.subheader("Payments")
        st.caption("Simulated. In a real version, Razorpay would send these links and refunds.")
        for i, l in enumerate(w["links"]):
            state = {"sent": f"open until {l['deadline']}", "paid": "paid", "missed": "not paid in time"}[l["status"]]
            st.html(f"<b>{esc(l['person'])}</b>, {inr(l['amount'])}: {state}")
            if l["status"] == "sent":
                a, b = st.columns(2)
                if a.button(f"{l['person']} pays", key=f"p{i}", width="stretch"):
                    W.pay(w, i)
                    st.rerun()
                if b.button("Deadline passes", key=f"m{i}", width="stretch"):
                    W.miss(w, i)
                    st.rerun()
        for r in w["refunds"]:
            txt = {"locked": "waiting for a new payment", "started": "started", "none": "not given, please message them"}[r["status"]]
            st.html(f"<b>Refund to {esc(r['to'])}</b> for {esc(r['seat_of'])}'s seat, {inr(r['amount'])}: {txt}")
        if not any(l["status"] == "sent" for l in w["links"]):
            got = sum(l["amount"] for l in w["links"] if l["status"] == "paid")
            back = sum(r["amount"] for r in w["refunds"] if r["status"] == "started")
            paid, need = W.paid_count(w), w["rules"]["minimum"]
            line = f"{paid} people have paid. {inr(got)} came in and {inr(back)} is going back."
            (st.success if paid >= need else st.warning)(("The trip can run. " if paid >= need else f"The trip is still {need - paid} short, so you decide if it runs. ") + line)


def called_off():
    st.html("<h3 style='margin:8px 0 4px'>The Coorg trek is called off. 20 travellers have replied.</h3><span class='muted'>Everyone paid ₹4,000 and could choose a new date, a credit or a full refund. The agent sorts the replies. Unclear ones wait for an answer.</span>")
    if not S.off:
        st.dataframe([{"Traveller": n, "Reply": t} for n, t, _ in W.REPLIES], hide_index=True, width="stretch", height=320)
        if st.button("Sort all 20 replies", type="primary", disabled=not w["rules"]["on"]):
            pairs, live = [(n, t) for n, t, _ in W.REPLIES], False
            picks = [c for _, _, c in W.REPLIES]
            if can_go_live():
                count_run()
                with st.spinner("Reading 20 replies..."):
                    try:
                        picks, live = agent.sort_replies(ai, pairs), True
                    except Exception as e:
                        print("sort error:", type(e).__name__)
            S.off = {"rows": [{"Traveller": n, "Reply": t, "Choice": c} for (n, t), c in zip(pairs, picks)], "live": live, "done": False, "v": 0}
            st.rerun()
        return
    o = S.off
    st.caption("Sorted by live AI." if o["live"] else "From the saved example, not live AI.")
    if o["done"]:
        rows = o["rows"]
        st.dataframe(rows, hide_index=True, width="stretch", height=420)
    else:
        rows = st.data_editor(o["rows"], hide_index=True, width="stretch", height=420, disabled=["Traveller", "Reply"], key=f"ed{o['v']}",
                              column_config={"Choice": st.column_config.SelectboxColumn("Choice (you can change it)", options=W.CHOICES, required=True)})
    c = {k: sum(r["Choice"] == k for r in rows) for k in W.CHOICES}
    st.html(f"<b>{c['New date']}</b> move date, <b>{c['Credit']}</b> keep a credit, <b>{c['Refund']}</b> get a refund. Money going back: <b>{inr(c['Refund'] * W.PRICE)}</b> of {inr(len(rows) * W.PRICE)}.")
    if o["done"]:
        st.success(f"Approved. {c['Refund']} refunds started and {c['New date'] + c['Credit']} travellers stay with you. Simulated.")
        return
    unclear = [r["Traveller"] for r in rows if r["Choice"] == "Unclear"]
    if unclear:
        st.warning(f"{', '.join(unclear)} didn't clearly choose. Ask before moving any money.")
        if st.button("Ask " + (unclear[0] if len(unclear) == 1 else "them")):
            real = {n: ch if ch != "Unclear" else "Refund" for n, _, ch in W.REPLIES}
            o["rows"] = [{**r, "Choice": real[r["Traveller"]], "Reply": r["Reply"] + " / Asked again: " + {"Refund": "Refund kar do", "Credit": "Credit is fine", "New date": "New date please"}[real[r["Traveller"]]]} if r["Choice"] == "Unclear" else r for r in rows]
            o["v"] += 1
            st.rerun()
    if st.button("Approve all", type="primary", disabled=bool(unclear)):
        o["rows"], o["done"] = rows, True
        w["log"].append(f"Coorg trek: {c['New date']} moved, {c['Credit']} credits, {c['Refund']} refunds approved.")
        st.rerun()


def rules():
    a, b = st.columns(2, gap="large")
    R = w["rules"]
    with a:
        st.subheader("You set these")
        R["on"] = st.toggle("The agent can read messages", R["on"])
        R["minimum"] = st.number_input("Minimum fully paid people", 1, W.TRIP["seats"], R["minimum"])
        R["fee"] = st.number_input("Change fee when a seat is refilled (₹)", 0, W.PRICE, R["fee"], 100)
        st.html("<b>Your refund policy when a seat isn't refilled</b><br>7 days or more before: 50%<br>3 to 6 days before: 25%<br>Less than 3 days before: no refund")
    with b:
        st.subheader("The agent's limits")
        st.html("<b>It can</b><br>Read messages, look up bookings, ask up to two questions and suggest a plan.<br><br>"
                "<b>It can't</b><br>Send a link, move a date or refund anyone without your approval.<br>Choose an amount. Fixed rules calculate all money.<br>Refund someone who didn't pay. Money returns to the original payer.<br><br>"
                "<b>It hands over to you</b><br>Emergencies, disputes and anything it can't solve safely.")


def activity():
    st.subheader("What happened")
    if not w["log"]:
        st.html("<span class='muted'>Nothing yet. Approved plans, payments and refunds will be listed here.</span>")
    for line in reversed(w["log"]):
        st.html(esc(line.replace("Rs ", "₹")))
    if S.traces:
        st.subheader("How the agent worked")
        for sender, r in reversed(S.traces):
            st.html(f"<b>{esc(sender)}</b>: {'asked a question' if r['type'] == 'ask' else 'suggested ' + str(len(r['steps'])) + ' step(s)'}, {'live AI' if r['live'] else 'saved example'}")
            show_trace(r)


{"The problem": problem, "Friday evening": friday, "Trip called off": called_off, "Your rules": rules, "Activity": activity}[view]()

st.divider()
x, y = st.columns([4, 1])
x.caption("Prototype. Travellers, trips and payments are made up. No real money or messages move. Not a Razorpay product.")
y.button("Start again", on_click=reset, width="stretch")
