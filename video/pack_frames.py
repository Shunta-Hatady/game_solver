"""動画で使うコマだけを JPEG にして video/public/frames/ に書き出す（git に入れる分）。

uv run python video/pack_frames.py

- 録画（video/public/clips/<名前>/00000.png …）は大きいので git に入れていない。
  動画が使うのはその一部なので、src/scenes.json の場面から使うコマを数え、そのコマだけを JPEG にする。
- これで、録画がない環境（git clone したところ）でも npm run render で同じ動画を書き出せる。
- 使うコマの数え方は src/HiyokoPV.tsx の clipSrc と同じ（早送りは切り捨て、最後のコマより先は最後のコマ）。
- scenes.json の clips（録画ごとのコマ数）も、録画から数え直して書きかえる。
- 録画がない clip は、frames/ にすでにあるコマをそのまま使う（足りなければ、足りないコマを知らせて止まる）。
"""
import json
import math
import os
import sys
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
VIDEO = Path(__file__).resolve().parent
SCENES = VIDEO / "src" / "scenes.json"
CLIPS = VIDEO / "public" / "clips"
FRAMES = VIDEO / "public" / "frames"


def s2f(sec: float, fps: int) -> int:
    return math.floor(sec * fps + 0.5)  # JavaScript の Math.round と同じ（0.5 は切り上げ）


def used_frames(data: dict) -> dict[str, set[int]]:
    fps, counts = data["fps"], data["clips"]
    used: dict[str, set[int]] = {}

    def add(clip: str, start: int, sec: float, speed: float) -> None:
        last = counts.get(clip, 10**9) - 1
        for f in range(s2f(sec, fps)):
            used.setdefault(clip, set()).add(min(last, start + math.floor(f * speed)))

    for sc in data["scenes"]:
        speed = sc.get("speed", 1)
        if sc["kind"] == "play":
            add(sc["clip"], sc["from"], sc["seconds"], speed)
        else:
            for side in ("left", "right"):
                add(sc[side]["clip"], sc["from"], sc["seconds"], speed)
    return used


def main() -> None:
    import pygame

    data = json.loads(SCENES.read_text())
    for name in list(data["clips"]) + [p.name for p in CLIPS.glob("*") if p.is_dir()]:
        if (CLIPS / name).is_dir():  # 録画があれば、コマ数を数え直す
            data["clips"][name] = len(list((CLIPS / name).glob("[0-9]*.png")))
    used = used_frames(data)
    data["clips"] = {k: v for k, v in data["clips"].items() if k in used}

    missing, wrote, kept, removed = [], 0, 0, 0
    for clip, frames in sorted(used.items()):
        out = FRAMES / clip
        out.mkdir(parents=True, exist_ok=True)
        for n in sorted(frames):
            src, dst = CLIPS / clip / f"{n:05d}.png", out / f"{n:05d}.jpg"
            if src.exists():
                pygame.image.save(pygame.image.load(str(src)), str(dst))
                wrote += 1
            elif dst.exists():
                kept += 1
            else:
                missing.append(f"{clip}/{n:05d}")
        for old in out.glob("*.jpg"):  # もう使わないコマは消す
            if int(old.stem) not in frames:
                old.unlink()
                removed += 1
    for d in FRAMES.glob("*"):
        if d.is_dir() and d.name not in used:
            for old in d.glob("*.jpg"):
                old.unlink()
                removed += 1
            d.rmdir()
    if missing:
        sys.exit(f"録画もなく frames/ にもないコマがある（{len(missing)}コマ。例: {missing[:3]}）。録画を用意してから実行する")
    SCENES.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    size = sum(p.stat().st_size for p in FRAMES.rglob("*.jpg"))
    print(f"使うコマ {sum(map(len, used.values()))}（書き出し {wrote}・そのまま {kept}・削除 {removed}）  "
          f"frames/ の大きさ {size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
