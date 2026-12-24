"""pygame 版で使っているキャラクターの絵を、透明な背景の PNG に書き出す（動画のタイトル・締めの飾り用）。

uv run python video/make_sprites.py   → video/public/sprites/*.png

絵は kit/pg_hiyoko.py の draw_chick・draw_hen・draw_cat などを、そのまま呼んで描く。
ひよこは大きさを指定できるので大きく描く。にわとり・ねこ・巣は大きさが決まっているので、描いてから拡大する。

pygame のなめらかな線（輪郭のぼかし）は、透明な背景に直接描くと色が混ざらず、半透明の点が残って透けて見える。
そこで、黒い背景と白い背景に同じ絵を描き、2枚の色の差から透明さを計算し直す（差が大きいほど透明）。
"""
import os
import sys
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "kit"))


def main() -> None:
    import pygame
    import pg_hiyoko as P

    out = ROOT / "video" / "public" / "sprites"
    out.mkdir(parents=True, exist_ok=True)
    app = P.App(0, True)

    def on(bg, size, draw, scale):
        s = pygame.Surface(size)
        s.fill(bg)
        draw(s, size[0] / 2, size[1] / 2)
        if scale != 1:
            s = pygame.transform.smoothscale(s, (int(size[0] * scale), int(size[1] * scale)))
        return s

    def save(name, size, draw, scale=1):
        black = on((0, 0, 0), size, draw, scale)
        white = on((255, 255, 255), size, draw, scale)
        bk, wh = pygame.image.tobytes(black, "RGB"), pygame.image.tobytes(white, "RGB")
        rgba = bytearray(len(bk) // 3 * 4)
        for i in range(len(bk) // 3):
            b = bk[3 * i:3 * i + 3]
            w = wh[3 * i:3 * i + 3]
            a = 255 - round(sum(w[k] - b[k] for k in range(3)) / 3)  # 黒と白の差が 0 なら不透明
            a = max(0, min(255, a))
            rgba[4 * i + 3] = a
            if a:
                for k in range(3):
                    rgba[4 * i + k] = min(255, round(b[k] * 255 / a))  # 黒の背景 = 色 × 不透明さ
        img = pygame.image.frombytes(bytes(rgba), black.get_size(), "RGBA")
        pygame.image.save(img, str(out / f"{name}.png"))

    sc = 5  # ひよこは5倍の大きさで描く
    for color in "ywb":
        for face, tag in ((1, "r"), (-1, "l")):
            save(f"chick_{color}_{tag}", (int(52 * sc), int(52 * sc)),
                 lambda s, x, y, c=color, f=face: app.draw_chick(s, x, y + 4 * sc, c, sc=sc, face=f, shadow=False))
    save("hen_r", (80, 80), lambda s, x, y: app.draw_hen(s, x, y + 3, face=1), scale=3)
    save("hen_l", (80, 80), lambda s, x, y: app.draw_hen(s, x, y + 3, face=-1), scale=3)
    save("cat", (80, 80), lambda s, x, y: app.draw_cat(s, x, y + 4, 0), scale=3)
    save("nest", (90, 60), lambda s, x, y: app.draw_nest(s, x, y - 4), scale=3)
    save("bell", (50, 50), lambda s, x, y: app.draw_item(s, "ベル", x, y, sc=1.0), scale=3)
    save("nap", (50, 50), lambda s, x, y: app.draw_item(s, "ねむり草", x, y, sc=1.0), scale=3)
    app.pool.shutdown(wait=False, cancel_futures=True)
    print("書き出した:", ", ".join(sorted(p.stem for p in out.glob("*.png"))))


if __name__ == "__main__":
    main()
