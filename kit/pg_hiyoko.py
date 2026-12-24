"""「ひよこのおさんぽ」の pygame 版の画面（tkinter 版 gui_hiyoko.py とは別に動く）。

uv run python kit/pg_hiyoko.py [--seed 0] [--mute]

  矢印キー / WASD : 移動   スペース : まつ（動けないときだけ）   e : おどかす（B3 が有効なとき）
  b : ベルを使う   z : ねむり草を使う（アイテム D が有効なとき）
  r : 同じ seed で最初から   n / p : 次 / 前の seed   Esc : タイトルへ
  1 / 2 / 3 : ソルバー（rule / lookahead / mcplan）に続きを打たせる   0 : 自分で打つ
  m : 音を消す / 出す   F11 : 全画面
  F9 : 録画の開始 / 停止（--record DIR を付けたとき。押すたびに DIR/clip1, clip2 … に 30コマ/秒の PNG を保存）

ゲームの中身は games/hiyoko.py をそのまま使うので、seed とルールは arena.py と同じ。
画面の飾り・エフェクト・効果音はゲームの乱数を使わない（ゲームの再現性に影響しない）。
"""
import argparse
import array
import math
import os
import random
import subprocess
import time
import multiprocessing
import queue
import threading
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame  # noqa: E402
import pygame.gfxdraw as gfx  # noqa: E402

from arena import load  # noqa: E402

KIT = Path(__file__).resolve().parent
hiyoko = load(str(KIT / "games" / "hiyoko.py"))
SOLVERS = {
    "1": ("rule", KIT / "solvers" / "hiyoko_rule.py"),
    "2": ("lookahead", KIT / "solvers" / "hiyoko_lookahead.py"),
    "3": ("mcplan", KIT / "solvers" / "hiyoko_mcplan.py"),
}

_worker_solvers = {}


def think(key: str, seed: int, history: list):
    """別のプロセスで動く。seed と それまでの手から同じ局面を作り直して、ソルバーに1手考えさせる。
    （ゲームの乱数は self.rng だけなので、同じ seed で同じ手を打てば同じ局面になる）"""
    if key not in _worker_solvers:
        _worker_solvers[key] = load(str(SOLVERS[key][1]))
    g = hiyoko.Game()
    g.reset(seed)
    for a in history:
        g.step(a)
    return _worker_solvers[key].act(g.clone())


# ---------------- 大きさ ----------------
N = hiyoko.SIZE
CELL = 76
BX, BY = 28, 64
BOARD = CELL * N
SIDE_X = BX + BOARD + 28
SIDE_W = 330
W = SIDE_X + SIDE_W + 24
H = BY + BOARD + 70
FPS = 60
MOVE_SEC = 0.14
AUTO_SEC = 0.26


def hexc(s, a=255):
    s = s.lstrip("#")
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16), a)


# ---------------- 色 ----------------
BG = hexc("#fff6e9")
INK = hexc("#5b4636")
SOFT_INK = hexc("#9c8573")
CARD = hexc("#ffffff")
CARD_LINE = hexc("#f1dcc4")
CARD_SHADOW = hexc("#f0e2cf")
GRASS = (hexc("#c8eab0"), hexc("#bce3a2"))
GRASS_HOME = (hexc("#ffefb0"), hexc("#ffe79a"))
PINK = hexc("#ff9db5")
BLUSH = hexc("#ffb3c4")
BEAK = hexc("#ffa53b")
CHICK = {"y": (hexc("#ffe066"), hexc("#f2c230")), "w": (hexc("#fffdf7"), hexc("#ddd6c8")),
         "b": (hexc("#e0a46a"), hexc("#b97a43"))}
CHICK_NAME = {"y": "きいろ", "w": "しろ", "b": "ちゃいろ"}
CAT = (hexc("#b9a7e6"), hexc("#8f7bc8"))
CAT_SLEEP = (hexc("#d7cff0"), hexc("#ada1d6"))
HOME_GOLD = hexc("#ffb627")
ITEM_KEY = {"ベル": "b", "ねむり草": "z"}
ROSE = hexc("#ff6b8b")
RED = hexc("#d63031")
WHITE = hexc("#ffffff")

KEYMAP = {
    pygame.K_UP: "うえ", pygame.K_w: "うえ", pygame.K_DOWN: "した", pygame.K_s: "した",
    pygame.K_LEFT: "ひだり", pygame.K_a: "ひだり", pygame.K_RIGHT: "みぎ", pygame.K_d: "みぎ",
    pygame.K_SPACE: "まつ", pygame.K_e: "おどかす", pygame.K_b: "ベル", pygame.K_z: "ねむり草",
}


def lerp(a, b, t):
    return a + (b - a) * t


def ease(t):
    return 1 - (1 - t) ** 3


def back_out(t):
    """少し行き過ぎてから戻る動き（ぽよん）。"""
    c = 1.9
    t -= 1
    return 1 + (c + 1) * t ** 3 + c * t ** 2


# ================= 文字 =================
def find_font(bold: bool):
    name = "NotoSansCJK-Bold.ttc" if bold else "NotoSansCJK-Regular.ttc"
    p = Path("/usr/share/fonts/opentype/noto") / name
    if p.exists():
        return str(p)
    try:
        out = subprocess.run(["fc-match", "-f", "%{file}", "Noto Sans CJK JP" + (":bold" if bold else "")],
                             capture_output=True, text=True, timeout=5).stdout.strip()
        return out or None
    except (OSError, subprocess.SubprocessError):
        return None


class Text:
    """文字を描く。1度描いた文字の画像は覚えておいて使い回す。"""

    def __init__(self):
        self.paths = {True: find_font(True), False: find_font(False)}
        self.fonts = {}
        self.cache = {}

    def font(self, size, bold=True):
        key = (size, bold)
        if key not in self.fonts:
            self.fonts[key] = pygame.font.Font(self.paths[bold], size)
        return self.fonts[key]

    def image(self, text, size, color, bold=True, outline=None, ow=2):
        key = (text, size, color, bold, outline, ow)
        img = self.cache.get(key)
        if img is None:
            f = self.font(size, bold)
            base = f.render(text, True, color[:3])
            if outline is not None:
                o = f.render(text, True, outline[:3])
                w, h = base.get_size()
                img = pygame.Surface((w + 2 * ow, h + 2 * ow), pygame.SRCALPHA)
                for dx in (-ow, 0, ow):
                    for dy in (-ow, 0, ow):
                        if dx or dy:
                            img.blit(o, (ow + dx, ow + dy))
                img.blit(base, (ow, ow))
            else:
                img = base
            if len(self.cache) > 4000:
                self.cache.clear()
            self.cache[key] = img
        return img

    def draw(self, surf, text, size, color, pos, anchor="center", bold=True, outline=None, ow=2,
             alpha=255, scale=1.0, width=None, line_gap=4):
        """anchor は center / w / e / n / nw / ne。width を渡すと その幅で折り返す。"""
        lines = []
        for para in str(text).split("\n"):
            lines += self.wrap(para, size, bold, width) if width else [para]
        imgs = [self.image(t, size, color, bold, outline, ow) for t in lines]
        if scale != 1.0:
            imgs = [pygame.transform.smoothscale_by(i, scale) for i in imgs]
        if alpha < 255:
            imgs = [i.copy() for i in imgs]
            for i in imgs:
                i.set_alpha(alpha)
        total_h = sum(i.get_height() for i in imgs) + line_gap * (len(imgs) - 1)
        x, y = pos
        if anchor in ("center", "w", "e"):
            y -= total_h / 2
        rects = []
        for img in imgs:
            w, h = img.get_size()
            if anchor in ("center", "n"):
                r = img.get_rect(midtop=(x, y))
            elif anchor in ("w", "nw"):
                r = img.get_rect(topleft=(x, y))
            else:
                r = img.get_rect(topright=(x, y))
            surf.blit(img, r)
            rects.append(r)
            y += h + line_gap
        return rects[0].unionall(rects[1:]) if rects else pygame.Rect(x, y, 0, 0)

    def wrap(self, text, size, bold, width):
        f = self.font(size, bold)
        out, cur = [], ""
        for ch in text:
            if f.size(cur + ch)[0] > width and cur:
                out.append(cur)
                cur = ch
            else:
                cur += ch
        return out + [cur]


# ================= 効果音（その場で合成する） =================
class Sound:
    SR = 22050

    def __init__(self, mute: bool):
        self.ok = False
        self.mute = mute
        self.queue = []  # (鳴らす時刻, 名前)
        try:
            pygame.mixer.init(self.SR, -16, 1, 512)
            self.ok = True
        except pygame.error:
            return
        n = lambda k: 440 * 2 ** ((k - 69) / 12)  # noqa: E731  MIDI の音の高さ -> Hz
        S = self.synth
        self.snd = {
            "pick": S([(n(88), n(88), 0.05), (n(93), n(93), 0.09)], 0.18, "square"),
            "hop": S([(n(76), n(84), 0.06)], 0.16, "tri"),
            "tick": S([(n(81), n(81), 0.04)], 0.13, "square"),
            "total": S([(n(84), n(84), 0.06), (n(88), n(88), 0.06), (n(91), n(91), 0.16)], 0.18, "square"),
            "cut": S([(220, 110, 0.35)], 0.22, "saw"),
            "meow": S([(520, 760, 0.12), (760, 430, 0.30)], 0.16, "tri", vibrato=7),
            "bump": S([(160, 120, 0.05)], 0.18, "tri"),
            # 飛び散り（コミカル）
            "boing": S([(170, 520, 0.11), (520, 240, 0.16)], 0.22, "tri", vibrato=14),
            "whee": S([(420, 1700, 0.5)], 0.13, "tri", vibrato=9),
            "kira": S([(n(96), n(96), 0.05), (n(100), n(100), 0.05), (n(103), n(103), 0.2)], 0.11, "square"),
            # おうち時間
            "soon": S([(n(81), n(81), 0.07), (0, 0, 0.05), (n(81), n(81), 0.07)], 0.1, "tri"),
            "home": S([(n(79), n(79), 0.08), (n(79), n(79), 0.08), (n(84), n(84), 0.08), (n(88), n(88), 0.08),
                       (n(91), n(91), 0.08), (n(96), n(96), 0.45)], 0.16, "square"),
            "homeend": S([(n(72), n(67), 0.16), (n(67), n(60), 0.4)], 0.15, "tri", vibrato=5),
            "stamp": S([(150, 55, 0.2)], 0.3, "square"),
            # アイテム
            "get": S([(n(84), n(84), 0.06), (n(88), n(88), 0.06), (n(91), n(91), 0.06), (n(96), n(96), 0.2)],
                     0.15, "square"),
            "bell": S([(n(93), n(93), 0.5)], 0.16, "tri", vibrato=6),
            "lullaby": S([(n(79), n(79), 0.22), (n(76), n(76), 0.22), (n(72), n(72), 0.5)], 0.14, "tri", vibrato=4),
            "end": S([(n(72), n(72), 0.12), (n(76), n(76), 0.12), (n(79), n(79), 0.12), (n(84), n(84), 0.35)],
                     0.16, "tri"),
        }
        for k, notes in enumerate([[72, 76, 79], [72, 76, 79, 84], [72, 76, 79, 84, 88],
                                   [72, 76, 79, 84, 88, 91], [72, 76, 79, 84, 88, 91, 96]]):
            seg = [(n(m), n(m), 0.07) for m in notes[:-1]] + [(n(notes[-1]), n(notes[-1]), 0.35)]
            self.snd[f"fan{k}"] = S(seg, 0.17, "square")

    def synth(self, segments, vol, wave, vibrato=0):
        out = array.array("h")
        phase = 0.0
        for f0, f1, dur in segments:
            n = int(self.SR * dur)
            for i in range(n):
                t = i / n
                fr = lerp(f0, f1, t) * (1 + 0.03 * math.sin(i / self.SR * 2 * math.pi * vibrato) if vibrato else 1)
                phase += fr / self.SR
                ph = phase % 1.0
                if wave == "square":
                    v = 1.0 if ph < 0.5 else -1.0
                elif wave == "saw":
                    v = 2 * ph - 1
                else:
                    v = 4 * abs(ph - 0.5) - 1
                env = min(1.0, i / (self.SR * 0.004)) * (1 - t) ** 1.2
                out.append(int(v * env * vol * 32767))
        return pygame.mixer.Sound(buffer=out.tobytes())

    def play(self, name, delay=0.0):
        if self.ok and not self.mute:
            self.queue.append((time.perf_counter() + delay, name))

    def update(self):
        now = time.perf_counter()
        rest = []
        for t, name in self.queue:
            if t <= now:
                self.snd[name].play()
            else:
                rest.append((t, name))
        self.queue = rest


# ================= 図形の道具 =================
def circle(s, c, x, y, r):
    x, y, r = int(round(x)), int(round(y)), int(round(r))
    if r >= 1:
        gfx.filled_circle(s, x, y, r, c)
        gfx.aacircle(s, x, y, r, c)


def ellipse(s, c, x, y, rx, ry):
    x, y, rx, ry = int(round(x)), int(round(y)), int(round(rx)), int(round(ry))
    if rx >= 1 and ry >= 1:
        gfx.filled_ellipse(s, x, y, rx, ry, c)
        gfx.aaellipse(s, x, y, rx, ry, c)


