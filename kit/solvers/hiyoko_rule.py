"""ひよこのおさんぽ ソルバー1「規則で打つ（近いもの優先）」

一番近いまいごに向かい、列が RETURN_AT 羽以上になったら（おうち時間なら HOME_RETURN_AT 羽以上で）
最短経路で巣に帰る。色・ねこ・まいごの時間切れ・巣の混雑は見ない。先読みもしない。比較の基準にする。
2つの羽数は、いまのルール（ねこが増える・まいごの時間切れあり）で調べた中で一番良かった組み合わせ。
（わざと弱い決まりにしないため。帰る羽数を 3〜7、おうち時間の羽数を 2・3・なし で調べた）

アイテム（ルール D）があるときは、次の決まりを足す。ここも先読みはしない。
  - 拾い: 庭のアイテムまでの道のりが ITEM_GO 手以内で、まだ帰る羽数に届いていなければ、拾いに行く
  - ベル: 列が BELL_AT 羽以上で、巣まで ベルの手数（3）以内に来たら、おうち時間でなければ鳴らす
  - ねむり草: 列が NAP_AT 羽以上で、起きている ねこが列から NAP_NEAR マス以内に来たら使う
"""
from collections import deque
from types import SimpleNamespace

MOVES = {"うえ": (-1, 0), "した": (1, 0), "ひだり": (0, -1), "みぎ": (0, 1)}
RETURN_AT = 6       # この羽数になったら帰る
HOME_RETURN_AT = 2  # おうち時間なら この羽数で帰る
# アイテムの4つの数字は seed 1000〜1099 で調べて一番良かった組み合わせ（2026-12-24）。
# （BELL_AT 2〜6・NAP_AT 2〜4・NAP_NEAR 1〜3・ITEM_GO 1〜4 を調べた）
ITEM_GO = 2         # アイテムがこの手数以内なら拾いに行く
BELL_AT = 5         # この羽数以上で 巣の近くに来たら ベルを鳴らす（少ない羽数で鳴らすと1手のむだのほうが大きい）
NAP_AT = 2          # この羽数以上で ねこが近づいたら ねむり草を使う
NAP_NEAR = 1        # ねこが列の となり（1マス）に来たら使う。2マスで使うと早すぎて むだになりやすい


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


def md(p, q) -> int:
    return abs(p[0] - q[0]) + abs(p[1] - q[1])


def act(game):
    legal = game.legal_actions()
    G = rules(game)
    blocked = set(game.train[:-1]) | {c["pos"] for c in game.cats}
    info = first_steps(G, game, blocked)
    k = len(game.train)
    items = getattr(G, "ITEM_RULE", False)
    if items and k >= NAP_AT and "ねむり草" in legal:
        awake = [c["pos"] for c in game.cats if c["sleep"] == 0]
        if awake and min(md(c, t) for c in awake for t in game.train) <= NAP_NEAR:
            return "ねむり草"
    if (items and k >= BELL_AT and "ベル" in legal and not game.is_home_time()
            and info.get(G.NEST, (99,))[0] <= G.BELL_LEN):
        return "ベル"
    if k >= RETURN_AT or (game.is_home_time() and k >= HOME_RETURN_AT):
        targets = [G.NEST]
    elif (items and game.item is not None and game.bag[game.item["kind"]] < G.ITEM_MAX
          and info.get(game.item["pos"], (99,))[0] <= ITEM_GO):
        targets = [game.item["pos"]]
    else:
        targets = list(game.chicks)
    reachable = [t for t in targets if t in info]
    if reachable:
        goal = min(reachable, key=lambda t: info[t][0])
        move = info[goal][1]
        if move in legal:
            return move
    return legal[0]
