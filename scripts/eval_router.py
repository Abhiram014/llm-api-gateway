"""Evaluate the router on the labelled prompts: accuracy, mistakes, and API cost.

The HELD_OUT set was never used to write the rules, so its accuracy is the honest number.

Usage: python -m scripts.eval_router
"""

import math

from app.config import settings
from app.costs import calculate_cost
from app.router import classify
from app.schemas import Usage
from scripts.router_prompts import EASY, HARD, HELD_OUT, MAIN

# We can't know how long each answer would be, so every answer is assumed to be this long.
# Then cost depends only on which model each prompt is sent to.
ASSUMED_ANSWER_TOKENS = 300


def model_for(difficulty: str) -> str:
    return settings.router_hard_model if difficulty == HARD else settings.router_easy_model


def cost(prompt: str, model: str) -> float:
    prompt_tokens = math.ceil(len(prompt) / 4)
    usage = Usage(
        prompt_tokens=prompt_tokens,
        completion_tokens=ASSUMED_ANSWER_TOKENS,
        total_tokens=prompt_tokens + ASSUMED_ANSWER_TOKENS,
    )
    return calculate_cost(model, usage)


def evaluate(name: str, prompts: list[tuple[str, str]]) -> None:
    counts = {(EASY, EASY): 0, (EASY, HARD): 0, (HARD, EASY): 0, (HARD, HARD): 0}
    mistakes = []
    for prompt, label in prompts:
        predicted, score, reasons = classify(prompt)
        counts[(label, predicted)] += 1
        if predicted != label:
            mistakes.append((label, predicted, score, reasons, prompt))

    correct = counts[(EASY, EASY)] + counts[(HARD, HARD)]
    total = len(prompts)
    print(f"\n=== {name}: {correct}/{total} correct ({100 * correct / total:.0f}%) ===")
    print("                    routed easy   routed hard")
    print(
        f"  labelled easy     {counts[(EASY, EASY)]:>11}   {counts[(EASY, HARD)]:>11}   <- wasted money"
    )
    print(f"  labelled hard     {counts[(HARD, EASY)]:>11}   {counts[(HARD, HARD)]:>11}")
    print("                              ^ weaker answers")

    for label, predicted, score, reasons, prompt in mistakes:
        print(
            f"  WRONG: labelled {label}, routed {predicted} (score {score}, {reasons}): {prompt[:70]}"
        )


def compare_costs(prompts: list[tuple[str, str]]) -> None:
    strong = settings.router_hard_model
    always_strong = sum(cost(prompt, strong) for prompt, _ in prompts)
    perfect = sum(cost(prompt, model_for(label)) for prompt, label in prompts)
    routed = sum(cost(prompt, model_for(classify(prompt)[0])) for prompt, _ in prompts)
    sent_cheap = sum(classify(prompt)[0] == EASY for prompt, _ in prompts)

    def saving(value: float) -> float:
        return 100 * (always_strong - value) / always_strong if always_strong else 0.0

    print(
        f"\n=== API cost for all {len(prompts)} prompts ({ASSUMED_ANSWER_TOKENS}-token answers) ==="
    )
    print(f"  Always {strong}:    ${always_strong:.6f}")
    print(f"  Router:               ${routed:.6f}  ({saving(routed):.0f}% saved)")
    print(f"  Perfect router:       ${perfect:.6f}  ({saving(perfect):.0f}% saved)")
    print(f"  Sent to {settings.router_easy_model}: {sent_cheap}/{len(prompts)} prompts")


if __name__ == "__main__":
    evaluate("Main set (rules were written on these)", MAIN)
    evaluate("Held-out set (never seen while writing rules)", HELD_OUT)
    compare_costs(MAIN + HELD_OUT)