def poly(s, c, pts):
    pts = [(int(round(x)), int(round(y))) for x, y in pts]
    if len(pts) >= 3:
        gfx.filled_polygon(s, pts, c)
        gfx.aapolygon(s, pts, c)


def arc_pts(cx, cy, rx, ry, a0, a1, n=14):
    """角度（度、上向きが正）a0 から a1 までの楕円の弧の点。"""
    return [(cx + rx * math.cos(math.radians(lerp(a0, a1, i / n))),
             cy - ry * math.sin(math.radians(lerp(a0, a1, i / n)))) for i in range(n + 1)]


def line(s, c, p0, p1, w=2):
    pygame.draw.line(s, c, p0, p1, max(1, int(w)))


def rrect(s, c, rect, r, border=0):
    pygame.draw.rect(s, c, pygame.Rect(rect), border, border_radius=int(r))


def card(s, rect, fill=CARD, edge=CARD_LINE, r=16):
    x, y, w, h = rect
    rrect(s, CARD_SHADOW, (x + 3, y + 4, w, h), r)
    rrect(s, fill, rect, r)
    rrect(s, edge, rect, r, 2)


def star_pts(cx, cy, r, rot=0.0):
    pts = []
    for i in range(10):
        rr = r if i % 2 == 0 else r * 0.45
        a = rot + i * math.pi / 5 - math.pi / 2
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return pts


