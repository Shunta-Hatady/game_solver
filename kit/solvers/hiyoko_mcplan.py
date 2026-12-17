"""ひよこのおさんぽ ソルバー「道順の候補 ＋ モンテカルロ」

1. いまの局面から、hiyoko_plan.py の道順計画で道順を全部出し、
   「何羽拾ってから帰るか（0〜3羽）」×「寄り道するか しないか」の組ごとに一番良い道順を1本ずつ候補にする。
   （このゲームで一番大事な判断＝何羽集めて いつ帰るか を、候補として並べる）
2. 候補ごとに、ゲームの複製で その道順どおりに実際に打ち進める試行を、時間の許す限りくり返す。
   ねこはゲームの本物の規則（80% で列に近づく・ときどき眠る・増える）で動くので、切られる危険が そのまま試行に出る。
3. 試行の結果（入った点 ＋ 残り手数 × FUTURE_RATE）の平均が一番高い道順を選び、その道順の最初の1手を打つ。

hiyoko_plan.py は ねこの危険を「1羽が1手で切られる確率」という式で見積もるが、
このソルバーは 道順ごとに本物の ねこの動きで試して測る。ここが違い。

アイテム（ルール D）があるときは、候補を次のように増やす（見込みの高い上位 ITEM_TOP 本だけ）。
  - 庭のアイテムを 先に拾いに行ってから その道順をたどる
  - 持っているアイテムの「使い方」をつけた道順（ベル / ねむり草 / 両方）
    ベル    : 拾い終わって帰る途中、巣まで BELL_LEN マス以内に来たら鳴らす
    ねむり草: 起きている ねこが列から NAP_NEAR マス以内に来たら使う
  使うか取っておくかも試行で比べる。そのため試行の点には、持っているアイテムの数の増減 × ITEM_VALUE を足す
  （使えば その分減るので、使って得する見込みが ITEM_VALUE より大きいときだけ 使う道順が選ばれる）。
"""
import importlib.util
import time
from pathlib import Path

TIME_BUDGET_SEC = 0.05
HORIZON = 30     # 1回の試行で打ち進める手数の上限
FUTURE_RATE = 1.0
ITEM_VALUE = {"ベル": 15.0, "ねむり草": 10.0}  # 持っているアイテム1個の値打ち（残り手数が少ないと下げる）
ITEM_VALUE_TURNS = 30  # 残りがこの手数より少ないと、値打ちを 残り手数/この数 に下げる
NAP_NEAR = 2           # ねむり草を使う、ねこと列の近さ
ITEM_TOP = 3           # アイテムの候補を足す、上位の道順の数

_spec = importlib.util.spec_from_file_location("hiyoko_plan_for_mcplan", Path(__file__).with_name("hiyoko_plan.py"))
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)
MOVES = P.MOVES


def md(p, q) -> int:
    return abs(p[0] - q[0]) + abs(p[1] - q[1])


def has_items(G) -> bool:
    return getattr(G, "ITEM_RULE", False)


def item_at(g, p) -> bool:
    return getattr(g, "item", None) is not None and g.item["pos"] == p


def use_item(G, g, targets, use):
    """道順の「アイテムの使い方」use に従って、いま使うアイテムを返す（使わないなら None）。"""
    if not use or not g.train:
        return None
    k = len(g.train)
    if ("ベル" in use and g.bag["ベル"] > 0 and not targets and k >= 2 and not g.is_home_time()
            and md(g.hen, G.NEST) <= G.BELL_LEN):
        return "ベル"
    if "ねむり草" in use and g.bag["ねむり草"] > 0 and k >= 2:
        awake = [c["pos"] for c in g.cats if c["sleep"] == 0]
        if awake and min(md(c, t) for c in awake for t in g.train) <= NAP_NEAR:
            return "ねむり草"
    return None


def follow(G, g, targets, arrive, use=()):
    """道順に沿って1手選ぶ。targets: まだ拾っていない まいご（やアイテム）の位置（拾う順）。
    arrive: 巣に入りたい手の番号。use: アイテムの使い方（"ベル" / "ねむり草" を入れた組）。"""
    legal = g.legal_actions()
    if len(legal) == 1:
        return legal[0]
    while targets and targets[0] not in g.chicks and not item_at(g, targets[0]):
        targets.pop(0)
    item = use_item(G, g, targets, use)
    if item in legal:
        return item
    awake = [c["pos"] for c in g.cats if c["sleep"] == 0]
    hen = g.hen
    goal = targets[0] if targets else G.NEST
    # 寄り道: 巣に早く着きすぎるなら、巣に入らずに近くで時間をつぶす
    wait = False
    if not targets and arrive is not None and not getattr(g, "bell", 0):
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
    _, seq, _, arrive, use = plan
    targets = list(seq)
    bag0 = dict(g.bag) if has_items(G) else None
    had_train = bool(g.train)
    for _ in range(HORIZON):
        if g.done():
            break
        if had_train and not g.train and g.hen == G.NEST:
            break  # 帰った
        had_train = had_train or bool(g.train)
        g.step(follow(G, g, targets, arrive, use))
    left = G.MAX_TURNS - g.turn
    rest = 0.5 * len(g.train) ** 2 if g.train else 0.0  # 帰れなかった列は少しだけ数える
    fr = FUTURE_RATE if future_rate is None else future_rate
    v = g.points - p0 + fr * left + rest
    if bag0 is not None:  # アイテムを拾えば得、使えば その分の値打ちが減る
        scale = min(1.0, left / ITEM_VALUE_TURNS)
        v += sum(ITEM_VALUE[k] * scale * (g.bag[k] - bag0[k]) for k in ITEM_VALUE)
    return v


def candidates(G, game) -> list:
    """「何羽拾ってから帰るか（0〜3羽）」×「寄り道するか しないか」の組ごとに、一番良い道順を1本ずつ。"""
    plans = P.best_plans(G, game, game.hen, list(game.train), list(game.train_colors), game.crowd, game.turn)
    cands, seen = [], set()
    for pl in plans:  # 見込み点の大きい順に並んでいるので、組ごとに最初の1本を取る
        key = (len(pl[1]), pl[2] > 0)
        if key not in seen and (pl[1] or game.train):
            seen.add(key)
            cands.append(tuple(pl) + ((),))  # 最後は アイテムの使い方（使わない）
    if has_items(G) and cands:
        top = cands[:ITEM_TOP]
        it = game.item
        if it is not None and game.bag[it["kind"]] < G.ITEM_MAX:  # 先にアイテムを拾いに行く
            for pl in top:
                cands.append((pl[0], [it["pos"]] + list(pl[1]), 0, None, ()))
        uses = [u for u in (("ベル",), ("ねむり草",), ("ベル", "ねむり草")) if all(game.bag[k] > 0 for k in u)]
        for pl in top:
            for u in uses:  # ベルで おうち時間を作るなら、本物のおうち時間を待つ寄り道はしない
                cands.append((pl[0], pl[1], pl[2], None if "ベル" in u else pl[3], u))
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
    return follow(G, game, list(best[1]), best[3], best[4])
