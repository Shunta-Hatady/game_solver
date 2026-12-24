# 紹介動画（30秒以内の mp4）の作り方

完成した動画は `out/hiyoko.mp4`（27秒）。Remotion（React で動画を作る道具）で作っている。
遊んでいる画面は pygame 版で録画して、そのコマの画像をはめ込んでいる。

## 別の環境で作り直すときの準備（1回だけ）
1. **Node.js 18 以上**。`node --version` で確かめる。st端末のシステムの Node は v12 で古いので、ホームに入れる。
   ```
   V=v20.20.2
   curl -fsSL https://nodejs.org/dist/$V/node-$V-linux-x64.tar.xz | tar -xJ -C ~/.local
   mv ~/.local/node-$V-linux-x64 ~/.local/node
   export PATH=~/.local/node/bin:$PATH   # 端末を開くたびに必要（~/.bashrc に書いてもよい）
   ```
   （npm は先頭の `#!/usr/bin/env node` で Node を探すので、PATH の先頭に新しい Node を置かないと古い v12 で動いて失敗する）
2. **日本語フォント「Noto Sans CJK JP」**。`fc-list :lang=ja | grep "Noto Sans CJK JP"` で確かめる。
   ない環境では、動画も pygame 版も字の見た目が変わる（pygame 版は字が化ける）。Ubuntu なら `fonts-noto-cjk`。
3. パッケージを入れる（版は package-lock.json で決まっている）。初回の書き出しで、描画用の Chrome が自動で入る。
   ```
   cd video && npm install
   ```

これで `npm run render` を実行すれば、`out/hiyoko.mp4` と同じ動画が書き出せる（録画がなくてもよい。下の「コマの置き場所」）。

## コマの置き場所
| フォルダ | 中身 | git |
|---|---|---|
| `public/clips/<名前>/` | 録画そのもの（30コマ/秒の PNG。1ゲーム約90MB） | 入れない |
| `public/frames/<名前>/` | 動画が実際に使うコマだけを JPEG にしたもの（約50MB） | **入れる** |
| `public/sprites/` | タイトルと締めの飾りに使うキャラクターの絵 | 入れる |

動画は `frames/` だけを読む。`clips/` は、場面を探して `frames/` を作るときだけ使う。
今の動画の録画（mc27・rule27・mc30）はソルバー（mcplan）が打ったもので、撮り直すと別の場面になる。
`frames/` に使う分が入っているので、場面を変えないなら撮り直さなくてよい。

## 場面や字幕を変える
1. `src/scenes.json` を書きかえる（何を書くかは `src/scenes.ts` の先頭の説明）。
   - 字幕・タイトル・結果の点数・締めの問いかけだけを変えるなら、2 は要らない。
   - 合計が30秒以内になるようにする（今は 3＋17＋4＋3 = 27秒）。
2. 使うコマが変わったら（場面を足す・from や seconds を変える）、録画から `frames/` を作り直す。
   ```
   uv run python video/pack_frames.py
   ```
   使わなくなったコマは消え、`scenes.json` の `clips`（録画ごとのコマ数）も数え直される。
   その録画が手元にないと、足りないコマを知らせて止まる。
3. 見ながら直す・書き出す。
   ```
   npm run studio    # ブラウザで動画を見ながら直せる
   npm run render    # out/hiyoko.mp4 に書き出す
   ```

## 新しく録画する
```
uv run python kit/pg_hiyoko.py --seed 0 --record video/public/clips     # 人が遊ぶ
```
- F9 で録画開始、もう一度 F9 で停止。押すたびに `clip1`、`clip2` … のフォルダに分かれる。
- 録画中は右上に赤い点が点滅する（動画には写らない）。

```
uv run python video/record_auto.py --seed 27 --solver 3 --name mc27     # ソルバーが打つ（1=rule 2=lookahead 3=mcplan）
```
- 画面は出さずに1ゲーム録画する。`public/clips/mc27/log.json` に、コマごとの [手数, 点, 列の羽数, ベル, ねむり草, おうち時間か] が入るので、見せ場のコマを探すのに使う。

## タイトルと締めの飾り
キャラクターの絵（ひよこ・にわとり・ねこ・巣・ベル・ねむり草）は、ゲームと同じ描き方で書き出した `public/sprites/` の画像。
ゲームの絵を変えたら `uv run python video/make_sprites.py` で書き出し直す。
