"""概率模块。

结合稀有度公示概率 (S/A/B/C) + 剩余抽牌次数 + 牌库余量，
给出每个配方的 "完成概率 + 期望得分"。

提供两种算法:

1. approx_completion_prob
   解析式近似。对每个"缺口" (requirement shortage) 独立用二项分布估一个
   "N 次抽牌中至少抽到 k 张满足条件的卡" 的概率, 各缺口概率相乘。
   优点: 快。缺点: 忽略通配符重叠 (抽到月桂既满足"月桂×2"又能顶"任意A")
         以及抽牌次数被多个缺口共享带来的相关性, 是一个"上界近似"。

2. simulate_completion_prob (蒙特卡洛)
   直接模拟剩余所有抽牌 + 未来会翻开的公共牌, 用抽到的全量卡池再跑
   一次 max_match 判定完成。处理了所有通配符相关性, 精度靠 trials 控制。
   假设玩家总能腾出手牌上限, 即每抽一张都可以选择保留进"用于凑型的池子"
   (这等价于"抽完丢进大池, 让 max_match 挑最佳子集")。
"""

from __future__ import annotations

import random
from collections import Counter
from math import comb
from typing import Dict, List, Optional, Tuple

from .cards import (
    CARD_BY_NAME,
    CARDS,
    CATEGORIES,
    RARITIES,
    RARITY_PROB,
    Card,
)
from .recipes import RECIPES, Recipe

# 延后导入避免循环
from .engine import GameState, max_match, quick_feasible  # noqa: E402


# ---------------------------------------------------------------------------
# 基础: 单次抽牌的条件概率
# ---------------------------------------------------------------------------


def _rarity_remain_total(state: GameState, rarity: str) -> int:
    return sum(state.remain_of(c.name) for c in RARITIES.get(rarity, []))


def single_draw_prob(state: GameState, kind: str, value: str) -> float:
    """单次抽牌, 抽到满足 (kind,value) 要求的卡的概率。

    模型:
      - 每次抽牌先按公示概率决定稀有度 (S 8.36% / A 29.72% / B 49.54% / C 12.38%).
      - 同稀有度内按"剩余张数"加权选具体卡 (游戏未公示同稀有度内权重, 采用等权近似).
      - 若某稀有度已被抽尽, 近似认为那份概率会按比例重新分配到其他稀有度,
        这里为简单起见直接用原始稀有度概率 (会略微低估, 属于保守估计).
    """
    if kind == "card":
        card = CARD_BY_NAME.get(value)
        if card is None:
            return 0.0
        remain = state.remain_of(value)
        rarity_total = _rarity_remain_total(state, card.rarity)
        if rarity_total <= 0 or remain <= 0:
            return 0.0
        return RARITY_PROB[card.rarity] * (remain / rarity_total)

    if kind == "rarity":
        if _rarity_remain_total(state, value) <= 0:
            return 0.0
        return RARITY_PROB.get(value, 0.0)

    if kind == "category":
        p = 0.0
        for rarity in RARITY_PROB:
            rar_total = _rarity_remain_total(state, rarity)
            if rar_total <= 0:
                continue
            cat_remain = sum(
                state.remain_of(c.name)
                for c in RARITIES.get(rarity, [])
                if c.category == value
            )
            if cat_remain > 0:
                p += RARITY_PROB[rarity] * (cat_remain / rar_total)
        return p

    return 0.0


def prob_at_least_k_in_n(p: float, n: int, k: int) -> float:
    """二项分布: n 次独立试验, 单次概率 p, 至少 k 次成功。"""
    if k <= 0:
        return 1.0
    if p <= 0 or n < k:
        return 0.0
    if p >= 1:
        return 1.0
    q = 1 - p
    # P(X >= k) = 1 - sum_{i<k} C(n,i) p^i q^(n-i)
    head = 0.0
    for i in range(k):
        head += comb(n, i) * (p**i) * (q ** (n - i))
    return max(0.0, min(1.0, 1 - head))


# ---------------------------------------------------------------------------
# 未来可用抽牌次数 (手动 + 公共牌自动翻开)
# ---------------------------------------------------------------------------


