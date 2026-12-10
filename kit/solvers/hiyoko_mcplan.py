"""ひよこのおさんぽ ソルバー「道順の候補 ＋ モンテカルロ」

1. いまの局面から、hiyoko_plan.py の道順計画で道順を全部出し、
   「何羽拾ってから帰るか（0〜3羽）」×「寄り道するか しないか」の組ごとに一番良い道順を1本ずつ候補にする。
   （このゲームで一番大事な判断＝何羽集めて いつ帰るか を、候補として並べる）
2. 候補ごとに、ゲームの複製で その道順どおりに実際に打ち進める試行を、時間の許す限りくり返す。
   ねこはゲームの本物の規則（80% で列に近づく・ときどき眠る・増える）で動くので、切られる危険が そのまま試行に出る。
3. 試行の結果（入った点 ＋ 残り手数 × FUTURE_RATE）の平均が一番高い道順を選び、その道順の最初の1手を打つ。

hiyoko_plan.py は ねこの危険を「1羽が1手で切られる確率」という式で見積もるが、
このソルバーは 道順ごとに本物の ねこの動きで試して測る。ここが違い。
"""
import importlib.util
import time
from pathlib import Path

TIME_BUDGET_SEC = 0.05
HORIZON = 30     # 1回の試行で打ち進める手数の上限
FUTURE_RATE = 1.0

_spec = importlib.util.spec_from_file_location("hiyoko_plan_for_mcplan", Path(__file__).with_name("hiyoko_plan.py"))
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)
MOVES = P.MOVES


def md(p, q) -> int:
    return abs(p[0] - q[0]) + abs(p[1] - q[1])


def follow(G, g, targets, arrive):
    """道順に沿って1手選ぶ。targets: まだ拾っていない まいごの位置（拾う順）。arrive: 巣に入りたい手の番号。"""
    legal = g.legal_actions()
    if len(legal) == 1:
        return legal[0]
    while targets and targets[0] not in g.chicks:
        targets.pop(0)
    awake = [c["pos"] for c in g.cats if c["sleep"] == 0]
    hen = g.hen
    goal = targets[0] if targets else G.NEST
    # 寄り道: 巣に早く着きすぎるなら、巣に入らずに近くで時間をつぶす
    wait = False
    if not targets and arrive is not None:
        rest = arrive - g.turn + 1          # 巣に入る手まで、この手を入れて あと何手か
        wait = md(hen, G.NEST) < rest
    best, best_key = None, None
    for a in legal:
        if a not in MOVES:
            continue
        dr, dc = MOVES[a]
        n = (hen[0] + dr, hen[1] + dc)
        if n == G.NEST and g.train and (targets or wait):
            continue  # まだ帰らない
        catd = min((md(n, c) for c in awake), default=9)
        if wait:
            far = md(n, G.NEST) > rest - 1  # これ以上離れると間に合わない
            key = (far, -min(catd, 4), md(n, G.NEST))
        else:
            key = (md(n, goal), -min(catd, 4))
        if best_key is None or key < best_key:
            best, best_key = a, key
    return best if best is not None else legal[0]


def playout(G, game, plan, future_rate=None) -> float:
    g = game.clone()
    p0 = g.points
    _, seq, _, arrive = plan
    targets = list(seq)
    had_train = bool(g.train)
    for _ in range(HORIZON):
        if g.done():
            break
        if had_train and not g.train and g.hen == G.NEST:
            break  # 帰った
        had_train = had_train or bool(g.train)
        g.step(follow(G, g, targets, arrive))
    left = G.MAX_TURNS - g.turn
    rest = 0.5 * len(g.train) ** 2 if g.train else 0.0  # 帰れなかった列は少しだけ数える
    fr = FUTURE_RATE if future_rate is None else future_rate
    return g.points - p0 + fr * left + rest


def candidates(G, game) -> list:
    """「何羽拾ってから帰るか（0〜3羽）」×「寄り道するか しないか」の組ごとに、一番良い道順を1本ずつ。"""
    plans = P.best_plans(G, game, game.hen, list(game.train), list(game.train_colors), game.crowd, game.turn)
    cands, seen = [], set()
    for pl in plans:  # 見込み点の大きい順に並んでいるので、組ごとに最初の1本を取る
        key = (len(pl[1]), pl[2] > 0)
        if key not in seen and (pl[1] or game.train):
            seen.add(key)
            cands.append(pl)
    return cands


def act(game):
    deadline = time.perf_counter() + TIME_BUDGET_SEC
    legal = game.legal_actions()
    if len(legal) == 1:
        return legal[0]
    G = P.rules(game)
    cands = candidates(G, game)
    if not cands:
        return P.move_values(game)[0][1]
    totals = [0.0] * len(cands)
    counts = [0] * len(cands)
    i = 0
    while time.perf_counter() < deadline or min(counts) == 0:
        k = i % len(cands)
        totals[k] += playout(G, game, cands[k])
        counts[k] += 1
        i += 1
    best = cands[max(range(len(cands)), key=lambda k: totals[k] / counts[k])]
    return follow(G, game, list(best[1]), best[3])
