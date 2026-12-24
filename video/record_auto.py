"""ソルバーに1ゲーム打たせて、pygame 版の画面を録画する（動画の素材づくり用）。

uv run python video/record_auto.py --seed 29 --solver 3 --name mc29
  → video/public/clips/mc29/00000.png …（30コマ/秒）と、video/public/clips/mc29/log.json

log.json は、コマごとの [手数, 点, 列の羽数, ベルの数, ねむり草の数, おうち時間か]。
ここから「ベルを使ったコマ」「列が切られたコマ」「巣に帰ったコマ」を探して、src/scenes.ts の from に書く。
画面は出さずに（SDL の dummy ドライバで）描く。ゲームの中身は pg_hiyoko.py と同じ。
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "kit"))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--solver", choices=["1", "2", "3"], required=True, help="1=rule 2=lookahead 3=mcplan")
    ap.add_argument("--name", required=True, help="保存するフォルダの名前")
    ap.add_argument("--tail", type=float, default=2.0, help="ゲームが終わってから録る秒数")
    args = ap.parse_args()

    import pygame
    import pg_hiyoko as P

    out = ROOT / "video" / "public" / "clips"
    if (out / args.name).exists():
        sys.exit(f"{out / args.name} がもうある。消すか、別の --name にする")
    app = P.App(args.seed, True, str(out))
    app.on_key(pygame.K_RETURN)  # タイトル → ゲーム
    app.on_key(getattr(pygame, f"K_{args.solver}"))
    (out / args.name).mkdir(parents=True)
    app.rec.on, app.rec.n, app.rec.next_t = True, 0, time.perf_counter()
    # Recorder は clip 番号でフォルダを決めるので、名前つきのフォルダに書くよう差し替える
    app.rec.capture = make_capture(app.rec, out / args.name)

    log, end_t = [], None
    while True:
        for _ in pygame.event.get():
            pass
        app.update()
        app.render()
        g = app.game
        while len(log) < app.rec.n:
            log.append([g.turn, g.points, len(g.train), g.bag["ベル"], g.bag["ねむり草"], g.is_home_time()])
        if g.done() and not app.fx and app.anim is None and end_t is None:
            end_t = time.perf_counter() + args.tail
        if end_t is not None and time.perf_counter() >= end_t:
            break
        app.clock.tick(P.FPS)
    app.rec.on = False
    app.rec.close()
    app.pool.shutdown(wait=False, cancel_futures=True)
    (out / args.name / "log.json").write_text(json.dumps(log))
    print(f"{args.name}: seed {args.seed} solver {args.solver} 点 {app.game.points}  {len(log)} コマ（{len(log) / 30:.1f} 秒）")


def make_capture(rec, folder):
    import pygame

    def capture(surf):
        now = time.perf_counter()
        if not rec.on or now < rec.next_t:
            return
        data = pygame.image.tobytes(surf, "RGB")
        while rec.next_t <= now:
            rec.q.put((folder / f"{rec.n:05d}.png", data, surf.get_size()))
            rec.n += 1
            rec.next_t += 1 / rec.REC_FPS
    return capture


if __name__ == "__main__":
    main()
