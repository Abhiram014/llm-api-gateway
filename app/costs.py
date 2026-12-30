import logging

from app.config import settings
from app.schemas import Usage

logger = logging.getLogger(__name__)

FREE_MODEL_PREFIXES = ("mock", "llama")


def calculate_cost(model: str, usage: Usage) -> float:
    """Estimated cost in USD for one response, from the configured price list."""
    if model.startswith(FREE_MODEL_PREFIXES):
        return 0.0

    prices = settings.model_prices.get(model)
    if prices is None:
        logger.warning("No price configured for model %s; counting cost as $0", model)
        return 0.0

    input_price, output_price = prices
    return (usage.prompt_tokens * input_price + usage.completion_tokens * output_price) / 1_000_000
