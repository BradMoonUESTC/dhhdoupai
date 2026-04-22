"""卡牌库定义。"""

from dataclasses import dataclass
from typing import Dict, List

# 不同稀有度抽卡概率（公示值）
RARITY_PROB: Dict[str, float] = {
    "S": 0.0836,
    "A": 0.2972,
    "B": 0.4954,
    "C": 0.1238,
}


@dataclass(frozen=True)
class Card:
    """单张卡牌定义。"""

    name: str
    rarity: str  # S / A / B / C
    category: str  # 香料 / 特产 / 工艺品 / 宝石
    max_per_game: int  # 一次游戏最多出现张数

    def __repr__(self) -> str:  # pragma: no cover - trivial
        return f"{self.name}[{self.rarity}/{self.category}]"


# 原始卡牌数据: (名称, 稀有度, 类别, 单局最大张数)
_CARD_DEFS = [
    ("藏红花", "S", "香料", 3),
    ("龙涎香", "S", "香料", 3),
    ("月桂", "A", "香料", 4),
    ("迷迭香", "A", "香料", 4),
    ("紫丁香", "B", "香料", 5),
    ("天竺葵", "B", "香料", 5),
    ("香柠檬", "B", "香料", 5),
    ("茴香", "B", "香料", 5),
    ("黄金", "S", "特产", 3),
    ("白金", "S", "特产", 3),
    ("可可", "S", "特产", 3),
    ("烟草", "A", "特产", 4),
    ("马黛茶", "A", "特产", 4),
    ("红茶", "A", "特产", 4),
    ("白银", "A", "特产", 4),
    ("菠萝", "B", "特产", 5),
    ("花生", "C", "特产", 5),
    ("宝石工艺品", "S", "工艺品", 3),
    ("高档衣服", "A", "工艺品", 4),
    ("金制工艺品", "A", "工艺品", 4),
    ("玻璃工艺品", "B", "工艺品", 5),
    ("银质工艺品", "B", "工艺品", 5),
    ("钻石", "S", "宝石", 3),
    ("蛋白石", "S", "宝石", 3),
    ("绿宝石", "S", "宝石", 3),
    ("珊瑚", "A", "宝石", 4),
    ("珍珠", "A", "宝石", 4),
    ("琥珀", "A", "宝石", 4),
    ("孔雀石", "A", "宝石", 4),
    ("水晶", "B", "宝石", 5),
]

CARDS: List[Card] = [Card(*d) for d in _CARD_DEFS]
CARD_BY_NAME: Dict[str, Card] = {c.name: c for c in CARDS}

# 便捷: 每个类别下的所有卡牌
CATEGORIES: Dict[str, List[Card]] = {}
for _c in CARDS:
    CATEGORIES.setdefault(_c.category, []).append(_c)

# 便捷: 每个稀有度下的所有卡牌
RARITIES: Dict[str, List[Card]] = {}
for _c in CARDS:
    RARITIES.setdefault(_c.rarity, []).append(_c)


def resolve_card(name: str) -> Card:
    """按名称查找卡牌，支持简单的前缀/模糊匹配以便CLI输入。"""
    if name in CARD_BY_NAME:
        return CARD_BY_NAME[name]
    # 前缀匹配
    prefix_hits = [c for c in CARDS if c.name.startswith(name)]
    if len(prefix_hits) == 1:
        return prefix_hits[0]
    # 子串匹配
    sub_hits = [c for c in CARDS if name in c.name]
    if len(sub_hits) == 1:
        return sub_hits[0]
    if prefix_hits:
        raise ValueError(
            f"卡牌名 '{name}' 歧义，可选: {[c.name for c in prefix_hits]}"
        )
    if sub_hits:
        raise ValueError(f"卡牌名 '{name}' 歧义，可选: {[c.name for c in sub_hits]}")
    raise ValueError(f"未找到卡牌: '{name}'")
