"""ソルバーのアイテムの拾い方・使い方を数える。
uv run python tools/item_stats.py SOLVER.py SEED_START N
"""
import importlib.util
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "kit"
sys.path.insert(0, str(ROOT))


def load(p):
    p = Path(p).resolve()
    spec = importlib.util.spec_from_file_location(f"{p.parent.name}_{p.stem}", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


G = load(ROOT / "games/hiyoko.py")
S = load(sys.argv[1])
start, n = int(sys.argv[2]), int(sys.argv[3])
recs = []
for seed in range(start, start + n):
    g = G.Game()
    g.reset(seed)
    random.seed(seed)
    picked = {"ベル": 0, "ねむり草": 0}
    uses = []
    pending_bell = None
    while not g.done():
        legal = g.legal_actions()
        a = S.act(g.clone())
        if a not in legal:
            a = random.choice(legal)
        before_bag = dict(g.bag)
        k = len(g.train)
        pts0 = g.points
        catd = min((abs(c["pos"][0] - t[0]) + abs(c["pos"][1] - t[1])
                    for c in g.cats if c["sleep"] == 0 for t in g.train), default=None)
        nestd = abs(g.hen[0] - G.NEST[0]) + abs(g.hen[1] - G.NEST[1])
        g.step(a)
        for kk in picked:
            if a not in G.ITEMS and g.bag[kk] > before_bag[kk]:
                picked[kk] += 1
        if a in G.ITEMS:
            u = {"kind": a, "turn": g.turn, "train": k, "catd": catd, "nestd": nestd, "gain": None}
            uses.append(u)
            if a == "ベル":
                pending_bell = u
        if pending_bell is not None and g.points > pts0 and a not in G.ITEMS:
            pending_bell["gain"] = g.points - pts0  # ベル中に入った点
            pending_bell = None
        if pending_bell is not None and g.bell == 0 and a not in G.ITEMS:
            pending_bell = None
    recs.append({"seed": seed, "score": g.points, "picked": picked, "uses": uses, "left": dict(g.bag)})
print(json.dumps(recs, ensure_ascii=False))
