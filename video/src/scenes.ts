// 動画の中身の設定。ここを書きかえれば、場面・字幕・長さが変わる。
// 録画: 人が遊ぶ  → uv run python kit/pg_hiyoko.py --record video/public/clips （F9 で開始・停止）
//       ソルバー → uv run python video/record_auto.py --seed 27 --solver 3 --name mc27
// 撮ったコマは public/clips/<名前>/00000.png … に入る（30コマ/秒）。

export const FPS = 30;

// 録画ごとのコマ数（最後のコマより先は、最後のコマのまま止める）
export const CLIPS: Record<string, number> = {
  mc27: 883,
  rule27: 781,
  mc30: 925,
};

export const TITLE = {
  seconds: 3,
  title: "ひよこのおさんぽ",
  tagline: "ひよこを集めて巣へ。ねこに列を切られるな！",
};

// 遊んでいる画面。from: 何コマ目から（0 から数える）、seconds: 使う長さ、speed: 早送り（1 = そのまま）
export type PlayScene = {
  kind: "play";
  clip: string;
  from: number;
  seconds: number;
  speed?: number;
  caption: string;
  sub?: string;
};
// 2つの録画を左右に並べる（同じ seed を別のソルバーが打つ）。字幕の \n は改行
export type VersusScene = {
  kind: "versus";
  left: { clip: string; label: string };
  right: { clip: string; label: string };
  from: number;
  seconds: number;
  speed?: number;
  caption: string;
};
export type Scene = PlayScene | VersusScene;

// いまはソルバーが打った録画（mcplan, seed 27・30）。人が遊んだ録画が撮れたら差しかえる。
export const SCENES: Scene[] = [
  { kind: "play", clip: "mc27", from: 40, seconds: 3, caption: "拾うと\n列が伸びる", sub: "巣に帰ると\n羽数² 点" },
  { kind: "play", clip: "mc27", from: 236, seconds: 3, caption: "ねこが来た！", sub: "帰る？ 粘る？\nアイテムを使う？" },
  { kind: "play", clip: "mc27", from: 335, seconds: 4, caption: "11羽で\nおうち時間に\n帰ると…", sub: "一気に +252点！" },
  { kind: "play", clip: "mc30", from: 530, seconds: 3, caption: "欲ばると…", sub: "ねこに切られて\n6羽が逃げた" },
  {
    kind: "versus",
    left: { clip: "rule27", label: "決まりで打つ　78点" },
    right: { clip: "mc27", label: "先を読んで打つ　329点" },
    from: 0,
    seconds: 4,
    speed: 7.5,
    caption: "同じ盤面でも、打ち方で点が変わる",
  },
];

// 最後の場面：3本のソルバーの平均点（seed 20〜219 の200ゲーム、docs/設計書.md の5章）
export const RESULT = {
  seconds: 4,
  title: "読むほど強い",
  bars: [
    { name: "決まりで打つ", file: "rule", score: 101.0 },
    { name: "手ごわいねこを想定して読む", file: "lookahead", score: 125.8 },
    { name: "本物のねこで何度も試す", file: "mcplan", score: 154.8 },
  ],
  note: "同じ seed の200ゲームの平均点",
};

// 締め（最後の場面）：ひよこの列が横切って、問いかけとタイトル。最後は暗くなる
export const OUTRO = {
  seconds: 3,
  question: "あなたのソルバーは 何点とれる？",
};
