"""Made-up trip data and the fixed rules. Every rupee is calculated here, never by the AI."""
import copy

PRICE = 4000
TRIP = {"name": "Sakleshpur camping", "leaves": "Saturday 16 January, 6 AM", "days_left": 1, "seats": 12}
NEXT_DATE = "Saturday 23 January"

_SOLO = ["Leela", "Nikhil", "Anu", "Joel", "Reema", "Tarun", "Zoya"]


def new_world():
    people = {n: {"payer": "Rohan", "paid": 4000, "owes": 0, "status": "going"} for n in ["Rohan", "Isha", "Aman", "Dev"]}
    people["Karan"] = {"payer": "Karan", "paid": 2000, "owes": 2000, "status": "going"}
    people.update({n: {"payer": n, "paid": 4000, "owes": 0, "status": "going"} for n in _SOLO})
    return {
        "people": people,
        "waiting": ["Neha", "Imran"],
        "next_date_open_seats": 3,
        "rules": {"minimum": 11, "fee": 300, "on": True},
        "links": [],      # payment links that were sent
        "refunds": [],    # refunds, locked until their seat is refilled
        "razorpay": [],   # links, payments and refunds, in order
        "log": [],
    }


def paid_count(w):
    return sum(p["status"] == "going" and p["owes"] == 0 for p in w["people"].values())


def going_count(w):
    return sum(p["status"] == "going" for p in w["people"].values())


def open_seats(w):
    held = sum(l["status"] == "sent" and l["kind"] == "seat" for l in w["links"])
    return TRIP["seats"] - going_count(w) - held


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
    return {"paid_by": payer, "group": group, "trip": TRIP["name"]}


def get_trip(w):
    return {**TRIP, "price_per_seat": PRICE, "fully_paid_people": paid_count(w), "minimum_paid_people_needed": w["rules"]["minimum"],
            "open_seats_now": open_seats(w), "still_owes": {n: p["owes"] for n, p in w["people"].items() if p["owes"] and p["status"] == "going"},
            "payment_links_already_open": [l["person"] for l in w["links"] if l["status"] == "sent"]}


def get_policy(w):
    return {"refund_percent_now": policy_percent(TRIP["days_left"]),
            "if_seat_is_refilled": f"Refund the price minus a Rs {w['rules']['fee']} change fee, only after the new person has paid.",
            "refund_goes_to": "Always the person who originally paid.",
            "exceptions": "Emergencies are decided by the organiser, never by the agent."}


def check_next_date(w):
    return {"date": NEXT_DATE, "open_seats": w["next_date_open_seats"], "extra_cost": 0}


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
    if len(moves) > w["next_date_open_seats"]:
        errors.append(f"Only {w['next_date_open_seats']} seats are open on {NEXT_DATE}.")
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
            s["amount"] = PRICE
        elif s["kind"] == "ask_balance":
            s["amount"] = p["owes"]
        elif s["kind"] == "refund":
            s["pay_to"] = p["payer"]
            s["wait_for"] = linked.get(s["person"])
            s["amount"] = -(max(0, p["paid"] - w["rules"]["fee"]) if s["wait_for"] else p["paid"] * policy_percent(TRIP["days_left"]) // 100)
            if s.get("set_amount") is not None:      # the organiser typed a different refund
                s["amount"] = -max(0, min(int(s["set_amount"]), p["paid"]))
    return steps


def forecast(w, steps):
    """Fully paid people if every payment in the plan arrives."""
    out = sum(s["kind"] in ("move_date", "refund") for s in steps)
    return paid_count(w) - out, paid_count(w) - out + sum(s["kind"] in ("offer_seat", "ask_balance") for s in steps)


# ---------- What would go to Razorpay. Simulated: nothing is sent. ----------
# Request shapes follow Razorpay's public API docs. Amounts are in paise.
EVENING = 1800009000      # Friday 15 January 2027, 4 PM IST
HOURS = {"7 PM": 3, "8 PM": 4, "9 PM": 5, "10 PM": 6}


def razorpay(w, text, amount, feature, call=None, body=None):
    w["razorpay"].append({"text": text, "amount": amount, "feature": feature, "call": call, "body": body})


def send_link(w, kind, person, amount, seat_of, deadline):
    w["links"].append({"kind": kind, "person": person, "amount": amount, "status": "sent", "seat_of": seat_of, "deadline": deadline})
    what = f"{TRIP['name']}: " + (f"{seat_of}'s seat" if seat_of else "seat" if kind == "seat" else "balance")
    razorpay(w, f"Link sent to {person}, closes at {deadline}", amount, "Payment Links", "POST /v1/payment_links",
             {"amount": amount * 100, "currency": "INR", "description": what, "customer": {"name": person},
              "expire_by": EVENING + HOURS[deadline] * 3600, "reference_id": f"trip16jan-{len(w['links'])}",
              "notes": {"trip": TRIP["name"], "replaces": seat_of or "none"}})


def send_refund(w, r):
    razorpay(w, f"Refund to {r['to']} for {r['seat_of']}'s seat", -r["amount"], "Refunds", f"POST /v1/payments/pay_{r['to']}_demo/refund",
             {"amount": r["amount"] * 100, "speed": "normal", "receipt": f"seat-{r['seat_of'].lower()}",
              "notes": {"trip": TRIP["name"], "seat": r["seat_of"]}})


# ---------- Actions. Only called after the organiser approves. ----------
def apply_plan(w, steps, deadline="8 PM"):
    steps = price_steps(w, steps)
    for s in steps:
        n, k = s["person"], s["kind"]
        if k == "move_date":
            w["people"][n]["status"] = "moved"
            w["next_date_open_seats"] -= 1
            w["log"].append(f"{n} moved to {NEXT_DATE}.")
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


def miss(w, i):
    """The deadline passed. Close the link and offer the seat to the next person waiting."""
    l = w["links"][i]
    if l["status"] != "sent":
        return
    l["status"] = "missed"
    w["log"].append(f"{l['person']} didn't pay in time.")
    razorpay(w, f"{l['person']}'s link closed unpaid", 0, "Payment Links", "Webhook: payment_link.expired")
    if l["kind"] == "balance":
        w["people"][l["person"]]["status"] = "out"
    if w["waiting"]:
        n = w["waiting"].pop(0)
        send_link(w, "seat", n, PRICE, l["seat_of"], "9 PM" if l["deadline"] in ("7 PM", "8 PM") else "10 PM")
        w["log"].append(f"Seat offered to {n}, the next person waiting.")
        return
    for r in w["refunds"]:
        if l["seat_of"] and r["seat_of"] == l["seat_of"] and r["status"] == "locked":
            r["status"], r["amount"] = "none", 0
            w["log"].append(f"Nobody took {r['seat_of']}'s seat, so the policy gives no refund. A person should message {r['to']}.")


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
