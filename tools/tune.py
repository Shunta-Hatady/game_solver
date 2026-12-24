"""ソルバーの定数を差し替えて点を測る。
uv run python tools/tune.py SOLVER.py SEED_START N 'NAME=value;NAME2=value' ...
lookahead の場合 M.NAME で mcplan 側の定数も変えられる。各設定の seed ごとの点を JSON で出す。
NAME を G.NAME と書くと、ゲームのルールの定数（例: G.ITEM_RULE=False）を変えられる。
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
out = {}
for conf in sys.argv[4:]:
    saved = []
    for kv in filter(None, conf.split(";")):
        name, val = kv.split("=", 1)
        obj = S
        if name.startswith("G."):
            obj, name = G, name[2:]
        while "." in name:
            head, name = name.split(".", 1)
            obj = getattr(obj, head)
        saved.append((obj, name, getattr(obj, name)))
        setattr(obj, name, eval(val))
    scores = []
    for seed in range(start, start + n):
        g = G.Game()
        g.reset(seed)
        random.seed(seed)
        while not g.done():
            legal = g.legal_actions()
            a = S.act(g.clone())
            g.step(a if a in legal else random.choice(legal))
        scores.append(g.points)
    out[conf] = scores
    for obj, name, val in saved:
        setattr(obj, name, val)
print(json.dumps(out, ensure_ascii=False))
