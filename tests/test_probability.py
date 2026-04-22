"""概率模块自测。运行: PYTHONPATH=. python tests/test_probability.py"""

import math
from collections import Counter

from dhhdoupai.cards import RARITIES, RARITY_PROB
from dhhdoupai.engine import GameState
from dhhdoupai.probability import (
    approx_completion_prob,
    effective_future_draws,
    prob_at_least_k_in_n,
    simulate_completion_prob,
    single_draw_prob,
)
from dhhdoupai.recipes import find_recipe


def _approx(a, b, tol=1e-9):
    return abs(a - b) <= tol


def test_prob_at_least_k():
    # 抛硬币 4 次至少 2 次正面 = 1 - C(4,0)/16 - C(4,1)/16 = 1 - 5/16 = 11/16
    assert _approx(prob_at_least_k_in_n(0.5, 4, 2), 11 / 16)
    # k = 0 恒为 1
    assert prob_at_least_k_in_n(0.1, 10, 0) == 1.0
    # n < k 为 0
    assert prob_at_least_k_in_n(0.9, 2, 3) == 0.0
    # p = 1, k<=n 为 1
    assert prob_at_least_k_in_n(1.0, 5, 5) == 1.0
    print("test_prob_at_least_k PASS")


def test_single_draw_prob_matches_rarity():
    st = GameState()
    st.start(["藏红花", "月桂", "月桂", "迷迭香", "烟草", "珊瑚", "紫丁香", "天竺葵"])
    # 单次抽到任意 B 的概率 = 49.54%
    p_b = single_draw_prob(st, "rarity", "B")
    assert _approx(p_b, RARITY_PROB["B"]), p_b
    # 单次抽到具体"紫丁香"的概率: 紫丁香剩 max-1=4 张, B 类总剩 = 4+5+5+5+5+5 = 29
    # (B卡: 紫丁香*(5-1)=4, 天竺葵*(5-1)=4, 香柠檬*5, 茴香*5, 菠萝*5, 水晶*5)
    p_zi = single_draw_prob(st, "card", "紫丁香")
    # 按当前剩余 = RARITY_PROB["B"] * (4 / total_B_remain)
    total_b = sum(st.remain_of(c.name) for c in RARITIES["B"])
    expected = RARITY_PROB["B"] * (4 / total_b)
    assert _approx(p_zi, expected, 1e-9), (p_zi, expected)
    # 类别概率: 香料 = sum_r P(r) * (该类别该稀有度余量 / 该稀有度总余量)
    p_spice = single_draw_prob(st, "category", "香料")
    assert 0 < p_spice < 1
    print("test_single_draw_prob_matches_rarity PASS")


def test_effective_future_draws():
    st = GameState()
    st.start(["藏红花", "月桂", "月桂", "迷迭香", "烟草", "珊瑚", "紫丁香", "天竺葵"])
    m, pub = effective_future_draws(st)
    # 0 次抽牌, 20 次剩余, 5 张公共牌(默认解锁2张)
    assert m == 20 and pub == 2, (m, pub)
    st.unlock_public(5)
    m, pub = effective_future_draws(st)
    assert m == 20 and pub == 5, (m, pub)
    # 模拟抽 5 次
    st.draw("可可")
    st.discard("珊瑚")
    st.draw("菠萝")
    st.discard("紫丁香")
    st.draw("金制工艺品")
    # draw_count=3, 已触发 2 次(第1张公共牌在draw_count=2时), 剩 triggers 4/6/8/10
    # 用户未 public 录入, 但函数只看触发数
    m, pub = effective_future_draws(st)
    # 3次后剩17次手动抽, triggers: 4/6/8/10 都可达, 都在前5槽, 所以 pub=4
    assert m == 17 and pub == 4, (m, pub)
    print("test_effective_future_draws PASS")


