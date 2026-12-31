"""Pick a model for "model": "auto" with simple, explainable rules.

Easy prompts go to the cheap model, hard ones to the strong model. Every decision records
the reasons (signals) that led to it.
"""

import re
from dataclasses import dataclass, field

from app.config import settings
from app.schemas import ChatCompletionRequest

# Each group that matches adds 2 points: one clear sign the prompt needs a strong model.
STRONG_SIGNALS = {
    "code": [
        r"\b(write|implement|refactor|debug)\b.*\b(function|class|script|query|code|program|component|tests?)\b",
        r"\bsql\b",
        r"\bbash\b",
        r"\bpytest\b",
        r"\bunit tests?\b",
        r"\b(error|exception|traceback|exit code)\b",
        r"\bdef ",
        r"```",
        r"\n\s{2,}\S",  # an indented line: pasted code
    ],
    "reasoning": [
        r"\bprove\b",
        r"\bshow that\b",
        r"\bstep by step\b",
        r"\bsolve\b",
        r"\bshow(ing)? (your )?work\b",
        r"\btime complexity\b",
        r"\bwalk (me )?through\b",
    ],
    "analysis": [
        r"\bcompare\b",
        r"\bpros and cons\b",
        r"\btrade-?offs?\b",
        r"\banaly[sz]e\b",
        r"\bversus\b",
        r"\bvs\.?\s",
        r"\brecommend one\b",
    ],
    "planning or long writing": [
        r"\bdesign\b",
        r"\bplan\b",
        r"\bessay\b",
        r"\bproposal\b",
        r"\boutline\b",
        r"\bstrategy\b",
        r"\bitinerary\b",
        r"\b\d+-word\b",
        r"\bschema\b",
    ],
}

# Each adds 1 point: a hint, not enough alone.
WEAK_SIGNALS = {
    "asks why": r"\bwhy\b",
    "asks to explain": r"\bexplain\b",
    "asks for exactness": r"\bexact(ly)?\b",
}

# Each takes 2 points away: the user is asking for something simple.
EASY_SIGNALS = {
    "asks for a simple explanation": r"like i'?m (5|five)\b",
}

HARD_THRESHOLD = 2
LONG_PROMPT_WORDS = 25
MANY_NUMBERS = 3


@dataclass
class RouteDecision:
    model: str
    difficulty: str  # "easy" or "hard"
    score: int
    reasons: list[str] = field(default_factory=list)


def classify(prompt: str) -> tuple[str, int, list[str]]:
    """Score a prompt: return ("easy" or "hard", points, the reasons for the points)."""
    text = prompt.lower()
    score = 0
    reasons = []

    for name, patterns in STRONG_SIGNALS.items():
        if any(re.search(pattern, text) for pattern in patterns):
            score += 2
            reasons.append(name)

    if len(re.findall(r"\d+(?:[.,]\d+)*", text)) >= MANY_NUMBERS:
        score += 2
        reasons.append("many numbers (a word problem)")

    for name, pattern in WEAK_SIGNALS.items():
        if re.search(pattern, text):
            score += 1
            reasons.append(name)

    if len(text.split()) >= LONG_PROMPT_WORDS:
        score += 1
        reasons.append("long prompt")

    for name, pattern in EASY_SIGNALS.items():
        if re.search(pattern, text):
            score -= 2
            reasons.append(name)

    difficulty = "hard" if score >= HARD_THRESHOLD else "easy"
    return difficulty, score, reasons


def route(request: ChatCompletionRequest) -> RouteDecision:
    """Decide which real model answers a "model": "auto" request, based on the last user message."""
    user_messages = [m.content for m in request.messages if m.role == "user"]
    prompt = user_messages[-1] if user_messages else ""

    difficulty, score, reasons = classify(prompt)
    model = settings.router_hard_model if difficulty == "hard" else settings.router_easy_model
    return RouteDecision(model=model, difficulty=difficulty, score=score, reasons=reasons)
