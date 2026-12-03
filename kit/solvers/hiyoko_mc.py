"""ひよこのおさんぽ ソルバー3「シミュレーションで打つ（モンテカルロ）」

各手について、ゲームの複製でその手を打ち、その後を DEPTH 手だけ打ち進める試行を、時間の許す限りくり返す。
打ち進めるときの自分の手はソルバー2の評価関数で選ぶ（無作為ではない）。ねこはゲームの本物の規則
（80%で列に近づく）で動くので、ねこの動きの確率がそのまま試行に入る。
打ち切った局面は「得点＋ソルバー2の評価値」で評価し、平均が一番高い手を選ぶ。
"""
import importlib.util
import time
from pathlib import Path

TIME_BUDGET_SEC = 0.06
DEPTH = 6

_spec = importlib.util.spec_from_file_location("hiyoko_eval_for_mc", Path(__file__).with_name("hiyoko_eval.py"))
E = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(E)


def playout(game, action) -> float:
    g = game.clone()
    g.step(action)
    for _ in range(DEPTH):
        if g.done():
            break
        g.step(E.choose(g))
    return g.score() + (E.leaf_value(g) if not g.done() else 0.0)


def act(game):
    deadline = time.perf_counter() + TIME_BUDGET_SEC
    actions = game.legal_actions()
    if len(actions) == 1:
        return actions[0]
    totals = [0.0] * len(actions)
    counts = [0] * len(actions)
    i = 0
    while time.perf_counter() < deadline or min(counts) == 0:
        k = i % len(actions)
        totals[k] += playout(game, actions[k])
        counts[k] += 1
        i += 1
    best = max(range(len(actions)), key=lambda k: totals[k] / counts[k])
    return actions[best]
