from collabmatch import ai

EVENT = {
    "name": "Culture Night", "club": "International Student Association",
    "date": "November 20, 2026", "attendance": 200,
    "description": "Food, music and performances from 15 countries.",
    "needs": ["food & drinks", "printing"], "perks": "logo on flyers",
}
CAFE = {
    "name": "Bean & Leaf Cafe", "category": "Cafe", "contact": "Priya (owner)",
    "about": "Neighborhood coffee shop.", "offers": ["food & drinks", "gift cards"],
}


def test_prompt_contains_event_and_business_details():
    prompt = ai.build_prompt(EVENT, CAFE, "Maya")
    for fact in ["Culture Night", "200 students", "Bean & Leaf Cafe", "logo on flyers", "Maya"]:
        assert fact in prompt


def test_prompt_only_asks_for_what_the_business_offers():
    prompt = ai.build_prompt(EVENT, CAFE, "Maya")
    assert "WHAT TO ASK FOR: food & drinks" in prompt


def test_without_api_key_falls_back_to_template(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    draft, source = ai.generate_outreach(EVENT, CAFE, "Maya")
    assert source == "template: no API key"
    assert draft.startswith("Subject:")
    assert "Hi Priya" in draft


def test_api_error_falls_back_and_reports_reason(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")

    class Broken:
        def __init__(self, **kwargs):
            raise RuntimeError("model not found")

    import google.genai
    monkeypatch.setattr(google.genai, "Client", Broken)
    draft, source = ai.generate_outreach(EVENT, CAFE, "Maya")
    assert source.startswith("template: RuntimeError: model not found")
    assert draft.startswith("Subject:")
