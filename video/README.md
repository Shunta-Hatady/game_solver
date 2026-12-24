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

ソルバーに1ゲーム打たせて録画することもできる（画面は出ない）。
```
uv run python video/record_auto.py --seed 27 --solver 3 --name mc27   # 1=rule 2=lookahead 3=mcplan
```
`public/clips/mc27/log.json` に、コマごとの [手数, 点, 列の羽数, ベル, ねむり草, おうち時間か] が入る。見せ場のコマを探すのに使う。

録画（`public/clips/`）は大きい（1ゲーム約90MB）ので git に入れていない。mcplan は毎回少し手が変わるので、
撮り直すと同じ場面にならない。今の動画に使っている mc27・rule27・mc30 は消さないこと。

## 2. 場面と字幕を決める
`src/scenes.ts` を書きかえる。
- `PLAY` に、使う録画（`clip`）、何コマ目から（`from`）、何秒（`seconds`）、字幕（`caption`・`sub`）を並べる。
- タイトル・最後の結果のグラフの文字と点数も、ここで変えられる。
- 合計が30秒以内になるようにする（タイトル4秒＋結果6秒なので、遊ぶ場面は20秒まで）。

## タイトルと締めの飾り
キャラクターの絵（ひよこ・にわとり・ねこ・巣・ベル・ねむり草）は、ゲームと同じ描き方で書き出した `public/sprites/` の画像を使っている。
ゲームの絵を変えたら `uv run python video/make_sprites.py` で書き出し直す。

## 3. 見ながら直す・書き出す
```
npm run studio    # ブラウザで動画を見ながら直せる
npm run render    # out/hiyoko.mp4 に書き出す
```
