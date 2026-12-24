// 動画の中身の設定。ここを書きかえれば、場面・字幕・長さが変わる。
// 録画は `uv run python kit/pg_hiyoko.py --record video/public/clips` で撮る（F9 で開始・停止）。
// 撮ったコマは public/clips/clip1/00000.png, 00001.png … に入る（30コマ/秒）。

export const FPS = 30;

export const TITLE = {
  seconds: 4,
  title: "ひよこのおさんぽ",
  tagline: "ひよこを集めて巣へ帰ろう。ねこに列を切られるな！",
};

// 遊んでいる画面の場面。clip: フォルダ名、from: 何コマ目から（0 から数える）、seconds: 使う長さ
export type PlayScene = { clip: string; from: number; seconds: number; caption: string; sub?: string };

export const PLAY: PlayScene[] = [
  { clip: "clip1", from: 0, seconds: 2, caption: "拾うと列が伸びる", sub: "帰ると 羽数² 点" },
  { clip: "clip1", from: 60, seconds: 2, caption: "ねこが列を狙う", sub: "長い列ほど 危ない" },
];

// 最後の場面：3本のソルバーの平均点（seed 20〜219 の200ゲーム、docs/設計書.md の5章）
export const RESULT = {
  seconds: 6,
  title: "読むほど強い",
  bars: [
    { name: "決まりで打つ", file: "rule", score: 101.0 },
    { name: "手ごわいねこを想定して読む", file: "lookahead", score: 125.8 },
    { name: "本物のねこで何度も試す", file: "mcplan", score: 154.8 },
  ],
  note: "同じ seed の200ゲームの平均点",
};
