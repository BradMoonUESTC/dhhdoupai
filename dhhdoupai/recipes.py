"""配方定义。

每个配方由若干条 requirement 组成，requirement 形如 (kind, value, count):
  - kind="card"     : 必须是指定名称的卡牌
  - kind="rarity"   : 任意该稀有度(S/A/B/C)的卡牌
  - kind="category" : 任意该类别(香料/特产/工艺品/宝石)的卡牌

所有配方最终提交时为 9 张。个别原始描述总和不等于 9 的配方会在校验中给出提示。
"""

from dataclasses import dataclass
from typing import List, Tuple

Requirement = Tuple[str, str, int]  # (kind, value, count)


@dataclass
class Recipe:
    name: str  # 简称
    series: str  # 所属系列(香料/特产/工艺品/宝石)
    score: int
    reqs: List[Requirement]

    @property
    def total_cards(self) -> int:
        return sum(r[2] for r in self.reqs)

    def describe(self) -> str:
        parts: List[str] = []
        for kind, value, cnt in self.reqs:
            if kind == "card":
                parts.append(f"{value}×{cnt}")
            elif kind == "rarity":
                parts.append(f"任意{value}×{cnt}")
            elif kind == "category":
                parts.append(f"任意{value}×{cnt}")
            else:
                parts.append(f"??{kind}:{value}×{cnt}")
        return " + ".join(parts) + f" = {self.score}分"


# ---------------------------- 配方列表 ----------------------------
RECIPES: List[Recipe] = [
    # 香料系列
    Recipe(
        "香料·龙涎迷迭天竺葵+工艺",
        "香料",
        7000,
        [
            ("card", "龙涎香", 2),
            ("card", "迷迭香", 2),
            ("card", "天竺葵", 2),
            ("category", "工艺品", 3),
        ],
    ),
    Recipe(
        "香料·藏红月桂+A+B",
        "香料",
        5000,
        [
            ("card", "藏红花", 1),
            ("card", "月桂", 2),
            ("rarity", "A", 3),
            ("rarity", "B", 3),
        ],
    ),
    Recipe(
        "香料·柠天竺紫丁+宝石",
        "香料",
        5000,
        [
            ("card", "香柠檬", 2),
            ("card", "天竺葵", 2),
            ("card", "紫丁香", 2),
            ("category", "宝石", 3),
        ],
    ),
    Recipe(
        "香料·纯香料9",
        "香料",
        4000,
        [("category", "香料", 9)],
    ),
    Recipe(
        "香料·紫丁香+S+B",
        "香料",
        3000,
        [
            ("card", "紫丁香", 2),
            ("rarity", "S", 2),
            ("rarity", "B", 5),
        ],
    ),
    # 特产系列
    Recipe(
        "特产·白金马黛烟草+S",
        "特产",
        9000,
        [
            ("card", "白金", 2),
            ("card", "马黛茶", 2),
            ("card", "烟草", 2),
            ("rarity", "S", 3),
        ],
    ),
    Recipe(
        "特产·可可烟草马黛+宝石",
        "特产",
        7000,
        [
            ("card", "可可", 2),
            ("card", "烟草", 2),
            ("card", "马黛茶", 2),
            ("category", "宝石", 3),
        ],
    ),
    Recipe(
        "特产·可可菠萝花生+香料",
        "特产",
        6000,
        [
            ("card", "可可", 2),
            ("card", "菠萝", 2),
            ("card", "花生", 2),
            ("category", "香料", 3),
        ],
    ),
    Recipe(
        "特产·可可菠萝+A+B",
        "特产",
        5000,
        [
            ("card", "可可", 1),
            ("card", "菠萝", 2),
            ("rarity", "A", 2),
            ("rarity", "B", 4),
        ],
    ),
    Recipe(
        "特产·纯特产9",
        "特产",
        3500,
        [("category", "特产", 9)],
    ),
    Recipe(
        "特产·菠萝+S+B",
        "特产",
        3000,
        [
            ("card", "菠萝", 2),
            ("rarity", "S", 2),
            ("rarity", "B", 5),
        ],
    ),
    # 工艺品系列
    Recipe(
        "工艺·黄金白金白银+工艺",
        "工艺品",
        9000,
        [
            ("card", "黄金", 2),
            ("card", "白金", 2),
            ("card", "白银", 2),
            ("category", "工艺品", 3),
        ],
    ),
    # 注意: 原始描述(钻石*2 金制*2 任意S*3 任意B*3)合计10张，疑似配方定义输入有误
    # 按原样登记，但分析器会在校验时提示
    Recipe(
        "工艺·钻石金制+S+B",
        "工艺品",
        7000,
        [
            ("card", "钻石", 2),
            ("card", "金制工艺品", 2),
            ("rarity", "S", 3),
            ("rarity", "B", 3),
        ],
    ),
    Recipe(
        "工艺·黄金绿宝水晶+A",
        "工艺品",
        6000,
        [
            ("card", "黄金", 1),
            ("card", "绿宝石", 1),
            ("card", "水晶", 2),
            ("rarity", "A", 5),
        ],
    ),
    Recipe(
        "工艺·纯工艺9",
        "工艺品",
        4000,
        [("category", "工艺品", 9)],
    ),
    Recipe(
        "工艺·水晶玻璃+S+B",
        "工艺品",
        3000,
        [
            ("card", "水晶", 1),
            ("card", "玻璃工艺品", 1),
            ("rarity", "S", 2),
            ("rarity", "B", 5),
        ],
    ),
    # 宝石系列
    Recipe(
        "宝石·钻石黄金金制+宝石",
        "宝石",
        8000,
        [
            ("card", "钻石", 2),
            ("card", "黄金", 2),
            ("card", "金制工艺品", 2),
            ("category", "宝石", 3),
        ],
    ),
    Recipe(
        "宝石·绿宝蛋白孔雀+工艺",
        "宝石",
        8000,
        [
            ("card", "绿宝石", 2),
            ("card", "蛋白石", 2),
            ("card", "孔雀石", 2),
            ("category", "工艺品", 3),
        ],
    ),
    Recipe(
        "宝石·蛋白孔雀+S+A",
        "宝石",
        8000,
        [
            ("card", "蛋白石", 2),
            ("card", "孔雀石", 2),
            ("rarity", "S", 2),
            ("rarity", "A", 3),
        ],
    ),
    Recipe(
        "宝石·金制水晶玻璃+宝石",
        "宝石",
        5000,
        [
            ("card", "金制工艺品", 2),
            ("card", "水晶", 2),
            ("card", "玻璃工艺品", 2),
            ("category", "宝石", 3),
        ],
    ),
    Recipe(
        "宝石·纯宝石9",
        "宝石",
        3500,
        [("category", "宝石", 9)],
    ),
]


def find_recipe(key: str) -> Recipe:
    """按索引或名字子串找配方。"""
    if key.isdigit():
        i = int(key)
        if 0 <= i < len(RECIPES):
            return RECIPES[i]
        raise ValueError(f"配方索引越界: {key}")
    hits = [r for r in RECIPES if key in r.name]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise ValueError(f"未找到配方: {key}")
    raise ValueError(f"配方 '{key}' 歧义，可选: {[r.name for r in hits]}")
