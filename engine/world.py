"""Made-up trip data and the fixed rules. Every rupee is calculated here, never by the AI."""
import copy

TODAY = 1799951400                      # Friday 15 January 2027, midnight IST. "Today" in the demo.
at = lambda day, hour: TODAY + ((day - 15) * 24 + hour) * 3600
TONIGHT = [("8 PM", at(15, 20)), ("9 PM", at(15, 21)), ("10 PM", at(15, 22))]
MONDAY = [("Monday 8 PM", at(18, 20)), ("Tuesday 8 PM", at(19, 20)), ("Wednesday 8 PM", at(20, 20))]


def _solo(names, price, owes=None):
    owes = owes or {}
    return {n: {"payer": n, "paid": price - owes.get(n, 0), "owes": owes.get(n, 0), "status": "going"} for n in names}


def _trip(id, name, date, leaves, days_left, seats, price, minimum, next_date, people, waiting=(), messages=(), deadlines=MONDAY, next_open=5):
    return {
        "trip": {"id": id, "name": name, "date": date, "leaves": leaves, "days_left": days_left, "seats": seats, "price": price, "next_date": next_date},
        "people": people, "waiting": list(waiting), "messages": list(messages), "deadlines": deadlines,
        "rules": {"minimum": minimum, "fee": 300, "on": True},
        "next_world": None, "next_open": next_open,
        "held": sum(p["paid"] for p in people.values()),     # money the organiser holds for this trip
        "off": None,      # set when the trip is called off
        "links": [],      # payment links that were sent
        "refunds": [],    # refunds, locked until their seat is refilled
        "razorpay": [],   # links, payments and refunds, in order
        "log": [],
    }


def new_worlds():
    """Four trips of one made-up organiser."""
    people = {n: {"payer": "Rohan", "paid": 4000, "owes": 0, "status": "going"} for n in ["Rohan", "Isha", "Aman", "Dev"]}
    people.update(_solo(["Karan"], 4000, {"Karan": 2000}))
    people.update(_solo(["Leela", "Nikhil", "Anu", "Joel", "Reema", "Tarun", "Zoya"], 4000))
    trips = [
        _trip("sakleshpur16", "Sakleshpur camping", "Sat 16 Jan", "Saturday 16 January, 6 AM", 1, 12, 4000, 11, "Saturday 23 January",
              people, ["Neha", "Imran"], ["Rohan", "Karan", "Leela"], TONIGHT),
        _trip("coorg16", "Coorg trek", "Sat 16 Jan", "Saturday 16 January, 5 AM", 1, 20, 4000, 14, "Saturday 23 January",
              _solo([n for n, _, _ in REPLIES], 4000), deadlines=TONIGHT),
        _trip("gokarna23", "Gokarna beach trek", "Sat 23 Jan", "Saturday 23 January, 6 AM", 8, 15, 5000, 10, "Saturday 30 January",
              _solo(["Sana", "Aditya", "Bhavna", "Cyrus", "Divya", "Gaurav", "Hina", "Ishan", "Jaya", "Kabir", "Lina", "Mohit", "Naina"], 5000, {"Sana": 2500}),
              ["Ritu"], ["Sana"]),
        _trip("sakleshpur23", "Sakleshpur, next weekend", "Sat 23 Jan", "Saturday 23 January, 6 AM", 8, 12, 4000, 11, "Saturday 30 January",
              _solo(["Abhay", "Charu", "Faiz", "Girish", "Heena", "Jas", "Kriti", "Lalit", "Meenal"], 4000)),
    ]
    worlds = {w["trip"]["id"]: w for w in trips}
    worlds["sakleshpur16"]["next_world"] = worlds["sakleshpur23"]     # moving a date fills a seat there
    coorg = worlds["coorg16"]
    coorg["off"] = {"replies": REPLIES, "rows": None, "live": False, "done": False, "v": 0}
    return worlds


def paid_count(w):
    return sum(p["status"] == "going" and p["owes"] == 0 for p in w["people"].values())


def going_count(w):
    return sum(p["status"] == "going" for p in w["people"].values())


