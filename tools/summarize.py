"""item_stats.py の出力（JSON）をまとめて表示する。"""
import json
import statistics as st
import sys
from collections import Counter

for path in sys.argv[1:]:
    R = json.load(open(path))
    print(f"== {path.split('/')[-1]}  平均点 {st.mean(r['score'] for r in R):.1f}  ({len(R)}ゲーム)")
    for kind in ("ベル", "ねむり草"):
        pk = sum(r["picked"][kind] for r in R)
        us = [u for r in R for u in r["uses"] if u["kind"] == kind]
        left = sum(r["left"][kind] for r in R)
        print(f"  {kind}: 拾った {pk} / 使った {len(us)} / 使わず終わった {left}")
        if us:
            print(f"    使った時の列 平均{st.mean(u['train'] for u in us):.1f}  分布{sorted(Counter(u['train'] for u in us).items())}")
            print(f"    使った手番 分布(10手ごと){sorted(Counter(u['turn']//10*10 for u in us).items())}")
            if kind == "ベル":
                gs = [u["gain"] for u in us]
                print(f"    ベル中に巣に入れた {sum(g is not None for g in gs)}/{len(gs)}  入った点 平均{st.mean([g for g in gs if g] or [0]):.1f}  巣まで{sorted(Counter(u['nestd'] for u in us).items())}")
            else:
                print(f"    ねこと列の距離 {sorted(Counter(u['catd'] for u in us).items())}")
