"""交互式命令行界面。"""

from __future__ import annotations

import json
import os
import shlex
import sys
import traceback
from typing import Dict, List, Optional

from .cards import CARDS, CARD_BY_NAME, CATEGORIES, RARITY_PROB, resolve_card
from .engine import Analyzer, GameState, max_match
from .probability import (
    approx_completion_prob,
    effective_future_draws,
    evaluate_discards,
    simulate_best_submitted_score,
    simulate_completion_prob,
    single_draw_prob,
)
from .recipes import RECIPES, find_recipe

HELP_TEXT = """\
可用命令:
  help                              显示本帮助
  cards [类别]                      列出卡牌库 (可选按类别过滤)
  recipes                           列出所有配方
  show <配方名或序号>               详细展开某个配方的当前匹配情况

  start <8张牌>                     开局 (举例: start 藏红花 可可 菠萝 水晶 迷迭香 紫丁香 黄金 茴香)
  restart <8张牌>                   重开 (仅当抽牌数 ≤ 11 时允许)

  draw <牌名>                       手动抽到一张牌 (计入抽牌次数, 可能触发公共牌)
  pack <牌名> [牌名...]             卡包/任务奖励获得卡 (加入手牌, 不计抽牌次数)
  discard <牌名>                    主动弃掉手牌中的一张 (一般无需弃牌)
  public <牌名>                     翻开一张公共牌
  unlock <n>                        设置已解锁公共牌槽数 (2/3/4/5)

  hand                              显示当前手牌
  status                            简要状态
  analyze | a [sim]                 完整策略分析 (加 sim 用蒙特卡洛; 默认解析式近似)
  best [trials]                     多目标联合蒙特卡洛: E[实际提交分] + 各配方提交概率 + 弃牌代价
  prob [sim] [trials]               只看各配方完成概率 & 期望得分
  wish                              查看最想抽到的牌清单
  discard-tip                       查看最不划算的手牌(弃牌建议)
  json [sim]                        以 JSON 输出分析摘要 (方便 LLM 进一步解读)

  save <路径>                       保存当前局面到文件
  load <路径>                       从文件载入局面
  history                           显示操作历史
  quit | exit                       退出

说明:
  - 牌名支持前缀/子串匹配, 例如 "紫丁" 可匹配 "紫丁香"。
  - 输入时多张牌以空格分隔。
  - 当一次抽牌后系统提示应该翻公共牌时, 记得用 public <牌名> 录入。
  - 前2张公共牌免费解锁, 第3~5张需活动钻石 3000/7000/10000, 使用 unlock 命令更新。
"""


RARITY_COLOR = {"S": "\033[1;33m", "A": "\033[1;35m", "B": "\033[1;36m", "C": "\033[1;32m"}
CLR_END = "\033[0m"


def _fmt_card(name: str) -> str:
    c = CARD_BY_NAME.get(name)
    if not c:
        return name
    col = RARITY_COLOR.get(c.rarity, "")
    return f"{col}{c.name}({c.rarity}/{c.category}){CLR_END}"


def _fmt_list(names: List[str]) -> str:
    if not names:
        return "(空)"
    return ", ".join(_fmt_card(n) for n in names)


