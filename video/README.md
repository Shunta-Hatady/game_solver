# 紹介動画（30秒以内の mp4）の作り方

Remotion（React で動画を作る道具）を使う。遊んでいる画面は pygame 版で録画して、コマの画像をはめ込む。

## 準備（1回だけ）
st端末の Node は v12 で古いので、ホームに入れた Node 20（`~/.local/node`）を使う。
```
export PATH=~/.local/node/bin:$PATH   # 端末を開くたびに必要（~/.bashrc に書いてもよい）
cd video && npm install
```

## 1. 遊んでいる画面を録画する
```
uv run python kit/pg_hiyoko.py --seed 0 --record video/public/clips
```
- F9 で録画開始、もう一度 F9 で停止。押すたびに `clip1`、`clip2` … のフォルダに分かれる。
- 30コマ/秒の PNG で保存される（1秒 = 30コマ。何コマ目から使うかは、ファイル名の番号で分かる）。
- 録画中は右上に赤い点が点滅する（動画には写らない）。

## 2. 場面と字幕を決める
`src/scenes.ts` を書きかえる。
- `PLAY` に、使う録画（`clip`）、何コマ目から（`from`）、何秒（`seconds`）、字幕（`caption`・`sub`）を並べる。
- タイトル・最後の結果のグラフの文字と点数も、ここで変えられる。
- 合計が30秒以内になるようにする（タイトル4秒＋結果6秒なので、遊ぶ場面は20秒まで）。

## 3. 見ながら直す・書き出す
```
npm run studio    # ブラウザで動画を見ながら直せる
npm run render    # out/hiyoko.mp4 に書き出す
```