def open_seats(w):
    held = sum(l["status"] == "sent" and l["kind"] == "seat" for l in w["links"])
    return w["trip"]["seats"] - going_count(w) - held


def next_open_seats(w):
    return open_seats(w["next_world"]) if w["next_world"] else w["next_open"]


def owed(w):
    return sum(p["owes"] for p in w["people"].values() if p["status"] == "going")


def has_open_link(w, name):
    return any(l["person"] == name and l["status"] == "sent" for l in w["links"])


def policy_percent(days_left):
    """Written policy: share of the price that is refunded when nobody takes the seat."""
    return 50 if days_left >= 7 else 25 if days_left >= 3 else 0


# ---------- Lookups the agent may use. None of them can change anything. ----------
def find_booking(w, name):
    name = str(name).strip().title()
    if name not in w["people"]:
        return {"error": f"No booking found for {name}."}
    payer = w["people"][name]["payer"]
    group = {n: {"paid": p["paid"], "owes": p["owes"], "status": p["status"]} for n, p in w["people"].items() if p["payer"] == payer}
    return {"paid_by": payer, "group": group, "trip": w["trip"]["name"]}


def get_trip(w):
    t = w["trip"]
    return {"name": t["name"], "leaves": t["leaves"], "days_left": t["days_left"], "seats": t["seats"], "price_per_seat": t["price"], "new_payment_links_close_at": w["deadlines"][0][0], "fully_paid_people": paid_count(w), "minimum_paid_people_needed": w["rules"]["minimum"],
            "open_seats_now": open_seats(w), "still_owes": {n: p["owes"] for n, p in w["people"].items() if p["owes"] and p["status"] == "going"},
            "payment_links_already_open": [l["person"] for l in w["links"] if l["status"] == "sent"]}


def get_policy(w):
    return {"refund_percent_now": policy_percent(w["trip"]["days_left"]),
            "if_seat_is_refilled": f"Refund the price minus a Rs {w['rules']['fee']} change fee, only after the new person has paid.",
            "refund_goes_to": "Always the person who originally paid.",
            "exceptions": "Emergencies are decided by the organiser, never by the agent."}


def check_next_date(w):
    return {"date": w["trip"]["next_date"], "open_seats": next_open_seats(w), "extra_cost": 0}


def waiting_list(w):
    return {"people_waiting": list(w["waiting"]), "note": "A traveller may also suggest a friend by name."}


# ---------- The checker. A plan reaches the organiser only if it passes. ----------
KINDS = {"move_date", "offer_seat", "ask_balance", "refund", "handover"}


def check_plan(w, steps):
    """Returns (clean_steps, errors). Adds the money to each step."""
    errors, clean, leaving = [], [], set()
    if not isinstance(steps, list) or not steps:
        return [], ["The plan has no steps."]
    known = w["people"]
    seen = set()
    for s in steps:
        if not isinstance(s, dict):
            errors.append("Each step must be an object.")
            continue
        kind, person = s.get("kind"), str(s.get("person") or "").strip().title()
        if kind not in KINDS:
            errors.append(f"Unknown step kind: {kind}.")
            continue
        if not person or not person.replace(" ", "").isalpha() or len(person) > 30:
            errors.append(f"{kind} needs one person's name.")
            continue
        if set(person.lower().split()) & {"friend", "friends", "unknown", "someone", "anna", "bhai", "akka", "didi"}:
            errors.append(f"{person} is not a real name. Ask for the name, or use the waiting list.")
            continue
        if (kind, person) in seen:
            errors.append(f"{kind} for {person} appears twice.")
            continue
        seen.add((kind, person))
        going = person in known and known[person]["status"] == "going"
        if kind in ("move_date", "refund"):
            if not going:
                errors.append(f"{person} is not on this trip, so {kind} is not possible.")
                continue
            if person in leaving:
                errors.append(f"{person} can't both move date and get a refund.")
                continue
            leaving.add(person)
            if known[person]["owes"]:
                errors.append(f"{person} hasn't paid in full. Use ask_balance or handover.")
                continue
        if kind == "ask_balance" and not (going and known[person]["owes"]):
            errors.append(f"{person} has no unpaid balance.")
            continue
        if kind in ("ask_balance", "offer_seat") and has_open_link(w, person):
            errors.append(f"{person} already has an open payment link. Don't send another.")
            continue
        if kind == "offer_seat" and person in known and known[person]["status"] != "out":
            errors.append(f"{person} already has a booking, so they can't be offered a seat.")
            continue
        clean.append({"kind": kind, "person": person, "why": str(s.get("why") or "")[:240],
                      "seat_of": str(s.get("seat_of") or "").strip().title() or None})
    moves = [s for s in clean if s["kind"] == "move_date"]
    if len(moves) > next_open_seats(w):
        errors.append(f"Only {next_open_seats(w)} seats are open on {w['trip']['next_date']}.")
    offers = [s for s in clean if s["kind"] == "offer_seat"]
    if len(offers) > open_seats(w) + len(leaving):
        errors.append("There are more seat offers than open seats.")
    refunds = [s for s in clean if s["kind"] == "refund"]
    used = set()
    for o in offers:                      # keep valid links between a seat offer and a refund
        ok = o["seat_of"] in {r["person"] for r in refunds} - used
        o["seat_of"] = o["seat_of"] if ok else None
        used.add(o["seat_of"])
    for r in refunds:                     # a refund without a linked offer takes the next free one
        if r["person"] not in used:
            free = next((o for o in offers if not o["seat_of"]), None)
            if free:
                free["seat_of"] = r["person"]
                used.add(r["person"])
    return price_steps(w, clean), errors


