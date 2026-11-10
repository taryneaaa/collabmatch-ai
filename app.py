"""CollabMatch AI: Streamlit UI.

Run with:  uv run streamlit run app.py
Set GEMINI_API_KEY to turn on AI-written outreach drafts.
"""

import os

import streamlit as st

from collabmatch import ai, matching, store

NEEDS = ["food & drinks", "prizes", "gift cards", "discount codes", "printing",
         "banners", "decorations", "venue"]

st.set_page_config(page_title="CollabMatch AI", layout="centered")
con = store.connect()
businesses = store.load_businesses()
biz_by_id = {b["id"]: b for b in businesses}


def ai_badge(source: str) -> None:
    if source == "gemini":
        st.caption(f"Drafted by Gemini ({ai.MODEL}). Edit anything before sending.")
    elif source == "template: no API key":
        st.caption("Template draft: no Gemini API key set, so AI drafting is off.")
    else:
        st.warning("Gemini call failed, so this is a template draft. Reason: " + source.removeprefix("template: "))


# ---------------- Sidebar ----------------
st.sidebar.title("CollabMatch AI")
role = st.sidebar.radio("I am a…", ["Student organizer", "Business", "Matches"])
st.sidebar.divider()
st.sidebar.caption("AI drafting: " + ("on (Gemini)" if os.getenv("GEMINI_API_KEY") else "off (template)"))


# ---------------- Student organizer ----------------
def student_page() -> None:
    st.title("Find sponsors for your event")

    all_events = store.events(con)
    with st.expander("Post a new event", expanded=not all_events):
        with st.form("new_event", clear_on_submit=True):
            organizer = st.text_input("Your name")
            club = st.text_input("Club or organization")
            name = st.text_input("Event name")
            c1, c2 = st.columns(2)
            date = c1.text_input("Date", placeholder="e.g. November 20, 2026")
            attendance = c2.number_input("Expected attendance", min_value=1, value=100, step=10)
            needs = st.multiselect("What do you need?", NEEDS)
            perks = st.text_input("What sponsors get", placeholder="e.g. logo on flyers, shout-out at the event")
            description = st.text_area("Short description")
            if st.form_submit_button("Post event", type="primary"):
                if not all([organizer, club, name, date, needs, perks]):
                    st.error("Fill in every field and pick at least one need.")
                else:
                    st.session_state.event_id = store.add_event(
                        con, organizer=organizer, club=club, name=name, date=date,
                        attendance=attendance, needs=needs, perks=perks,
                        description=description)
                    st.rerun()

    all_events = store.events(con)
    if not all_events:
        st.info("Post your first event to see recommended businesses.")
        return

    ids = [e["id"] for e in all_events]
    default = ids.index(st.session_state.get("event_id", ids[-1])) if st.session_state.get("event_id") in ids else len(ids) - 1
    event_id = st.selectbox("Your event", ids, index=default,
                            format_func=lambda i: next(e["name"] for e in all_events if e["id"] == i))
    st.session_state.event_id = event_id
    event = store.get_event(con, event_id)

    # Dashboard
    sent = [b for b in businesses if store.get_request(con, event_id, b["id"])]
    matched = [m for m in store.matches(con) if m[0] == event_id]
    confirmed = [m for m in matched if store.is_confirmed(con, *m)]
    c1, c2, c3 = st.columns(3)
    c1.metric("Requests sent", len(sent))
    c2.metric("Matches", len(matched))
    c3.metric("Confirmed sponsors", len(confirmed))

    # Drafting step
    pending = st.session_state.get("drafting")
    if pending:
        business = biz_by_id[pending]
        st.subheader(f"Request to {business['name']}")
        key = f"draft_{event_id}_{pending}"
        if key not in st.session_state:
            with st.spinner("Writing a personalized request…"):
                draft, source = ai.generate_outreach(event, business, event["organizer"])
            st.session_state[key] = draft
            st.session_state[key + "_src"] = source
        ai_badge(st.session_state[key + "_src"])
        message = st.text_area("Your message", key=key, height=300)

        def clear_draft():
            st.session_state.pop(key, None)
            st.session_state.pop(key + "_src", None)

        c1, c2, c3 = st.columns(3)
        if c2.button("↻ Regenerate", width="stretch"):
            clear_draft()  # next rerun asks Gemini for a fresh draft
            st.rerun()
        if c1.button("Send request", type="primary", width="stretch"):
            store.save_request(con, event_id, pending, message, st.session_state[key + "_src"])
            store.swipe(con, event_id, pending, "student", True)
            if store.liked(con, event_id, pending, "business"):
                st.session_state.flash = f"It's a match! {business['name']} already liked your event. Chat is open on the Matches page."
            else:
                st.session_state.flash = f"Request sent to {business['name']}."
            del st.session_state.drafting
            clear_draft()
            st.rerun()
        if c3.button("Cancel", width="stretch"):
            del st.session_state.drafting
            clear_draft()  # so a failed draft is never reused
            st.rerun()
        return

    if "flash" in st.session_state:
        st.success(st.session_state.pop("flash"))

    # Swipe deck
    st.subheader("Recommended businesses")
    deck = matching.rank_businesses(event, businesses, store.swiped_ids(con, event_id, "student"))
    if not deck:
        st.info("You've seen every business that fits this event's needs.")
        return
    card = deck[0]
    with st.container(border=True):
        st.markdown(f"### {card['name']}")
        st.caption(f"{card['category']} · match score {card['score']}")
        st.write(card["about"])
        st.markdown("**Why we recommend it**")
        for r in card["reasons"]:
            st.markdown(f"- {r}")
        c1, c2 = st.columns(2)
        if c1.button("✕ Pass", width="stretch"):
            store.swipe(con, event_id, card["id"], "student", False)
            st.rerun()
        if c2.button("♥ Interested", type="primary", width="stretch"):
            st.session_state.drafting = card["id"]
            st.rerun()
    st.caption(f"{len(deck) - 1} more businesses in your deck")


