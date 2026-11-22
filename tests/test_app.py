import importlib

import pytest


@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("COLLABMATCH_DB", str(tmp_path / "test.db"))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    import app as app_module
    importlib.reload(app_module)
    app_module.app.config["TESTING"] = True
    return app_module.app


def sign_in_student(client, name="Maya", club="International Student Association"):
    client.post("/signin/student", data={"name": name, "club": club})


def post_event(client):
    client.post("/events/new", data={
        "name": "Culture Night", "date": "November 20, 2026", "attendance": "200",
        "needs": ["food & drinks", "printing", "prizes"],
        "perks": "Logo on all flyers", "description": "Food and music from 15 countries.",
    })
    with client.session_transaction() as s:
        return s["event_id"]


def test_there_are_at_least_50_businesses(app):
    import app as app_module
    assert len(app_module.BUSINESSES) >= 50


def test_deck_is_ranked_and_only_fits_the_event(app):
    c = app.test_client()
    sign_in_student(c)
    eid = post_event(c)
    deck = c.get(f"/api/deck?event_id={eid}").get_json()
    needs = {"food & drinks", "printing", "prizes"}
    best_overlap = max(len(needs & set(b["offers"])) for b in deck)
    assert len(needs & set(deck[0]["offers"])) == best_overlap   # broadest fit comes first
    assert [b["score"] for b in deck] == sorted((b["score"] for b in deck), reverse=True)
    assert all(needs & set(b["offers"]) for b in deck)


def test_full_flow_pitch_then_business_likes_back_then_chat(app):
    student, biz = app.test_client(), app.test_client()
    sign_in_student(student)
    eid = post_event(student)

    draft = student.post("/api/draft", json={"event_id": eid, "business_id": 1}).get_json()
    assert draft["source"] == "template" and draft["draft"].startswith("Subject:")

    r = student.post("/api/pitch", json={"event_id": eid, "business_id": 1, "message": draft["draft"]})
    assert r.get_json()["match"] is False

    biz.post("/signin/business", data={"business_id": 1})
    cards = biz.get("/api/business/deck").get_json()
    assert cards[0]["id"] == eid and cards[0]["pitch"]          # pitched events come first

    r = biz.post("/api/business/swipe", json={"event_id": eid, "liked": True}).get_json()
    assert r["match"] is True

    biz.post(r["chat_url"].replace("/chat/", "/api/chat/"), json={"body": "Happy to help!"})
    student.post(f"/api/chat/{eid}/1", json={"body": "Thank you!"})
    msgs = student.get(f"/api/chat/{eid}/1").get_json()
    assert [m["sender"] for m in msgs["messages"]] == ["business", "student"]

    assert student.post(f"/api/confirm/{eid}/1", json={}).status_code == 200
    assert b"Confirmed" in student.get("/matches").data


def test_students_cannot_touch_other_clubs_events(app):
    owner, other = app.test_client(), app.test_client()
    sign_in_student(owner)
    eid = post_event(owner)
    sign_in_student(other, name="Sam", club="Coding Club")
    assert other.get(f"/api/deck?event_id={eid}").status_code == 403
    assert other.post("/api/pitch", json={"event_id": eid, "business_id": 1, "message": "hi"}).status_code == 403


def test_empty_pitch_is_rejected(app):
    c = app.test_client()
    sign_in_student(c)
    eid = post_event(c)
    assert c.post("/api/pitch", json={"event_id": eid, "business_id": 1, "message": "  "}).status_code == 400


def test_chat_is_closed_until_both_sides_match(app):
    c = app.test_client()
    sign_in_student(c)
    eid = post_event(c)
    c.post("/api/pitch", json={"event_id": eid, "business_id": 1, "message": "hi"})
    assert c.get(f"/chat/{eid}/1").status_code == 404


def test_a_new_business_can_sign_up_and_appears_in_student_decks(app):
    biz, student = app.test_client(), app.test_client()
    r = biz.post("/signin/business/new", data={
        "name": "Corner Coffee Co.", "category": "Cafe", "emoji": "☕", "miles": "0.3",
        "offers": ["food & drinks"], "contact": "Sofia", "role": "owner",
        "about": "Tiny cafe across from the library.", "targets_students": "on",
    })
    assert r.status_code == 302 and r.headers["Location"].endswith("/business")
    assert b"Corner Coffee Co." in biz.get("/business").data

    sign_in_student(student)
    eid = post_event(student)
    names = [b["name"] for b in student.get(f"/api/deck?event_id={eid}").get_json()]
    assert "Corner Coffee Co." in names


def test_duplicate_or_incomplete_business_is_rejected(app):
    c = app.test_client()
    dup = c.post("/signin/business/new", data={"name": "Bean & Leaf Cafe", "miles": "1",
                                                "offers": ["prizes"], "contact": "X"})
    assert b"already on CollabMatch" in dup.data
    missing = c.post("/signin/business/new", data={"name": "New Place", "miles": "1", "contact": "X"})
    assert b"at least one thing you can offer" in missing.data