def test_approx_completion_prob():
    st = GameState()
    # 已经完成的配方概率应为 1
    st.start(["藏红花", "月桂", "月桂", "迷迭香", "烟草", "珊瑚", "紫丁香", "天竺葵"])
    r = find_recipe("香料·藏红月桂+A+B")
    # 8/9, 需要再抽 1 张 B. 未来 22 次机会(20 手动 + 2 公共), p_B = 49.54%
    # P >= 1 ≈ 1 - (1-0.4954)^22 ≈ 几乎 1
    p = approx_completion_prob(st, r)
    assert p > 0.99, p
    # 完成中的配方
    r_done = find_recipe("香料·纯香料9")
    st_done = GameState()
    st_done.start(["藏红花", "龙涎香", "月桂", "迷迭香", "紫丁香", "天竺葵", "香柠檬", "茴香"])
    st_done.draw("月桂")  # 9张全香料
    p_done = approx_completion_prob(st_done, r_done)
    assert p_done == 1.0, p_done
    print("test_approx_completion_prob PASS")


def test_simulate_vs_approx_consistency():
    st = GameState()
    st.start(["藏红花", "月桂", "月桂", "迷迭香", "烟草", "珊瑚", "紫丁香", "天竺葵"])
    r = find_recipe("香料·藏红月桂+A+B")
    p_sim = simulate_completion_prob(st, r, trials=400, seed=1)
    p_approx = approx_completion_prob(st, r)
    # 两者都应该接近 1
    assert p_sim > 0.95 and p_approx > 0.95, (p_sim, p_approx)
    # 一个更难的场景: 差得远的配方(缺口多)
    r_hard = find_recipe("宝石·钻石黄金金制+宝石")  # 当前池几乎没关系, 应该很低
    p_sim_hard = simulate_completion_prob(st, r_hard, trials=400, seed=1)
    # 蒙特卡洛值应在 0~0.5 之间(缺 9 张具名+类别, 稀有度要求严格)
    assert 0 <= p_sim_hard <= 0.5, p_sim_hard
    print(f"test_simulate_vs_approx_consistency PASS "
          f"(easy sim={p_sim:.3f} approx={p_approx:.3f}; hard sim={p_sim_hard:.3f})")


def test_total_rarity_prob_sums_to_one():
    assert _approx(sum(RARITY_PROB.values()), 1.0, 1e-6)
    print("test_total_rarity_prob_sums_to_one PASS")


def test_multiobjective_best_submitted():
    from dhhdoupai.probability import (
        evaluate_discards,
        simulate_best_submitted_score,
    )
    st = GameState()
    st.start(["琥珀", "珊瑚", "珍珠", "香柠檬", "香柠檬", "天竺葵", "紫丁香", "花生"])
    st.draw("水晶")
    st.discard("花生")
    st.draw("马黛茶")
    st.pack("藏红花")

    r = simulate_best_submitted_score(st, trials=400, seed=7)
    # E[实际提交分] 应明显高于单配方最大期望 (约4000+)
    assert r["expected_score"] > 3500, r["expected_score"]
    # 柠天竺紫丁+宝石 应占较高的提交概率
    top_submit = max(r["submit_prob"].items(), key=lambda x: x[1])
    assert top_submit[0] == "香料·柠天竺紫丁+宝石", top_submit
    # 0分出现率应 < 5% (几乎总有配方完成)
    assert r["score_distribution"].get(0, 0) < 0.05, r["score_distribution"]

    # 弃牌代价: 天竺葵/紫丁香/香柠檬 的 cost 应 > 多余宝石的 cost
    dis = evaluate_discards(st, trials=300, seed=7)
    cost_by_card = {d["card"]: d["cost"] for d in dis["per_card"]}
    assert cost_by_card["天竺葵"] > cost_by_card["珊瑚"], cost_by_card
    assert cost_by_card["紫丁香"] > cost_by_card["珊瑚"], cost_by_card
    # 多出来的一张宝石 cost 应接近 0
    assert cost_by_card["珊瑚"] < 100, cost_by_card["珊瑚"]
    print(
        f"test_multiobjective_best_submitted PASS  "
        f"E[提交分]={r['expected_score']:.0f}, 最常提交={top_submit[0]}"
    )


if __name__ == "__main__":
    test_total_rarity_prob_sums_to_one()
    test_prob_at_least_k()
    test_single_draw_prob_matches_rarity()
    test_effective_future_draws()
    test_approx_completion_prob()
    test_simulate_vs_approx_consistency()
    test_multiobjective_best_submitted()
    print("\n全部自测通过")
