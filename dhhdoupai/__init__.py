"""斗牌游戏辅助分析工具。"""

from .cards import Card, CARDS, CARD_BY_NAME, RARITY_PROB
from .recipes import Recipe, RECIPES
from .engine import GameState, Analyzer, max_match, card_matches
from .probability import (
    approx_completion_prob,
    effective_future_draws,
    evaluate_discards,
    expected_values,
    prob_at_least_k_in_n,
    simulate_best_submitted_score,
    simulate_completion_prob,
    single_draw_prob,
)

__all__ = [
    "Card",
    "CARDS",
    "CARD_BY_NAME",
    "RARITY_PROB",
    "Recipe",
    "RECIPES",
    "GameState",
    "Analyzer",
    "max_match",
    "card_matches",
    "single_draw_prob",
    "prob_at_least_k_in_n",
    "effective_future_draws",
    "approx_completion_prob",
    "simulate_completion_prob",
    "simulate_best_submitted_score",
    "evaluate_discards",
    "expected_values",
]
