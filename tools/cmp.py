"""tune.py の出力を合わせて、最初の設定との差と SE を出す。"""
import json
import statistics as st
import sys

data = {}
for p in sys.argv[1:]:
    for k, v in json.load(open(p)).items():
        data.setdefault(k, []).extend(v)
base_k = next(iter(data))
base = data[base_k]
for k, v in sorted(data.items(), key=lambda kv: -st.mean(kv[1])):
    d = [a - b for a, b in zip(v, base)]
    se = st.stdev(d) / len(d) ** 0.5 if len(d) > 1 and any(d) else 0
    print(f"{st.mean(v):7.1f}  差{st.mean(d):+6.1f} (SE {se:4.1f})  n={len(v)}  {k or '(いまの設定)'}")
