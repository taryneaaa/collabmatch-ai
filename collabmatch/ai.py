"""AI handler: drafts personalized sponsorship requests with the Gemini API.

The LLM has ONE job in the MVP: turn structured event + business data into a
short, specific outreach message the student can edit before sending.
"""

import os

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")

SYSTEM_INSTRUCTION = (
    "You write short sponsorship requests from college student organizers to "
    "local small businesses. Be warm, specific and professional. Never invent "
    "facts that are not in the details you are given."
)


def build_prompt(event: dict, business: dict, organizer: str) -> str:
    """Combine event and business details into the prompt sent to the LLM."""
    overlap = sorted(set(event["needs"]) & set(business["offers"]))
    ask = ", ".join(overlap) if overlap else ", ".join(event["needs"])
    return f"""Write a sponsorship request email.

EVENT
- Name: {event['name']}
- Host club: {event['club']}
- Date: {event['date']}
- Expected attendance: {event['attendance']} students
- Description: {event['description']}

BUSINESS
- Name: {business['name']} ({business['category']})
- Contact: {business['contact']}
- About: {business['about']}

WHAT TO ASK FOR: {ask}
WHAT THE BUSINESS GETS: {event['perks']}
SIGN OFF AS: {organizer}

Rules:
- Subject line first, starting with "Subject:".
- Under 150 words in the body.
- Mention one detail about the business that shows the email is not generic.
- End with one clear next step (a reply or a short call).
"""


def template_draft(event: dict, business: dict, organizer: str) -> str:
    """Fallback used when no API key is set or the API call fails."""
    overlap = sorted(set(event["needs"]) & set(business["offers"]))
    ask = " and ".join(overlap) if overlap else "support"
    first_name = business["contact"].split()[0]
    return (
        f"Subject: Partnering with {event['club']} for {event['name']}\n\n"
        f"Hi {first_name},\n\n"
        f"I'm {organizer} from {event['club']}. On {event['date']} we're hosting "
        f"{event['name']} for about {event['attendance']} students, and we'd love "
        f"{business['name']}'s help with {ask}. In return we can offer: {event['perks']}.\n\n"
        f"Would you be open to a quick reply or a 10-minute call this week?\n\n"
        f"Thank you,\n{organizer}"
    )


def generate_outreach(event: dict, business: dict, organizer: str) -> tuple[str, str]:
    """Return (draft, source).

    source is 'gemini', 'template: no API key', or 'template: <error>' so the
    UI can say exactly why a draft fell back.
    """
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return template_draft(event, business, organizer), "template: no API key"
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=MODEL,
            contents=build_prompt(event, business, organizer),
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                temperature=0.7,
            ),
        )
        text = (response.text or "").strip()
        if not text:
            raise ValueError("empty response")
        return text, "gemini"
    except Exception as err:  # API down, quota hit, bad key: keep the app usable
        return template_draft(event, business, organizer), f"template: {type(err).__name__}: {err}"[:300]
