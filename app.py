"""CollabMatch AI: Flask web app.

Run with:  uv run python app.py   then open http://localhost:5000
Set GEMINI_API_KEY to turn on AI-written pitches.
"""

import os
from functools import wraps

from flask import (Flask, abort, g, jsonify, redirect, render_template, request,
                   session, url_for)

from collabmatch import ai, matching, store

NEEDS = ["food & drinks", "prizes", "gift cards", "discount codes", "printing", "banners",
         "decorations", "venue", "photography", "music", "merch"]

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "collabmatch-dev-only")

BUSINESSES = store.load_businesses()   # the 58 seeded businesses
CATEGORIES = sorted({b["category"] for b in BUSINESSES})
EMOJIS = ["☕", "🍕", "🌮", "🍔", "🍜", "🥐", "🍩", "🧋", "🍦", "🥗", "📚", "🎨", "🎧", "🎤",
          "📸", "🖨️", "👕", "🧗", "🧘", "🎮", "🎲", "💐", "💅", "💈", "🏛️", "🛍️", "🪴", "⭐"]


# ---------------- helpers ----------------
def db():
    if "db" not in g:
        g.db = store.connect()
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    con = g.pop("db", None)
    if con is not None:
        con.close()


def all_businesses() -> list[dict]:
    """Seeded businesses plus any added through the app."""
    return BUSINESSES + store.custom_businesses(db())


def biz_map() -> dict:
    return {b["id"]: b for b in all_businesses()}


def student():
    return session.get("student")


def business_id():
    return session.get("business_id")


def student_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not student():
            return redirect(url_for("signin_student"))
        return view(*args, **kwargs)
    return wrapper


def business_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if business_id() not in biz_map():
            return redirect(url_for("signin_business"))
        return view(*args, **kwargs)
    return wrapper


def my_events():
    s = student()
    return store.events_for(db(), s["name"], s["club"]) if s else []


def own_event(event_id) -> dict:
    """The event, but only if it belongs to the signed-in student."""
    e = store.get_event(db(), int(event_id))
    s = student()
    if not e or not s or (e["organizer"], e["club"]) != (s["name"], s["club"]):
        abort(403)
    return e


def get_business(bid) -> dict:
    b = biz_map().get(int(bid))
    if not b:
        abort(404)
    return b


def chat_role(event, biz) -> str:
    """Who is speaking in this chat: 'student', 'business', or 403."""
    s = student()
    if s and (event["organizer"], event["club"]) == (s["name"], s["club"]):
        return "student"
    if business_id() == biz["id"]:
        return "business"
    abort(403)


@app.template_filter("initials")
def initials(text: str, n: int = 2) -> str:
    """'International Student Association' -> 'IS' (skips small words)."""
    words = [w for w in text.split() if w.lower() not in {"of", "the", "and", "for", "&"}]
    return "".join(w[0] for w in words[:n]).upper() or "?"


@app.context_processor
def globals_for_templates():
    return {"me_student": student(), "me_business": biz_map().get(business_id()) if business_id() else None,
            "ai_on": bool(os.getenv("GEMINI_API_KEY")), "ai_model": ai.MODEL}


# ---------------- pages ----------------
@app.get("/")
def landing():
    if student():
        return redirect(url_for("discover"))
    if business_id() and business_id() in biz_map():
        return redirect(url_for("business_home"))
    return render_template("landing.html")


@app.route("/signin/student", methods=["GET", "POST"])
def signin_student():
    error = None
    if request.method == "POST":
        name, club = request.form.get("name", "").strip(), request.form.get("club", "").strip()
        if name and club:
            session.clear()
            session["student"] = {"name": name, "club": club}
            return redirect(url_for("discover"))
        error = "Enter your name and your club."
    return render_template("signin_student.html", error=error)


@app.route("/signin/business", methods=["GET", "POST"])
def signin_business():
    if request.method == "POST":
        bid = request.form.get("business_id", type=int)
        if bid in biz_map():
            session.clear()
            session["business_id"] = bid
            return redirect(url_for("business_home"))
    return render_template("signin_business.html", businesses=sorted(all_businesses(), key=lambda b: b["name"].lower()))