# ================= アプリ =================
class App:
    MENU = [("あそぶ", "play", "y"), ("あそびかた", "howto", "w"), ("おてほんを見る（mcplan）", "demo", "b"),
            ("やめる", "quit", "sleep")]
    MENU_STYLE = {
        "y": ("y", hexc("#fff4c7"), hexc("#f2c230"), hexc("#c98a00")),
        "w": ("w", hexc("#f6f3ec"), hexc("#cfc6b5"), hexc("#8a7d6b")),
        "b": ("b", hexc("#f8e6d3"), hexc("#c98b52"), hexc("#9a5b25")),
        "sleep": ("y", hexc("#eeeaf8"), hexc("#ada1d6"), hexc("#6e5fa8")),
    }
    TIERS = [  # (この点以上, ことば, 色, 紙吹雪, 光の輪, 後光, 揺れ, 寄り, 音)
        (100, "でんせつ級！！！", hexc("#ff2e7e"), 160, 3, True, 10, 0.06, 4),
        (50, "さいこう！！！", hexc("#ff4d4d"), 110, 3, True, 7, 0.045, 3),
        (25, "すごい！！", hexc("#ff8c1a"), 70, 2, True, 3, 0.03, 2),
        (10, "グッド！", hexc("#f5a700"), 36, 1, False, 0, 0.0, 1),
        (0, "ナイス！", hexc("#5cb85c"), 18, 1, False, 0, 0.0, 0),
    ]
    CONFETTI = [hexc(c) for c in ("#ff6b8b", "#ffd166", "#06d6a0", "#4cc9f0", "#b388eb", "#ff9f1c", "#ffffff")]
    PAGES = 3

    def __init__(self, seed: int, mute: bool, record: str | None = None):
        pygame.init()
        self.rec = Recorder(record) if record else None
        pygame.display.set_caption("ひよこのおさんぽ")
        try:
            self.screen = pygame.display.set_mode((W, H), pygame.SCALED, vsync=1)
        except pygame.error:
            self.screen = pygame.display.set_mode((W, H), pygame.SCALED)
        self.canvas = pygame.Surface((W, H))
        self.layer = pygame.Surface((W, H), pygame.SRCALPHA)  # 半透明のエフェクト用
        self.T = Text()
        self.sound = Sound(mute)
        self.clock = pygame.time.Clock()
        # ソルバーは別のプロセスで考えさせる（画面が止まらず、mc も持ち時間を まるまる使える）
        self.pool = ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context("spawn"))
        self.solver_cache = {}
        self.best = {}
        self.scene = "title"
        self.menu = 0
        self.page = 0
        self.buttons = []
        self.frame = 0
        self.running = True
        self.deco = random.Random(2026)  # 飾り用。ゲームの乱数とは別
        self.fxr = random.Random(7)      # エフェクト用。ゲームの乱数とは別
        self.flowers = {(r, c): (self.deco.choice([PINK, WHITE, hexc("#ffd166"), hexc("#a0c4ff")]),
                                 self.deco.uniform(-22, 22), self.deco.uniform(-22, 22))
                        for r in range(N) for c in range(N) if self.deco.random() < 0.35}
        self.boards = {home: self.make_board(home) for home in (False, True)}
        self.shadow_img = self.make_shadow()
        self.vignette = self.make_vignette()
        self.seed = seed
        self.new_game(seed)

    # ---------- 前もって作っておく絵 ----------
    def make_board(self, home: bool):
        s = pygame.Surface((BOARD + 20, BOARD + 20), pygame.SRCALPHA)
        card(s, (0, 0, BOARD + 20, BOARD + 20), fill=hexc("#fff5d1") if home else hexc("#e9f6dc"), r=18)
        tiles = GRASS_HOME if home else GRASS
        for r in range(N):
            for c in range(N):
                x0, y0 = 10 + c * CELL, 10 + r * CELL
                rrect(s, tiles[(r + c) % 2], (x0 + 2, y0 + 2, CELL - 4, CELL - 4), 12)
                if (r, c) in self.flowers:
                    col, dx, dy = self.flowers[(r, c)]
                    fx, fy = x0 + CELL / 2 + dx, y0 + CELL / 2 + dy
                    for ox, oy in [(0, -3.5), (3.3, -1), (2, 3), (-2, 3), (-3.3, -1)]:
                        circle(s, col, fx + ox, fy + oy, 2.8)
                    circle(s, hexc("#ffcf4d"), fx, fy, 1.8)
        return s

    def make_shadow(self):
        s = pygame.Surface((60, 16), pygame.SRCALPHA)
        for i in range(6):
            ellipse(s, (90, 70, 40, 14 + i * 6), 30, 8, 28 - i * 3, 7 - i)
        return s

    def make_vignette(self):
        s = pygame.Surface((BOARD + 20, BOARD + 20), pygame.SRCALPHA)
        for i in range(36):
            a = int(150 * (1 - i / 36) ** 2)
            pygame.draw.rect(s, (255, 30, 50, a), (i, i, BOARD + 20 - 2 * i, BOARD + 20 - 2 * i), 1,
                             border_radius=18)
        return s

    def shadow(self, s, x, y, w):
        img = pygame.transform.smoothscale(self.shadow_img, (int(w), int(w * 0.27)))
        s.blit(img, img.get_rect(center=(x, y)))

    # ---------- ゲームの進行 ----------
    def new_game(self, seed: int) -> None:
        self.stop_auto()
        self.seed = seed
        self.game = hiyoko.Game()
        self.game.reset(seed)
        self.msg = "まいごのひよこを つれて帰ろう！"
        self.anim = None
        self.face = 1
        self.played_by_solver = False
        self.solver_name = ""
        self.history = []  # 打った手（ソルバーのプロセスで局面を作り直すのに使う）
        self.fx = []
        self.shown = 0.0
        self.smug_until = 0.0
        self.ended_sound = False

    def snapshot(self):
        g = self.game
        return {"hen": g.hen, "train": list(g.train), "colors": list(g.train_colors),
                "cats": [c["pos"] for c in g.cats], "points": g.points,
                "chicks": {p: v[0] for p, v in g.chicks.items()},
                "bag": dict(g.bag) if hiyoko.ITEM_RULE else {},
                "breakdown": self.breakdown(g), "pre": g.clone()}

    def breakdown(self, g):
        k = len(g.train)
        if k == 0:
            return []
        rows = [f"{k}羽 × {k}羽 = {k * k}"]
        if hiyoko.COLOR_RULE:
            kinds = set(g.train_colors)
            if len(kinds) == 1 and k >= 2:
                rows.append(f"{CHICK_NAME[g.train_colors[0]]}そろい ×{hiyoko.SAME_COLOR_MULT}")
            elif len(kinds) == len(hiyoko.COLORS):
                rows.append(f"3色そろい +{hiyoko.RAINBOW_BONUS}")
        if g.is_home_time():
            rows.append("★おうち時間 ×2")
        if hiyoko.CROWD_RULE and g.crowd > 0:
            m = hiyoko.CROWD_MAX + 1
            rows.append(f"巣のこみぐあい ×{m - g.crowd}/{m}")
        return rows

    def do(self, action) -> None:
        g = self.game
        old = self.snapshot()
        g.step(action)
        self.history.append(action)
        gained = g.points - old["points"]
        if g.hen[1] != old["hen"][1]:
            self.face = 1 if g.hen[1] > old["hen"][1] else -1
        picked = g.hen != old["hen"] and g.hen in old["chicks"]
        moved = [old["hen"]] + (old["train"] if picked else old["train"][:-1])
        moved_colors = ([old["chicks"][g.hen]] if picked else []) + old["colors"]
        if not old["train"] and not picked:
            moved, moved_colors = [], []
        delivered = g.hen == hiyoko.NEST and old["train"] and not g.train
        cut = not delivered and len(g.train) < len(moved)
        prev_train = []
        for i, p in enumerate(g.train):
            if picked:
                prev_train.append(g.hen if i == 0 else old["train"][i - 1])
            elif i < len(old["train"]):
                prev_train.append(old["train"][i])
            else:
                prev_train.append(p)
        prev_cats = [old["cats"][i] if i < len(old["cats"]) else c["pos"] for i, c in enumerate(g.cats)]
        self.anim = ({"hen": old["hen"], "train": prev_train, "cats": prev_cats}, time.perf_counter())

        was_home = old["pre"].is_home_time()  # 巣に入った手が おうち時間だったか
        now_home = g.is_home_time()
        if not g.done() and hiyoko.HOME_TIME_RULE:
            if now_home and not was_home:
                self.fx_home_start(bell=action == "ベル")
            elif was_home and not now_home:
                self.fx_home_end(delay=1.4 if delivered else 0.0)
            elif hiyoko.HOME_START - g.turn % hiyoko.HOME_PERIOD == 2:
                self.sound.play("soon")

        got = next((k for k in hiyoko.ITEMS if g.bag[k] > old["bag"][k]), None) if hiyoko.ITEM_RULE else None
        if got:
            self.fx_get(g.hen, got)
        if action == "ベル":
            self.sound.play("bell")
        elif action == "ねむり草":
            self.fx_nap()

        if delivered:
            self.msg = f"おかえり！ +{gained} 点"
            self.fx_deliver(gained, old["breakdown"], moved, moved_colors, home=was_home)
        elif cut:
            keep = len(g.train)
            pre = old["pre"]
            pre.train, pre.train_colors = list(moved), list(moved_colors)
            full = pre.delivery_points()
            pre.train, pre.train_colors = list(moved[:keep]), list(moved_colors[:keep])
            loss = full - pre.delivery_points()
            lost = len(moved) - keep
            self.msg = f"にゃーん！ {lost} 羽 にげちゃった…"
            self.fx_cut(moved[keep:], moved_colors[keep:], lost, full, loss)
            if picked:
                self.fx_pick(g.hen)
        elif picked:
            self.msg = "ひよこを ひろった！"
            self.fx_pick(g.hen)
        elif action == "おどかす":
            self.msg = "シャーッ！ ねこを おどかした"
        elif action == "ベル":
            self.msg = f"カラーン♪ {hiyoko.BELL_LEN}手だけ おうち時間！"
        elif action == "ねむり草":
            self.msg = f"すやぁ… ねこが {hiyoko.NAP_LEN}手 ねむった"
        elif got:
            self.msg = f"{got}を ひろった！（{ITEM_KEY[got]} キーで使う）"
        else:
            self.msg = ""
        if g.done():
            self.msg = f"おしまい！ {g.points} 点でした"
            if not self.played_by_solver:
                old_best = self.best.get(self.seed)
                if old_best is None or g.points > old_best:
                    self.best[self.seed] = g.points
                    if old_best is not None:
                        self.msg += "  ベスト更新！"
            self.stop_auto()

    def try_move(self, action) -> None:
        if action not in self.game.legal_actions():
            self.msg = {"まつ": "動けるときは 待てないよ",
                        "おどかす": "となりに ねこがいないか、おどかす回数がないよ",
                        "ベル": "ベルを もっていないよ",
                        "ねむり草": "ねむり草を もっていないよ"}.get(action, "そっちには 進めないよ")
            self.sound.play("bump")
            return
        self.do(action)

    # ---------- ソルバー（別のスレッドで考えさせて、画面を止めない） ----------
    def start_auto(self, key: str) -> None:
        self.stop_auto()
        name, path = SOLVERS[key]
        if key not in self.solver_cache:
            self.solver_cache[key] = load(str(path))
        self.solver = (name, self.solver_cache[key])
        self.solver_key = key
        self.solver_name = name
        self.played_by_solver = True
        self.next_auto = time.perf_counter() + AUTO_SEC

    def stop_auto(self) -> None:
        self.solver = None
        self.future = None  # 考え中の手があっても使わない

    def update_auto(self) -> None:
        if self.solver is None or self.game.done():
            return
        now = time.perf_counter()
        if self.future is None:
            if now >= self.next_auto - 0.1:
                self.future = self.pool.submit(think, self.solver_key, self.seed, list(self.history))
            return
        if self.future.done() and now >= self.next_auto and self.anim is None:
            try:
                action = self.future.result()
            except Exception as ex:  # ソルバーのプロセスが落ちたときなど
                self.msg = f"ソルバーが止まった: {type(ex).__name__}"
                self.stop_auto()
                return
            self.future = None
            if action not in self.game.legal_actions():
                action = self.game.legal_actions()[0]
            self.do(action)
            self.next_auto = time.perf_counter() + AUTO_SEC

    # ================= 入力 =================
    def on_key(self, k) -> None:
        if k == pygame.K_F11:
            pygame.display.toggle_fullscreen()
            return
        if k == pygame.K_F9 and self.rec:
            self.rec.toggle()
            return
        if k == pygame.K_m:
            self.sound.mute = not self.sound.mute
            return
        if self.scene == "title":
            self.title_key(k)
        elif self.scene == "howto":
            self.howto_key(k)
        else:
            self.game_key(k)

    def game_key(self, k) -> None:
        if k == pygame.K_ESCAPE:
            self.choose("title")
        elif k == pygame.K_r:
            self.new_game(self.seed)
        elif k == pygame.K_n:
            self.new_game(self.seed + 1)
        elif k == pygame.K_p:
            self.new_game(max(0, self.seed - 1))
        elif k in (pygame.K_1, pygame.K_2, pygame.K_3):
            self.start_auto(chr(k))
        elif k == pygame.K_0:
            self.stop_auto()
        elif k in KEYMAP and self.solver is None and not self.game.done():
            self.try_move(KEYMAP[k])

    def title_key(self, k) -> None:
        if k in (pygame.K_UP, pygame.K_w):
            self.menu = (self.menu - 1) % len(self.MENU)
            self.sound.play("tick")
        elif k in (pygame.K_DOWN, pygame.K_s):
            self.menu = (self.menu + 1) % len(self.MENU)
            self.sound.play("tick")
        elif k in (pygame.K_LEFT, pygame.K_a):
            self.choose("seed-")
        elif k in (pygame.K_RIGHT, pygame.K_d):
            self.choose("seed+")
        elif k in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
            self.choose(self.MENU[self.menu][1])
        elif k == pygame.K_h:
            self.choose("howto")
        elif k in (pygame.K_q, pygame.K_ESCAPE):
            self.running = False

    def howto_key(self, k) -> None:
        if k in (pygame.K_RIGHT, pygame.K_d, pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
            if self.page + 1 < self.PAGES:
                self.page += 1
                self.sound.play("tick")
            elif k in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
                self.scene = "title"
        elif k in (pygame.K_LEFT, pygame.K_a):
            self.page = max(0, self.page - 1)
        elif k in (pygame.K_ESCAPE, pygame.K_q, pygame.K_BACKSPACE):
            self.scene = "title"

    def choose(self, what: str) -> None:
        if what == "play":
            self.new_game(self.seed)
            self.scene = "game"
        elif what == "demo":
            self.new_game(self.seed)
            self.scene = "game"
            self.start_auto("3")
        elif what == "howto":
            self.page = 0
            self.scene = "howto"
        elif what == "quit":
            self.running = False
        elif what == "seed-":
            self.seed = max(0, self.seed - 1)
        elif what == "seed+":
            self.seed += 1
        elif what in ("back", "title"):
            self.stop_auto()
            self.scene = "title"
        elif what == "retry":
            self.new_game(self.seed)
        elif what == "nextseed":
            self.new_game(self.seed + 1)
        elif what == "next":
            self.howto_key(pygame.K_RIGHT)
        elif what == "prev":
            self.howto_key(pygame.K_LEFT)
        if what not in ("quit",):
            self.sound.play("tick")

    def on_click(self, pos) -> None:
        for rect, what in self.buttons:
            if rect.collidepoint(pos) and not what.startswith("menu:"):
                self.choose(what)
                return

    def on_motion(self, pos) -> None:
        if self.scene != "title":
            return
        for rect, what in self.buttons:
            if rect.collidepoint(pos) and what.startswith("menu:"):
                i = int(what[5:])
                if i != self.menu:
                    self.menu = i
                    self.sound.play("tick")

    # ================= 毎コマ =================
    def run(self) -> None:
        while self.running:
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    self.running = False
                elif ev.type == pygame.KEYDOWN:
                    self.on_key(ev.key)
                elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                    self.on_click(ev.pos)
                elif ev.type == pygame.MOUSEMOTION:
                    self.on_motion(ev.pos)
            self.update()
            self.render()
            self.clock.tick(FPS)
        self.pool.shutdown(wait=False, cancel_futures=True)
        if self.rec:
            self.rec.close()
        pygame.quit()

    def update(self) -> None:
        self.frame += 1
        now = time.perf_counter()
        if self.anim is not None and now - self.anim[1] >= MOVE_SEC:
            self.anim = None
        self.fx = [e for e in self.fx if now < e["t0"] + e["dur"]]
        g = self.game
        if self.shown != g.points:
            diff = g.points - self.shown
            self.shown = g.points if abs(diff) < 1 else self.shown + max(1.0, diff * 0.1)
        if self.scene == "game":
            self.update_auto()
            if g.done() and not self.fx and self.anim is None and not self.ended_sound:
                self.ended_sound = True
                self.sound.play("end")
        self.sound.update()

    def render(self) -> None:
        self.buttons = []
        s = self.canvas
        if self.scene == "title":
            self.draw_title(s)
        elif self.scene == "howto":
            self.draw_howto(s)
        else:
            self.draw_game(s)
        # 揺れと寄り（画面全体を少し大きくする）
        now = time.perf_counter()
        ox = oy = 0.0
        zoom = 0.0
        for e in self.fx:
            if now < e["t0"]:
                continue
            p = (now - e["t0"]) / e["dur"]
            if e["kind"] == "shake":
                a = e["amp"] * (1 - p) ** 2
                ox += a * math.sin(now * 93)
                oy += a * math.cos(now * 71)
            elif e["kind"] == "zoom":
                zoom += e["amount"] * math.sin(math.pi * min(1, p * 2)) * (1 - p)
        self.screen.fill(BG)
        if zoom > 0.001:
            img = pygame.transform.smoothscale_by(s, 1 + zoom)
            self.screen.blit(img, img.get_rect(center=(W / 2 + ox, H / 2 + oy)))
        else:
            self.screen.blit(s, (ox, oy))
        if self.rec:
            self.rec.capture(self.screen)
            if self.rec.on and self.frame // 20 % 2 == 0:  # 録画中のしるし（動画には写らない）
                pygame.draw.circle(self.screen, (230, 40, 40), (W - 16, 16), 7)
        pygame.display.flip()

    # ================= キャラクター =================
    def draw_chick_spin(self, s, x, y, color, sc, face, angle, dizzy=False):
        """くるくる回るひよこ（いったん別の絵に描いてから回す）。"""
        size = int(110 * sc) + 8
        tmp = pygame.Surface((size, size), pygame.SRCALPHA)
        self.draw_chick(tmp, size / 2, size / 2, color, sc=sc, face=face, shadow=False, dizzy=dizzy)
        img = pygame.transform.rotate(tmp, angle)
        s.blit(img, img.get_rect(center=(x, y)))

    def draw_chick(self, s, x, y, color, sc=1.0, lost=False, num=None, face=1, sleepy=False, shadow=True,
                   dizzy=False):
        body, edge = CHICK[color]
        r = 17 * sc
        if shadow:
            self.shadow(s, x, y + r * 1.0, r * 1.9)
        for dx in (-0.35, 0.35):
            line(s, BEAK, (x + dx * r, y + r * 0.75), (x + dx * r, y + r * 1.02), 2 * sc)
        ellipse(s, edge, x, y + 0.05 * r, r + 2, 0.95 * r + 2)
        ellipse(s, body, x, y + 0.05 * r, r, 0.95 * r)
        pygame.draw.aalines(s, edge, False, [(x, y - r * 0.85), (x - 2 * sc, y - r * 1.08), (x - 3 * sc, y - r * 1.25)])
        pygame.draw.aalines(s, edge, False, [(x, y - r * 0.85), (x + 2.5 * sc, y - r * 1.05), (x + 4 * sc, y - r * 1.2)])
        wx = x - face * r * 0.45
        poly(s, edge, arc_pts(wx, y + 0.3 * r, 0.45 * r, 0.35 * r, 200, 340))
        ex = x + face * r * 0.3
        if sleepy:
            pygame.draw.aalines(s, INK, False, arc_pts(ex, y - r * 0.3, 3.5 * sc, 3 * sc, 180, 360, 8))
            zy = y - r * 1.15 - 3 * ((self.frame // 30) % 2)
            pygame.draw.lines(s, hexc("#8f7bc8"), False, [(x + r * 0.6, zy), (x + r * 0.95, zy),
                                                         (x + r * 0.6, zy + r * 0.35), (x + r * 0.95, zy + r * 0.35)], 2)
        elif dizzy:  # 目が「×」
            ey, d, w = y - r * 0.32, 3.4 * sc, max(1, int(round(1.8 * sc)))
            pygame.draw.line(s, INK, (ex - d, ey - d), (ex + d, ey + d), w)
            pygame.draw.line(s, INK, (ex - d, ey + d), (ex + d, ey - d), w)
        else:
            ellipse(s, INK, ex, y - r * 0.32, 2.8 * sc, 3.2 * sc)
            circle(s, WHITE, ex + 0.8 * sc - face * 0.5, y - r * 0.32 - 1.2 * sc, 1.1 * sc)
        ellipse(s, BLUSH, ex + face * 2 * sc, y + r * 0.2, 4 * sc, 2.4 * sc)
        bx = x + face * r * 0.85
        poly(s, BEAK, [(bx, y - r * 0.2), (bx + face * 8 * sc, y - r * 0.05), (bx, y + r * 0.1)])
        if lost:
            qx, qy = x + r * 0.95, y - r * 1.35
            circle(s, CARD_LINE, qx, qy, 10)
            circle(s, WHITE, qx, qy, 8.5)
            self.T.draw(s, "?", 12, SOFT_INK, (qx, qy))
        if num is not None:
            nx, ny = x - r * 0.95, y - r * 1.0
            circle(s, WHITE, nx, ny, 9)
            circle(s, hexc("#ff8fab"), nx, ny, 7.5)
            self.T.draw(s, str(num), 10, WHITE, (nx, ny))

    def draw_hen(self, s, x, y, face=1):
        r = 25
        self.shadow(s, x, y + r * 0.95, r * 2.1)
        for dx in (-0.3, 0.3):
            line(s, BEAK, (x + dx * r, y + r * 0.7), (x + dx * r, y + r * 0.98), 3)
        tx = x - face * r * 0.95
        poly(s, hexc("#e0d3c3"), [(tx + face * 3, y - r * 0.15), (tx - face * 13, y - r * 0.68), (tx - face * 7, y + r * 0.2)])
        poly(s, WHITE, [(tx + face * 4, y - r * 0.1), (tx - face * 10, y - r * 0.55), (tx - face * 5, y + r * 0.12)])
        ellipse(s, hexc("#e0d3c3"), x, y + 0.05 * r, r + 2, 0.9 * r + 2)
        ellipse(s, WHITE, x, y + 0.05 * r, r, 0.9 * r)
        cx = x + face * r * 0.15
        for dx, rr, dy in ((-7, 5.5, -0.95), (0, 6.5, -1.12), (7, 5.5, -0.95)):
            circle(s, hexc("#ff5e5e"), cx + dx, y + r * dy, rr)
        wx = x - face * r * 0.25
        poly(s, hexc("#efe6da"), arc_pts(wx, y + 0.3 * r, 0.5 * r, 0.4 * r, 190, 350))
        ex = x + face * r * 0.42
        ellipse(s, INK, ex, y - r * 0.28, 3.5, 4.2)
        circle(s, WHITE, ex + 1 - face * 0.5, y - r * 0.28 - 1.6, 1.3)
        ellipse(s, BLUSH, ex + face * 1, y + r * 0.18, 5, 3)
        bx = x + face * r * 0.9
        poly(s, BEAK, [(bx, y - r * 0.25), (bx + face * 11, y - r * 0.08), (bx, y + r * 0.1)])
        ellipse(s, hexc("#ff5e5e"), bx - face * 2, y + r * 0.2, 3, 5)

    def draw_cat(self, s, x, y, sleep_left: int, smug=False):
        body, edge = CAT_SLEEP if sleep_left else CAT
        r = 24
        self.shadow(s, x, y + r * 0.9, r * 2.1)
        for sg in (-1, 1):
            poly(s, edge, [(x + sg * r * 0.98, y - r * 0.15), (x + sg * r * 0.78, y - r * 1.2), (x + sg * r * 0.15, y - r * 0.72)])
            poly(s, body, [(x + sg * r * 0.88, y - r * 0.2), (x + sg * r * 0.75, y - r * 1.05), (x + sg * r * 0.25, y - r * 0.7)])
            poly(s, PINK, [(x + sg * r * 0.78, y - r * 0.4), (x + sg * r * 0.7, y - r * 0.9), (x + sg * r * 0.4, y - r * 0.65)])
        ellipse(s, edge, x, y + 0.03 * r, r + 2, 0.88 * r + 2)
        ellipse(s, body, x, y + 0.03 * r, r, 0.88 * r)
        ey = y - r * 0.15
        if sleep_left:
            for sg in (-1, 1):
                pygame.draw.aalines(s, INK, False, arc_pts(x + sg * 9, ey, 5, 4, 180, 360, 8))
            for i, z in enumerate("Zz"):
                self.T.draw(s, z, 14 - i * 3, edge, (x + r * 0.95 + i * 10, y - r * 1.05 - i * 10 - (self.frame // 10) % 3))
            self.T.draw(s, f"あと{sleep_left}手 ねむる", 10, SOFT_INK, (x, y + r * 1.4), bold=False)
        elif smug:
            for sg in (-1, 1):
                pygame.draw.lines(s, INK, False, [(x + sg * 4, ey - 1), (x + sg * 14, ey - 4), (x + sg * 4, ey + 2)], 3)
            poly(s, hexc("#7a3b52"), arc_pts(x, y + 2, 12, 9, 200, 340))
            self.T.draw(s, "ニヤッ", 14, hexc("#c0392b"), (x, y - r * 1.6), outline=WHITE)
        else:
            for sg in (-1, 1):
                ellipse(s, INK, x + sg * 9, ey, 5.5, 6)
                ellipse(s, hexc("#fff4a3"), x + sg * 9, ey, 4.5, 5)
                ellipse(s, INK, x + sg * 9, ey, 1.6, 4)
        poly(s, PINK, [(x - 3, y + 1), (x + 3, y + 1), (x, y + 4)])
        if not smug:
            pygame.draw.aalines(s, INK, False, arc_pts(x - 3, y + 4, 3, 3, 180, 360, 6))
            pygame.draw.aalines(s, INK, False, arc_pts(x + 3, y + 4, 3, 3, 180, 360, 6))
        for sg in (-1, 1):
            for dy in (-2, 3):
                pygame.draw.aaline(s, edge, (x + sg * 8, y + 3 + dy * 0.3), (x + sg * 21, y + dy))
            ellipse(s, BLUSH, x + sg * 14, y + 4, 4, 2.5)

    def draw_item(self, s, kind, x, y, sc=1.0, gray=False):
        """ベル（金色の鐘）と ねむり草（葉っぱと Zz）。gray=True で持っていない表示。"""
        if kind == "ベル":
            body, dark = (hexc("#d9d2c5"), hexc("#b8af9f")) if gray else (hexc("#ffcf3f"), hexc("#e09a00"))
            circle(s, dark, x, y - 15 * sc, 3.2 * sc)
            dome = arc_pts(x, y + 4 * sc, 10.5 * sc, 16 * sc, 0, 180)
            poly(s, dark, [(x + 15 * sc, y + 9 * sc)] + [(px + (1 if px > x else -1), py - 1) for px, py in dome]
                 + [(x - 15 * sc, y + 9 * sc)])
            poly(s, body, [(x + 13.5 * sc, y + 8 * sc)] + dome + [(x - 13.5 * sc, y + 8 * sc)])
            ellipse(s, dark, x, y + 9 * sc, 15 * sc, 3.6 * sc)
            circle(s, dark, x, y + 12.5 * sc, 3.4 * sc)
            if not gray:
                ellipse(s, (255, 255, 255, 200), x - 4.5 * sc, y - 4 * sc, 2.2 * sc, 5 * sc)
        else:
            leaf, dark = (hexc("#d9d2c5"), hexc("#b8af9f")) if gray else (hexc("#3fb950"), hexc("#1f6f2c"))
            for ang, ln in ((-35, 17), (0, 20), (35, 17)):
                a = math.radians(ang - 90)
                tip = (x + ln * sc * math.cos(a), y + 10 * sc + ln * sc * math.sin(a))
                mid = (x + ln * 0.5 * sc * math.cos(a), y + 10 * sc + ln * 0.5 * sc * math.sin(a))
                nx_, ny_ = -math.sin(a) * 5.5 * sc, math.cos(a) * 5.5 * sc
                pts = [(x, y + 10 * sc), (mid[0] + nx_, mid[1] + ny_), tip, (mid[0] - nx_, mid[1] - ny_)]
                poly(s, leaf, pts)
                pygame.draw.aaline(s, dark, (x, y + 10 * sc), tip)
            if not gray:
                self.T.draw(s, "z", int(11 * sc) + 2, hexc("#8f7bc8"), (x + 13 * sc, y - 13 * sc), outline=WHITE)

    def draw_nest(self, s, x, y):
        ellipse(s, hexc("#a8763a"), x, y + 9, 35, 19)
        ellipse(s, hexc("#c99a5b"), x, y + 9, 33, 17)
        ellipse(s, hexc("#f2dfb8"), x, y + 5, 25, 9)
        for i in range(-3, 4):
            pygame.draw.aalines(s, hexc("#e7c48a"), False, arc_pts(x + i * 3, y + 11, 30, 12, 200 + i * 4, 240 + i * 4, 6))
        ellipse(s, hexc("#e9dcc6"), x - 3, y + 2, 7, 9)
        ellipse(s, hexc("#fffaf0"), x - 3, y + 2, 6, 8)
        ellipse(s, hexc("#e9dcc6"), x + 6, y + 3, 6.5, 8)
        ellipse(s, hexc("#fffaf0"), x + 6, y + 3, 5.5, 7)

    # ================= ゲーム画面 =================
    def center(self, p):
        r, c = p
        return BX + c * CELL + CELL / 2, BY + r * CELL + CELL / 2

    def moving(self, new, old):
        x1, y1 = self.center(new)
        if self.anim is None or old is None:
            return x1, y1
        t = ease(min(1.0, (time.perf_counter() - self.anim[1]) / MOVE_SEC))
        x0, y0 = self.center(old)
        hop = -8 * (1 - abs(2 * t - 1)) if old != new else 0
        return lerp(x0, x1, t), lerp(y0, y1, t) + hop

    def pill(self, s, rect, text, what, size=15, fill=hexc("#ffe6ed"), edge=PINK, ink=hexc("#e0557a")):
        r = pygame.Rect(rect)
        hover = r.collidepoint(pygame.mouse.get_pos())
        if hover:
            r = r.inflate(4, 4)
        rrect(s, fill, r, r.height // 2)
        rrect(s, edge, r, r.height // 2, 2)
        self.T.draw(s, text, size, ink, r.center)
        self.buttons.append((r, what))

    def draw_game(self, s) -> None:
        g = self.game
        now = time.perf_counter()
        L = self.layer
        L.fill((0, 0, 0, 0))
        home = g.is_home_time()
        s.fill(BG)
        self.T.draw(s, "ひよこのおさんぽ", 26, INK, (BX, 34), anchor="w")
        self.T.draw(s, f"seed {self.seed}", 15, SOFT_INK, (BX + 250, 38), anchor="w", bold=False)
        rem = self.home_left(g)                                            # おうち時間の のこり手数
        soon = hiyoko.HOME_START - g.turn % hiyoko.HOME_PERIOD           # おうち時間まで あと何手
        soon_on = hiyoko.HOME_TIME_RULE and not home and not g.done() and 1 <= soon <= 2
        if home and not g.done():
            last = rem == 1
            bounce = (6 if last else 3) * abs(math.sin(now * (9 if last else 4)))
            r = pygame.Rect(BX + BOARD - 215, 16 - bounce, 215, 36)
            blink = last and int(now * 6) % 2 == 0
            rrect(s, RED if blink else HOME_GOLD, r, 18)
            self.T.draw(s, "★ ラスト1手！ ×2" if last else f"★ おうち時間 ×2  あと{rem}手", 15, WHITE, r.center)
        elif soon_on:
            r = pygame.Rect(BX + BOARD - 215, 16, 215, 36)
            on = int(now * 3) % 2 == 0
            rrect(s, hexc("#fff3cc") if on else BG, r, 18)
            rrect(s, HOME_GOLD, r, 18, 2)
            self.T.draw(s, f"もうすぐ おうち時間！ あと{soon}手", 14, hexc("#e08a00"), r.center)

        s.blit(self.boards[home], (BX - 10, BY - 10))
        nx, ny = self.center(hiyoko.NEST)
        if (home and not g.done()) or soon_on:  # 巣が光る（予告のときは うっすら）
            self.nest_glow(L, nx, ny, now, 1.0 if home else 0.35)
            s.blit(L, (0, 0))
            L.fill((0, 0, 0, 0))
        self.draw_nest(s, nx, ny)
        if home and not g.done():  # 巣の上で はねる矢印と のこり手数
            bob = 6 * abs(math.sin(now * 6))
            col = RED if rem == 1 else hexc("#ff9f1c")
            self.T.draw(s, "ラスト1手！" if rem == 1 else f"あと{rem}手", 13, col, (nx, ny - 66 - bob), outline=WHITE)
            self.T.draw(s, "▼", 18, col, (nx, ny - 46 - bob), outline=WHITE)
        self.draw_fx(s, "under", now)   # 光の輪と後光は キャラの下
        s.blit(L, (0, 0))
        L.fill((0, 0, 0, 0))

        prev = self.anim[0] if self.anim else {"hen": None, "train": [None] * len(g.train), "cats": [None] * len(g.cats)}
        hx, hy = self.moving(g.hen, prev["hen"])
        pts = [(hx, hy)] + [self.moving(p, q) for p, q in zip(g.train, prev["train"])]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            d = math.hypot(x1 - x0, y1 - y0)
            for k in range(1, int(d // 9)):
                circle(s, hexc("#ffc4d2"), lerp(x0, x1, k * 9 / d), lerp(y0, y1, k * 9 / d) + 12, 2.2)

        if hiyoko.ITEM_RULE and g.item is not None:
            x, y = self.center(g.item["pos"])
            bob = 4 * math.sin(now * 4)
            pulse = 0.5 + 0.5 * math.sin(now * 6)
            pygame.draw.circle(L, (255, 255, 255, int(90 + 70 * pulse)), (x, y + 2), 26)
            s.blit(L, (0, 0))
            L.fill((0, 0, 0, 0))
            self.shadow(s, x, y + 20, 34)
            self.draw_item(s, g.item["kind"], x, y + bob - 2, 1.15 if g.item["kind"] == "ベル" else 1.45)
            life = g.item["life"]
            self.T.draw(s, g.item["kind"], 11, INK, (x, y + 30), outline=WHITE, bold=True)
            if life <= 3:
                self.T.draw(s, f"あと{life}", 12, hexc("#e05a5a"), (x - 18, y - 30), outline=WHITE)

        for p, (color, life) in g.chicks.items():
            x, y = self.center(p)
            wob = 2 * math.sin(now * 3 + p[0] * 1.7 + p[1])
            self.draw_chick(s, x, y + wob, color, sc=0.8, lost=True, face=1 if p[1] < N // 2 else -1)
            if life is not None and life <= 3:
                self.T.draw(s, f"あと{life}", 12, hexc("#e05a5a"), (x, y + 28))

        for i in range(len(g.train) - 1, -1, -1):
            x, y = self.moving(g.train[i], prev["train"][i])
            fc = 1 if pts[i][0] >= x else -1
            self.draw_chick(s, x, y, g.train_colors[i], sc=0.9, num=i + 1, face=fc)

        self.draw_hen(s, hx, hy, face=self.face)
        for cat, old in zip(g.cats, prev["cats"]):
            x, y = self.moving(cat["pos"], old)
            self.draw_cat(s, x, y, cat["sleep"], smug=now < self.smug_until)

        self.draw_cut_filter(s, now)
        s.set_clip(pygame.Rect(BX - 10, BY - 10, BOARD + 20, BOARD + 20))  # 飛び散るひよこは庭の外に出たら見えない
        self.draw_fx(s, "board", now)
        s.set_clip(None)
        self.draw_fx(s, "over", now)
        s.blit(L, (0, 0))
        s.set_clip(pygame.Rect(BX - 10, BY - 10, BOARD + 20, BOARD + 20))
        self.draw_fx(s, "banner", now)  # おうち時間の帯は 紙ふぶきより上
        s.set_clip(None)
        self.draw_fx(s, "top", now)
        self.timeline(s)
        self.side(s, now)
        self.pill(s, (SIDE_X, 14, 150, 34), "やりなおし", "retry")
        self.pill(s, (SIDE_X + SIDE_W - 150, 14, 150, 34), "タイトルへ", "title")
        if g.done() and not self.fx and self.anim is None:
            self.result_panel(s)

    def draw_cut_filter(self, s, now) -> None:
        """取られた瞬間、盤のふちが うっすら赤くにじむ（コミカル寄りなので弱め）。"""
        e = next((e for e in self.fx if e["kind"] == "cutfilter" and now >= e["t0"]), None)
        if e is None:
            return
        p = (now - e["t0"]) / e["dur"]
        rect = pygame.Rect(BX - 10, BY - 10, BOARD + 20, BOARD + 20)
        v = self.vignette.copy()
        v.set_alpha(int(110 * (1 - p)))
        s.blit(v, rect)

    @staticmethod
    def home_left(g) -> int:
        """おうち時間が あと何手つづくか（ベルの分もふくむ）。"""
        real = hiyoko.HOME_PERIOD - g.turn % hiyoko.HOME_PERIOD if (
            hiyoko.HOME_TIME_RULE and g.turn % hiyoko.HOME_PERIOD >= hiyoko.HOME_START) else 0
        return max(real, getattr(g, "bell", 0))

    def nest_glow(self, L, nx, ny, now, k) -> None:
        """おうち時間の巣：ふくらんだりしぼんだりする光と、回る光の筋。k は強さ。"""
        pulse = 0.6 + 0.4 * math.sin(now * 5)
        for i in range(6):
            a = int((70 - 10 * i) * pulse * k)
            pygame.draw.circle(L, (255, 150, 30, a), (nx, ny + 6), 34 + i * 11)
        Ln = 120 + 12 * math.sin(now * 3)
        for i in range(10):
            ang = i * math.pi / 5 + now * 0.9
            pygame.draw.polygon(L, (255, 255, 255, int(120 * k)), [
                (nx, ny), (nx + Ln * math.cos(ang - 0.07), ny + Ln * math.sin(ang - 0.07)),
                (nx + Ln * math.cos(ang + 0.07), ny + Ln * math.sin(ang + 0.07))])

    def timeline(self, s) -> None:
        g = self.game
        top = BY + BOARD + 28
        w = BOARD / hiyoko.MAX_TURNS
        rrect(s, hexc("#efe3d2"), (BX - 4, top - 4, BOARD + 8, 20), 10)
        for t in range(hiyoko.MAX_TURNS):
            home = hiyoko.HOME_TIME_RULE and t % hiyoko.HOME_PERIOD >= hiyoko.HOME_START
            if home:
                fill = HOME_GOLD if t >= g.turn else hexc("#e0b46a")
            else:
                fill = hexc("#fffaf2") if t >= g.turn else hexc("#d8c7b2")
            pygame.draw.rect(s, fill, (BX + t * w + 0.5, top, w - 1, 12))
        x = BX + min(g.turn, hiyoko.MAX_TURNS) * w
        self.draw_chick(s, x, top - 2, "y", sc=0.45, shadow=False)

    def side(self, s, now) -> None:
        g = self.game
        x0, x1 = SIDE_X, SIDE_X + SIDE_W
        y = BY - 10
        counting = int(self.shown) < g.points
        card(s, (x0, y, SIDE_W, 92), fill=hexc("#fff6e0") if counting else CARD,
             edge=HOME_GOLD if counting else CARD_LINE)
        self.T.draw(s, "とくてん", 14, SOFT_INK, (x0 + 18, y + 22), anchor="w")
        sc = 1.0 + (0.12 * abs(math.sin(now * 20)) if counting else 0)
        self.T.draw(s, str(int(self.shown)), 42, hexc("#ff9f1c") if counting else ROSE, (x0 + 18, y + 60),
                    anchor="w", scale=sc)
        self.T.draw(s, "のこり", 14, SOFT_INK, (x1 - 18, y + 22), anchor="e")
        self.T.draw(s, f"{hiyoko.MAX_TURNS - g.turn} 手", 28, INK, (x1 - 18, y + 60), anchor="e")
        y += 106

        home = g.is_home_time()
        lost = next((e for e in self.fx if e["kind"] == "lostcard" and now >= e["t0"]), None)
        if lost:
            card(s, (x0, y, SIDE_W, 112), fill=hexc("#ffe3e3"), edge=hexc("#ff6b6b"))
        else:
            card(s, (x0, y, SIDE_W, 112), fill=hexc("#fff3cc") if home else CARD, edge=HOME_GOLD if home else CARD_LINE)
        self.T.draw(s, "いま巣に帰ると", 14, SOFT_INK, (x0 + 18, y + 20), anchor="w")
        if lost:
            jx = 4 * math.sin(now * 60) * (1 - (now - lost["t0"]) / lost["dur"])
            r = self.T.draw(s, f"+{lost['before']}", 30, hexc("#c9a3a3"), (x0 + 18 + jx, y + 52), anchor="w")
            line(s, hexc("#ff3b3b"), (r.left - 4, r.centery + 3), (r.right + 4, r.centery - 3), 5)
            self.T.draw(s, f"→ +{g.delivery_points()} 点", 24, RED, (r.right + 14, y + 52), anchor="w")
        else:
            self.T.draw(s, f"+{g.delivery_points()} 点", 30, hexc("#e08a00") if home else INK, (x0 + 18, y + 52),
                        anchor="w")
            if home:
                self.T.draw(s, "★×2", 20, HOME_GOLD, (x1 - 18, y + 52), anchor="e")
            elif hiyoko.HOME_TIME_RULE and g.turn < hiyoko.MAX_TURNS:
                to_home = hiyoko.HOME_START - g.turn % hiyoko.HOME_PERIOD
                self.T.draw(s, f"おうち時間まで\nあと {to_home} 手", 12, SOFT_INK, (x1 - 18, y + 52), anchor="e",
                            bold=False, line_gap=0)
        if g.train:
            kinds = set(g.train_colors)
            tag = ""
            if hiyoko.COLOR_RULE and len(kinds) == 1 and len(g.train) >= 2:
                tag = f"{CHICK_NAME[g.train_colors[0]]}そろい ×2"
            elif hiyoko.COLOR_RULE and len(kinds) == len(hiyoko.COLORS):
                tag = "3色そろい +5"
            step = min(26, (SIDE_W - 40) / max(1, len(g.train)))
            for i, c in enumerate(g.train_colors):
                self.draw_chick(s, x0 + 30 + i * step, y + 88, c, sc=0.55, shadow=False)
            if tag:
                self.T.draw(s, tag, 13, ROSE, (x1 - 16, y + 88), anchor="e")
        else:
            self.T.draw(s, "まだ だれも ついてきていないよ", 13, SOFT_INK, (x0 + 18, y + 88), anchor="w", bold=False)
        y += 126

        if hiyoko.ITEM_RULE:
            card(s, (x0, y, SIDE_W, 50))
            self.T.draw(s, "もちもの", 14, SOFT_INK, (x0 + 18, y + 25), anchor="w")
            for i, kind in enumerate(hiyoko.ITEMS):
                ix = x0 + 112 + i * 108
                have = g.bag[kind]
                self.draw_item(s, kind, ix, y + 24, 0.75, gray=have == 0)
                self.T.draw(s, f"×{have}", 15, INK if have else SOFT_INK, (ix + 16, y + 25), anchor="w")
                self.T.draw(s, f"[{ITEM_KEY[kind]}]", 11, SOFT_INK, (ix + 44, y + 26), anchor="w", bold=False)
            y += 62

        if hiyoko.CROWD_RULE or hiyoko.SCARE_RULE or hiyoko.MORE_CATS_RULE:
            card(s, (x0, y, SIDE_W, 56))
            if hiyoko.CROWD_RULE:
                self.T.draw(s, "巣のこみぐあい", 14, SOFT_INK, (x0 + 18, y + 28), anchor="w")
                for k in range(hiyoko.CROWD_MAX):
                    circle(s, hexc("#d9c3a3"), x0 + 150 + k * 24, y + 28, 10)
                    circle(s, hexc("#c99a5b") if k < g.crowd else hexc("#f3eadc"), x0 + 150 + k * 24, y + 28, 8.5)
                m = hiyoko.CROWD_MAX + 1
                self.T.draw(s, f"点 ×{m - g.crowd}/{m}", 14, INK, (x1 - 16, y + 28), anchor="e")
            parts = []
            if hiyoko.SCARE_RULE:
                parts.append(f"おどかす {g.scares}")
            if hiyoko.MORE_CATS_RULE:
                parts.append(f"ねこ {len(g.cats)}匹")
            if parts:
                self.T.draw(s, "  ".join(parts), 11, SOFT_INK, (x1 - 16, y + 48), anchor="e", bold=False)
            y += 70

        card(s, (x0, y, SIDE_W, 70), fill=hexc("#fff0f4"), edge=hexc("#ffd0dc"))
        self.T.draw(s, self.msg or " ", 15, hexc("#e0557a"), (x0 + 18, y + 24), anchor="w", width=SIDE_W - 36)
        if self.solver is not None:
            mode = f"▶ {self.solver[0]} が おさんぽ中（0 でとめる）"
        else:
            mode = "あなたが おさんぽ中" if not self.game.done() else ""
        self.T.draw(s, mode, 12, SOFT_INK, (x0 + 18, y + 52), anchor="w", bold=False)
        y += 84
        help_lines = ["←↑↓→ / WASD  いどう", "スペース  まつ（動けないとき）"]
        if hiyoko.SCARE_RULE:
            help_lines.append("e  おどかす")
        if hiyoko.ITEM_RULE:
            help_lines.append("b  ベル（3手 おうち時間）   z  ねむり草")
        help_lines += ["r やりなおし   n / p  つぎ / まえの seed", "1 2 3  rule / 先読み / mcplan におまかせ",
                       "Esc タイトル   m 音 " + ("オフ" if self.sound.mute else "オン") + "   F11 全画面"]
        self.T.draw(s, "\n".join(help_lines), 12, SOFT_INK, (x0 + 6, y), anchor="nw", bold=False, line_gap=1)

    def result_panel(self, s) -> None:
        g = self.game
        dim = pygame.Surface((BOARD + 20, BOARD + 20), pygame.SRCALPHA)
        rrect(dim, (60, 40, 20, 90), dim.get_rect(), 18)
        s.blit(dim, (BX - 10, BY - 10))
        cx, cy = BX + BOARD / 2, BY + BOARD / 2
        r = pygame.Rect(0, 0, 400, 260)
        r.center = (cx, cy)
        card(s, r, fill=hexc("#fffaf0"), edge=HOME_GOLD, r=20)
        self.T.draw(s, "おさんぽ おしまい！", 26, hexc("#ffa53b"), (cx, r.top + 40), outline=hexc("#fffaf0"))
        self.T.draw(s, f"{g.points} 点", 48, ROSE, (cx, r.top + 102))
        best = self.best.get(self.seed)
        who = f"{self.solver_name} がおさんぽ" if self.played_by_solver else (
            f"この seed のベスト {best} 点" if best is not None else "")
        self.T.draw(s, who, 14, SOFT_INK, (cx, r.top + 148), bold=False)
        now = time.perf_counter()
        for i, (k, sg) in enumerate([("y", -1), ("w", 1)]):
            self.draw_chick(s, cx + sg * 150, r.top + 96 + 3 * math.sin(now * 8 + i), k, sc=0.9, face=-sg)
        by = r.bottom - 66
        self.pill(s, (r.left + 20, by, 115, 36), "もう一度", "retry", size=14)
        self.pill(s, (r.left + 143, by, 115, 36), "つぎの seed", "nextseed", size=14)
        self.pill(s, (r.left + 266, by, 114, 36), "タイトルへ", "title", size=14)
        self.T.draw(s, "r もう一度　 n つぎ　 Esc タイトル", 11, SOFT_INK, (cx, r.bottom - 16), bold=False)

    # ================= エフェクト =================
    def add_fx(self, kind, dur, delay=0.0, **data) -> None:
        self.fx.append({"kind": kind, "t0": time.perf_counter() + delay, "dur": dur, **data})

    def fx_pick(self, p) -> None:
        x, y = self.center(p)
        self.add_fx("ring", 0.35, x=x, y=y, r=40, color=PINK, width=4)
        self.add_fx("rise", 0.7, x=x, y=y - 30, text="+1 ピヨ♪", color=hexc("#ff7aa2"), size=16)
        for _ in range(6):
            a = self.fxr.uniform(0, 2 * math.pi)
            self.add_fx("spark", 0.4, x=x, y=y, vx=math.cos(a) * 120, vy=math.sin(a) * 120, color=hexc("#ffd166"))
        self.sound.play("pick")

    def fx_deliver(self, gained, rows, moved, colors, home=False) -> None:
        nx, ny = self.center(hiyoko.NEST)
        _, word, color, n_conf, n_ring, rays, shake, zoom, fan = next(t for t in self.TIERS if gained >= t[0])
        hop = 0.07
        for i, (p, c) in enumerate(zip(moved, colors)):
            sx, sy = self.center(p)
            self.add_fx("homing", 0.28, delay=i * hop, sx=sx, sy=sy, tx=nx, ty=ny, color=c)
            self.add_fx("ring", 0.3, delay=i * hop + 0.28, x=nx, y=ny, r=34, color=hexc("#fff1a8"), width=3)
            self.sound.play("hop", delay=i * hop + 0.25)
        land = len(moved) * hop + 0.25
        if rows:
            step = 0.3
            self.add_fx("breakdown", 1.0 + step * len(rows) + 0.9, delay=0.1, rows=rows, total=gained,
                        color=color, step=step)
            for i in range(len(rows)):
                self.sound.play("tick", delay=0.1 + i * step)
            self.sound.play("total", delay=0.1 + len(rows) * step)
            hi = next((i for i, r in enumerate(rows) if "おうち時間" in r), None)
            if home and hi is not None:  # 「×2」のハンコを ドン！と押す
                at = 0.1 + hi * step + 0.05
                self.add_fx("stamp", 1.0 + step * len(rows) + 0.9 - hi * step, delay=at,
                            x=BX + BOARD / 2 + 128, y=BY + 14 + 24 + 28 * hi)
                self.add_fx("shake", 0.25, delay=at + 0.1, amp=5)
                self.sound.play("stamp", delay=at + 0.08)
        if home:  # おうち時間に帰ったら いつもより派手に
            rays = True
            n_ring += 1
            n_conf += 50
            zoom = max(zoom, 0.03)
        for k in range(n_ring):
            self.add_fx("ring", 0.8, delay=land + k * 0.12, x=nx, y=ny, r=150 + 40 * k, color=color, width=10)
        if rays:
            self.add_fx("rays", 1.8, delay=land, x=nx, y=ny)
        if shake:
            self.add_fx("shake", 0.45, delay=land, amp=shake)
        if zoom:
            self.add_fx("zoom", 0.35, delay=land, amount=zoom)
        self.add_fx("flash", 0.35, delay=land, color=hexc("#fff8d6"), alpha=200)
        parts = []
        for _ in range(n_conf):
            ang = self.fxr.uniform(-math.pi, 0)
            sp = self.fxr.uniform(220, 600)
            parts.append((math.cos(ang) * sp, math.sin(ang) * sp - 140, self.fxr.choice(self.CONFETTI),
                          self.fxr.uniform(-12, 12), self.fxr.random() < 0.3, self.fxr.random() < 0.15))
        self.add_fx("confetti", 1.8, delay=land, x=nx, y=ny, parts=parts)
        self.add_fx("big", 1.6, delay=land, x=nx, y=ny + 70, text=word, color=color, size=36)
        self.add_fx("big", 1.6, delay=land + 0.08, x=nx, y=ny + 122, text=f"+{gained}", color=color, size=42)
        for i in range(min(10, 2 + gained // 12)):
            self.add_fx("heart", 1.3, delay=land + i * 0.07, x=nx + self.fxr.uniform(-70, 70), y=ny,
                        color=self.fxr.choice([ROSE, PINK, HOME_GOLD]))
        self.sound.play(f"fan{fan}", delay=land)

    HOLD = 0.13  # 飛び散る前に ぴたっと止まる時間（ヒットストップ）
    GRAV = 1500  # 飛び散るひよこの重力（px/秒²）

    def fx_cut(self, positions, colors, lost, full, loss) -> None:
        """ねこに切られた：ポカッ！→ ひよこが ぽーんと飛び散る（コミカル寄り）。
        逃げた羽数で大きさが変わる。1〜2羽: ぴよっと跳ねる / 3〜4羽: 飛んで はねて 走り去る / 5羽以上: お空の星に。"""
        self.smug_until = time.perf_counter() + 1.6
        mode = "hop" if lost <= 2 else "fly" if lost <= 4 else "star"
        cx, cy = self.center(positions[0])  # 切られたところ
        self.add_fx("impact", 0.42, x=cx, y=cy)
        G, H0 = self.GRAV, self.HOLD
        n = len(positions)
        for i, (p, c) in enumerate(zip(positions, colors)):
            x, y = self.center(p)
            side = -1 if i % 2 == 0 else 1  # 左右に だいたい半分ずつ
            if mode == "star":
                tx = min(BX + BOARD - 30, max(BX + 30, x + side * self.fxr.uniform(40, 200)))
                ty = BY + self.fxr.uniform(18, 80)
                fly = 0.7 + 0.25 * i / max(1, n - 1)
                self.add_fx("scatter", H0 + fly, mode=mode, x0=x, y0=y, tx=tx, ty=ty, fly=fly, color=c,
                            spin=side * self.fxr.uniform(500, 800), face=side)
                self.add_fx("twinkle", 0.75, delay=H0 + fly, x=tx, y=ty, first=(i == 0))
                if i in (0, n - 1):
                    self.sound.play("kira", delay=H0 + fly)
                continue
            big = mode == "fly"
            vx = side * self.fxr.uniform(150, 300) if big else side * self.fxr.uniform(70, 150)
            vy = -self.fxr.uniform(480, 640) if big else -self.fxr.uniform(280, 360)
            drop = self.fxr.uniform(6, 22)  # 着地は少し下（前後に散らばって見える）
            t1 = (-vy + math.sqrt(vy * vy + 2 * G * drop)) / G
            vb = -0.38 * (vy + G * t1) if big else 0.0  # 1回だけ ぽよんと はねる
            t2 = -2 * vb / G
            self.add_fx("scatter", H0 + t1 + t2 + 1.5, mode=mode, x0=x, y0=y, vx=vx, vy=vy, drop=drop,
                        t1=t1, vb=vb, t2=t2, color=c, spin=side * self.fxr.uniform(540, 900), face=side,
                        talk=(i == 0))
        for _ in range(min(16, 3 * lost)):  # 羽根が ふわふわ舞う
            col = self.fxr.choice(colors)
            self.add_fx("feather", self.fxr.uniform(1.5, 2.1), delay=H0, x=cx, y=cy,
                        vx=self.fxr.uniform(-75, 75), up=self.fxr.uniform(40, 95), ph=self.fxr.uniform(0, 6.3),
                        color=col)
        self.add_fx("shake", 0.4, delay=0.02, amp=min(9, 3 + lost * 1.2))
        self.add_fx("cutfilter", 0.6)
        bx, by = BX + BOARD / 2, BY + BOARD / 2
        word = {"hop": "ぴよっ！？", "fly": "ぴよーーっ！！", "star": "ぴよよよ〜ん！！！"}[mode]
        self.add_fx("big", 1.5, delay=H0, x=bx, y=by - 44, text=word, color=hexc("#ff7a1a"),
                    size={"hop": 32, "fly": 40, "star": 46}[mode], jitter=True)
        self.add_fx("big", 1.5, delay=H0 + 0.12, x=bx, y=by + 8, text=f"{lost}羽 とんでった…  −{loss}点ぶん",
                    color=RED, size=22, jitter=True)
        if mode == "star":
            self.add_fx("big", 1.4, delay=H0 + 0.9, x=bx, y=by + 46, text="おそらの 星に なっちゃった…☆",
                        color=hexc("#6c5b7b"), size=16)
        elif loss >= 15:
            self.add_fx("big", 1.4, delay=H0 + 0.35, x=bx, y=by + 46, text=f"あと少しで +{full} 点 だったのに…",
                        color=hexc("#6c5b7b"), size=16)
        self.add_fx("lostcard", 1.6, before=full)
        self.sound.play("boing")
        self.sound.play("meow", delay=0.16)
        if mode == "star":
            self.sound.play("whee", delay=H0)

    def fx_get(self, p, kind) -> None:
        x, y = self.center(p)
        self.add_fx("ring", 0.45, x=x, y=y, r=56, color=hexc("#7fd17a") if kind == "ねむり草" else HOME_GOLD, width=6)
        self.add_fx("rise", 1.0, x=x, y=y - 34, text=f"{kind} ゲット！", color=hexc("#ff9f1c"), size=17)
        for _ in range(10):
            a = self.fxr.uniform(0, 2 * math.pi)
            self.add_fx("spark", 0.5, x=x, y=y, vx=math.cos(a) * 160, vy=math.sin(a) * 160, color=hexc("#ffd166"))
        self.sound.play("get")

    def fx_nap(self) -> None:
        """ねむり草：ねこの上に もくもく雲と Zzz、庭が少し青くなる。"""
        for c in self.game.cats:
            x, y = self.center(c["pos"])
            self.add_fx("puff", 1.2, x=x, y=y)
            self.add_fx("rise", 1.4, delay=0.15, x=x, y=y - 36, text="すやぁ…", color=hexc("#8f7bc8"), size=15)
        self.add_fx("flash", 0.8, color=hexc("#b9b3ff"), alpha=90)
        self.add_fx("big", 1.3, x=BX + BOARD / 2, y=BY + BOARD - 50, text=f"ねむり草！ ねこが {hiyoko.NAP_LEN}手 ねむる",
                    color=hexc("#6e5fa8"), size=22)
        self.sound.play("lullaby")

    def fx_home_start(self, bell=False) -> None:
        """おうち時間の はじまり：金色の帯が庭を横切り、ファンファーレ。"""
        nx, ny = self.center(hiyoko.NEST)
        if bell:
            self.add_fx("homebanner", 1.9, title="♪ ベルで おうち時間！ ♪",
                        sub=f"{hiyoko.BELL_LEN}手だけ 巣に帰ると 点が ×2")
        else:
            self.add_fx("homebanner", 1.9)
        self.add_fx("flash", 0.4, color=hexc("#ffe58a"), alpha=150)
        self.add_fx("ring", 0.7, delay=0.1, x=nx, y=ny, r=200, color=HOME_GOLD, width=10)
        parts = []
        for _ in range(60):
            ang = self.fxr.uniform(-math.pi, 0)
            sp = self.fxr.uniform(200, 520)
            parts.append((math.cos(ang) * sp, math.sin(ang) * sp - 120,
                          self.fxr.choice([HOME_GOLD, hexc("#ffd166"), WHITE, hexc("#ff9f1c")]),
                          self.fxr.uniform(-12, 12), self.fxr.random() < 0.3, self.fxr.random() < 0.4))
        self.add_fx("confetti", 1.8, delay=0.1, x=nx, y=ny, parts=parts)
        self.sound.play("home")

    def fx_home_end(self, delay=0.0) -> None:
        self.add_fx("homeend", 1.5, delay=delay)
        self.sound.play("homeend", delay=delay)

    def draw_fx(self, s, layer, now) -> None:
        """layer: under（キャラの下） / over（キャラの上・半透明の層） / top（いちばん上の文字）"""
        L = self.layer
        for e in self.fx:
            if now < e["t0"]:
                continue
            k = e["kind"]
            want = ("under" if k in ("ring", "rays") else
                    "top" if k in ("big", "breakdown", "rise", "impact", "twinkle", "homeend", "stamp") else
                    "board" if k == "scatter" else "banner" if k == "homebanner" else "over")
            if want != layer:
                continue
            p = min(1.0, (now - e["t0"]) / e["dur"])
            t = now - e["t0"]
            if k == "ring":
                r = 14 + (e["r"] - 14) * ease(p)
                c = e["color"][:3] + (int(255 * (1 - p)),)
                w = max(1.0, e["width"] * (1 - p) + 1)
                size = int(2 * r + 4)
                ring = pygame.Surface((size, size), pygame.SRCALPHA)  # 円を塗ってから内側をくり抜く
                circle(ring, c, size / 2, size / 2, r)
                if r - w >= 1:
                    gfx.filled_circle(ring, size // 2, size // 2, int(r - w), (0, 0, 0, 0))
                L.blit(ring, ring.get_rect(center=(e["x"], e["y"])))
            elif k == "rays":
                grow = ease(min(1, p * 4)) * (1 - max(0, p - 0.7) / 0.3)
                Ln = 300 * grow
                for i in range(12):
                    a = i * math.pi / 6 + t * 1.2
                    pts = [(e["x"], e["y"]),
                           (e["x"] + Ln * math.cos(a - 0.11), e["y"] + Ln * math.sin(a - 0.11)),
                           (e["x"] + Ln * math.cos(a + 0.11), e["y"] + Ln * math.sin(a + 0.11))]
                    pygame.draw.polygon(L, (255, 240, 150, 110), pts)
            elif k == "flash":
                c = e["color"][:3] + (int(e["alpha"] * (1 - p)),)
                pygame.draw.rect(L, c, (BX - 10, BY - 10, BOARD + 20, BOARD + 20), border_radius=18)
            elif k == "homing":
                q = ease(p)
                x = lerp(e["sx"], e["tx"], q)
                y = lerp(e["sy"], e["ty"], q) - 46 * math.sin(math.pi * q)
                self.draw_chick(s, x, y, e["color"], sc=0.9 - 0.45 * q, shadow=False)
            elif k == "confetti":
                for vx, vy, col, spin, round_, star in e["parts"]:
                    x = e["x"] + vx * t
                    y = e["y"] + vy * t + 560 * t * t
                    sz = 5.5 * (1 - p * 0.5)
                    c = col[:3] + (int(255 * min(1, 2.5 * (1 - p))),)
                    if star:
                        pygame.draw.polygon(L, c, star_pts(x, y, sz * 1.6, spin * t))
                    elif round_:
                        pygame.draw.circle(L, c, (x, y), sz)
                    else:
                        a = spin * t
                        ca, sa = math.cos(a) * sz, math.sin(a) * sz
                        pygame.draw.polygon(L, c, [(x - ca * 1.6 + sa * 0.6, y - sa * 1.6 - ca * 0.6),
                                                   (x + ca * 1.6 + sa * 0.6, y + sa * 1.6 - ca * 0.6),
                                                   (x + ca * 1.6 - sa * 0.6, y + sa * 1.6 + ca * 0.6),
                                                   (x - ca * 1.6 - sa * 0.6, y - sa * 1.6 + ca * 0.6)])
            elif k == "spark":
                x, y = e["x"] + e["vx"] * t, e["y"] + e["vy"] * t
                pygame.draw.polygon(L, e["color"][:3] + (int(255 * (1 - p)),), star_pts(x, y, 6 * (1 - p) + 1))
            elif k == "heart":
                x = e["x"] + 10 * math.sin(t * 7)
                y = e["y"] - 150 * ease(p)
                sz = 10 * (1 - p * 0.4)
                c = e["color"][:3] + (int(255 * (1 - p)),)
                pygame.draw.circle(L, c, (x - sz * 0.5, y - sz * 0.1), sz * 0.55)
                pygame.draw.circle(L, c, (x + sz * 0.5, y - sz * 0.1), sz * 0.55)
                pygame.draw.polygon(L, c, [(x - sz * 1.02, y + sz * 0.05), (x + sz * 1.02, y + sz * 0.05), (x, y + sz * 1.1)])
            elif k == "scatter":
                self.draw_scatter(s, e, t)
            elif k == "puff":  # もくもく雲
                for j in range(7):
                    a = j * 2 * math.pi / 7 + t
                    rr = 14 + 26 * ease(min(1, p * 2))
                    pygame.draw.circle(L, (235, 230, 255, int(200 * (1 - p))),
                                       (e["x"] + rr * math.cos(a), e["y"] + rr * 0.6 * math.sin(a) - 10 * p),
                                       16 * (1 - 0.4 * p))
            elif k == "feather":
                q = ease(min(1, t / 0.35))
                x = e["x"] + e["vx"] * q + 12 * math.sin(t * 5 + e["ph"])
                y = e["y"] - e["up"] * q + 42 * max(0, t - 0.35)
                a = 0.7 * math.sin(t * 5 + e["ph"])
                alpha = int(255 * min(1, 3.3 * (1 - p)))
                body, edge = CHICK[e["color"]]
                pts = [(x + 8 * math.cos(u) * math.cos(a) - 3 * math.sin(u) * math.sin(a),
                        y + 8 * math.cos(u) * math.sin(a) + 3 * math.sin(u) * math.cos(a))
                       for u in (j * math.pi / 6 for j in range(12))]
                pygame.draw.polygon(L, body[:3] + (alpha,), pts)
                pygame.draw.polygon(L, edge[:3] + (alpha,), pts, 1)
            elif k == "impact":  # マンガの「ポカッ！」
                R = 50 * (back_out(min(1, t / 0.1)) if t < 0.1 else 1.0) * (1 - 0.6 * max(0, p - 0.6) / 0.4)
                R = max(1.0, R)
                pts = [(e["x"] + (R if j % 2 == 0 else R * 0.55) * math.cos(j * math.pi / 8 + 0.2),
                        e["y"] + (R if j % 2 == 0 else R * 0.55) * math.sin(j * math.pi / 8 + 0.2)) for j in range(16)]
                pygame.draw.polygon(s, hexc("#ff9f1c"), [(x + (x - e["x"]) * 0.12, y + (y - e["y"]) * 0.12)
                                                          for x, y in pts])
                pygame.draw.polygon(s, hexc("#ffe066"), pts)
                self.T.draw(s, "ポカッ！", 17, RED, (e["x"], e["y"]), outline=WHITE, scale=max(0.05, R / 50))
            elif k == "twinkle":  # お空の星：キラーン☆
                R = 26 * math.sin(math.pi * p)
                x, y = e["x"], e["y"]
                for rr, col in ((R, hexc("#ffd166")), (R * 0.55, WHITE)):
                    q = rr * 0.22
                    pygame.draw.polygon(s, col, [(x, y - rr), (x + q, y - q), (x + rr, y), (x + q, y + q),
                                                 (x, y + rr), (x - q, y + q), (x - rr, y), (x - q, y - q)])
                if e["first"]:
                    self.T.draw(s, "キラーン☆", 16, hexc("#ff9f1c"), (x, y + 30), outline=WHITE,
                                alpha=int(255 * min(1, 3 * (1 - p))))
            elif k == "homebanner":
                self.draw_home_banner(s, e, t)
            elif k == "homeend":  # しぼんで沈む「おわり…」
                sc = 1.0 - 0.3 * p
                self.T.draw(s, "おうち時間 おわり…", 26, hexc("#b08a5a"), (BX + BOARD / 2, BY + 70 + 30 * ease(p)),
                            outline=WHITE, ow=3, scale=sc, alpha=int(255 * min(1, 3 * (1 - p))))
            elif k == "stamp":  # 「×2」のハンコ
                sc = 2.6 - 1.6 * ease(min(1, t / 0.12))
                if "img" not in e:
                    img = pygame.Surface((76, 76), pygame.SRCALPHA)
                    red = hexc("#e8453c")
                    circle(img, red, 38, 38, 34)
                    circle(img, hexc("#fffdf5"), 38, 38, 29)
                    pygame.draw.circle(img, red, (38, 38), 26, 2)
                    self.T.draw(img, "×2", 26, red, (38, 34))
                    self.T.draw(img, "おうち", 9, red, (38, 56))
                    e["img"] = img
                img = pygame.transform.rotozoom(e["img"], 14, sc)
                img.set_alpha(int(255 * min(1, (1 - p) / 0.15)))
                s.blit(img, img.get_rect(center=(e["x"], e["y"])))
            elif k == "rise":
                self.T.draw(s, e["text"], e["size"], e["color"], (e["x"], e["y"] - 44 * ease(p)), outline=WHITE,
                            alpha=int(255 * min(1, 3 * (1 - p))))
            elif k == "big":
                self.big_text(s, e, p, t)
            elif k == "breakdown":
                self.draw_breakdown(s, e, p, t)

    def big_text(self, s, e, p, t) -> None:
        # ぽんっと大きく出て弾み、最後はふわっと消える
        sc = back_out(min(1, t / 0.28)) if t < 0.28 else 1.0
        sc = max(0.05, sc)
        x, y = e["x"], e["y"] - 26 * max(0, p - 0.75) / 0.25
        if e.get("jitter"):
            x += 5 * math.sin(t * 70) * (1 - p)
        alpha = int(255 * min(1, (1 - p) / 0.2))
        self.T.draw(s, e["text"], e["size"], e["color"], (x, y), outline=WHITE, ow=3, scale=sc, alpha=alpha)

    def draw_scatter(self, s, e, t) -> None:
        """飛び散るひよこ 1羽。ぴたっと止まる → 放物線で飛ぶ（×目でくるくる） → ぽよんと はねる → 走り去る。"""
        col, face = e["color"], e["face"]
        if t < self.HOLD:  # ヒットストップ：その場で ぶるぶる
            self.draw_chick(s, e["x0"] + 3 * math.sin(t * 120), e["y0"], col, sc=0.95, face=face, shadow=False,
                            dizzy=True)
            return
        t -= self.HOLD
        if e["mode"] == "star":
            q = ease(min(1, t / e["fly"]))
            x = lerp(e["x0"], e["tx"], q)
            y = lerp(e["y0"], e["ty"], q) - 110 * math.sin(math.pi * q)
            self.draw_chick_spin(s, x, y, col, 0.9 * (1 - 0.85 * q), face, e["spin"] * t, dizzy=True)
            return
        G = self.GRAV
        vx, t1, t2 = e["vx"], e["t1"], e["t2"]
        if t < t1:  # 飛んでいる
            x, y = e["x0"] + vx * t, e["y0"] + e["vy"] * t + G * t * t / 2
            self.draw_chick_spin(s, x, y, col, 0.9, face, e["spin"] * t, dizzy=True)
            if e["talk"]:
                self.T.draw(s, "ぴよっ!?", 13, hexc("#2c7be5"), (x, y - 34), outline=WHITE)
            return
        xl, yl = e["x0"] + vx * t1, e["y0"] + e["drop"]
        t -= t1
        if t < t2:  # ぽよん
            x, y = xl + vx * 0.5 * t, yl + e["vb"] * t + G * t * t / 2
            self.draw_chick_spin(s, x, y, col, 0.9, face, 25 * math.sin(t * 30) * face, dizzy=True)
            return
        x0r = xl + vx * 0.5 * t2
        t -= t2
        # 走り去る（足をバタバタ、汗が飛ぶ）
        x = x0r + face * 430 * max(0.0, t - 0.12)
        y = yl - 5 * abs(math.sin(t * 26))
        if t < 0.12:  # 着地のあと 目を回して ちょっとだけ止まる
            self.draw_chick(s, x0r, yl, col, sc=0.9 * (1 + 0.15 * (1 - t / 0.12)), face=face, shadow=False,
                            dizzy=True)
            return
        for j in range(3):
            lx = x - face * (22 + j * 8)
            pygame.draw.line(s, (200, 184, 166), (lx, y - 7 + j * 7), (lx - face * 12, y - 7 + j * 7), 2)
        self.draw_chick(s, x, y, col, sc=0.9, face=face, shadow=False)
        ex = x - face * 10
        for j in range(2):
            ty = y - 14 - ((t * 7 + j * 0.5) % 1) * 14
            ellipse(s, hexc("#6ec6ff"), ex - face * j * 6, ty, 2.6, 3.6)
        if e["talk"]:
            self.T.draw(s, "ピィ〜！", 14, hexc("#2c7be5"), (x, y - 32), outline=WHITE)

    def draw_home_banner(self, s, e, t) -> None:
        """金色の帯が左から すべりこみ、少し止まって、右へ抜けていく。"""
        d = e["dur"]
        if t < 0.35:
            off = -(BOARD + 40) * (1 - back_out(t / 0.35))
        elif t > d - 0.35:
            off = (BOARD + 40) * ease((t - (d - 0.35)) / 0.35)
        else:
            off = 0
        cy = BY + BOARD / 2 - 70
        band = pygame.Rect(BX - 10 + off, cy - 42, BOARD + 20, 84)
        pygame.draw.rect(s, hexc("#ffcf4d"), band.inflate(0, 14))
        pygame.draw.rect(s, HOME_GOLD, band)
        for j in range(12):  # 斜めのしま
            x = band.left + j * 50 + (t * 80) % 50
            pygame.draw.polygon(s, hexc("#ffc23d"), [(x, band.top), (x + 20, band.top), (x - 10, band.bottom),
                                                     (x - 30, band.bottom)])
        pygame.draw.line(s, WHITE, (band.left, band.top + 4), (band.right, band.top + 4), 3)
        pygame.draw.line(s, WHITE, (band.left, band.bottom - 4), (band.right, band.bottom - 4), 3)
        mx = band.centerx
        pulse = 1 + 0.06 * math.sin(t * 14)
        self.T.draw(s, e.get("title", "★ おうち時間！ ★"), 34, WHITE, (mx, cy - 8), outline=hexc("#e07b00"), ow=4,
                    scale=pulse)
        self.T.draw(s, e.get("sub", "いま 巣に帰ると 点が ×2"), 15, hexc("#7a4a00"), (mx, cy + 26))
        for sg, c in ((-1, "y"), (1, "w")):  # 帯の上で はしゃぐ ひよこ
            hop = -abs(math.sin(t * 12 + sg)) * 14
            self.draw_chick(s, mx + sg * 205, cy + 2 + hop, c, sc=0.9, face=-sg, shadow=False)

    def draw_breakdown(self, s, e, p, t) -> None:
        rows, step = e["rows"], e["step"]
        shown = [r for i, r in enumerate(rows) if t >= i * step]
        total_at = len(rows) * step
        x0 = BX + BOARD / 2 - 140
        y0 = BY + 14 - 40 * max(0, p - 0.85) / 0.15
        h = 22 + 28 * len(shown) + (38 if t >= total_at else 0)
        card(s, (x0, y0, 280, h), fill=hexc("#fffdf5"), edge=e["color"])
        for i, r in enumerate(shown):
            age = t - i * step
            dx = 30 * (1 - ease(min(1, age / 0.15)))
            self.T.draw(s, r, 17, INK, (x0 + 20 + dx, y0 + 24 + 28 * i), anchor="w",
                        alpha=int(255 * min(1, age / 0.15)))
        if t >= total_at:
            age = t - total_at
            ty = y0 + 24 + 28 * len(shown) + 6
            pygame.draw.line(s, CARD_LINE, (x0 + 16, ty - 18), (x0 + 264, ty - 18), 2)
            sc = back_out(min(1, age / 0.25)) if age < 0.25 else 1.0
            self.T.draw(s, f"= +{e['total']} 点", 24, e["color"], (x0 + 260, ty + 2), anchor="e", scale=max(0.05, sc))

    # ================= タイトル =================
    def meadow(self, s) -> None:
        now = time.perf_counter()
        s.fill(hexc("#fff3dc"))
        for i, (cx, cy, k) in enumerate([(120, 70, 1.0), (W - 170, 110, 0.8), (W / 2 + 40, 40, 0.6)]):
            cx += 14 * math.sin(now / 1.5 + i * 2)
            for dx, dy, r in [(-28, 6, 20), (0, 0, 28), (30, 6, 20), (12, 12, 20)]:
                circle(s, WHITE, cx + dx * k, cy + dy * k, r * k)
        ellipse(s, hexc("#cdecb3"), W * 0.2, H + 30, W * 0.55, 220)
        ellipse(s, hexc("#bfe5a1"), W * 0.8, H + 50, W * 0.5, 210)
        pygame.draw.rect(s, hexc("#b2dd93"), (0, H - 90, W, 90))
        cols = [c for c, _, _ in self.flowers.values()]
        for i, (fx, fy) in enumerate([(60, H - 60), (180, H - 40), (W - 90, H - 70), (W - 260, H - 35),
                                      (W / 2 - 60, H - 25), (W / 2 + 140, H - 58)]):
            for ox, oy in [(0, -4), (3.8, -1.2), (2.4, 3.4), (-2.4, 3.4), (-3.8, -1.2)]:
                circle(s, cols[i % len(cols)], fx + ox, fy + oy, 3.2)
            circle(s, hexc("#ffcf4d"), fx, fy, 2)

    def parade(self, s, y) -> None:
        now = time.perf_counter()
        x = (now * 96) % (W + 520) - 120
        for i, c in enumerate("ywbyw"):
            hop = -abs(math.sin(now * 10 + i * 0.9)) * 6
            self.draw_chick(s, x - 44 * (i + 1), y + 6 + hop, c, sc=0.8)
        self.draw_hen(s, x, y - 2 - abs(math.sin(now * 10)) * 5)
        self.draw_cat(s, x - 44 * 6 - 50, y + 2, 0)

    def draw_title(self, s) -> None:
        now = time.perf_counter()
        self.meadow(s)
        title = "ひよこのおさんぽ"
        step = 62
        x0 = W / 2 - step * (len(title) - 1) / 2
        colors = [hexc(c) for c in ("#ff8fab", "#ff8fab", "#ffb627", "#ff8fab", "#ffa53b", "#ffa53b", "#ffa53b", "#ffa53b")]
        for i, ch in enumerate(title):
            dy = 6 * math.sin(now * 5 + i * 0.7)
            self.T.draw(s, ch, 54, hexc("#e8cdb0"), (x0 + i * step + 4, 118 + dy + 5), outline=hexc("#e8cdb0"), ow=4)
            self.T.draw(s, ch, 54, colors[i], (x0 + i * step, 118 + dy), outline=WHITE, ow=4)
        self.T.draw(s, "まいごのひよこを つれて、巣に帰ろう", 16, SOFT_INK, (W / 2, 178), bold=False)
        self.draw_chick(s, W / 2 - 320, 120 + 4 * math.sin(now * 3), "y", sc=1.3, face=1)
        self.draw_chick(s, W / 2 + 320, 120 + 4 * math.sin(now * 3 + 1), "b", sc=1.3, face=-1)

        mx0, mw = W / 2 - 170, 340
        my = 214
        card(s, (mx0, my, mw, 286))
        for i, (label, what, style) in enumerate(self.MENU):
            y = my + 22 + i * 52
            sel = i == self.menu
            chick, bg, edge, ink = self.MENU_STYLE[style]
            r = pygame.Rect(mx0 + 18, y, mw - 36, 42)
            if sel:
                rrect(s, bg, r, 20)
                rrect(s, edge, r, 20, 2)
                if style == "sleep":
                    self.draw_chick(s, mx0 + 48, y + 23 + math.sin(now * 2), chick, sc=0.6, sleepy=True, shadow=False)
                else:
                    self.draw_chick(s, mx0 + 48 + 2 * math.sin(now * 12), y + 22, chick, sc=0.6, shadow=False)
            self.T.draw(s, label, 20 if sel else 18, ink if sel else INK, (W / 2 + 10, y + 21), bold=sel)
            self.buttons.append((r, f"menu:{i}"))
            self.buttons.append((r, what))
        sy = my + 236
        pygame.draw.line(s, CARD_LINE, (mx0 + 24, sy - 14), (mx0 + mw - 24, sy - 14), 2)
        self.T.draw(s, "seed", 15, SOFT_INK, (mx0 + 40, sy + 12), anchor="w")
        for lx, txt, what in [(W / 2 - 70, "◀", "seed-"), (W / 2 + 50, "▶", "seed+")]:
            circle(s, HOME_GOLD, lx, sy + 12, 15)
            circle(s, hexc("#fff3cc"), lx, sy + 12, 13)
            self.T.draw(s, txt, 12, hexc("#e08a00"), (lx, sy + 12))
            self.buttons.append((pygame.Rect(lx - 16, sy - 4, 32, 32), what))
        self.T.draw(s, str(self.seed), 24, INK, (W / 2 - 10, sy + 12))
        best = self.best.get(self.seed)
        if best is not None:
            self.T.draw(s, f"ベスト {best}", 13, ROSE, (mx0 + mw - 24, sy + 12), anchor="e")
        self.T.draw(s, "↑↓ えらぶ　 Enter けってい　 ←→ seed　 h あそびかた　 m 音 " +
                    ("オフ" if self.sound.mute else "オン"), 13, SOFT_INK, (W / 2, my + 312), bold=False)
        self.parade(s, H - 58)

    # ================= あそびかた =================
    def draw_howto(self, s) -> None:
        self.meadow(s)
        x0, x1, y0, y1 = 70, W - 70, 40, H - 110
        card(s, (x0, y0, x1 - x0, y1 - y0))
        titles = ["おさんぽの しかた", "巣に帰ると とくてん", "ねこに 気をつけて"]
        self.T.draw(s, titles[self.page], 28, hexc("#ffa53b"), (W / 2, y0 + 42), outline=hexc("#fff3dc"))
        for i in range(self.PAGES):
            circle(s, PINK if i == self.page else CARD_LINE, W / 2 - 20 + i * 20, y1 - 21, 5)
        getattr(self, f"howto_page{self.page}")(s, x0 + 40, y0 + 90, x1 - 40)
        bys = y1 - 40
        if self.page > 0:
            self.pill(s, (x0 + 30, bys, 120, 34), "◀ まえ", "prev")
        if self.page + 1 < self.PAGES:
            self.pill(s, (x1 - 150, bys, 120, 34), "つぎ ▶", "next")
        else:
            self.pill(s, (x1 - 190, bys, 160, 34), "タイトルへ", "back")
        self.T.draw(s, "←→ ページ　 Esc タイトルへ", 13, SOFT_INK, (W / 2, H - 70), bold=False)
        self.parade(s, H - 30)

    def bullet(self, s, x, y, text, width) -> None:
        circle(s, HOME_GOLD, x + 4, y, 4)
        self.T.draw(s, text, 16, INK, (x + 18, y), anchor="w", bold=False, width=width)

    def howto_page0(self, s, x, y, xr) -> None:
        bob = math.sin(time.perf_counter() * 7) * 3
        self.draw_hen(s, x + 80, y + 40 + bob)
        for i, c in enumerate("yw"):
            self.draw_chick(s, x + 30 - i * 40, y + 46, c, sc=0.8, num=i + 1, face=1)
        self.T.draw(s, "→", 28, SOFT_INK, (x + 150, y + 40))
        self.draw_chick(s, x + 200, y + 44 + bob, "b", sc=0.8, lost=True, face=-1)
        self.T.draw(s, "まいご", 13, SOFT_INK, (x + 200, y + 86))
        self.draw_nest(s, xr - 90, y + 40)
        self.T.draw(s, "巣（まん中）", 13, SOFT_INK, (xr - 90, y + 86))
        lines = ["←↑↓→ か WASD で、にわとりが 1マスずつ 歩くよ",
                 "まいごのひよこに さわると、後ろに 1列で ついてくる（+1点）",
                 "自分の列の上は 通れない（いちばん後ろの子の所だけは OK）",
                 "まいごは いつも 4羽。拾うと 別の場所に 1羽あらわれる",
                 f"{hiyoko.MAX_TURNS}手 歩いたら おしまい"]
        for i, t in enumerate(lines):
            self.bullet(s, x, y + 124 + i * 40, t, xr - x - 20)

    def howto_page1(self, s, x, y, xr) -> None:
        self.T.draw(s, "つれて帰った数 × つれて帰った数 が とくてん！", 19, hexc("#e0557a"), (x, y + 6), anchor="w")
        for i, k in enumerate([1, 2, 3, 4, 5]):
            bx = x + 10 + i * 128
            for j in range(k):
                self.draw_chick(s, bx + j * 20, y + 56 - (j % 2) * 4, "y", sc=0.5, shadow=False)
            self.T.draw(s, f"{k}羽 → {k * k}点", 15, INK, (bx + 30, y + 90))
        rows = []
        if hiyoko.COLOR_RULE:
            rows.append(("yyy", "同じ色だけの列（2羽以上）なら ×2"))
            rows.append(("ywb", "3色そろった列なら +5"))
        if hiyoko.HOME_TIME_RULE:
            rows.append(("★", f"おうち時間（{hiyoko.HOME_START}〜{hiyoko.HOME_PERIOD - 1}手目、"
                               f"{hiyoko.HOME_PERIOD + hiyoko.HOME_START}〜{2 * hiyoko.HOME_PERIOD - 1}手目…）に帰ると ×2"))
        if hiyoko.CROWD_RULE:
            rows.append(("巣", f"帰るたびに 巣がこむ（最大{hiyoko.CROWD_MAX}）。こみ1つで 点が1/4へる。"
                               f"{hiyoko.CROWD_RECOVER}手ごとに 1つ すく"))
        for i, (icon, text) in enumerate(rows):
            ry = y + 140 + i * 46
            if icon == "★":
                rrect(s, HOME_GOLD, (x + 4, ry - 16, 70, 32), 16)
                self.T.draw(s, "★×2", 15, WHITE, (x + 39, ry))
            elif icon == "巣":
                for k in range(3):
                    circle(s, hexc("#d9c3a3"), x + 17 + k * 22, ry, 10)
                    circle(s, hexc("#c99a5b") if k < 2 else hexc("#f3eadc"), x + 17 + k * 22, ry, 8.5)
            else:
                for j, c in enumerate(icon):
                    self.draw_chick(s, x + 14 + j * 24, ry, c, sc=0.5, shadow=False)
            self.T.draw(s, text, 15, INK, (x + 96, ry), anchor="w", bold=False, width=xr - x - 110)
        self.T.draw(s, "→ 長い列で、いいタイミングに 帰るほど 大きく もらえるよ", 16, hexc("#e08a00"),
                    (x, y + 144 + len(rows) * 46), anchor="w")

    def howto_page2(self, s, x, y, xr) -> None:
        now = time.perf_counter()
        self.draw_cat(s, x + 60, y + 36, 0)
        self.T.draw(s, "おきている", 13, SOFT_INK, (x + 60, y + 86))
        self.draw_cat(s, x + 200, y + 36, 2)
        bx = xr - 300
        self.draw_hen(s, bx + 250, y + 36)
        for i, c in enumerate("ywby"):
            dx = bx + 200 - i * 44
            if i >= 2:
                dx -= 20 + 6 * math.sin(now * 12 + i)
            self.draw_chick(s, dx, y + 42, c, sc=0.7)
        self.T.draw(s, "にゃっ!", 16, CAT[1], (bx + 92, y - 4), outline=WHITE)
        self.T.draw(s, "ねこが入ったところから 後ろが にげる", 13, SOFT_INK, (bx + 120, y + 86))
        lines = [f"ねこは 毎手、{int(hiyoko.CHASE_P * 100)}%で 列のまん中に 近づいてくる（のこりは ふらふら歩き）",
                 "ねこが 列のひよこの マスに入ると、その子から 後ろが みんな にげる",
                 "ねこは にわとり・巣・まいごの マスには 入れない"]
        if hiyoko.SLEEP_RULE:
            lines.append(f"ときどき {hiyoko.SLEEP_LEN}手 ねむる（Zz）。ねている間は 動かない")
        if hiyoko.MORE_CATS_RULE:
            lines.append(f"{'・'.join(str(t) for t in hiyoko.CAT_ADD_TURNS)}手目に ねこが ふえる")
        if hiyoko.SCARE_RULE:
            lines.append(f"e で となりのねこを おどかせる（{hiyoko.SCARES}回まで）")
        lines.append("列が 長いほど 点は大きいけど、ねらわれやすい。いつ帰るかが だいじ！")
        for i, t in enumerate(lines):
            self.bullet(s, x, y + 124 + i * 40, t, xr - x - 20)


class Recorder:
    """動画用に画面を 30コマ/秒の PNG で保存する（F9 で開始・停止）。
    演出は実際の経過時間で動くので、保存が遅れてコマの時刻を飛ばしたら、同じ絵を重ねて埋める
    （動画の速さが実際と同じになる）。保存は別のスレッドで行い、画面を止めない。"""
    REC_FPS = 30

    def __init__(self, folder: str):
        self.root = Path(folder)
        self.on = False
        self.clip = 0
        self.n = 0
        self.next_t = 0.0
        self.q = queue.Queue(maxsize=600)
        self.th = threading.Thread(target=self._writer, daemon=True)
        self.th.start()

    def toggle(self) -> None:
        self.on = not self.on
        if self.on:
            self.clip += 1
            while (self.root / f"clip{self.clip}").exists():
                self.clip += 1
            (self.root / f"clip{self.clip}").mkdir(parents=True)
            self.n = 0
            self.next_t = time.perf_counter()
        print(f"録画{'開始' if self.on else '停止'}: {self.root / f'clip{self.clip}'}（{self.n} コマ）", flush=True)

    def capture(self, surf) -> None:
        if not self.on:
            return
        now = time.perf_counter()
        if now < self.next_t:
            return
        data = pygame.image.tobytes(surf, "RGB")
        while self.next_t <= now:  # 飛ばした時刻の分も、同じ絵で埋める
            self.q.put((self.root / f"clip{self.clip}" / f"{self.n:05d}.png", data, surf.get_size()))
            self.n += 1
            self.next_t += 1 / self.REC_FPS

    def _writer(self) -> None:
        while True:
            item = self.q.get()
            if item is None:
                return
            path, data, size = item
            pygame.image.save(pygame.image.frombytes(data, size, "RGB"), str(path))

    def close(self) -> None:
        if self.on:
            self.toggle()
        self.q.put(None)
        self.th.join()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--mute", action="store_true", help="効果音を出さない")
    ap.add_argument("--record", metavar="DIR", help="F9 で録画できるようにする（PNG の保存先）")
    args = ap.parse_args()
    App(args.seed, args.mute, args.record).run()


if __name__ == "__main__":
    main()
