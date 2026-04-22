"""临时：分析当前局面（起手9张，按用户报的手牌构造）。"""
from dhhdoupai.engine import GameState, Analyzer
from dhhdoupai.probability import (
    approx_completion_prob,
    effective_future_draws,
    simulate_best_submitted_score,
    simulate_completion_prob,
    single_draw_prob,
    evaluate_discards,
)
from dhhdoupai.recipes import RECIPES
from dhhdoupai.cards import CARD_BY_NAME

# 用户声明的手牌（9张 -- 可能多列一张，先全分析）
hand_all = [
    "红茶", "红茶", "金制工艺品", "金制工艺品",
    "迷迭香", "天竺葵", "菠萝", "花生", "烟草",
]

# 按 8 张起手 + 1 张 pack 来构造（不影响卡池分析本身）
state = GameState()
state.start(hand_all[:8])
state.pack(hand_all[8])  # 把烟草当作额外的一张

ana = Analyzer(state)
summary = ana.summary()
manual, future_pub = effective_future_draws(state)

print(f"手牌: {state.hand}")
print(f"已用抽牌 0/20, 未来手动 {manual} 次 + 公共牌 {future_pub} 张")
print()
print("===== 所有配方的解析完成概率 + 期望得分 =====")

rows = []
for r in RECIPES:
    from dhhdoupai.engine import max_match
    m = max_match(ana.pool(), r)
    if m.completed:
        p = 1.0
    else:
        p = approx_completion_prob(state, r)
    exp = p * r.score
    rows.append((r, m, p, exp))

rows.sort(key=lambda x: -x[3])
for r, m, p, exp in rows:
    need = r.total_cards
    short = need - m.matched
    print(f"  {r.name:<30s} 分值{r.score:>5d}  匹配{m.matched}/{need}  "
          f"缺{short}  P={p*100:5.2f}%  E={exp:7.1f}")

print()
print("===== 弃牌贡献度 =====")
for name, sc in ana.discard_recommendations(len(set(state.hand))):
    c = CARD_BY_NAME[name]
    print(f"  {name:<10s} ({c.rarity}/{c.category})  贡献={sc}")

print()
print("===== 心愿单 =====")
for w in ana.draw_wishlist()[:10]:
    pp = single_draw_prob(state, w['kind'], w['value']) * 100
    print(f"  {w['label']:<8s}  强度{w['score_weight']:>6d}  "
          f"单抽命中 {pp:5.2f}%  库余{w['remain_in_game']}  "
          f"服务: {', '.join(sorted(set(w['for_recipes'])))}")

print()
print("===== 蒙特卡洛(联合择优, trials=2000) =====")
res = simulate_best_submitted_score(state, trials=2000, seed=42)
print(f"E[实际提交分] = {res['expected_score']:.1f}")
print("提交分分布:")
for s, p in sorted(res['score_distribution'].items(), key=lambda x: -x[0]):
    bar = "█" * int(p * 40)
    print(f"  {s:>5d}分 {p*100:5.1f}% {bar}")
print("\n各配方被择优提交的概率:")
for name, p in sorted(res['submit_prob'].items(), key=lambda x: -x[1])[:10]:
    rec = next(r for r in RECIPES if r.name == name)
    print(f"  {name:<30s} {rec.score:>5d}分  {p*100:5.2f}%")

print("\n各配方能凑齐的概率 (独立):")
for name, p in sorted(res['completion_prob'].items(), key=lambda x: -x[1])[:10]:
    rec = next(r for r in RECIPES if r.name == name)
    print(f"  {name:<30s} {rec.score:>5d}分  {p*100:5.2f}%")

print()
print("===== 弃牌代价评估 =====")
dis = evaluate_discards(state, trials=1000, seed=42)
print(f"基准 E[提交分] = {dis['base_expected']:.1f}")
for it in dis['per_card']:
    c = CARD_BY_NAME[it['card']]
    tag = "★可弃" if it['cost'] <= 30 else ("△慎弃" if it['cost'] <= 200 else "×别弃")
    print(f"  {it['card']:<12s} ({c.rarity})  弃后E={it['expected_after_discard']:7.1f}  "
          f"代价={it['cost']:+7.1f}  {tag}")
