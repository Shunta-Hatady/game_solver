"""ひよこのおさんぽ ソルバー1「規則で打つ（近いもの優先）」

一番近いまいごに向かい、列が2羽以上になったら最短経路で巣に帰る。
色・おうち時間・ねこの狙い・巣の混雑は見ない。先読みもしない。比較の基準にする。
"""
from collections import deque
from types import SimpleNamespace

MOVES = {"うえ": (-1, 0), "した": (1, 0), "ひだり": (0, -1), "みぎ": (0, 1)}
RETURN_AT = 2  # この羽数になったら帰る


_rules_cache = {}


def rules(game):
    """ゲームのファイルの定数（SIZE・NEST・倍率など）を G.SIZE のように読めるようにする。
    arena.py はゲームを sys.modules に登録しないので、クラスのメソッドが持つ globals から読む。"""
    cls = type(game)
    if cls not in _rules_cache:
        _rules_cache[cls] = SimpleNamespace(**cls.reset.__globals__)
    return _rules_cache[cls]


def first_steps(G, game, blocked) -> dict:
    """にわとりから各マスへの最短距離と、そこへ行くための最初の1手を幅優先探索で求める。"""
    start = game.hen
    info = {start: (0, None)}
    q = deque([start])
    while q:
        p = q.popleft()
        d, first = info[p]
        for name, (dr, dc) in MOVES.items():
            n = (p[0] + dr, p[1] + dc)
            if not (0 <= n[0] < G.SIZE and 0 <= n[1] < G.SIZE) or n in blocked or n in info:
                continue
            info[n] = (d + 1, first or name)
            q.append(n)
    return info


def act(game):
    legal = game.legal_actions()
    G = rules(game)
    blocked = set(game.train[:-1]) | {c["pos"] for c in game.cats}
    info = first_steps(G, game, blocked)
    if len(game.train) >= RETURN_AT:
        targets = [G.NEST]
    else:
        targets = list(game.chicks)
    reachable = [t for t in targets if t in info]
    if reachable:
        goal = min(reachable, key=lambda t: info[t][0])
        move = info[goal][1]
        if move in legal:
            return move
    return legal[0]