def effective_future_draws(state: GameState) -> Tuple[int, int]:
    """返回 (剩余手动抽牌数, 未来还能为我所用的公共牌数)。

    公共牌在抽牌计数达到 2/4/6/8/10 时依次翻开, 受 unlocked_public_slots 限制。
    """
    manual = state.draws_left()
    remaining_triggers = [t for t in (2, 4, 6, 8, 10) if t > state.draw_count]
    already_public = len(state.public)
    future_public = 0
    slots = state.unlocked_public_slots
    for t in remaining_triggers:
        needed_manual = t - state.draw_count
        if needed_manual > manual:
            break
        slot_index = t // 2  # 1..5, 第几张公共牌
        if slot_index <= already_public:
            continue  # 这张已经翻开
        if slot_index <= slots:
            future_public += 1
    return manual, future_public


# ---------------------------------------------------------------------------
# 解析式近似: 各缺口独立, 概率相乘
# ---------------------------------------------------------------------------


def approx_completion_prob(
    state: GameState, recipe: Recipe, use_public: bool = True
) -> float:
    pool = state.pool(include_locked_public=False)
    m = max_match(pool, recipe)
    if m.completed:
        return 1.0
    manual, future_pub = effective_future_draws(state)
    total_draws = manual + (future_pub if use_public else 0)
    if total_draws <= 0:
        return 0.0
    result = 1.0
    for kind, value, need in m.shortage:
        p = single_draw_prob(state, kind, value)
        result *= prob_at_least_k_in_n(p, total_draws, need)
        if result <= 0:
            return 0.0
    return result


# ---------------------------------------------------------------------------
# 蒙特卡洛模拟
# ---------------------------------------------------------------------------


def _weighted_choice(items: List, weights: List[float]) -> object:
    total = sum(weights)
    r = random.random() * total
    acc = 0.0
    for it, w in zip(items, weights):
        acc += w
        if r <= acc:
            return it
    return items[-1]


def _simulate_drawn_pool(
    state: GameState, total_draws: int, rng: random.Random
) -> Counter:
    """抽 total_draws 次, 按稀有度公示概率 + 同稀有度剩余比例采样, 动态衰减。"""
    seen = dict(state.seen)
    drawn: Counter = Counter()
    for _ in range(total_draws):
        # 重新归一化: 只保留还有剩余的稀有度
        avail = {
            r: p
            for r, p in RARITY_PROB.items()
            if any(
                (c.max_per_game - seen.get(c.name, 0)) > 0
                for c in RARITIES.get(r, [])
            )
        }
        if not avail:
            break
        total_p = sum(avail.values())
        rarities = list(avail.keys())
        probs = [avail[r] / total_p for r in rarities]
        u = rng.random()
        acc = 0.0
        chosen_rarity = rarities[-1]
        for r, pr in zip(rarities, probs):
            acc += pr
            if u <= acc:
                chosen_rarity = r
                break
        cards_in_rar = [
            c
            for c in RARITIES[chosen_rarity]
            if (c.max_per_game - seen.get(c.name, 0)) > 0
        ]
        weights = [c.max_per_game - seen.get(c.name, 0) for c in cards_in_rar]
        total_w = sum(weights)
        u2 = rng.random() * total_w
        acc2 = 0.0
        chosen_card = cards_in_rar[-1]
        for c, w in zip(cards_in_rar, weights):
            acc2 += w
            if u2 <= acc2:
                chosen_card = c
                break
        seen[chosen_card.name] = seen.get(chosen_card.name, 0) + 1
        drawn[chosen_card] += 1
    return drawn


def simulate_completion_prob(
    state: GameState,
    recipe: Recipe,
    trials: int = 1000,
    seed: Optional[int] = None,
) -> float:
    """蒙特卡洛估计 recipe 在未来抽牌结束前被凑齐的概率。

    注意: 假设用户会为目标保留所有有用抽到的牌 (丢无用), 因此直接把所有抽到
    的牌加入"候选池", 最后让 max_match 选最佳子集。这在目标已定的前提下
    是最优策略的等价近似。
    """
    base_pool = state.pool(include_locked_public=False)
    # 已达成
    if max_match(base_pool, recipe).completed:
        return 1.0
    manual, future_pub = effective_future_draws(state)
    total_draws = manual + future_pub
    if total_draws <= 0:
        return 0.0

    rng = random.Random(seed)
    wins = 0
    for _ in range(trials):
        drawn = _simulate_drawn_pool(state, total_draws, rng)
        pool = Counter(base_pool)
        for c, n in drawn.items():
            pool[c] += n
        if max_match(pool, recipe).completed:
            wins += 1
    return wins / trials


