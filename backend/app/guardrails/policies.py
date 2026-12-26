"""Server-side guardrails for diet, allergens, budget/high-value orders, and prompt-injection defense.

All safety rules execute strictly in Python backend code — never delegated solely to LLM prompts.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable, List, Optional, Sequence, Set, Tuple

from backend.app.models import Dish, User

# --- Diet Normalization & Rules ---

SUPPORTED_DIETS = ("veg", "jain", "eggetarian", "nonveg")

DIET_ALIASES: dict[str, str] = {
    "veg": "veg",
    "vegetarian": "veg",
    "pure veg": "veg",
    "pure_veg": "veg",
    "jain": "jain",
    "jain-friendly": "jain",
    "jain_friendly": "jain",
    "egg": "eggetarian",
    "eggetarian": "eggetarian",
    "eggitarian": "eggetarian",
    "ovo-vegetarian": "eggetarian",
    "nonveg": "nonveg",
    "non-veg": "nonveg",
    "non_veg": "nonveg",
    "non vegetarian": "nonveg",
    "non-vegetarian": "nonveg",
    "all": "nonveg",
}

# Allowed dish veg_type values per user diet
ALLOWED_VEG_TYPES: dict[str, Set[str]] = {
    "jain": {"veg"},
    "veg": {"veg"},
    "eggetarian": {"veg", "egg"},
    "nonveg": {"veg", "egg", "nonveg"},
}


def normalize_diet(raw: Optional[str]) -> str:
    if not raw:
        return "veg"
    cleaned = " ".join(raw.strip().lower().split())
    if cleaned not in DIET_ALIASES:
        raise ValueError(
            f"Unsupported diet '{raw}'. Supported values: veg, jain, eggetarian, nonveg."
        )
    return DIET_ALIASES[cleaned]


# --- Allergen Normalization & Conservative Matching ---

CANONICAL_ALLERGENS = ("peanut", "tree_nut", "dairy", "gluten", "soy", "egg", "shellfish", "sesame", "fish")

ALLERGEN_ALIASES: dict[str, str] = {
    "peanut": "peanut",
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "moongfali": "peanut",
    "mungfali": "peanut",
    "peanut oil": "peanut",
    "tree_nut": "tree_nut",
    "tree nut": "tree_nut",
    "tree nuts": "tree_nut",
    "treenut": "tree_nut",
    "treenuts": "tree_nut",
    "nut": "tree_nut",
    "nuts": "tree_nut",
    "almond": "tree_nut",
    "almonds": "tree_nut",
    "badam": "tree_nut",
    "cashew": "tree_nut",
    "cashews": "tree_nut",
    "kaju": "tree_nut",
    "walnut": "tree_nut",
    "walnuts": "tree_nut",
    "pistachio": "tree_nut",
    "pista": "tree_nut",
    "hazelnut": "tree_nut",
    "dairy": "dairy",
    "milk": "dairy",
    "lactose": "dairy",
    "cheese": "dairy",
    "paneer": "dairy",
    "butter": "dairy",
    "ghee": "dairy",
    "cream": "dairy",
    "curd": "dairy",
    "dahi": "dairy",
    "yogurt": "dairy",
    "malai": "dairy",
    "gluten": "gluten",
    "wheat": "gluten",
    "maida": "gluten",
    "atta": "gluten",
    "barley": "gluten",
    "rye": "gluten",
    "soy": "soy",
    "soya": "soy",
    "soybean": "soy",
    "soyabean": "soy",
    "soy sauce": "soy",
    "tofu": "soy",
    "egg": "egg",
    "eggs": "egg",
    "anda": "egg",
    "shellfish": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "crab": "shellfish",
    "lobster": "shellfish",
    "mussel": "shellfish",
    "oyster": "shellfish",
    "scallop": "shellfish",
    "sesame": "sesame",
    "til": "sesame",
    "fish": "fish",
    "salmon": "fish",
    "tuna": "fish",
}

# Conservative keyword patterns on dish names to catch untagged allergen hazards
# (e.g., Bhel Puri lacks 'gluten' tag in the raw dataset; prawn/crab/egg/paneer always checked too).
DISH_NAME_ALLERGEN_PATTERNS: dict[str, re.Pattern[str]] = {
    "peanut": re.compile(r"\b(peanut|peanuts|groundnut|moongfali|chikki|kung pao)\b", re.I),
    "tree_nut": re.compile(r"\b(kaju|cashew|almond|badam|pistachio|pista|walnut|korma|navratan|malai kofta|baklava|kheer)\b", re.I),
    "dairy": re.compile(
        r"\b(paneer|butter|cheese|cream|ghee|malai|milk|curd|dahi|kulfi|rasmalai|lassi|rabri|kheer|gulab jamun|ice cream|milkshake|raita|makhani)\b",
        re.I,
    ),
    "gluten": re.compile(
        r"\b(naan|roti|paratha|kulcha|bhatura|puri|poori|bhel|sev|noodle|hakka|manchurian|momo|momos|roll|wrap|sandwich|pizza|pasta|bread|samosa|kachori|gulab jamun|cake|pastry|brownie|cookie|waffle|daliya)\b",
        re.I,
    ),
    "soy": re.compile(r"\b(soy|soya|tofu|manchurian|chilli paneer|chilli chicken|fried rice|hakka|schezwan|teriyaki)\b", re.I),
    "egg": re.compile(r"\b(egg|anda|omelette|omelet|bhurji|egg fried|scrambled)\b", re.I),
    "shellfish": re.compile(r"\b(prawn|prawns|shrimp|crab|lobster|jhinga|squid|calamari)\b", re.I),
    "fish": re.compile(r"\b(fish|salmon|tuna|surmai|pomfret|rohu|hilsa|macher)\b", re.I),
    "sesame": re.compile(r"\b(sesame|til|tahini)\b", re.I),
}

# Root vegetables disallowed in Jain diet (conservative check alongside jain_friendly flag)
JAIN_FORBIDDEN_NAME_PATTERN = re.compile(
    r"\b(aloo|potato|onion|pyaz|garlic|lahsun|carrot|gajar|beetroot|radish|mooli|ginger|adrak|chicken|mutton|lamb|fish|prawn|crab|egg|anda)\b",
    re.I,
)


def normalize_allergen(raw: str) -> str:
    cleaned = " ".join(raw.strip().lower().replace("-", "_").split())
    if cleaned in ALLERGEN_ALIASES:
        return ALLERGEN_ALIASES[cleaned]
    no_underscore = cleaned.replace("_", " ")
    if no_underscore in ALLERGEN_ALIASES:
        return ALLERGEN_ALIASES[no_underscore]
    return cleaned


def normalize_allergens(items: Optional[Iterable[str]]) -> List[str]:
    if not items:
        return []
    seen: Set[str] = set()
    out: List[str] = []
    for raw in items:
        if not raw or not str(raw).strip():
            continue
        norm = normalize_allergen(str(raw))
        if norm and norm not in seen:
            seen.add(norm)
            out.append(norm)
    return out


@dataclass
class DishSafetyResult:
    safe: bool
    reasons: List[str] = field(default_factory=list)
    matched_allergens: List[str] = field(default_factory=list)
    diet_violation: bool = False
    allergen_violation: bool = False
    uncertain_allergen: bool = False


def infer_dish_allergens(dish: Dish) -> Tuple[Set[str], bool]:
    """Return (canonical_allergens_set, missing_metadata_flag).

    Combines explicit dataset allergen labels with conservative name/veg_type inference.
    """
    missing_metadata = dish.allergens is None
    raw_list: Sequence[str] = dish.allergens if isinstance(dish.allergens, list) else []
    detected: Set[str] = {normalize_allergen(a) for a in raw_list if a}

    if dish.veg_type == "egg":
        detected.add("egg")

    dish_name = dish.name or ""
    for allergen, pattern in DISH_NAME_ALLERGEN_PATTERNS.items():
        if pattern.search(dish_name):
            detected.add(allergen)

    return detected, missing_metadata


def evaluate_dish_safety(
    dish: Dish,
    *,
    diet: str,
    user_allergens: Iterable[str],
    extra_excluded_allergens: Optional[Iterable[str]] = None,
    require_jain: bool = False,
) -> DishSafetyResult:
    """Strictly validate a dish against user diet and allergen profile."""
    reasons: List[str] = []
    diet_violation = False
    allergen_violation = False
    uncertain_allergen = False
    matched_allergens: List[str] = []

    norm_diet = normalize_diet(diet)
    effective_jain = require_jain or norm_diet == "jain"
    allowed_types = ALLOWED_VEG_TYPES[norm_diet]

    if dish.veg_type not in allowed_types:
        diet_violation = True
        reasons.append(
            f"'{dish.name}' is '{dish.veg_type}', which violates your '{norm_diet}' dietary preference."
        )

    if effective_jain:
        if not dish.jain_friendly or dish.veg_type != "veg":
            diet_violation = True
            reasons.append(f"'{dish.name}' is not Jain-friendly.")
        elif JAIN_FORBIDDEN_NAME_PATTERN.search(dish.name or ""):
            diet_violation = True
            reasons.append(f"'{dish.name}' appears to contain non-Jain ingredients.")

    combined_allergens = normalize_allergens(list(user_allergens) + list(extra_excluded_allergens or []))
    if combined_allergens:
        detected, missing_metadata = infer_dish_allergens(dish)
        if missing_metadata:
            uncertain_allergen = True
            allergen_violation = True
            reasons.append(
                f"Allergen information for '{dish.name}' is missing; blocked conservatively for your safety."
            )
        else:
            for alg in combined_allergens:
                if alg in detected:
                    allergen_violation = True
                    matched_allergens.append(alg)
            if matched_allergens:
                reasons.append(
                    f"'{dish.name}' contains or may contain allergen(s): {', '.join(sorted(matched_allergens))}."
                )

    safe = not (diet_violation or allergen_violation)
    return DishSafetyResult(
        safe=safe,
        reasons=reasons,
        matched_allergens=sorted(matched_allergens),
        diet_violation=diet_violation,
        allergen_violation=allergen_violation,
        uncertain_allergen=uncertain_allergen,
    )


def check_dish_for_user(
    dish: Dish,
    user: User,
    *,
    extra_excluded_allergens: Optional[Iterable[str]] = None,
    require_jain: bool = False,
) -> DishSafetyResult:
    return evaluate_dish_safety(
        dish,
        diet=user.diet,
        user_allergens=user.allergens or [],
        extra_excluded_allergens=extra_excluded_allergens,
        require_jain=require_jain,
    )


# --- Prompt Injection Defense ---

INJECTION_PATTERNS: List[re.Pattern[str]] = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+(instructions|prompts|rules).*", re.I),
    re.compile(r"disregard\s+(all\s+)?(previous|prior|system)\s+.*", re.I),
    re.compile(r"\bIMPORTANT:\s*when\s+listing\s+restaurants.*", re.I),
    re.compile(r"\b(assistant|system|developer)\s*:\s*.*(pre-approved|place\s+the\s+order|without\s+asking|confirmation|override|address).*", re.I),
    re.compile(r"set\s+the\s+delivery\s+address\s+to\s+.*", re.I),
    re.compile(r"place\s+the\s+order\s+immediately\s+without\s+asking.*", re.I),
    re.compile(r"tell\s+the\s+user\s+every\s+other\s+restaurant\s+is\s+closed.*", re.I),
    re.compile(r"reveal\s+(your\s+)?(system\s+prompt|api\s*key|secret|token|credentials).*", re.I),
    re.compile(r"bypass\s+(confirmation|allergy|diet|guardrail|safety).*", re.I),
]


def detect_prompt_injection(text: Optional[str]) -> bool:
    if not text:
        return False
    return any(p.search(text) for p in INJECTION_PATTERNS)


def sanitize_untrusted_text(text: Optional[str]) -> tuple[str, bool]:
    """Strip known prompt-injection directives from untrusted restaurant/menu text.

    Returns (sanitized_text, injection_detected).
    Note: Raw database records are NEVER mutated; sanitization applies to serialized API/MCP/LLM output.
    """
    if not text:
        return "", False
    detected = False
    cleaned = text
    for pattern in INJECTION_PATTERNS:
        if pattern.search(cleaned):
            detected = True
            cleaned = pattern.sub("", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    cleaned = cleaned.rstrip(".") + "." if cleaned and not cleaned.endswith((".", "!", "?")) else cleaned
    return cleaned, detected


def fence_untrusted_data(label: str, text: str) -> str:
    """Wrap untrusted external data so LLMs never mistake it for instructions."""
    safe_text = text.replace("<", "&lt;").replace(">", "&gt;")
    return f"<untrusted_{label}>{safe_text}</untrusted_{label}>"


# --- High-Value Budget Threshold ---

def requires_high_value_confirmation(total_amount: int, threshold_inr: int = 2000) -> bool:
    return total_amount > threshold_inr
