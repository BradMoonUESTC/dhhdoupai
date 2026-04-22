"""核心引擎：匹配算法 + 游戏状态 + 分析器。"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Tuple

from .cards import (
    CARD_BY_NAME,
    CARDS,
    CATEGORIES,
    RARITIES,
    RARITY_PROB,
    Card,
    resolve_card,
)
from .recipes import RECIPES, Recipe, Requirement

# ----------------------------------------------------------------------------
# 匹配算法
# ----------------------------------------------------------------------------


def card_matches(card: Card, kind: str, value: str) -> bool:
    """判断 card 是否符合某个要求的 (kind,value)。"""
    if kind == "card":
        return card.name == value
    if kind == "rarity":
        return card.rarity == value
    if kind == "category":
        return card.category == value
    return False


@dataclass
class MatchResult:
    matched: int  # 已满足的总张数 (<= recipe.total_cards)
    detail: Dict[int, int]  # req_idx -> 已填入张数
    used: Counter  # Card -> 使用数量
    recipe: Recipe

    @property
    def shortage(self) -> List[Tuple[str, str, int]]:
        out: List[Tuple[str, str, int]] = []
        for i, (kind, value, cnt) in enumerate(self.recipe.reqs):
            missing = cnt - self.detail.get(i, 0)
            if missing > 0:
                out.append((kind, value, missing))
        return out

    @property
    def completed(self) -> bool:
        return self.matched >= self.recipe.total_cards


def quick_feasible(pool: Counter, recipe: Recipe) -> bool:
    """快速必要条件: 池子里每个要求的"可用候选卡"总数是否 >= 该要求的数量。
    不处理 wildcards 之间的资源争抢, 只是个上界过滤器。用于在大批量检查前剪枝。
    """
    for kind, value, cnt in recipe.reqs:
        if kind == "card":
            card = CARD_BY_NAME.get(value)
            if card is None or pool.get(card, 0) < cnt:
                return False
        else:
            total = 0
            for c, n in pool.items():
                if card_matches(c, kind, value):
                    total += n
            if total < cnt:
                return False
    return True


def max_match(pool: Counter, recipe: Recipe) -> MatchResult:
    """
    给定卡池 pool (Counter[Card] -> int)，求能贡献给 recipe 的最大张数。
    先固定地填充 specific (具体卡牌) 要求，然后对剩余卡做带回溯的通配符分配。
    """
    remaining = Counter(pool)
    specific_fill: Dict[int, int] = {}
    specific_used: Counter = Counter()

    # 1) 固定填充所有 "card" 具名要求（具名要求之间不会冲突，直接按需拿最多）
    for i, (kind, value, cnt) in enumerate(recipe.reqs):
        if kind == "card":
            card = CARD_BY_NAME.get(value)
            have = 0
            if card is not None:
                have = min(remaining.get(card, 0), cnt)
                if have > 0:
                    remaining[card] -= have
                    if remaining[card] <= 0:
                        del remaining[card]
                    specific_used[card] += have
            specific_fill[i] = have

    # 2) 剩余池子展开成列表，用回溯把尽可能多的卡分配到通配符要求中
    wild_idx = [i for i, (k, _, _) in enumerate(recipe.reqs) if k != "card"]
    wild_need = [recipe.reqs[i][2] for i in wild_idx]

    flat: List[Card] = []
    for c, n in remaining.items():
        flat.extend([c] * n)

    base_matched = sum(specific_fill.values())
    best = [base_matched]
    best_assign = [[0] * len(wild_idx)]
    best_used: List[Counter] = [Counter()]

    cur = [0] * len(wild_idx)
    cur_used: Counter = Counter()

    target_total = recipe.total_cards  # 一旦达成就可以提前返回

    def bt(idx: int, matched: int) -> bool:
        # 更新最优
        total = base_matched + matched
        if total > best[0]:
            best[0] = total
            best_assign[0] = cur[:]
            best_used[0] = Counter(cur_used)
            if total >= target_total:
                return True  # 已满足，全局提前结束

        # 上界剪枝
        cap_left = sum(wn - cn for wn, cn in zip(wild_need, cur))
        cards_left = len(flat) - idx
        if total + min(cap_left, cards_left) <= best[0]:
            return False
        if idx >= len(flat) or cap_left == 0:
            return False

        c = flat[idx]
        for k, wi in enumerate(wild_idx):
            if cur[k] < wild_need[k]:
                kind = recipe.reqs[wi][0]
                value = recipe.reqs[wi][1]
                if card_matches(c, kind, value):
                    cur[k] += 1
                    cur_used[c] += 1
                    if bt(idx + 1, matched + 1):
                        return True
                    cur[k] -= 1
                    cur_used[c] -= 1
                    if cur_used[c] == 0:
                        del cur_used[c]
        # 跳过这张卡
        return bt(idx + 1, matched)

    bt(0, 0)

    detail = dict(specific_fill)
    for k, wi in enumerate(wild_idx):
        detail[wi] = best_assign[0][k]

    used = Counter(specific_used)
    used.update(best_used[0])
    return MatchResult(matched=best[0], detail=detail, used=used, recipe=recipe)


# ----------------------------------------------------------------------------
# 游戏状态
# ----------------------------------------------------------------------------


@dataclass
class GameState:
    hand: List[str] = field(default_factory=list)  # 手牌(卡牌名列表)
    public: List[str] = field(default_factory=list)  # 公共牌
    draw_count: int = 0  # 手动抽牌次数
    seen: Counter = field(default_factory=Counter)  # name -> 已出现次数
    history: List[str] = field(default_factory=list)
    unlocked_public_slots: int = 2  # 默认前2张公共牌免费
    started: bool = False

    # -------------------- 构造/重置 --------------------
    def start(self, initial_cards: List[str]) -> None:
        if len(initial_cards) != 8:
            raise ValueError(f"开局需要8张手牌，收到 {len(initial_cards)} 张")
        for name in initial_cards:
            if name not in CARD_BY_NAME:
                raise ValueError(f"未知卡牌: {name}")
        self.hand = list(initial_cards)
        self.public = []
        self.draw_count = 0
        self.seen = Counter(initial_cards)
        self.history = [f"[开局] 起手 8 张: {', '.join(initial_cards)}"]
        self.started = True

    def restart(self, initial_cards: List[str]) -> None:
        if self.draw_count > 11:
            raise ValueError(
                f"抽牌次数 {self.draw_count} 已超过 11 次，无法重开（规则限制）"
            )
        self.start(initial_cards)
        self.history.append("[重开] 手牌已重置")

    # -------------------- 主要动作 --------------------
    def draw(self, card_name: str) -> List[str]:
        """
        手动抽牌 (计入 draw_count, 可能触发公共牌翻开)。
        返回本次抽牌产生的提示列表。
        规则: 提交时只取 9 张满足配方即可, 手牌持有数可以超过 9 张。
        """
        if not self.started:
            raise RuntimeError("尚未开局，请先 start <8张牌>")
        if card_name not in CARD_BY_NAME:
            raise ValueError(f"未知卡牌: {card_name}")
        if self.draw_count >= 20:
            raise RuntimeError("已达到单局抽牌上限 20 次")
        self.hand.append(card_name)
        self.draw_count += 1
        self.seen[card_name] += 1
        self.history.append(f"[抽牌#{self.draw_count}] +{card_name}")

        notices: List[str] = []
        if self.draw_count in (2, 4, 6, 8, 10):
            slot = self.draw_count // 2
            notices.append(
                f"⚑ 抽牌数达到 {self.draw_count} 次，应翻开第 {slot} 张公共牌 "
                f"(前2张免费, 第3/4/5张需3000/7000/10000钻石)"
            )
        if len(self.hand) > 9:
            notices.append(
                f"ℹ 手牌持有 {len(self.hand)} 张，提交时从中选 9 张即可"
            )
        return notices

    def pack(self, card_name: str) -> None:
        """从卡包/任务奖励获得一张牌加入手牌。不计入 draw_count, 不触发公共牌。"""
        if not self.started:
            raise RuntimeError("尚未开局")
        if card_name not in CARD_BY_NAME:
            raise ValueError(f"未知卡牌: {card_name}")
        self.hand.append(card_name)
        self.seen[card_name] += 1
        self.history.append(f"[卡包] +{card_name}")

    def discard(self, card_name: str) -> None:
        if card_name not in self.hand:
            raise ValueError(f"手牌中没有: {card_name}")
        self.hand.remove(card_name)
        self.history.append(f"[弃牌] -{card_name}")

    def add_public(self, card_name: str) -> None:
        if len(self.public) >= 5:
            raise RuntimeError("公共牌已满 5 张")
        if card_name not in CARD_BY_NAME:
            raise ValueError(f"未知卡牌: {card_name}")
        self.public.append(card_name)
        self.seen[card_name] += 1
        self.history.append(f"[公共牌#{len(self.public)}] +{card_name}")

    def unlock_public(self, slots: int) -> None:
        if not 2 <= slots <= 5:
            raise ValueError("解锁数只能在 2~5 之间")
        self.unlocked_public_slots = slots
        self.history.append(f"[解锁] 公共牌解锁至 {slots} 张")

    # -------------------- 查询 --------------------
    def pool(self, include_locked_public: bool = False) -> Counter:
        """手牌 + 已解锁公共牌 -> 可用卡池。"""
        c: Counter = Counter()
        for n in self.hand:
            c[CARD_BY_NAME[n]] += 1
        limit = len(self.public) if include_locked_public else min(
            len(self.public), self.unlocked_public_slots
        )
        for n in self.public[:limit]:
            c[CARD_BY_NAME[n]] += 1
        return c

    def remain_of(self, name: str) -> int:
        card = CARD_BY_NAME[name]
        return max(0, card.max_per_game - self.seen.get(name, 0))

    def remain_by_rarity(self, rarity: str) -> int:
        return sum(self.remain_of(c.name) for c in RARITIES.get(rarity, []))

    def remain_by_category(self, category: str) -> int:
        return sum(self.remain_of(c.name) for c in CATEGORIES.get(category, []))

    def draws_left(self) -> int:
        return max(0, 20 - self.draw_count)

    def can_redraw(self) -> bool:
        return self.draw_count <= 11

    def to_json(self) -> str:
        return json.dumps(
            {
                "hand": self.hand,
                "public": self.public,
                "draw_count": self.draw_count,
                "seen": dict(self.seen),
                "history": self.history,
                "unlocked_public_slots": self.unlocked_public_slots,
                "started": self.started,
            },
            ensure_ascii=False,
            indent=2,
        )

    @classmethod
    def from_json(cls, s: str) -> "GameState":
        d = json.loads(s)
        st = cls(
            hand=list(d.get("hand", [])),
            public=list(d.get("public", [])),
            draw_count=int(d.get("draw_count", 0)),
            seen=Counter(d.get("seen", {})),
            history=list(d.get("history", [])),
            unlocked_public_slots=int(d.get("unlocked_public_slots", 2)),
            started=bool(d.get("started", False)),
        )
        return st


# ----------------------------------------------------------------------------
# 分析器
# ----------------------------------------------------------------------------


@dataclass
class RecipeReport:
    recipe: Recipe
    match: MatchResult

    @property
    def completed(self) -> bool:
        return self.match.completed

    @property
    def short_count(self) -> int:
        return self.recipe.total_cards - self.match.matched

    @property
    def progress(self) -> float:
        if self.recipe.total_cards == 0:
            return 0.0
        return self.match.matched / self.recipe.total_cards

    def describe_shortage(self, state: GameState) -> List[Dict]:
        items: List[Dict] = []
        for kind, value, need in self.match.shortage:
            if kind == "card":
                remain_in_game = state.remain_of(value)
                label = value
            elif kind == "rarity":
                remain_in_game = state.remain_by_rarity(value)
                label = f"任意{value}"
            elif kind == "category":
                remain_in_game = state.remain_by_category(value)
                label = f"任意{value}"
            else:  # pragma: no cover
                remain_in_game = 0
                label = f"{kind}:{value}"
            items.append(
                {
                    "kind": kind,
                    "value": value,
                    "need": need,
                    "label": label,
                    "remain_in_game": remain_in_game,
                }
            )
        return items


class Analyzer:
    """面向游戏状态的分析器。"""

    def __init__(self, state: GameState):
        self.state = state

    # ---------- 基础 ----------
    def pool(self) -> Counter:
        return self.state.pool(include_locked_public=False)

    def report_all(self) -> List[RecipeReport]:
        pool = self.pool()
        reports = [RecipeReport(r, max_match(pool, r)) for r in RECIPES]
        reports.sort(key=self._sort_key)
        return reports

    @staticmethod
    def _sort_key(rep: "RecipeReport"):
        # 完成的排前面, 按分数降序
        # 未完成的按: 1) 缺口张数升序 2) 分数降序
        if rep.completed:
            return (0, -rep.recipe.score)
        return (1, rep.short_count, -rep.recipe.score)

    # ---------- 推荐 ----------
    def top_targets(self, n: int = 5) -> List[RecipeReport]:
        return self.report_all()[:n]

    def card_usefulness(self, recipes: Optional[List[Recipe]] = None) -> Dict[str, int]:
        """
        计算手牌中每张卡的"贡献度": 若从卡池(手+公)里移除它,
        多个候选配方的总匹配量会下降多少。越高越有用。
        """
        if recipes is None:
            recipes = [r.recipe for r in self.top_targets(5)]

        base_pool = self.pool()
        base_total = sum(max_match(base_pool, r).matched for r in recipes)

        usefulness: Dict[str, int] = {}
        # 每张手牌卡单独去掉一次
        hand_unique = sorted(set(self.state.hand))
        for name in hand_unique:
            card = CARD_BY_NAME[name]
            if base_pool.get(card, 0) <= 0:
                usefulness[name] = 0
                continue
            p = Counter(base_pool)
            p[card] -= 1
            if p[card] <= 0:
                del p[card]
            new_total = sum(max_match(p, r).matched for r in recipes)
            usefulness[name] = base_total - new_total
        return usefulness

    def discard_recommendations(self, k: int = 3) -> List[Tuple[str, int]]:
        """返回最应弃掉的手牌 (name, usefulness_score)。"""
        usef = self.card_usefulness()
        rarity_weight = {"S": 4, "A": 3, "B": 2, "C": 1}
        # 优先级: 贡献低 → 稀有度低 → 名称(稳定排序)
        ranked = sorted(
            usef.items(),
            key=lambda kv: (
                kv[1],
                rarity_weight.get(CARD_BY_NAME[kv[0]].rarity, 0),
                kv[0],
            ),
        )
        return ranked[:k]

    def draw_wishlist(self) -> List[Dict]:
        """
        给出'最想抽到的牌/类别'清单, 帮助判断抽牌期望。
        根据 top 配方的缺口汇总。
        """
        tops = self.top_targets(5)
        wish: Dict[str, Dict] = {}
        for rep in tops:
            if rep.completed:
                continue
            weight = rep.recipe.score
            for item in rep.describe_shortage(self.state):
                key = f"{item['kind']}:{item['value']}"
                w = wish.setdefault(
                    key,
                    {
                        "kind": item["kind"],
                        "value": item["value"],
                        "label": item["label"],
                        "score_weight": 0,
                        "total_need": 0,
                        "remain_in_game": item["remain_in_game"],
                        "for_recipes": [],
                    },
                )
                w["score_weight"] += weight * item["need"]
                w["total_need"] = max(w["total_need"], item["need"])
                w["for_recipes"].append(rep.recipe.name)
        items = sorted(wish.values(), key=lambda x: -x["score_weight"])
        return items

    # ---------- 汇总报告 ----------
    def summary(self) -> Dict:
        tops = self.top_targets(8)
        report_data: List[Dict] = []
        for rep in tops:
            report_data.append(
                {
                    "recipe": rep.recipe.name,
                    "series": rep.recipe.series,
                    "score": rep.recipe.score,
                    "desc": rep.recipe.describe(),
                    "matched": rep.match.matched,
                    "need": rep.recipe.total_cards,
                    "completed": rep.completed,
                    "progress": round(rep.progress, 3),
                    "shortage": rep.describe_shortage(self.state),
                }
            )

        best = report_data[0] if report_data else None
        return {
            "hand": list(self.state.hand),
            "public_open": self.state.public[: self.state.unlocked_public_slots],
            "public_locked": self.state.public[self.state.unlocked_public_slots :],
            "draw_count": self.state.draw_count,
            "draws_left": self.state.draws_left(),
            "can_redraw": self.state.can_redraw(),
            "top_recipes": report_data,
            "best_target": best,
            "discard_recommend": self.discard_recommendations(3),
            "wishlist": self.draw_wishlist()[:8],
        }
