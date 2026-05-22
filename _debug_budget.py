import os, sys
os.environ["LLM_MODE"] = "rule_only"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from services.replan import _fallback_replan_delta, _parse_budget, _has_budget_upper_bound_language

text = "现在预算改成100以内"
budget = _parse_budget(text)
has_upper = _has_budget_upper_bound_language(text)
print(f"budget={budget}, has_upper={has_upper}")

# Simulate fallback
base_intent = {
    "budgetMax": None,
    "budgetIntent": "flexible",
    "priceSensitivity": "low",
    "budgetFlexibility": "high",
    "scene": "date",
    "priorityAspects": ["environment", "taste"],
    "dietConstraints": [],
    "avoidRisks": [],
    "cuisinePreference": [],
    "toleratedWeaknesses": [],
    "conflictPoints": [],
    "partySize": 2,
}

delta = _fallback_replan_delta(text, base_intent, None, None)
print("\nDelta operations:")
for op in delta.get("operations", []):
    print(f"  {op.get('op')} {op.get('field')} = {op.get('value')} (old: {op.get('oldValue')})")
print(f"Source: {delta.get('source')}")
print(f"Replan type: {delta.get('replanType')}")
