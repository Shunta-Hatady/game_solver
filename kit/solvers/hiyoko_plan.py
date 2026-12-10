"""ひよこのおさんぽ ソルバー「ルート計画＋評価関数」

各手について、にわとりが動いた直後の局面で「これからの道順」を全部調べ、一番良い道順の見込み点を
その手の評価にする（ねこは動かさない。シミュレーションはしない）。

道順 = 「まいごを最大 MAX_PICK 羽、この順番で拾い、WAIT 手だけ寄り道して、巣に入る」。
道順の見込み点 =
    拾う点（1羽1点）
  ＋ 巣に入ったときの点（羽数の2乗・色・おうち時間・混雑） × 切られずに着く確率
  ＋ 帰ったあとの残り手数 × FUTURE_RATE（帰ったあとにも点を稼げる分）
切られずに着く確率は、ねこ1匹ずつについて「列に届くまでの手数」（ねこから列のまん中までの距離 ÷ CAT_SPEED
＋ 眠っている残りの手数）を見積もり、届くまでは 列の1羽あたり1手 Q_FAR、届いたあとは 1羽あたり1手 H_NEAR
の確率で切られるとして計算する。列が長いほど・ねこに追いつかれてからの道のりが長いほど小さくなる。
あとから増えるねこ（B1）も、増える手番から数に入れる。いま起きているねこが列のすぐ近くにいるときは、
最初の1手の危険も足す。
距離は、ねこ・自分の列・（列があるときは）巣を通れないとした幅優先探索で測る。
まいごに時間切れ（C2）があるときは、たどり着く前に帰ってしまう まいごは道順に入れない。

FUTURE_RATE を大きくしすぎると、列を持ったまま巣のまわりをうろうろするのが得に見えてしまう
（帰った直後は 次の道順を一から始めるので見込みが低く出るため）。調べた範囲では 1.0 が一番よかった。
"""
from collections import deque
from itertools import permutations
from types import SimpleNamespace

MOVES = {"うえ": (-1, 0), "した": (1, 0), "ひだり": (0, -1), "みぎ": (0, 1)}
MAX_PICK = 3        # 1つの道順で拾う まいごの数の上限
MAX_WAIT = 8        # おうち時間に合わせるための寄り道の上限（手）
Q_FAR = 0.006       # ねこがまだ届かないとき、列の1羽が1手で切られる確率
H_NEAR = 0.03       # ねこが届いたあと、列の1羽が1手で切られる確率（ねこ1匹あたり）
CAT_SPEED = 0.8     # ねこが列に近づく速さ（1手あたりのマス）
NEW_CAT_DIST = 4    # 増えたねこが列に届くまでの手数の見積もり
FUTURE_RATE = 0.5   # 帰ったあと、残り1手あたりに見込む点

_rules_cache = {}


def rules(game):
    """ゲームのファイルの定数（SIZE・NEST・倍率など）を G.SIZE のように読めるようにする。"""
    cls = type(game)
    if cls not in _rules_cache:
        _rules_cache[cls] = SimpleNamespace(**cls.reset.__globals__)
    return _rules_cache[cls]


def bfs(G, start, blocked) -> dict:
    d = {start: 0}
    q = deque([start])
    while q:
        p = q.popleft()
        for dr, dc in MOVES.values():
            n = (p[0] + dr, p[1] + dc)
            if 0 <= n[0] < G.SIZE and 0 <= n[1] < G.SIZE and n not in blocked and n not in d:
                d[n] = d[p] + 1
                q.append(n)
    return d


def nest_dist(G, d: dict):
    """巣を通れないとした距離の表から、巣に入るまでの手数を出す（巣のとなりまで + 1）。"""
    best = None
    for dr, dc in MOVES.values():
        n = (G.NEST[0] + dr, G.NEST[1] + dc)
        if n in d and (best is None or d[n] + 1 < best):
            best = d[n] + 1
    return best


