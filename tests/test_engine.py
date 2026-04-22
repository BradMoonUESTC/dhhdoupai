"""最小化的自测脚本，可直接运行: python tests/test_engine.py"""

from collections import Counter

from dhhdoupai.cards import CARD_BY_NAME
from dhhdoupai.engine import Analyzer, GameState, max_match
from dhhdoupai.recipes import RECIPES, find_recipe


def pool_of(names):
    c = Counter()
    for n in names:
        c[CARD_BY_NAME[n]] += 1
    return c


def test_pure_spice_9():
    r = find_recipe("纯香料9")
    # 9 张香料
    pool = pool_of(["藏红花", "月桂", "月桂", "迷迭香", "紫丁香", "紫丁香", "天竺葵", "香柠檬", "茴香"])
    m = max_match(pool, r)
    assert m.matched == 9 and m.completed, m
    # 7 张香料 + 2 张宝石 -> 7/9
    pool2 = pool_of(["藏红花", "月桂", "迷迭香", "紫丁香", "天竺葵", "香柠檬", "茴香", "钻石", "珍珠"])
    m2 = max_match(pool2, r)
    assert m2.matched == 7, m2
    print("test_pure_spice_9 PASS")


def test_specific_plus_rarity():
    r = find_recipe("香料·藏红月桂+A+B")
    # 需: 藏红花*1, 月桂*2, 任意A*3, 任意B*3 = 9
    # 构造: 藏红花 + 月桂*2 + (迷迭香+烟草+珊瑚 → 都是A)*3 + (紫丁香+天竺葵+水晶 → B)*3
    pool = pool_of([
        "藏红花", "月桂", "月桂",
        "迷迭香", "烟草", "珊瑚",
        "紫丁香", "天竺葵", "水晶",
    ])
    m = max_match(pool, r)
    assert m.completed, m
    # 缺一张B的场景
    pool2 = pool_of([
        "藏红花", "月桂", "月桂",
        "迷迭香", "烟草", "珊瑚",
        "紫丁香", "天竺葵", "钻石",  # 钻石是S, 不是B
    ])
    m2 = max_match(pool2, r)
    assert m2.matched == 8, m2
    print("test_specific_plus_rarity PASS")


def test_wildcard_overlap():
    # 工艺·水晶玻璃+S+B: 水晶*1 + 玻璃工艺品*1 + 任意S*2 + 任意B*5 = 9
    # 水晶是B, 玻璃工艺品是B。具名要求先占用, 通配符要在剩余池里匹配
    r = find_recipe("工艺·水晶玻璃+S+B")
    pool = pool_of([
        "水晶", "玻璃工艺品",
        "黄金", "白金",            # 2张 S
        "紫丁香", "天竺葵", "香柠檬", "茴香", "菠萝",  # 5张 B
    ])
    m = max_match(pool, r)
    assert m.completed, m
    print("test_wildcard_overlap PASS")


def test_state_flow():
    st = GameState()
    st.start(["藏红花", "月桂", "月桂", "迷迭香", "烟草", "珊瑚", "紫丁香", "天竺葵"])
    # 抽到水晶, 应在第2次抽牌时收到公共牌提示
    n1 = st.draw("迷迭香")  # 8 -> 9
    st.discard("珊瑚")  # 回到 8 张, 才能继续抽
    n2 = st.draw("水晶")  # 8 -> 9, 此时 draw_count=2
    assert st.draw_count == 2
    assert any("第 1 张公共牌" in msg for msg in n2), n2
    st.add_public("茴香")
    a = Analyzer(st)
    s = a.summary()
    assert s["best_target"] is not None
    print("test_state_flow PASS, best =", s["best_target"]["recipe"])


def test_discard_recommendation():
    st = GameState()
    # 给一手很凑不起来的牌: 7张随机 + 1张明显无用的花生
    st.start(["藏红花", "月桂", "月桂", "迷迭香", "烟草", "珊瑚", "紫丁香", "花生"])
    tips = Analyzer(st).discard_recommendations(3)
    names = [t[0] for t in tips]
    # 花生是C卡, 在任何S/A/B要求下都只能充当"任意类别"牌; 应在建议弃牌里
    print("推荐弃牌:", tips)
    assert "花生" in names
    print("test_discard_recommendation PASS")


if __name__ == "__main__":
    test_pure_spice_9()
    test_specific_plus_rarity()
    test_wildcard_overlap()
    test_state_flow()
    test_discard_recommendation()
    print("\n全部自测通过")