def price_steps(w, steps):
    steps = copy.deepcopy(steps)
    linked = {s["seat_of"]: s["person"] for s in steps if s["kind"] == "offer_seat" and s["seat_of"]}
    for s in steps:
        p = w["people"].get(s["person"], {})
        s["amount"], s["pay_to"], s["wait_for"] = 0, None, None
        if s["kind"] == "offer_seat":
            s["amount"] = w["trip"]["price"]
        elif s["kind"] == "ask_balance":
            s["amount"] = p["owes"]
        elif s["kind"] == "refund":
            s["pay_to"] = p["payer"]
            s["wait_for"] = linked.get(s["person"])
            s["amount"] = -(max(0, p["paid"] - w["rules"]["fee"]) if s["wait_for"] else p["paid"] * policy_percent(w["trip"]["days_left"]) // 100)
            if s.get("set_amount") is not None:      # the organiser typed a different refund
                s["amount"] = -max(0, min(int(s["set_amount"]), p["paid"]))
    return steps


def forecast(w, steps):
    """Fully paid people if every payment in the plan arrives."""
    out = sum(s["kind"] in ("move_date", "refund") for s in steps)
    return paid_count(w) - out, paid_count(w) - out + sum(s["kind"] in ("offer_seat", "ask_balance") for s in steps)


# ---------- What would go to Razorpay. Simulated: nothing is sent. ----------
# Request shapes follow Razorpay's public API docs. Amounts are in paise.

def razorpay(w, text, amount, feature, call=None, body=None):
    w["razorpay"].append({"text": text, "amount": amount, "feature": feature, "call": call, "body": body})


def send_link(w, kind, person, amount, seat_of, deadline):
    w["links"].append({"kind": kind, "person": person, "amount": amount, "status": "sent", "seat_of": seat_of, "deadline": deadline})
    what = f"{w['trip']['name']}: " + (f"{seat_of}'s seat" if seat_of else "seat" if kind == "seat" else "balance")
    razorpay(w, f"Link sent to {person}, closes at {deadline}", amount, "Payment Links", "POST /v1/payment_links",
             {"amount": amount * 100, "currency": "INR", "description": what, "customer": {"name": person},
              "expire_by": dict(w["deadlines"])[deadline], "reference_id": f"{w['trip']['id']}-{len(w['links'])}",
              "notes": {"trip": w["trip"]["name"], "replaces": seat_of or "none"}})


def send_refund(w, r):
    w["held"] -= r["amount"]
    razorpay(w, f"Refund to {r['to']} for {r['seat_of']}'s seat", -r["amount"], "Refunds", f"POST /v1/payments/pay_{r['to']}_demo/refund",
             {"amount": r["amount"] * 100, "speed": "normal", "receipt": f"seat-{r['seat_of'].lower()}",
              "notes": {"trip": w["trip"]["name"], "seat": r["seat_of"]}})


# ---------- Actions. Only called after the organiser approves. ----------
def apply_plan(w, steps, deadline=None):
    deadline = deadline or w["deadlines"][0][0]
    steps = price_steps(w, steps)
    for s in steps:
        n, k = s["person"], s["kind"]
        if k == "move_date":
            w["people"][n]["status"] = "moved"
            w["held"] -= w["people"][n]["paid"]
            if w["next_world"]:
                other = w["next_world"]
                other["people"][n] = {**w["people"][n], "status": "going"}
                other["held"] += w["people"][n]["paid"]
                other["log"].append(f"{n} joined from {w['trip']['date']}, already paid.")
            else:
                w["next_open"] -= 1
            w["log"].append(f"{n} moved to {w['trip']['next_date']}.")
        elif k == "refund":
            w["people"][n]["status"] = "left"
            st = "locked" if s["wait_for"] else "started" if s["amount"] else "none"
            w["refunds"].append({"seat_of": n, "to": s["pay_to"], "amount": -s["amount"], "status": st})
            if st == "started":
                send_refund(w, w["refunds"][-1])
            w["log"].append(f"{n} left the trip. " + (f"Refund to {s['pay_to']} waits for a new payment." if st == "locked" else f"Refund: Rs {-s['amount']}."))
        elif k in ("offer_seat", "ask_balance"):
            send_link(w, "seat" if k == "offer_seat" else "balance", n, s["amount"], s["seat_of"], deadline)
            if n in w["waiting"]:
                w["waiting"].remove(n)
            w["log"].append(f"Payment link for Rs {s['amount']} sent to {n}, open until {deadline}.")
        else:
            w["log"].append(f"{n}'s case was handed to a person.")
    return steps


def pay(w, i):
    l = w["links"][i]
    if l["status"] != "sent":
        return
    l["status"] = "paid"
    w["log"].append(f"{l['person']} paid Rs {l['amount']}.")
    razorpay(w, f"{l['person']} paid", l["amount"], "Payment received", "Webhook: payment_link.paid")
    w["held"] += l["amount"]
    if l["kind"] == "balance":
        p = w["people"][l["person"]]
        p["paid"] += l["amount"]
        p["owes"] = 0
        return
    w["people"][l["person"]] = {"payer": l["person"], "paid": l["amount"], "owes": 0, "status": "going"}
    for r in w["refunds"]:
        if r["seat_of"] == l["seat_of"] and r["status"] == "locked":
            r["status"] = "started"
            send_refund(w, r)
            w["log"].append(f"Refund of Rs {r['amount']} to {r['to']} started.")


def later(w, deadline):
    names = [d for d, _ in w["deadlines"]]
    return names[min(names.index(deadline) + 1, len(names) - 1)]


def miss(w, i):
    """The deadline passed. Close the link and offer the seat to the next person waiting."""
    l = w["links"][i]
    if l["status"] != "sent":
        return
    l["status"] = "missed"
    w["log"].append(f"{l['person']} didn't pay in time.")
    razorpay(w, f"{l['person']}'s link closed unpaid", 0, "Payment Links", "Webhook: payment_link.expired")
    if l["kind"] == "balance":            # the seat is released, but the part already paid is still theirs to settle
        p = w["people"][l["person"]]
        p["status"], l["seat_of"] = "out", l["person"]
        w["refunds"].append({"seat_of": l["person"], "to": p["payer"], "amount": max(0, p["paid"] - w["rules"]["fee"]), "status": "locked"})
    if w["waiting"]:
        n = w["waiting"].pop(0)
        send_link(w, "seat", n, w["trip"]["price"], l["seat_of"], later(w, l["deadline"]))
        w["log"].append(f"Seat offered to {n}, the next person waiting.")
        return
    for r in w["refunds"]:                # nobody took the seat, so the written policy applies
        if l["seat_of"] and r["seat_of"] == l["seat_of"] and r["status"] == "locked":
            r["amount"] = w["people"][r["seat_of"]]["paid"] * policy_percent(w["trip"]["days_left"]) // 100
            r["status"] = "started" if r["amount"] else "none"
            if r["amount"]:
                send_refund(w, r)
            w["log"].append(f"Nobody took {r['seat_of']}'s seat, so the policy gives " + (f"Rs {r['amount']} back." if r["amount"] else f"no refund. A person should message {r['to']}."))


# ---------- The called-off trip ----------
REPLIES = [("Asha", "Next weekend works for me", "New date"), ("Bilal", "Koi baat nahi, next weekend chalega", "New date"),
           ("Chitra", "Refund please, I fly out on Monday", "Refund"), ("Deepak", "Shift me to the next one", "New date"),
           ("Esha", "Keep it as credit, will use it in March", "Credit"), ("Farhan", "Next date is fine", "New date"),
           ("Gauri", "Agle weekend aa jaungi", "New date"), ("Harsh", "Paisa wapas kar do please", "Refund"),
           ("Ila", "Saturday 23rd works", "New date"), ("Jatin", "Credit rakh lo, baad mein dekhte hain", "Credit"),
           ("Kavya", "Next weekend, same tent as Ila", "New date"), ("Lokesh", "I want my money back", "Refund"),
           ("Manu", "Move me ahead, no problem", "New date"), ("Nisha", "Credit is okay", "Credit"),
           ("Omar", "Next weekend pakka", "New date"), ("Pooja", "Exams next week, so refund", "Refund"),
           ("Ravi", "Chalega, next weekend", "New date"), ("Simran", "Credit for a longer trek please", "Credit"),
           ("Tara", "Jo theek lage kar do", "Unclear"), ("Uday", "Haan next weekend", "New date")]
CHOICES = ["New date", "Credit", "Refund", "Unclear"]

SHORT_REPLIES = [("Next weekend works for me", "New date"), ("Refund please", "Refund"), ("Koi baat nahi, next date chalega", "New date"),
                 ("Jo theek lage kar do", "Unclear"), ("Credit rakh lo, baad mein dekhte hain", "Credit"), ("Shift me to the next one", "New date"),
                 ("Paisa wapas kar do please", "Refund"), ("Next date is fine", "New date")]


def call_off(w):
    """The organiser cancels the whole trip. Everyone still on it is asked what they want."""
    for l in w["links"]:
        if l["status"] == "sent":
            l["status"] = "cancelled"
            razorpay(w, f"{l['person']}'s link cancelled", 0, "Payment Links", "POST /v1/payment_links/{id}/cancel")
    for r in [r for r in w["refunds"] if r["status"] == "locked"]:      # they paid too, so they also get to choose
        w["people"][r["seat_of"]]["status"] = "going"
        w["refunds"].remove(r)
    names = [n for n, p in w["people"].items() if p["status"] == "going" and p["paid"]]
    replies = []
    for i, n in enumerate(names):
        text, choice = SHORT_REPLIES[i % len(SHORT_REPLIES)]
        if choice == "Unclear" and i >= len(SHORT_REPLIES):
            text, choice = "Next weekend pakka", "New date"
        replies.append((n, text, choice))
    w["off"] = {"replies": replies, "rows": None, "live": False, "done": False, "v": 0}
    w["log"].append(f"Organiser called off the trip. {len(names)} travellers were asked to choose.")


def settle(w, rows):
    """After approval: refund the people who chose a refund, keep the rest."""
    new = {"New date": "moved", "Credit": "credit", "Refund": "left"}
    for r in rows:
        p = w["people"][r["Traveller"]]
        p["status"] = new[r["Choice"]]
        if r["Choice"] == "Refund":
            refund = {"seat_of": r["Traveller"], "to": p["payer"], "amount": p["paid"], "status": "started"}
            w["refunds"].append(refund)
            send_refund(w, refund)
    w["off"]["rows"], w["off"]["done"] = rows, True
    c = {k: sum(r["Choice"] == k for r in rows) for k in new}
    w["log"].append(f"Trip called off: {c['New date']} chose a new date, {c['Credit']} a credit, {c['Refund']} a refund.")