@app.route("/signin/business/new", methods=["GET", "POST"])
def new_business():
    error, form = None, {}
    if request.method == "POST":
        form = request.form
        offers = [o for o in form.getlist("offers") if o in NEEDS]
        name, contact = form.get("name", "").strip(), form.get("contact", "").strip()
        role = form.get("role", "").strip() or "owner"
        miles = form.get("miles", type=float)
        if not (name and contact and offers and miles is not None and miles >= 0):
            error = "Add your business name, your name, the distance from campus and at least one thing you can offer."
        elif name.lower() in {b["name"].lower() for b in all_businesses()}:
            error = "A business with that name is already on CollabMatch. Pick it from the list instead."
        else:
            bid = store.add_business(
                db(), name=name[:60], category=form.get("category") or "Other",
                emoji=form.get("emoji") if form.get("emoji") in EMOJIS else "⭐",
                miles=round(miles, 1), offers=offers,
                past_sponsor=bool(form.get("past_sponsor")),
                targets_students=bool(form.get("targets_students")),
                contact=f"{contact[:30]} ({role[:30]})",
                about=form.get("about", "").strip()[:300] or f"{name} is new on CollabMatch.",
            )
            session.clear()
            session["business_id"] = bid
            return redirect(url_for("business_home"))
    return render_template("business_new.html", error=error, form=form, needs=NEEDS,
                           categories=CATEGORIES + ["Other"], emojis=EMOJIS)


@app.get("/signout")
def signout():
    session.clear()
    return redirect(url_for("landing"))


@app.route("/events/new", methods=["GET", "POST"])
@student_required
def new_event():
    error, form = None, {}
    if request.method == "POST":
        form = request.form
        needs = [n for n in request.form.getlist("needs") if n in NEEDS]
        fields = {k: form.get(k, "").strip() for k in ("name", "date", "perks", "description")}
        attendance = form.get("attendance", type=int)
        if not all([fields["name"], fields["date"], fields["perks"], needs, attendance]):
            error = "Fill in the event name, date, attendance, perks and at least one need."
        else:
            s = student()
            eid = store.add_event(db(), organizer=s["name"], club=s["club"], attendance=attendance,
                                  needs=needs, **fields)
            session["event_id"] = eid
            return redirect(url_for("discover"))
    return render_template("event_new.html", needs=NEEDS, error=error, form=form)


@app.get("/discover")
@student_required
def discover():
    events = my_events()
    if not events:
        return redirect(url_for("new_event"))
    ids = [e["id"] for e in events]
    eid = request.args.get("event", type=int) or session.get("event_id")
    if eid not in ids:
        eid = ids[-1]
    session["event_id"] = eid
    event = next(e for e in events if e["id"] == eid)
    found = [m for m in store.matches(db()) if m[0] == eid]
    stats = {"sent": store.request_count(db(), eid), "matches": len(found),
             "confirmed": sum(store.is_confirmed(db(), *m) for m in found)}
    return render_template("discover.html", events=events, event=event, stats=stats)


@app.get("/business")
@business_required
def business_home():
    return render_template("business.html")


@app.get("/matches")
def matches_page():
    bizs = biz_map()
    if not student() and business_id() not in bizs:
        return redirect(url_for("landing"))
    con = db()
    mine = {e["id"] for e in my_events()}
    rows = []
    for eid, bid in store.matches(con):
        if eid in mine or bid == business_id():
            msgs = store.get_messages(con, eid, bid)
            rows.append({"event": store.get_event(con, eid), "biz": bizs[bid],
                         "last": msgs[-1]["body"] if msgs else None,
                         "confirmed": store.is_confirmed(con, eid, bid)})
    rows.reverse()
    return render_template("matches.html", rows=rows)


@app.get("/chat/<int:event_id>/<int:biz_id>")
def chat(event_id, biz_id):
    event, biz = store.get_event(db(), event_id), get_business(biz_id)
    if not event:
        abort(404)
    role = chat_role(event, biz)
    if not store.is_match(db(), event_id, biz_id):
        abort(404)
    return render_template("chat.html", event=event, biz=biz, role=role,
                           messages=store.get_messages(db(), event_id, biz_id),
                           confirmed=store.is_confirmed(db(), event_id, biz_id),
                           pitch=store.get_request(db(), event_id, biz_id))


