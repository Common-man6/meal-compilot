# -*- coding: utf-8 -*-
from services.intent_parser import parse_meal_intent


def test_total_party_size_wins_over_subgroup_count():
    text = "\u4e09\u4e2a\u4eba\u5403\uff0c\u4e00\u4e2a\u4eba\u60f3\u51fa\u7247\uff0c\u5176\u4ed6\u4eba\u8981\u6c42\u5473\u9053\u597d\uff0c\u80fd\u63a5\u53d7\u6392\u961f\u534a\u5c0f\u65f6\u4ee5\u5185"
    intent = parse_meal_intent(text, [])

    assert intent["partySize"] == 3
    assert intent["scene"] != "solo"
    assert intent["photoNeed"] == "important"
    assert {"taste", "photo"}.issubset(set(intent["priorityAspects"]))
    assert intent["waitToleranceMinutes"] == 30
    assert intent["commonConstraints"] == {"waitToleranceMinutes": 30}

    groups = intent["groupPreferences"]
    assert {
        "count": 1,
        "preferences": {"photoNeed": "important", "priorityAspects": ["photo"]},
        "constraints": {},
    } in groups
    assert {
        "count": 2,
        "preferences": {"priorityAspects": ["taste"]},
        "constraints": {},
    } in groups


def test_single_solo_input_keeps_empty_group_preferences():
    intent = parse_meal_intent("\u6211\u4e00\u4e2a\u4eba\u5403", [])

    assert intent["partySize"] == 1
    assert intent["scene"] == "solo"
    assert intent["groupPreferences"] == []
    assert intent["commonConstraints"] == {}
