"""Rule-based ranking and mutual-match logic.

Ranking is deliberately NOT done by the LLM: with a few dozen businesses, a
transparent score is faster, free, repeatable, and lets us show the student
*why* a business was recommended.
"""

WEIGHTS = {
    "need_overlap": 40,   # per need the business can cover
    "past_sponsor": 25,
    "targets_students": 15,
    "distance": 20,       # full points at 0 miles, none at MAX_MILES or more
}
MAX_MILES = 5.0


def score_business(event: dict, business: dict) -> tuple[int, list[str]]:
    """Return (score, reasons) for how well a business fits an event."""
    score = 0
    reasons = []

    overlap = sorted(set(event["needs"]) & set(business["offers"]))
    if overlap:
        score += WEIGHTS["need_overlap"] * len(overlap)
        reasons.append("Offers " + ", ".join(overlap))

    if business["past_sponsor"]:
        score += WEIGHTS["past_sponsor"]
        reasons.append("Has sponsored student events before")

    if business["targets_students"]:
        score += WEIGHTS["targets_students"]
        reasons.append("Markets to students")

    closeness = max(0.0, 1 - business["miles"] / MAX_MILES)
    score += round(WEIGHTS["distance"] * closeness)
    reasons.append(f"{business['miles']} miles from campus")

    return score, reasons


def rank_businesses(event: dict, businesses: list[dict], already_swiped: set[int]) -> list[dict]:
    """Businesses the student hasn't swiped on yet, best fit first.

    Businesses that cover none of the event's needs are left out.
    """
    ranked = []
    for b in businesses:
        if b["id"] in already_swiped:
            continue
        score, reasons = score_business(event, b)
        if not set(event["needs"]) & set(b["offers"]):
            continue
        ranked.append({**b, "score": score, "reasons": reasons})
    return sorted(ranked, key=lambda b: (-b["score"], b["miles"]))


def is_mutual_match(student_liked: bool, business_liked: bool) -> bool:
    """A chat opens only when both sides swiped right."""
    return student_liked and business_liked