class CLI:
    def __init__(self) -> None:
        self.state = GameState()

    # ----------- 运行入口 -----------
    def run(self) -> None:
        print("==== 斗牌辅助分析器 ==== 输入 help 查看命令。")
        while True:
            try:
                line = input("doupai> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                return
            if not line:
                continue
            try:
                if self._dispatch(line):
                    return
            except SystemExit:
                raise
            except Exception as exc:  # noqa: BLE001
                print(f"[错误] {exc}")
                # 打开下面一行可显示完整堆栈用于调试
                # traceback.print_exc()

    # ----------- 命令分发 -----------
    def _dispatch(self, line: str) -> bool:
        parts = shlex.split(line)
        cmd, args = parts[0].lower(), parts[1:]
        if cmd in ("help", "h", "?"):
            print(HELP_TEXT)
        elif cmd == "cards":
            self._cmd_cards(args)
        elif cmd == "recipes":
            self._cmd_recipes()
        elif cmd == "show":
            self._cmd_show(args)
        elif cmd == "start":
            self._cmd_start(args)
        elif cmd == "restart":
            self._cmd_restart(args)
        elif cmd == "draw":
            self._cmd_draw(args)
        elif cmd == "pack":
            self._cmd_pack(args)
        elif cmd == "discard":
            self._cmd_discard(args)
        elif cmd == "public":
            self._cmd_public(args)
        elif cmd == "unlock":
            self._cmd_unlock(args)
        elif cmd == "hand":
            self._cmd_hand()
        elif cmd == "status":
            self._cmd_status()
        elif cmd in ("analyze", "a"):
            self._cmd_analyze(args)
        elif cmd == "prob":
            self._cmd_prob(args)
        elif cmd == "best":
            self._cmd_best(args)
        elif cmd == "wish":
            self._cmd_wish()
        elif cmd in ("discard-tip", "discardtip", "tip"):
            self._cmd_discard_tip()
        elif cmd == "json":
            self._cmd_json(args)
        elif cmd == "save":
            self._cmd_save(args)
        elif cmd == "load":
            self._cmd_load(args)
        elif cmd == "history":
            for h in self.state.history:
                print(" ", h)
        elif cmd in ("quit", "exit", "q"):
            return True
        else:
            print(f"未知命令: {cmd}. 输入 help 查看帮助。")
        return False

    # ----------- 单个命令实现 -----------
    def _cmd_cards(self, args: List[str]) -> None:
        if args:
            cat = args[0]
            lst = CATEGORIES.get(cat, [])
            if not lst:
                print(f"类别 {cat} 不存在, 可选: {list(CATEGORIES.keys())}")
                return
            for c in lst:
                print(f"  {c.rarity}  {c.name}  (一局最多 {c.max_per_game} 张)")
        else:
            for cat, lst in CATEGORIES.items():
                print(f"[{cat}]")
                for c in lst:
                    print(
                        f"  {c.rarity}  {c.name}  (一局最多 {c.max_per_game} 张)"
                    )

    def _cmd_recipes(self) -> None:
        by_series: dict = {}
        for i, r in enumerate(RECIPES):
            by_series.setdefault(r.series, []).append((i, r))
        for series, lst in by_series.items():
            print(f"[{series}系列]")
            for i, r in lst:
                warn = ""
                if r.total_cards != 9:
                    warn = f"  ⚠ 原始描述合计 {r.total_cards} 张(≠9,可能有误)"
                print(f"  #{i:2d}  {r.describe()}{warn}")

    def _cmd_show(self, args: List[str]) -> None:
        if not args:
            print("用法: show <配方名或序号>")
            return
        recipe = find_recipe(args[0])
        pool = self.state.pool()
        m = max_match(pool, recipe)
        print(f"【{recipe.name}】 {recipe.describe()}")
        print(f"  总需: {recipe.total_cards} 张, 当前匹配: {m.matched} 张, "
              f"{'已达成' if m.completed else f'还缺 {recipe.total_cards - m.matched} 张'}")
        for i, (kind, value, cnt) in enumerate(recipe.reqs):
            got = m.detail.get(i, 0)
            label = value if kind == "card" else f"任意{value}"
            tag = {"card": "具名", "rarity": "稀有度", "category": "类别"}[kind]
            print(f"    [{tag}] {label} 需 {cnt}, 已有 {got}")
        if m.used:
            print("  当前若提交, 将使用以下卡牌:")
            for c, n in m.used.items():
                print(f"    {n}×{_fmt_card(c.name)}")

    def _cmd_start(self, args: List[str]) -> None:
        names = [resolve_card(a).name for a in args]
        self.state.start(names)
        print(f"开局完成, 手牌: {_fmt_list(self.state.hand)}")
        self._cmd_analyze()

    def _cmd_restart(self, args: List[str]) -> None:
        names = [resolve_card(a).name for a in args]
        self.state.restart(names)
        print(f"重开完成, 手牌: {_fmt_list(self.state.hand)}")
        self._cmd_analyze()

    def _cmd_draw(self, args: List[str]) -> None:
        if not args:
            print("用法: draw <牌名>")
            return
        name = resolve_card(args[0]).name
        notices = self.state.draw(name)
        print(f"[+] 抽到 {_fmt_card(name)} (第 {self.state.draw_count} 次抽牌)")
        for n in notices:
            print("   ", n)

    def _cmd_pack(self, args: List[str]) -> None:
        if not args:
            print("用法: pack <牌名> [更多牌名...]")
            return
        for a in args:
            name = resolve_card(a).name
            self.state.pack(name)
            print(f"[卡包+] {_fmt_card(name)}  (手牌变为 {len(self.state.hand)} 张, 不计抽牌次数)")

    def _cmd_discard(self, args: List[str]) -> None:
        if not args:
            print("用法: discard <牌名>")
            return
        name = resolve_card(args[0]).name
        self.state.discard(name)
        print(f"[-] 弃掉 {_fmt_card(name)}")

    def _cmd_public(self, args: List[str]) -> None:
        if not args:
            print("用法: public <牌名>")
            return
        name = resolve_card(args[0]).name
        self.state.add_public(name)
        print(f"[公共] 翻开 {_fmt_card(name)} (第 {len(self.state.public)} 张公共牌)")

    def _cmd_unlock(self, args: List[str]) -> None:
        if not args:
            print(f"当前已解锁公共牌槽数: {self.state.unlocked_public_slots}")
            return
        n = int(args[0])
        self.state.unlock_public(n)
        print(f"已解锁公共牌槽数更新为: {n}")

    def _cmd_hand(self) -> None:
        print(f"手牌({len(self.state.hand)} 张): {_fmt_list(self.state.hand)}")
        if self.state.public:
            open_n = min(len(self.state.public), self.state.unlocked_public_slots)
            print(
                f"公共牌({len(self.state.public)}/5, 已解锁 {open_n}): "
                f"{_fmt_list(self.state.public[:open_n])}"
                + (
                    f"  | 未解锁: {_fmt_list(self.state.public[open_n:])}"
                    if open_n < len(self.state.public)
                    else ""
                )
            )

    def _cmd_status(self) -> None:
        s = self.state
        self._cmd_hand()
        print(
            f"抽牌次数: {s.draw_count}/20  剩余: {s.draws_left()}  "
            f"可重开: {'是' if s.can_redraw() else '否'}"
        )

    # ---------- 概率辅助 ----------
    def _annotate_probs(self, items: List[dict], use_sim: bool, trials: int = 800):
        """为 summary 中每个配方条目计算 完成概率 + 期望得分。就地修改并按期望排序。"""
        for it in items:
            recipe = next(r for r in RECIPES if r.name == it["recipe"])
            if it["completed"]:
                p = 1.0
            elif use_sim:
                p = simulate_completion_prob(self.state, recipe, trials=trials, seed=42)
            else:
                p = approx_completion_prob(self.state, recipe)
            it["prob"] = round(p, 4)
            it["expected"] = round(p * it["score"], 1)
        # 已达成的保持在前(按分值降序); 未达成按期望得分降序, 再按分值降序
        items.sort(
            key=lambda x: (
                0 if x["completed"] else 1,
                -(x["score"] if x["completed"] else x["expected"]),
                -x["score"],
            )
        )
        return items

    def _cmd_analyze(self, args: Optional[List[str]] = None) -> None:
        if not self.state.started:
            print("尚未开局, 先执行 start <8张牌>")
            return
        use_sim = bool(args) and args[0].lower() in ("sim", "mc", "simulate")
        rep = Analyzer(self.state)
        self._cmd_status()
        summary = rep.summary()
        manual, future_pub = effective_future_draws(self.state)
        print(
            f"未来可用: 手动抽牌 {manual} 次 + 还会翻开 {future_pub} 张公共牌 "
            f"(解锁槽 {self.state.unlocked_public_slots}/5)  "
            f"[概率模式: {'蒙特卡洛' if use_sim else '解析近似'}]"
        )

        items = self._annotate_probs(list(summary["top_recipes"]), use_sim)

        print("\n===== Top 候选配方 (按期望得分排序) =====")
        for i, item in enumerate(items[:8]):
            flag = (
                "✔ 可达成" if item["completed"] else f"缺 {item['need']-item['matched']}张"
            )
            short_desc = (
                ", ".join(
                    f"{s['label']}×{s['need']}(库余{s['remain_in_game']})"
                    for s in item["shortage"]
                )
                or "-"
            )
            prob_pct = f"{item['prob']*100:5.1f}%"
            print(
                f" {i+1}. [{item['series']:>3s}] {item['recipe']:<26s}  "
                f"分值 {item['score']:>4d}  匹配 {item['matched']}/{item['need']}  "
                f"{flag:<7s}  P(完成)={prob_pct}  E[分]={item['expected']:>7.1f}"
            )
            print(f"        要求: {item['desc']}")
            print(f"        缺口: {short_desc}")

        print("\n===== 弃牌建议 (贡献度越低越该弃) =====")
        for name, score in summary["discard_recommend"]:
            card = CARD_BY_NAME[name]
            print(f"  {_fmt_card(name)}  贡献={score}  单局最多{card.max_per_game}张")

        print("\n===== 抽牌心愿单 (按 期望得分×缺口张数 权重) =====")
        for w in summary["wishlist"]:
            p = single_draw_prob(self.state, w["kind"], w["value"]) * 100
            print(
                f"  {w['label']:<8s}  需求强度 {w['score_weight']:>5d}  "
                f"单抽命中率 {p:5.2f}%  (库余 {w['remain_in_game']}, 服务于: "
                f"{', '.join(set(w['for_recipes']))})"
            )

        # 建议: 期望最高
        best = items[0] if items else None
        if best:
            print("\n===== 建议 =====")
            if best["completed"]:
                # 比较是否该继续冲更高期望的未达成目标
                higher = [
                    x
                    for x in items
                    if (not x["completed"]) and x["expected"] > best["score"] * 0.8
                ]
                msg = (
                    f"  当前已可提交: 【{best['recipe']}】 +{best['score']}分。"
                )
                if higher:
                    top_h = higher[0]
                    msg += (
                        f" 但 【{top_h['recipe']}】({top_h['score']}分) 期望 "
                        f"E={top_h['expected']:.0f} (P={top_h['prob']*100:.1f}%), "
                        f"可考虑冒险继续抽。"
                    )
                else:
                    msg += " 没有期望更高的未达成目标, 建议直接提交。"
                print(msg)
            else:
                print(
                    f"  主攻目标: 【{best['recipe']}】 (分值 {best['score']}, "
                    f"还缺 {best['need']-best['matched']} 张, "
                    f"P={best['prob']*100:.1f}%, 期望得分 {best['expected']:.0f})"
                )

    def _cmd_best(self, args: Optional[List[str]] = None) -> None:
        """多目标联合模拟: 考虑"同时达成只能提交最高分"的规则, 给出 E[实际提交分] 和弃牌代价."""
        if not self.state.started:
            print("尚未开局")
            return
        trials = 1000
        if args:
            for a in args:
                if a.isdigit():
                    trials = int(a)
        print(f"[多目标联合模拟 trials={trials}] 正在计算...")
        res = simulate_best_submitted_score(self.state, trials=trials, seed=42)
        print(f"\n本局 E[实际提交分] = {res['expected_score']:.1f}  (trials={trials})")
        # 分数分布
        dist = sorted(res["score_distribution"].items(), key=lambda x: -x[0])
        print("提交分分布:")
        for s, p in dist:
            bar = "█" * int(p * 40)
            print(f"  {s:>5d}分  {p*100:5.1f}%  {bar}")

        print("\n各配方被'择优提交'的概率 (= 它是最终那张被结算的牌型):")
        sp = sorted(res["submit_prob"].items(), key=lambda x: -x[1])
        for name, p in sp:
            recipe = next(r for r in RECIPES if r.name == name)
            print(f"  {name:<28s} {recipe.score:>5d}分  {p*100:5.1f}%")

        print("\n各配方'能凑齐'的概率 (不考虑被谁择优):")
        cp = sorted(res["completion_prob"].items(), key=lambda x: -x[1])
        for name, p in cp[:10]:
            recipe = next(r for r in RECIPES if r.name == name)
            print(f"  {name:<28s} {recipe.score:>5d}分  {p*100:5.1f}%")

        # 弃牌代价
        if self.state.hand:
            print(f"\n弃牌代价评估 (trials={trials//2}, 快速近似):")
            dis = evaluate_discards(self.state, trials=max(trials // 2, 300), seed=42)
            print(f"基准 E[提交分] = {dis['base_expected']:.1f}")
            print(f"{'弃掉的卡':<12s} {'弃后E[提交分]':>14s}  {'代价(分)':>10s}  建议")
            for item in dis["per_card"]:
                card = CARD_BY_NAME[item["card"]]
                suggest = "★可弃" if item["cost"] <= 30 else ("△慎弃" if item["cost"] <= 200 else "×别弃")
                print(
                    f"  {_fmt_card(item['card']):<20s} "
                    f"{item['expected_after_discard']:>10.1f}     "
                    f"{item['cost']:>+7.1f}    {suggest}"
                )

    def _cmd_prob(self, args: Optional[List[str]] = None) -> None:
        if not self.state.started:
            print("尚未开局")
            return
        use_sim = False
        trials = 800
        if args:
            for a in args:
                if a.lower() in ("sim", "mc"):
                    use_sim = True
                elif a.isdigit():
                    trials = int(a)
        manual, future_pub = effective_future_draws(self.state)
        print(
            f"未来 {manual} 次手动抽牌 + {future_pub} 张公共牌  "
            f"[{'蒙特卡洛 trials=' + str(trials) if use_sim else '解析近似'}]"
        )
        rep = Analyzer(self.state)
        items = self._annotate_probs(
            list(rep.summary()["top_recipes"]), use_sim, trials
        )
        print(f"{'配方':<28s} {'分值':>5s} {'匹配':>6s}  {'P(完成)':>8s}  {'E[分]':>8s}")
        for it in items:
            print(
                f"{it['recipe']:<28s} {it['score']:>5d} {it['matched']:>2d}/{it['need']:<2d}  "
                f"{it['prob']*100:>6.1f}%   {it['expected']:>8.1f}"
            )

    def _cmd_wish(self) -> None:
        if not self.state.started:
            print("尚未开局")
            return
        rep = Analyzer(self.state)
        for w in rep.draw_wishlist():
            print(
                f"  {w['label']}  强度 {w['score_weight']}  "
                f"(库余 {w['remain_in_game']})"
            )

    def _cmd_discard_tip(self) -> None:
        if not self.state.started:
            print("尚未开局")
            return
        rep = Analyzer(self.state)
        for name, score in rep.discard_recommendations(len(set(self.state.hand))):
            card = CARD_BY_NAME[name]
            print(
                f"  {_fmt_card(name)}  贡献={score}  "
                f"(单局最多{card.max_per_game}张)"
            )

    def _cmd_json(self, args: Optional[List[str]] = None) -> None:
        if not self.state.started:
            print("{}")
            return
        use_sim = bool(args) and args[0].lower() in ("sim", "mc", "simulate")
        rep = Analyzer(self.state)
        summary = rep.summary()
        self._annotate_probs(summary["top_recipes"], use_sim)
        manual, future_pub = effective_future_draws(self.state)
        summary["future_manual_draws"] = manual
        summary["future_public_draws"] = future_pub
        summary["prob_mode"] = "simulation" if use_sim else "approx"
        summary["rarity_prob"] = RARITY_PROB
        # best_target 重新取期望最高
        summary["best_target"] = summary["top_recipes"][0] if summary["top_recipes"] else None
        print(json.dumps(summary, ensure_ascii=False, indent=2))

    def _cmd_save(self, args: List[str]) -> None:
        path = args[0] if args else "state.json"
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.state.to_json())
        print(f"已保存到 {path}")

    def _cmd_load(self, args: List[str]) -> None:
        path = args[0] if args else "state.json"
        with open(path, "r", encoding="utf-8") as f:
            self.state = GameState.from_json(f.read())
        print(f"已加载 {path}")
        self._cmd_status()


def main() -> int:
    CLI().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
