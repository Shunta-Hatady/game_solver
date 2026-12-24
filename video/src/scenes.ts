// 動画の中身の設定は scenes.json にある（Python の pack_frames.py も同じファイルを読むため JSON にしている）。
// scenes.json を書きかえれば、場面・字幕・長さが変わる。書きかえたら pack_frames.py を実行してから書き出す。
//
// scenes.json の中身
//   fps      : 1秒のコマ数（録画も 30コマ/秒）
//   clips    : 録画ごとのコマ数（最後のコマより先は、最後のコマのまま止める）。pack_frames.py が数え直す
//   title    : 最初の画面（seconds 秒）
//   scenes   : 遊んでいる画面を並べる。字幕の \n は改行
//     kind "play"   : clip の from コマ目から seconds 秒。speed は早送り（なければ 1）
//     kind "versus" : left と right の録画を左右に並べる（同じ seed を別のソルバーが打つ）
//   result   : 3本のソルバーの平均点（seed 20〜219 の200ゲーム、docs/設計書.md の5章）
//   outro    : 締めの問いかけ
import data from "./scenes.json";

export type PlayScene = { kind: "play"; clip: string; from: number; seconds: number; speed?: number; caption: string; sub?: string };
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

export const FPS: number = data.fps;
export const CLIPS: Record<string, number> = data.clips;
export const TITLE = data.title;
export const SCENES = data.scenes as Scene[];
export const RESULT = data.result;
export const OUTRO = data.outro;