# ---------------- JSON API ----------------
@app.get("/api/deck")
@student_required
def api_deck():
    event = own_event(request.args.get("event_id", type=int))
    ranked = matching.rank_businesses(event, all_businesses(), store.swiped_ids(db(), event["id"], "student"))
    return jsonify(ranked)


@app.post("/api/swipe")
@student_required
def api_swipe():
    data = request.get_json(force=True)
    event, biz = own_event(data["event_id"]), get_business(data["business_id"])
    store.swipe(db(), event["id"], biz["id"], "student", bool(data.get("liked")))
    return jsonify(ok=True)


@app.post("/api/draft")
@student_required
def api_draft():
    data = request.get_json(force=True)
    event, biz = own_event(data["event_id"]), get_business(data["business_id"])
    draft, source = ai.generate_outreach(event, biz, event["organizer"])
    return jsonify(draft=draft, source="gemini" if source == "gemini" else "template",
                   reason=None if source == "gemini" else source.removeprefix("template: "),
                   model=ai.MODEL)


@app.post("/api/pitch")
@student_required
def api_pitch():
    data = request.get_json(force=True)
    event, biz = own_event(data["event_id"]), get_business(data["business_id"])
    message = (data.get("message") or "").strip()
    if not message:
        return jsonify(error="The message is empty."), 400
    store.save_request(db(), event["id"], biz["id"], message, data.get("source", "template"))
    store.swipe(db(), event["id"], biz["id"], "student", True)
    matched = store.is_match(db(), event["id"], biz["id"])
    return jsonify(match=matched, chat_url=url_for("chat", event_id=event["id"], biz_id=biz["id"]))


@app.get("/api/business/deck")
@business_required
def api_business_deck():
    con, bid = db(), business_id()
    done = store.business_swiped_events(con, bid)
    cards = []
    for e in store.events(con):
        if e["id"] in done:
            continue
        req = store.get_request(con, e["id"], bid)
        e["pitch"] = req["message"] if req else None
        e["fits"] = sorted(set(e["needs"]) & set(get_business(bid)["offers"]))
        cards.append(e)
    cards.sort(key=lambda e: (e["pitch"] is None, not e["fits"], -e["id"]))
    return jsonify(cards)


@app.post("/api/business/swipe")
@business_required
def api_business_swipe():
    data = request.get_json(force=True)
    event = store.get_event(db(), int(data["event_id"]))
    if not event:
        abort(404)
    store.swipe(db(), event["id"], business_id(), "business", bool(data.get("liked")))
    matched = bool(data.get("liked")) and store.is_match(db(), event["id"], business_id())
    return jsonify(match=matched, chat_url=url_for("chat", event_id=event["id"], biz_id=business_id()))


@app.route("/api/chat/<int:event_id>/<int:biz_id>", methods=["GET", "POST"])
def api_chat(event_id, biz_id):
    event, biz = store.get_event(db(), event_id), get_business(biz_id)
    if not event or not store.is_match(db(), event_id, biz_id):
        abort(404)
    role = chat_role(event, biz)
    if request.method == "GET":
        return jsonify(role=role, messages=store.get_messages(db(), event_id, biz_id))
    body =(request.get_json(force=True).get("body") or "").strip()[:2000]
    if not body:
        return jsonify(error="Empty message."), 400
    store.add_message(db(), event_id, biz_id, role, body)
    return jsonify(ok=True, sender=role, body=body)


@app.post("/api/confirm/<int:event_id>/<int:biz_id>")
def api_confirm(event_id, biz_id):
    event, biz = store.get_event(db(), event_id), get_business(biz_id)
    if not event or not store.is_match(db(), event_id, biz_id):
        abort(404)
    chat_role(event, biz)
    store.confirm(db(), event_id, biz_id)
    return jsonify(ok=True)


if __name__ == "__main__":
    app.run(debug=True, port=int(os.getenv("PORT", 5000)))