# ---------------------------------------------------------------------------
# 综合: 期望得分
# ---------------------------------------------------------------------------


def expected_values(
    state: GameState,
    recipes: List[Recipe],
    use_simulation: bool = False,
    trials: int = 800,
    seed: Optional[int] = 42,
) -> List[Dict]:
    """给出每个配方的 完成概率 + 期望得分, 按期望得分降序。"""
    out: List[Dict] = []
    for r in recipes:
        if use_simulation:
            p = simulate_completion_prob(state, r, trials=trials, seed=seed)
        else:
            p = approx_completion_prob(state, r)
        out.append(
            {
                "recipe": r.name,
                "score": r.score,
                "prob": p,
                "expected": p * r.score,
            }
        )
    out.sort(key=lambda x: -x["expected"])
    return out


# ---------------------------------------------------------------------------
# 多目标联合模拟: 考虑"同时达成多配方只能提交最高分"的规则
# ---------------------------------------------------------------------------


def simulate_best_submitted_score(
    state: GameState,
    trials: int = 1000,
    seed: Optional[int] = 42,
    pool_override: Optional[Counter] = None,
    draws_override: Optional[int] = None,
) -> Dict:
    """蒙特卡洛: 模拟未来所有抽牌, 每次取所有已完成配方中最高分作为本次提交分。

    返回:
        expected_score   - 平均实际提交分 (即 E[max(已完成配方分值)])
        completion_prob  - 每个配方的"能凑齐概率" (不计是否被提交)
        submit_prob      - 每个配方"被择优提交"的概率 (和 = P(至少凑齐一个))
        score_distribution - 各提交分档出现的频率
    """
    base_pool = (
        pool_override if pool_override is not None
        else state.pool(include_locked_public=False)
    )
    manual, future_pub = effective_future_draws(state)
    total_draws = (
        draws_override if draws_override is not None else (manual + future_pub)
    )
    rng = random.Random(seed)

    scores: List[int] = []
    submit_counter: Counter = Counter()
    complete_counter: Counter = Counter()

    for _ in range(trials):
        if total_draws > 0:
            drawn = _simulate_drawn_pool(state, total_draws, rng)
        else:
            drawn = Counter()
        pool = Counter(base_pool)
        for c, n in drawn.items():
            pool[c] += n

        best_score = 0
        best_name: Optional[str] = None
        for r in RECIPES:
            # 先快速必要条件过滤 (大多数配方在这里直接被否掉)
            if not quick_feasible(pool, r):
                continue
            m = max_match(pool, r)
            if m.completed:
                complete_counter[r.name] += 1
                if r.score > best_score:
                    best_score = r.score
                    best_name = r.name
        scores.append(best_score)
        if best_name is not None:
            submit_counter[best_name] += 1

    score_dist: Counter = Counter(scores)
    return {
        "expected_score": sum(scores) / trials,
        "trials": trials,
        "completion_prob": {k: v / trials for k, v in complete_counter.items()},
        "submit_prob": {k: v / trials for k, v in submit_counter.items()},
        "score_distribution": {s: c / trials for s, c in score_dist.items()},
    }


def evaluate_discards(
    state: GameState,
    trials: int = 500,
    seed: Optional[int] = 42,
) -> Dict:
    """对每张当前手牌, 估算弃掉它之后 E[提交分] 的下降 (即"弃牌代价")。

    注意:
    - seen 保持不变 (已经见过这张卡, 会影响牌库剩余估计, 所以即便弃了仍算"已出现")
    - 只评估当前手牌中的 distinct 名称, 有重复时表示"弃其中一张"
    """
    base = simulate_best_submitted_score(state, trials=trials, seed=seed)
    base_score = base["expected_score"]
    base_pool = state.pool(include_locked_public=False)

    results: List[Dict] = []
    for name in sorted(set(state.hand)):
        card = CARD_BY_NAME[name]
        new_pool = Counter(base_pool)
        if new_pool.get(card, 0) <= 0:
            continue
        new_pool[card] -= 1
        if new_pool[card] == 0:
            del new_pool[card]
        r = simulate_best_submitted_score(
            state, trials=trials, seed=seed, pool_override=new_pool
        )
        results.append(
            {
                "card": name,
                "expected_after_discard": r["expected_score"],
                "cost": base_score - r["expected_score"],
            }
        )
    results.sort(key=lambda x: x["cost"])
    return {
        "base_expected": base_score,
        "per_card": results,
    }
