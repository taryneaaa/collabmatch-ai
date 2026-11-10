from collabmatch.matching import is_mutual_match, rank_businesses, score_business

EVENT = {"needs": ["food & drinks", "printing"]}

CAFE = {"id": 1, "offers": ["food & drinks"], "past_sponsor": True, "targets_students": True, "miles": 0.0}
PRINTER = {"id": 2, "offers": ["printing"], "past_sponsor": False, "targets_students": False, "miles": 5.0}
FLORIST = {"id": 3, "offers": ["decorations"], "past_sponsor": True, "targets_students": True, "miles": 0.5}


def test_score_adds_up_every_factor():
    score, reasons = score_business(EVENT, CAFE)
    assert score == 40 + 25 + 15 + 20
    assert "Offers food & drinks" in reasons


def test_far_business_gets_no_distance_points():
    score, _ = score_business(EVENT, PRINTER)
    assert score == 40


def test_ranking_drops_businesses_that_cover_no_needs():
    ranked = rank_businesses(EVENT, [PRINTER, FLORIST, CAFE], already_swiped=set())
    assert [b["id"] for b in ranked] == [1, 2]


def test_ranking_skips_businesses_already_swiped():
    ranked = rank_businesses(EVENT, [CAFE, PRINTER], already_swiped={1})
    assert [b["id"] for b in ranked] == [2]


def test_chat_opens_only_on_mutual_interest():
    assert is_mutual_match(True, True)
    assert not is_mutual_match(True, False)
    assert not is_mutual_match(False, True)