# ---------------- Business ----------------
def business_page() -> None:
    business_id = st.selectbox("Your business", [b["id"] for b in businesses],
                               format_func=lambda i: biz_by_id[i]["name"])
    business = biz_by_id[business_id]
    st.title(f"Welcome, {business['name']}")

    if "flash" in st.session_state:
        st.success(st.session_state.pop("flash"))

    done = store.business_swiped_events(con, business_id)
    open_events = [e for e in store.events(con) if e["id"] not in done]
    requests = [e for e in open_events if store.get_request(con, e["id"], business_id)]
    others = [e for e in open_events if not store.get_request(con, e["id"], business_id)]

    def event_card(e, request=None):
        with st.container(border=True):
            st.markdown(f"### {e['name']}")
            st.caption(f"{e['club']} · {e['date']} · ~{e['attendance']} students")
            st.write(e["description"])
            st.markdown(f"**Looking for:** {', '.join(e['needs'])}  \n**Sponsors get:** {e['perks']}")
            if request:
                st.markdown("**Their message**")
                st.text(request["message"])
            c1, c2 = st.columns(2)
            if c1.button("✕ Pass", key=f"p{e['id']}", width="stretch"):
                store.swipe(con, e["id"], business_id, "business", False)
                st.rerun()
            if c2.button("♥ Interested", key=f"i{e['id']}", type="primary", width="stretch"):
                store.swipe(con, e["id"], business_id, "business", True)
                if store.liked(con, e["id"], business_id, "student"):
                    st.session_state.flash = f"It's a match with {e['club']}! Chat is open on the Matches page."
                else:
                    st.session_state.flash = f"Interest sent. If {e['club']} likes you back, you'll match."
                st.rerun()

    st.subheader(f"Requests from students ({len(requests)})")
    if not requests:
        st.caption("No new requests.")
    for e in requests:
        event_card(e, store.get_request(con, e["id"], business_id))

    st.subheader(f"Browse upcoming events ({len(others)})")
    if not others:
        st.caption("No other events right now.")
    for e in others:
        event_card(e)


# ---------------- Matches ----------------
def matches_page() -> None:
    st.title("Matches")
    found = store.matches(con)
    if not found:
        st.info("No matches yet. A chat opens when a student and a business both swipe right.")
        return
    labels = {m: f"{store.get_event(con, m[0])['name']} × {biz_by_id[m[1]]['name']}" for m in found}
    pick = st.selectbox("Conversation", found, format_func=labels.get)
    event_id, business_id = pick
    event, business = store.get_event(con, event_id), biz_by_id[business_id]

    if store.is_confirmed(con, event_id, business_id):
        st.success(f"Confirmed: {business['name']} is sponsoring {event['name']}.")
    for m in store.get_messages(con, event_id, business_id):
        name = event["organizer"] if m["sender"] == "student" else business["name"]
        with st.chat_message("user" if m["sender"] == "student" else "assistant", avatar="🎓" if m["sender"] == "student" else "🏪"):
            st.markdown(f"**{name}:** {m['body']}")

    sender = st.radio("Send as", ["student", "business"], horizontal=True,
                      format_func=lambda s: event["organizer"] if s == "student" else business["name"])
    text = st.chat_input("Write a message")
    if text:
        store.add_message(con, event_id, business_id, sender, text)
        st.rerun()
    if not store.is_confirmed(con, event_id, business_id):
        if st.button("Confirm collaboration", type="primary"):
            store.confirm(con, event_id, business_id)
            st.rerun()


{"Student organizer": student_page, "Business": business_page, "Matches": matches_page}[role]()