def delivery_value(G, k, colors, arrive_turn, crowd, steps) -> float:
    """k 羽（色 colors）を arrive_turn 手目の手で巣に入れたときの点。混雑は steps 手ぶん回復するとみなす。"""
    if k == 0:
        return 0.0
    pts = k * k
    if G.COLOR_RULE:
        kinds = set(colors)
        if len(kinds) == 1 and k >= 2:
            pts *= G.SAME_COLOR_MULT
        elif len(kinds) == len(G.COLORS):
            pts += G.RAINBOW_BONUS
    if G.HOME_TIME_RULE and arrive_turn % G.HOME_PERIOD >= G.HOME_START:
        pts *= 2
    if G.CROWD_RULE:
        c = max(0, crowd - steps // G.CROWD_RECOVER)
        pts = pts * (G.CROWD_MAX + 1 - c) / (G.CROWD_MAX + 1)
    return pts


def near_risk(game, train) -> float:
    """次のねこの1手で列を切られる確率（起きているねこが列のすぐ近くにいるとき大きい）。"""
    awake = [c["pos"] for c in game.cats if c["sleep"] == 0]
    if not train or not awake:
        return 0.0
    dc = min(abs(c[0] - t[0]) + abs(c[1] - t[1]) for c in awake for t in train)
    return {1: 0.6, 2: 0.15}.get(dc, 0.0)


def cat_reach(G, game, hen, train, turn) -> list:
    """ねこ1匹ずつが列に届くまでの手数の見積もり。"""
    target = train[len(train) // 2] if train else hen
    out = []
    for c in game.cats:
        d = abs(c["pos"][0] - target[0]) + abs(c["pos"][1] - target[1])
        out.append(c["sleep"] + max(0, d - 1) / CAT_SPEED)
    if G.MORE_CATS_RULE:
        for t in G.CAT_ADD_TURNS:
            if t >= turn:
                out.append(t - turn + NEW_CAT_DIST)
    return out


def survive(reach, start, d, k) -> float:
    """start 手目から d 手のあいだ、k 羽の列が切られずにすむ確率。"""
    if k == 0 or d == 0:
        return 1.0
    exposed = 0.0
    for r in reach:
        exposed += max(0.0, start + d - max(start, r))
    return (1 - Q_FAR) ** (k * d) * (1 - H_NEAR) ** (k * exposed)


def best_plans(G, game, hen, train, colors, crowd, turn, picked=None, limit=None):
    """にわとりが hen・列が train のときの道順を全部調べ、(見込み点, 拾う順の位置, 寄り道, 巣に入る手) を
    見込み点の大きい順に返す。turn は次に打つ手の番号（game.turn と同じ数え方）。"""
    cats = {c["pos"] for c in game.cats}
    left = G.MAX_TURNS - turn
    k0 = len(train)
    wall = cats | {G.NEST}
    d_hen = bfs(G, hen, set(train[:-1]) | wall)
    chicks = [(p, c) for p, (c, _) in game.chicks.items() if p != picked and p in d_hen]
    life = {p: (v[1] if v[1] is not None else 999) for p, v in game.chicks.items()}
    d_from = {p: bfs(G, p, wall) for p, _ in chicks}
    nest_from = {p: nest_dist(G, d_from[p]) for p, _ in chicks}
    nest_from_hen = nest_dist(G, d_hen)
    first = 1 - near_risk(game, train)
    reach = cat_reach(G, game, hen, train, turn)
    out = []
    for m in range(0, MAX_PICK + 1):
        for seq in permutations(chicks, m):
            pos, steps, surv, k, ok = hen, 0, 1.0, k0, True
            for p, _ in seq:
                d = (d_hen if pos == hen else d_from[pos]).get(p)
                if d is None or steps + d > life[p]:  # 届かない / 着く前に帰ってしまう
                    ok = False
                    break
                surv *= survive(reach, steps, d, k)
                steps += d
                pos, k = p, k + 1
            if not ok or k == 0:
                continue
            d = nest_from_hen if pos == hen else nest_from[pos]
            if d is None:
                continue
            cols = colors + [c for _, c in seq]
            for w in range(MAX_WAIT + 1):
                total = steps + d + w
                if total > left:
                    break
                arrive = turn + total - 1
                s = surv * first * survive(reach, steps, d + w, k)
                v = m + delivery_value(G, k, cols, arrive, crowd, total) * s + FUTURE_RATE * (left - total)
                out.append((v, [p for p, _ in seq], w, arrive))
    if not out:
        out.append((0.0, [], 0, None))
    out.sort(key=lambda x: -x[0])
    return out[:limit] if limit else out


def simulate_move(G, game, action):
    """にわとりだけを動かした結果 (入る点, hen, train, colors, crowd, 拾った位置) を返す。ねこは動かさない。"""
    hen, train, colors, crowd = game.hen, list(game.train), list(game.train_colors), game.crowd
    if action not in MOVES:
        return 0, hen, train, colors, crowd, None
    dr, dc = MOVES[action]
    new = (hen[0] + dr, hen[1] + dc)
    gained, picked = 0, None
    if new in game.chicks:
        picked = new
        train = [hen] + train
        colors = [game.chicks[new][0]] + colors
        gained += 1
    elif train:
        train = [hen] + train[:-1]
    if new == G.NEST and train:
        gained += game.delivery_points()
        train, colors = [], []
        if G.CROWD_RULE:
            crowd = min(G.CROWD_MAX, crowd + 1)
    return gained, new, train, colors, crowd, picked


def move_values(game):
    """合法手ごとの (評価値, 手, その後の一番良い道順) を返す。モンテカルロのソルバーも使う。"""
    G = rules(game)
    out = []
    for a in game.legal_actions():
        gained, hen, train, colors, crowd, picked = simulate_move(G, game, a)
        plans = best_plans(G, game, hen, train, colors, crowd, game.turn + 1, picked, limit=4)
        out.append((gained + plans[0][0], a, plans))
    out.sort(key=lambda x: -x[0])
    return out


def act(game):
    return move_values(game)[0][1]
