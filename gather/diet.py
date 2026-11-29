"""Tell dietary needs (things the kitchen must respect) apart from food wishes.

"I'm allergic to peanuts", "vegetarian", "halal", "no pork"  -> dietary needs
"I'd love chicken and chips", "spicy please"                  -> food wishes

The model is asked to keep them apart; this is the safety net in code, so a liked
dish can never end up listed as a restriction (and an allergy never gets lost as a wish).
"""
import re

RESTRICTION = re.compile(
    r"allerg|intoleran|sensitiv|coeliac|celiac|vegetarian|vegan|pescatarian|plant[- ]based|halal|kosher|"
    r"gluten|lactose|\bnuts?\b|peanut|tree ?nut|shellfish|"
    r"diabet|sugar[- ]free|low[- ](salt|sodium|sugar|carb|fat)|keto|paleo|fodmap|"
    r"\bno\b|\bnot?\b|without|free\b|don'?t eat|doesn'?t eat|can'?t (eat|have)|avoid|teetotal|"
    r"non[- ]?alcohol|pregnan|jain|hindu|fasting|religious",
    re.I)


def is_restriction(item: str) -> bool:
    return bool(RESTRICTION.search(item or ""))


def split(items) -> tuple[list[str], list[str]]:
    """(dietary needs, food wishes) from whatever the model put under "dietary"."""
    needs, wishes = [], []
    for raw in items or []:
        item = " ".join(str(raw).split())[:60]
        if item:
            (needs if is_restriction(item) else wishes).append(item.lower() if is_restriction(item) else item)
    return needs, wishes


def _key(s: str) -> str:
    s = re.sub(r"\b(allergy|allergic|intolerance|intolerant|free|to|an?|the)\b", " ", s.lower())
    s = re.sub(r"(nut)s\b|(egg)s\b", r"\1\2", s)
    return " ".join(s.split())


def same(a: str, b: str) -> bool:
    """Does a correction ("not vegetarian", "nuts") refer to a recorded item ("vegetarian", "nut allergy")?"""
    ka, kb = _key(a), _key(b)
    return bool(ka and kb) and (ka == kb or ka in kb or kb in ka)
