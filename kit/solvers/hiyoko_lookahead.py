"""ひよこのおさんぽ ソルバー「決定的な先読み（いちばん手ごわい ねこを想定）」

1. hiyoko_plan.py の道順計画で、「何羽拾ってから帰るか（0〜3羽）」×「寄り道するか しないか」の組ごとに
   一番良い道順を1本ずつ候補にする（hiyoko_mcplan.py と同じ候補）。
2. 候補ごとに、ゲームの複製で その道順どおりに打ち進める先読みを「1回だけ」する。
   このとき ねこは「決して眠らず、必ず列のまん中に近づく」と決めつける（乱数を固定する）。
   新しく出る まいごの場所も 固定（空いている先頭のマス）にする。
3. 先読みの結果（入った点 ＋ 残り手数 × FUTURE_RATE）が一番高い道順の、最初の1手を打つ。
アイテム（ルール D）の候補（拾いに行く・ベル・ねむり草の使い方）も hiyoko_mcplan.py と同じものを読む。
ねこは必ず追ってくると決めつけるので、ねむり草は mcplan より使いたがる。

hiyoko_mcplan.py は ねこを確率どおりに動かして何十回も試し、平均で比べる。
このソルバーは いちばん手ごわい ねこ1通りだけを読む。危ない道順を避けやすいが、
ねこが眠ったり よそ見したりする「運のよい場合」は数えない。
"""
import importlib.util
from pathlib import Path

FUTURE_RATE = 0.5
NAP_NEAR = 1  # ねむり草を使う、ねこと列の近さ。2 より 1 のほうが良かった（seed 1000〜1099 で +5.7）

_spec = importlib.util.spec_from_file_location("hiyoko_mcplan_for_lookahead",
                                               Path(__file__).with_name("hiyoko_mcplan.py"))
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)
P = M.P
M.NAP_NEAR = NAP_NEAR  # このファイル専用に読み込んだ mcplan なので、mcplan 本体の値は変わらない


class FixedRng:
    """ゲームの乱数の代わり。random() がいつも 0.5 なので、ねこは眠らず（10% 未満にならない）、
    必ず追う（80% 未満になる）。choice は先頭を選ぶ。"""

    def random(self):
        return 0.5

    def choice(self, seq):
        return seq[0]

    def randint(self, a, b):
        return (a + b) // 2

    def sample(self, pop, k):
        return list(pop)[:k]


def fixed_clone(game):
    c = type(game).clone(game)  # クラス本来の clone（下で差し替える clone を呼ばないように）
    c.rng = FixedRng()
    c.clone = lambda: fixed_clone(c)  # 先読みの中で さらに複製しても 固定の乱数のまま
    return c


def act(game):
    legal = game.legal_actions()
    if len(legal) == 1:
        return legal[0]
    G = P.rules(game)
    cands = M.candidates(G, game)
    if not cands:
        return P.move_values(game)[0][1]
    best, best_v = None, None
    for pl in cands:
        v = M.playout(G, fixed_clone(game), pl, FUTURE_RATE)
        if best_v is None or v > best_v:
            best, best_v = pl, v
    return M.follow(G, game, list(best[1]), best[3], best[4])
