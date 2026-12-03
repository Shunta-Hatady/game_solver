"""ひよこのおさんぽ ソルバー2「評価関数で打つ（局面の良さを点数化）」

各手について、にわとりが動いた直後の局面を自分で計算し（ねこはまだ動かさない）、
  その手で入る点 ＋ 局面の評価値
が最も高い手を選ぶ。評価値は次の2つの和。
  ・連れている列の見込み点: 巣に着く時刻での点（色・おうち時間・混雑を反映）×（ねこに切られずに着く確率）
    おうち時間を待つため、少し遅れて着く場合も考えて一番良いものを取る
  ・次に拾うひよこの価値: 拾うと見込み点がどれだけ増えるか を、そこまでの距離で割り引いたもの
ねこの危険は「起きているねこと列の距離」から1手あたりの切られる確率を見積もって表す。
"""
from collections import deque
from types import SimpleNamespace

MOVES = {"うえ": (-1, 0), "した": (1, 0), "ひだり": (0, -1), "みぎ": (0, 1)}
MAX_DELAY = 8         # おうち時間を待つために遅らせる手数の上限
DISCOUNT = 0.85       # 次のひよこの価値を、距離1につきこの割合で割り引く
UNREACHABLE = 99


_rules_cache = {}


def rules(game):
    """ゲームのファイルの定数（SIZE・NEST・倍率など）を G.SIZE のように読めるようにする。
    arena.py はゲームを sys.modules に登録しないので、クラスのメソッドが持つ globals から読む。"""
    cls = type(game)
    if cls not in _rules_cache:
        _rules_cache[cls] = SimpleNamespace(**cls.reset.__globals__)
    return _rules_cache[cls]


def dist(p, q) -> int:
    return abs(p[0] - q[0]) + abs(p[1] - q[1])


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


def delivery_value(G, k, colors, arrive_turn, crowd, steps) -> float:
    """k 羽（色 colors）を arrive_turn 手目に巣へ入る手で届けたときの点。混雑は steps 手ぶん回復するとみなす。"""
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


def step_risk(G, game, train) -> float:
    """1手あたり列を切られる確率の見積もり。起きているねこが列に近いほど高い。"""
    awake = [c["pos"] for c in game.cats if c["sleep"] == 0]
    if not train or not awake:
        return 0.0
    dc = min(dist(c, t) for c in awake for t in train)
    base = {1: 0.5, 2: 0.25, 3: 0.12}.get(dc, 0.04)
    return min(0.9, base * (1 + 0.1 * len(train)))


def train_value(G, game, k, colors, turn, crowd, d_nest, risk) -> float:
    """いまの列を巣に届けたときの見込み点（ねこに切られる危険と、おうち時間を待つ得を含む）。"""
    left = G.MAX_TURNS - turn
    if k == 0 or d_nest > left:
        return 0.0
    best = 0.0
    for delay in range(0, min(MAX_DELAY, left - d_nest) + 1):
        steps = d_nest + delay
        v = delivery_value(G, k, colors, turn + steps - 1, crowd, steps) * (1 - risk) ** steps
        best = max(best, v)
    return best


def evaluate(G, game, hen, train, colors, crowd, turn, picked=None) -> float:
    """局面の評価値（これから得られそうな点の見積もり）。"""
    blocked = set(train[:-1]) | {c["pos"] for c in game.cats}
    from_hen = bfs(G, hen, blocked)
    from_nest = bfs(G, G.NEST, {c["pos"] for c in game.cats})
    k = len(train)
    left = G.MAX_TURNS - turn
    risk = step_risk(G, game, train)
    d_nest = from_hen.get(G.NEST, UNREACHABLE)
    now = train_value(G, game, k, colors, turn, crowd, d_nest, risk)

    # 次に拾うひよこの価値（拾ってから巣に帰れるものだけ）
    best_gain = 0.0
    for p, (color, _) in game.chicks.items():
        if p == picked or p not in from_hen:
            continue
        d = from_hen[p]
        back = from_nest.get(p, UNREACHABLE)
        if d + back > left:
            continue
        risk2 = step_risk(G, game, train + [p])
        after = train_value(G, game, k + 1, colors + [color], turn + d, crowd, back, risk2)
        gain = (1 + after - now) * DISCOUNT ** d
        best_gain = max(best_gain, gain)
    return now + best_gain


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
        # 巣にまいごはいないので、ここに来るのは拾わなかったとき。いまの列のまま届けた点が入る
        gained += game.delivery_points()
        train, colors = [], []
        if G.CROWD_RULE:
            crowd = min(G.CROWD_MAX, crowd + 1)
    return gained, new, train, colors, crowd, picked


def choose(game):
    G = rules(game)
    legal = game.legal_actions()
    best, best_v = legal[0], float("-inf")
    for a in legal:
        gained, hen, train, colors, crowd, picked = simulate_move(G, game, a)
        v = gained + evaluate(G, game, hen, train, colors, crowd, game.turn + 1, picked)
        if v > best_v:
            best, best_v = a, v
    return best


def leaf_value(game) -> float:
    """いまの局面の評価値。モンテカルロのソルバー3が打ち切った局面の評価に使う。"""
    G = rules(game)
    return evaluate(G, game, game.hen, list(game.train), list(game.train_colors), game.crowd, game.turn)


def act(game):
    return choose(game)
