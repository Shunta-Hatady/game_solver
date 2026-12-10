"""「ひよこのおさんぽ」をウィンドウで遊ぶ画面（標準ライブラリの tkinter を使う）。

uv run python kit/gui_hiyoko.py [--seed 0]

  矢印キー / WASD : 移動   スペース : まつ（動けないときだけ）   e : おどかす（B3 が有効なとき）
  r : 同じ seed で最初から   n : 次の seed   p : 前の seed   Esc : タイトルへ   q : やめる
  1 / 2 / 3 : ソルバー（rule / lookahead / mcplan）に続きを打たせる   0 : 自分で打つ（自動を止める）

ゲームの中身は games/hiyoko.py をそのまま使うので、seed とルールはターミナル版・arena.py と同じ。
画面の飾り（花など）はゲームの乱数を使わない。
"""
import argparse
import math
import random
import time
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path

from arena import load

KIT = Path(__file__).resolve().parent
hiyoko = load(str(KIT / "games" / "hiyoko.py"))
SOLVERS = {
    "1": ("rule", KIT / "solvers" / "hiyoko_rule.py"),
    "2": ("lookahead", KIT / "solvers" / "hiyoko_lookahead.py"),
    "3": ("mcplan", KIT / "solvers" / "hiyoko_mcplan.py"),
}

N = hiyoko.SIZE
CELL = 76
BX, BY = 28, 64                 # 盤の左上
BOARD = CELL * N
SIDE_X = BX + BOARD + 28        # 右の欄の左端
SIDE_W = 330
W = SIDE_X + SIDE_W + 24
H = BY + BOARD + 70
FRAME_MS = 16
MOVE_SEC = 0.14                 # 1手の移動にかける時間（秒）
AUTO_MS = 260

FONT = "Noto Sans CJK JP"


_FONTS = {}
_WARM = {"canvas": None}
# Tk はフォントごとに、日本語や記号の字形を初めて使うときに 30〜40ms かかる。
# しかも、そのフォントを使う文字が1つもなくなると読み込んだものを捨ててしまう。
# そこで、フォントを作ったら見えない所に下描きを1つ置いて、ずっと残しておく。
_WARM_TEXT = "あア漢！ー〜…♪→★×＝−⌂↺◀▶"
USED_FONTS = [(n, "bold") for n in (8, 9, 10, 11, 12, 13, 15, 16, 17, 18, 20, 22, 24, 30, 32, 34, 36, 40, 44)] + \
             [(n, "normal") for n in (8, 9, 10, 11, 12, 13, 15)]


def f(size, weight="bold"):
    """フォントは作るのが重いので、大きさと太さごとに1回だけ作って使い回す。"""
    key = (size, weight)
    if key not in _FONTS:
        _FONTS[key] = tkfont.Font(family=FONT, size=size, weight=weight)
        if _WARM["canvas"] is not None:
            _WARM["canvas"].create_text(-2000, -2000, text=_WARM_TEXT, font=_FONTS[key], tags="warm")
    return _FONTS[key]


# ---- 色 ----
BG = "#fff6e9"
INK = "#5b4636"
SOFT_INK = "#9c8573"
CARD = "#ffffff"
CARD_LINE = "#f1dcc4"
GRASS = ("#c8eab0", "#bce3a2")
GRASS_HOME = ("#ffefb0", "#ffe79a")
PINK = "#ff9db5"
BLUSH = "#ffb3c4"
BEAK = "#ffa53b"
CHICK = {"y": ("#ffe066", "#f2c230"), "w": ("#fffdf7", "#ddd6c8"), "b": ("#e0a46a", "#b97a43")}
CHICK_NAME = {"y": "きいろ", "w": "しろ", "b": "ちゃいろ"}
CAT = ("#b9a7e6", "#8f7bc8")
CAT_SLEEP = ("#d7cff0", "#ada1d6")
HOME_GOLD = "#ffb627"

KEYMAP = {
    "Up": "うえ", "w": "うえ", "Down": "した", "s": "した",
    "Left": "ひだり", "a": "ひだり", "Right": "みぎ", "d": "みぎ",
    "space": "まつ", "e": "おどかす",
}


def lerp(a, b, t):
    return a + (b - a) * t


def ease(t):
    return 1 - (1 - t) ** 3


class App:
    def __init__(self, root: tk.Tk, seed: int) -> None:
        self.root = root
        root.title("ひよこのおさんぽ")
        root.configure(bg=BG)
        root.resizable(False, False)
        self.cv = tk.Canvas(root, width=W, height=H, bg=BG, highlightthickness=0)
        self.cv.pack()
        _WARM["canvas"] = self.cv
        self.solver = None
        self.solver_cache = {}
        self.auto_id = None
        self.anim = None          # 移動中のときの (前の位置, 進み具合)
        self.popups = []          # 浮かんで消える文字 [x, y, 文字, 色, 残りコマ]
        self.frame = 0
        self.dirty = True
        self.titems = {}          # グループ名 -> 使い回す文字の部品 [id, 設定, 位置] のリスト
        self.tcount = {}
        self.tgroup = "main"
        self.ox = self.oy = 0.0
        self.fx = []
        self.fxr = random.Random(7)  # エフェクトの飛び散り方用。ゲームの乱数とは別
        deco = random.Random(2026)  # 飾り用。ゲームの乱数とは別
        self.flowers = {(r, c): (deco.choice([PINK, "#ffffff", "#ffd166", "#a0c4ff"]),
                                 deco.uniform(-22, 22), deco.uniform(-22, 22))
                        for r in range(N) for c in range(N) if deco.random() < 0.35}
        self.scene = "title"      # title / howto / game
        self.menu = 0
        self.page = 0
        self.best = {}            # seed -> この起動中のいちばん良い得点（自分で遊んだときだけ）
        self.buttons = []         # マウス用 [(x0, y0, x1, y1, 動作)]
        root.bind("<Key>", self.on_key)
        root.after(30, self.prewarm)
        root.bind("<Button-1>", self.on_click)
        root.bind("<Motion>", self.on_motion)
        self.new_game(seed)
        self.tick()

    # ---------- ゲームの進行 ----------
    def new_game(self, seed: int) -> None:
        self.stop_auto()
        self.seed = seed
        self.game = hiyoko.Game()
        self.game.reset(seed)
        self.msg = "まいごのひよこを つれて帰ろう！"
        self.anim = None
        self.popups = []
        self.face = 1
        self.played_by_solver = False
        self.fx = []              # エフェクト（時間で動いて消える飾り）
        self.shown = 0.0          # 右の欄に出している得点（数え上げ用）
        self.smug_until = 0.0     # この時刻まで ねこが「ニヤッ」とする
        self.ox = self.oy = 0.0   # 画面の揺れ

    def snapshot(self):
        g = self.game
        return {"hen": g.hen, "train": list(g.train), "colors": list(g.train_colors),
                "cats": [c["pos"] for c in g.cats], "points": g.points,
                "chicks": {p: v[0] for p, v in g.chicks.items()},
                "value": g.delivery_points(), "breakdown": self.breakdown(g), "pre": g.clone()}

    def breakdown(self, g):
        """いま巣に帰ったときの点の内訳（エフェクトで1行ずつ見せる）。"""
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
        gained = g.points - old["points"]
        if g.hen[1] != old["hen"][1]:
            self.face = 1 if g.hen[1] > old["hen"][1] else -1
        picked = g.hen != old["hen"] and g.hen in old["chicks"]
        # ねこが動く前の列（にわとりが動いた直後の並び）
        moved = [old["hen"]] + (old["train"] if picked else old["train"][:-1])
        moved_colors = ([old["chicks"][g.hen]] if picked else []) + old["colors"]
        if not old["train"] and not picked:
            moved, moved_colors = [], []
        delivered = g.hen == hiyoko.NEST and old["train"] and not g.train
        cut = not delivered and len(g.train) < len(moved)
        # 列のひよこ1羽ずつの「前の位置」（拾ったときは列が動かない）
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

        if delivered:
            self.msg = f"おかえり！ +{gained} 点"
            self.fx_deliver(gained, old["breakdown"], moved, moved_colors)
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

    def popup(self, p, text, color, big=False) -> None:
        x, y = self.center(p)
        self.popups.append([x, y - 30, text, color, 40, big])

    def on_key(self, ev) -> None:
        self.dirty = True
        k = ev.keysym
        if self.scene == "title":
            self.title_key(k)
            return
        if self.scene == "howto":
            self.howto_key(k)
            return
        if k == "Escape":
            self.stop_auto()
            self.scene = "title"
        elif k in ("r", "R"):
            self.new_game(self.seed)
        elif k in ("n", "N"):
            self.new_game(self.seed + 1)
        elif k in ("p", "P"):
            self.new_game(max(0, self.seed - 1))
        elif k == "q":
            self.root.destroy()
        elif k in SOLVERS:
            self.start_auto(k)
        elif k == "0":
            self.stop_auto()
        elif k in KEYMAP and self.solver is None and not self.game.done():
            action = KEYMAP[k]
            if action not in self.game.legal_actions():
                self.msg = {"まつ": "動けるときは 待てないよ",
                            "おどかす": "となりに ねこがいないか、おどかす回数がないよ"
                            }.get(action, "そっちには 進めないよ")
                return
            self.do(action)

    # ---------- ソルバーに打たせる ----------
    def start_auto(self, key: str) -> None:
        self.stop_auto()
        name, path = SOLVERS[key]
        if key not in self.solver_cache:
            self.solver_cache[key] = load(str(path))
        self.solver = (name, self.solver_cache[key])
        self.played_by_solver = True
        self.solver_name = name
        self.auto_id = self.root.after(AUTO_MS, self.auto_step)

    def stop_auto(self) -> None:
        if self.auto_id is not None:
            self.root.after_cancel(self.auto_id)
        self.auto_id = None
        self.solver = None

    def auto_step(self) -> None:
        self.auto_id = None
        if self.solver is None or self.game.done():
            return
        action = self.solver[1].act(self.game.clone())
        if action not in self.game.legal_actions():
            action = self.game.legal_actions()[0]
        self.do(action)
        if self.solver is not None:
            self.auto_id = self.root.after(AUTO_MS, self.auto_step)

    # ---------- コマ送り ----------
    def tick(self) -> None:
        self.frame += 1
        if self.anim is not None:
            if time.perf_counter() - self.anim[1] >= MOVE_SEC:
                self.anim = None
                self.dirty = True  # 止まった位置で もう1回描く
        for pp in self.popups:
            pp[1] -= 0.8
            pp[4] -= 1
        self.popups = [pp for pp in self.popups if pp[4] > 0]
        now = time.perf_counter()
        self.fx = [e for e in self.fx if now < e["t0"] + e["dur"]]
        if self.scene == "game" and self.shown != self.game.points:
            diff = self.game.points - self.shown
            self.shown = self.game.points if abs(diff) < 1 else self.shown + max(1.0, diff * 0.12)
            self.dirty = True
        if self.fx:
            self.dirty = True
        # 動きがないときは、ゆらゆら用に 6 コマに1回だけ描き直す
        if self.scene == "title":
            self.draw_title()
        elif self.scene == "howto":
            if self.dirty or self.frame % 4 == 0:
                self.dirty = False
                self.draw_howto()
        elif self.anim is not None or self.popups or self.frame % 6 == 0 or self.dirty:
            self.dirty = False
            self.draw()
        self.root.after(FRAME_MS, self.tick)

    # ---------- 描画の道具 ----------
    # Tk は日本語の文字を作るのが遅い（1個 1ms 以上）。そこで、文字は消さずに残して
    # 位置や中身が変わったときだけ書き換え、丸や多角形だけを毎回描き直す。
    def begin_frame(self) -> None:
        self.cv.addtag_withtag("old", "!txt && !warm")  # 文字と下描き以外に「old」の印をつける
        self.tcount = {}
        self.tgroup = "main"
        self.ox = self.oy = 0.0
        self.quiet = False  # True のときは盤の上の文字を描かない（結果のカードに透けないように）

    def end_frame(self) -> None:
        if self.ox or self.oy:
            self.cv.move("!txt && !old && !warm", self.ox, self.oy)
        self.cv.delete("old")
        for name in list(self.titems):  # 今回使わなかった文字は隠す
            items = self.titems[name]
            used = self.tcount.get(name, 0)
            if used == 0 and name.startswith("fx"):  # 終わったエフェクトの文字は消す
                for item in items:
                    self.cv.delete(item[0])
                del self.titems[name]
                continue
            for item in items[used:]:
                if item[1] is not None:
                    self.cv.itemconfigure(item[0], state="hidden")
                    item[1] = None
        self.cv.tag_raise("txt")

    def group(self, name: str) -> None:
        """ここから先の文字を、別のグループとして数える。
        出たり消えたりする文字があっても、ほかのグループの文字がずれて書き換えにならないようにする。"""
        self.tgroup = name

    def text(self, x, y, **kw):
        """create_text の代わり。グループの中で呼ばれた順番ごとに、文字の部品を使い回す。"""
        kw.setdefault("anchor", "center")
        x, y = x + self.ox, y + self.oy
        items = self.titems.setdefault(self.tgroup, [])
        i = self.tcount.get(self.tgroup, 0)
        self.tcount[self.tgroup] = i + 1
        if i == len(items):
            item_id = self.cv.create_text(x, y, tags="txt", **kw)
            items.append([item_id, kw, (x, y)])
            return item_id
        item = items[i]
        if item[1] != kw:
            self.cv.itemconfigure(item[0], state="normal", **kw)
            item[1] = kw
        if item[2] != (x, y):
            self.cv.coords(item[0], x, y)
            item[2] = (x, y)
        return item[0]

    def center(self, p):
        r, c = p
        return BX + c * CELL + CELL / 2, BY + r * CELL + CELL / 2

    def moving(self, new, old):
        """移動中なら、前の位置と今の位置のあいだの座標を返す。"""
        x1, y1 = self.center(new)
        if self.anim is None or old is None:
            return x1, y1, 0.0
        t = ease(min(1.0, (time.perf_counter() - self.anim[1]) / MOVE_SEC))
        x0, y0 = self.center(old)
        hop = -8 * (1 - abs(2 * t - 1)) if old != new else 0  # ぴょこっと跳ねる
        return lerp(x0, x1, t), lerp(y0, y1, t) + hop, t

    def rrect(self, x0, y0, x1, y1, r, **kw):
        pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1,
               x1 - r, y1, x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
        return self.cv.create_polygon(pts, smooth=True, **kw)

    def card(self, x0, y0, x1, y1, fill=CARD, line=CARD_LINE):
        self.rrect(x0 + 3, y0 + 4, x1 + 3, y1 + 4, 16, fill="#f0e2cf", outline="")
        self.rrect(x0, y0, x1, y1, 16, fill=fill, outline=line, width=2)

    # ---------- キャラクター ----------
    def draw_chick(self, x, y, color, s=1.0, lost=False, num=None, face=1, sleepy=False):
        cv = self.cv
        body, edge = CHICK[color]
        r = 17 * s
        cv.create_oval(x - r * 0.9, y + r * 0.85, x + r * 0.9, y + r * 1.15, fill="#d9cdb8", outline="")
        # 足
        for dx in (-0.35, 0.35):
            cv.create_line(x + dx * r, y + r * 0.8, x + dx * r, y + r * 1.05, fill=BEAK, width=2 * s)
        cv.create_oval(x - r, y - r * 0.9, x + r, y + r, fill=body, outline=edge, width=2)
        # とさか（ぴょこっと毛）
        cv.create_line(x, y - r * 0.85, x - 3 * s, y - r * 1.25, fill=edge, width=2, smooth=True)
        cv.create_line(x, y - r * 0.85, x + 4 * s, y - r * 1.2, fill=edge, width=2, smooth=True)
        # 羽
        wx = x - face * r * 0.45
        cv.create_arc(wx - r * 0.45, y - r * 0.05, wx + r * 0.45, y + r * 0.65, start=200 if face > 0 else -20,
                      extent=140, style="chord", fill=edge, outline="")
        # 顔
        ex = x + face * r * 0.3
        if sleepy:  # とじた目と「z」
            cv.create_arc(ex - 3.5 * s, y - r * 0.4, ex + 3.5 * s, y - r * 0.4 + 6 * s, start=180, extent=180,
                          style="arc", outline=INK, width=max(1, 1.5 * s))
            zy = y - r * 1.1 - 3 * ((self.frame // 20) % 2)
            cv.create_line(x + r * 0.6, zy, x + r * 0.95, zy, x + r * 0.6, zy + r * 0.35, x + r * 0.95, zy + r * 0.35,
                           fill="#8f7bc8", width=1.5)
        else:
            cv.create_oval(ex - 2.8 * s, y - r * 0.35, ex + 2.8 * s, y - r * 0.35 + 6 * s, fill=INK, outline="")
            cv.create_oval(ex - 1.2 * s + 1, y - r * 0.35 + 1, ex + 0.6 * s + 1, y - r * 0.35 + 2.8 * s,
                           fill="white", outline="")
        cv.create_oval(ex + face * 2 * s - 4 * s, y + r * 0.05, ex + face * 2 * s + 4 * s, y + r * 0.05 + 5 * s,
                       fill=BLUSH, outline="")
        bx = x + face * r * 0.85
        cv.create_polygon(bx, y - r * 0.2, bx + face * 8 * s, y - r * 0.05, bx, y + r * 0.1,
                          fill=BEAK, outline="")
        if lost:
            # 「?」のふきだし
            qx, qy = x + r * 0.9, y - r * 1.35
            cv.create_oval(qx - 9, qy - 9, qx + 9, qy + 9, fill="white", outline=CARD_LINE, width=2)
            if not self.quiet:
                self.text(qx, qy, text="?", font=f(10), fill=SOFT_INK)
        if num is not None:
            nx, ny = x - r * 0.95, y - r * 1.0
            cv.create_oval(nx - 8, ny - 8, nx + 8, ny + 8, fill="#ff8fab", outline="white", width=2)
            if not self.quiet:
                self.text(nx, ny, text=str(num), font=f(8), fill="white")

    def draw_hen(self, x, y, face=1):
        cv = self.cv
        r = 25
        cv.create_oval(x - r, y + r * 0.8, x + r, y + r * 1.1, fill="#e5d6c0", outline="")
        for dx in (-0.3, 0.3):
            cv.create_line(x + dx * r, y + r * 0.7, x + dx * r, y + r * 1.0, fill=BEAK, width=3)
        cv.create_oval(x - r, y - r * 0.85, x + r, y + r * 0.95, fill="white", outline="#e0d3c3", width=2)
        # しっぽ
        tx = x - face * r * 0.95
        cv.create_polygon(tx, y - r * 0.1, tx - face * 12, y - r * 0.6, tx - face * 6, y + r * 0.15,
                          fill="white", outline="#e0d3c3", width=2, smooth=True)
        # とさか
        cx = x + face * r * 0.15
        cv.create_polygon(cx - 11, y - r * 0.75, cx - 8, y - r * 1.25, cx - 3, y - r * 0.95,
                          cx + 1, y - r * 1.4, cx + 5, y - r * 0.95, cx + 10, y - r * 1.2, cx + 9, y - r * 0.75,
                          fill="#ff5e5e", outline="#e04848", smooth=True)
        # 羽
        wx = x - face * r * 0.25
        cv.create_arc(wx - r * 0.5, y - r * 0.1, wx + r * 0.5, y + r * 0.7, start=200 if face > 0 else -20,
                      extent=140, style="chord", fill="#f3ece2", outline="#e0d3c3")
        # 顔
        ex = x + face * r * 0.4
        cv.create_oval(ex - 3.5, y - r * 0.4, ex + 3.5, y - r * 0.4 + 8, fill=INK, outline="")
        cv.create_oval(ex - 1, y - r * 0.4 + 1.5, ex + 1.5, y - r * 0.4 + 4, fill="white", outline="")
        cv.create_oval(ex - 4, y + r * 0.05, ex + 6, y + r * 0.05 + 6, fill=BLUSH, outline="")
        bx = x + face * r * 0.9
        cv.create_polygon(bx, y - r * 0.25, bx + face * 11, y - r * 0.08, bx, y + r * 0.1,
                          fill=BEAK, outline="")
        cv.create_oval(bx - face * 2 - 3, y + r * 0.05, bx - face * 2 + 3, y + r * 0.05 + 9,
                       fill="#ff5e5e", outline="")

    def draw_cat(self, x, y, sleep_left: int, smug: bool = False):
        cv = self.cv
        body, edge = CAT_SLEEP if sleep_left else CAT
        r = 24
        cv.create_oval(x - r, y + r * 0.75, x + r, y + r * 1.05, fill="#e5d6c0", outline="")
        # 耳
        for sgn in (-1, 1):
            cv.create_polygon(x + sgn * r * 0.95, y - r * 0.2, x + sgn * r * 0.75, y - r * 1.15,
                              x + sgn * r * 0.2, y - r * 0.7, fill=body, outline=edge, width=2)
            cv.create_polygon(x + sgn * r * 0.78, y - r * 0.4, x + sgn * r * 0.7, y - r * 0.9,
                              x + sgn * r * 0.38, y - r * 0.65, fill=PINK, outline="")
        cv.create_oval(x - r, y - r * 0.85, x + r, y + r * 0.9, fill=body, outline=edge, width=2)
        # 顔
        ey = y - r * 0.15
        if sleep_left:
            for sgn in (-1, 1):
                cv.create_arc(x + sgn * 9 - 5, ey - 4, x + sgn * 9 + 5, ey + 4, start=180, extent=180,
                              style="arc", outline=INK, width=2)
            for i, z in enumerate("Zz"[:2]):
                if not self.quiet:
                    self.text(x + r * 0.9 + i * 9, y - r * 1.0 - i * 9 - (self.frame // 6) % 3,
                                   text=z, font=f(11 - i * 2), fill=edge)
            if not self.quiet:
                self.text(x, y + r * 1.35, text=f"あと{sleep_left}手 ねむる", font=f(8, "normal"), fill=SOFT_INK)
        elif smug:
            # ニヤッ（目を細めて、口を大きく）
            for sgn in (-1, 1):
                cv.create_line(x + sgn * 4, ey - 1, x + sgn * 14, ey - 4, x + sgn * 4, ey + 2,
                               fill=INK, width=2.5)
            cv.create_arc(x - 12, y - 6, x + 12, y + 12, start=200, extent=140, style="chord",
                          fill="#7a3b52", outline=INK, width=1.5)
            if not self.quiet:
                self.text(x, y - r * 1.55, text="ニヤッ", font=f(11), fill="#c0392b")
        else:
            for sgn in (-1, 1):
                cv.create_oval(x + sgn * 9 - 4.5, ey - 5, x + sgn * 9 + 4.5, ey + 5, fill="#fff4a3", outline=INK)
                cv.create_oval(x + sgn * 9 - 1.5, ey - 4, x + sgn * 9 + 1.5, ey + 4, fill=INK, outline="")
        cv.create_polygon(x - 3, y + 1, x + 3, y + 1, x, y + 4, fill=PINK, outline="")
        cv.create_arc(x - 6, y + 1, x, y + 8, start=180, extent=180, style="arc", outline=INK, width=1.5)
        cv.create_arc(x, y + 1, x + 6, y + 8, start=180, extent=180, style="arc", outline=INK, width=1.5)
        for sgn in (-1, 1):
            for dy in (-2, 3):
                cv.create_line(x + sgn * 8, y + 3 + dy * 0.3, x + sgn * 20, y + dy, fill=edge, width=1)
        cv.create_oval(x - 18, y + 1, x - 11, y + 6, fill=BLUSH, outline="")
        cv.create_oval(x + 11, y + 1, x + 18, y + 6, fill=BLUSH, outline="")

    def draw_nest(self, x, y):
        cv = self.cv
        cv.create_oval(x - 33, y - 8, x + 33, y + 26, fill="#c99a5b", outline="#a8763a", width=2)
        cv.create_oval(x - 25, y - 4, x + 25, y + 14, fill="#f2dfb8", outline="")
        for i in range(-3, 4):
            cv.create_arc(x - 30 + i * 3, y - 2, x + 30 + i * 3, y + 24, start=200 + i * 4, extent=40,
                          style="arc", outline="#e7c48a", width=2)
        cv.create_oval(x - 9, y - 6, x + 3, y + 10, fill="#fffaf0", outline="#e9dcc6")
        cv.create_oval(x + 1, y - 4, x + 12, y + 10, fill="#fffaf0", outline="#e9dcc6")
        if not self.quiet:
            self.text(x, y - 24, text="す", font=f(10), fill="#a8763a")

    # ---------- 画面全体 ----------
    def draw(self) -> None:
        g, cv = self.game, self.cv
        self.begin_frame()
        now = time.perf_counter()
        self.quiet = g.done() and self.anim is None and not self.fx
        for e in self.fx:
            if e["kind"] == "shake" and now >= e["t0"]:
                p = (now - e["t0"]) / e["dur"]
                a = e["amp"] * (1 - p) ** 2
                self.ox += a * math.sin(now * 93)
                self.oy += a * math.cos(now * 71)
        self.buttons = []
        home = g.is_home_time()

        # タイトル
        self.text(BX, 32, text="ひよこのおさんぽ", font=f(22), fill=INK, anchor="w")
        self.text(BX + 250, 36, text=f"seed {self.seed}", font=f(12, "normal"), fill=SOFT_INK, anchor="w")
        if home:
            bx = BX + BOARD - 120
            bounce = 2 * (self.frame // 10 % 2)
            self.rrect(bx, 16 - bounce, BX + BOARD, 50 - bounce, 16, fill=HOME_GOLD, outline="")
            self.text((bx + BX + BOARD) / 2, 33 - bounce, text="★ おうち時間 ×2", font=f(12), fill="white")

        # 盤
        self.card(BX - 10, BY - 10, BX + BOARD + 10, BY + BOARD + 10, fill="#e9f6dc" if not home else "#fff5d1")
        tiles = GRASS_HOME if home else GRASS
        for r in range(N):
            for c in range(N):
                x0, y0 = BX + c * CELL, BY + r * CELL
                self.rrect(x0 + 2, y0 + 2, x0 + CELL - 2, y0 + CELL - 2, 12,
                           fill=tiles[(r + c) % 2], outline="")
                if (r, c) in g.grass:
                    self.rrect(x0 + 4, y0 + 4, x0 + CELL - 4, y0 + CELL - 4, 12, fill="#8fd16f", outline="")
                    for k in range(5):
                        gx = x0 + 14 + k * 12
                        cv.create_line(gx, y0 + CELL - 14, gx + 3, y0 + CELL - 34, fill="#5fae45", width=3)
                elif (r, c) in self.flowers:
                    col, dx, dy = self.flowers[(r, c)]
                    fx, fy = x0 + CELL / 2 + dx, y0 + CELL / 2 + dy
                    for k in range(5):
                        ox, oy = [(0, -3.5), (3.3, -1), (2, 3), (-2, 3), (-3.3, -1)][k]
                        cv.create_oval(fx + ox - 2.6, fy + oy - 2.6, fx + ox + 2.6, fy + oy + 2.6,
                                       fill=col, outline="")
                    cv.create_oval(fx - 1.6, fy - 1.6, fx + 1.6, fy + 1.6, fill="#ffcf4d", outline="")

        self.group("board")
        self.draw_nest(*self.center(hiyoko.NEST))
        self.draw_fx("under", now)

        prev = self.anim[0] if self.anim else {"hen": None, "train": [None] * len(g.train),
                                                 "cats": [None] * len(g.cats)}
        hx, hy, _ = self.moving(g.hen, prev["hen"])

        # 列をつなぐ点線
        pts = [(hx, hy)] + [self.moving(p, q)[:2] for p, q in zip(g.train, prev["train"])]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            cv.create_line(x0, y0 + 10, x1, y1 + 10, fill="#ffc4d2", width=4, dash=(2, 6), capstyle="round")

        # まいご
        for p, (color, life) in g.chicks.items():
            x, y = self.center(p)
            wob = 1.5 if (self.frame // 15 + p[0] + p[1]) % 2 else -1.5
            self.draw_chick(x, y + wob, color, s=0.8, lost=True, face=1 if p[1] < N // 2 else -1)
            if life is not None and life <= 3:
                if not self.quiet:
                    self.text(x, y + 26, text=f"あと{life}", font=f(9), fill="#e05a5a")

        # ついてくるひよこ（後ろから描いて、前の子が上に重なるように）
        for i in range(len(g.train) - 1, -1, -1):
            x, y, _ = self.moving(g.train[i], prev["train"][i])
            nxt = pts[i]
            fc = 1 if nxt[0] >= x else -1
            self.draw_chick(x, y, g.train_colors[i], s=0.9, num=i + 1, face=fc)

        self.draw_hen(hx, hy, face=self.face)

        for i, (cat, old) in enumerate(zip(g.cats, prev["cats"])):
            self.group(f"cat{i}")
            x, y, _ = self.moving(cat["pos"], old)
            self.draw_cat(x, y, cat["sleep"], smug=now < self.smug_until)


        self.group("popup")
        for x, y, text, color, life, big in ([] if self.quiet else self.popups):
            self.text(x, y, text=text, font=f(20 if big else 13), fill=color)
        self.group("side")
        self.timeline()
        self.side()
        # 右上のボタン
        self.pill(SIDE_X, 14, SIDE_X + 150, 46, "↺ やりなおし", "retry")
        self.pill(SIDE_X + SIDE_W - 150, 14, SIDE_X + SIDE_W, 46, "⌂ タイトルへ", "title")
        self.draw_fx("over", now)
        if self.quiet:
            self.group("result")
            self.result_panel()
        self.end_frame()

    def result_panel(self) -> None:
        """ゲームが終わったら、盤の上に結果とボタンを出す。"""
        cv, g = self.cv, self.game
        cx, cy = BX + BOARD / 2, BY + BOARD / 2
        x0, x1, y0, y1 = cx - 200, cx + 200, cy - 130, cy + 130
        self.card(x0, y0, x1, y1, fill="#fffaf0", line=HOME_GOLD)
        self.outlined(cx, y0 + 40, "おさんぽ おしまい！", 20, "#ffa53b", outline="#fffaf0", w=2)
        self.text(cx, y0 + 100, text=f"{g.points} 点", font=f(36), fill="#ff6b8b")
        best = self.best.get(self.seed)
        who = f"{self.solver_name} がおさんぽ" if self.played_by_solver else (
            f"この seed のベスト {best} 点" if best is not None else "")
        self.text(cx, y0 + 146, text=who, font=f(11, "normal"), fill=SOFT_INK)
        for i, (k, s) in enumerate([("y", -1), ("w", 1)]):
            self.draw_chick(cx + s * 150, y0 + 96 + 3 * math.sin(self.frame / 6 + i), k, s=0.9, face=-s)
        by = y1 - 66
        self.pill(x0 + 20, by, x0 + 135, by + 36, "もう一度", "retry")
        self.pill(x0 + 143, by, x0 + 258, by + 36, "つぎの seed", "nextseed")
        self.pill(x0 + 266, by, x1 - 20, by + 36, "タイトルへ", "title")
        self.text(cx, y1 - 16, text="r もう一度　 n つぎ　 Esc タイトル", font=f(9, "normal"), fill=SOFT_INK)

    def timeline(self) -> None:
        """80手の帯。おうち時間を金色で示し、いまの位置にひよこを置く。"""
        cv, g = self.cv, self.game
        top = BY + BOARD + 28
        w = BOARD / hiyoko.MAX_TURNS
        self.rrect(BX - 4, top - 4, BX + BOARD + 4, top + 16, 10, fill="#efe3d2", outline="")
        for t in range(hiyoko.MAX_TURNS):
            home = hiyoko.HOME_TIME_RULE and t % hiyoko.HOME_PERIOD >= hiyoko.HOME_START
            if home:
                fill = HOME_GOLD if t >= g.turn else "#e0b46a"
            else:
                fill = "#fffaf2" if t >= g.turn else "#d8c7b2"
            cv.create_rectangle(BX + t * w + 0.5, top, BX + (t + 1) * w - 0.5, top + 12, fill=fill, outline="")
        x = BX + min(g.turn, hiyoko.MAX_TURNS) * w
        self.draw_chick(x, top - 2, "y", s=0.45)

    def side(self) -> None:
        cv, g = self.cv, self.game
        x0, x1 = SIDE_X, SIDE_X + SIDE_W
        y = BY - 10

        # 得点
        self.card(x0, y, x1, y + 92)
        self.text(x0 + 18, y + 22, text="とくてん", font=f(11), fill=SOFT_INK, anchor="w")
        counting = int(self.shown) < g.points
        self.text(x0 + 18, y + 60, text=str(int(self.shown)), font=f(40 if counting else 34),
                  fill="#ff9f1c" if counting else "#ff6b8b", anchor="w")
        self.text(x1 - 18, y + 22, text="のこり", font=f(11), fill=SOFT_INK, anchor="e")
        self.text(x1 - 18, y + 60, text=f"{hiyoko.MAX_TURNS - g.turn} 手", font=f(22), fill=INK, anchor="e")
        y += 106

        # いま帰ると
        home = g.is_home_time()
        now = time.perf_counter()
        lost = next((e for e in self.fx if e["kind"] == "lostcard" and now >= e["t0"]), None)
        if lost:
            self.card(x0, y, x1, y + 112, fill="#ffe3e3", line="#ff6b6b")
        else:
            self.card(x0, y, x1, y + 112, fill="#fff3cc" if home else CARD, line=HOME_GOLD if home else CARD_LINE)
        self.text(x0 + 18, y + 20, text="いま巣に帰ると", font=f(11), fill=SOFT_INK, anchor="w")
        if lost:
            # 取られる前の点を 赤い線で消して見せる
            jx = 3 * math.sin(now * 60) * (1 - (now - lost["t0"]) / lost["dur"])
            tid = self.text(x0 + 18 + jx, y + 52, text=f"+{lost['before']}", font=f(24), fill="#c9a3a3", anchor="w")
            bx0, by0, bx1, by1 = self.cv.bbox(tid)
            self.cv.create_line(bx0 - 4, (by0 + by1) / 2 + 2, bx1 + 4, (by0 + by1) / 2 - 2, fill="#ff3b3b", width=4)
            self.text(bx1 + 14, y + 52, text=f"→ +{g.delivery_points()} 点", font=f(20), fill="#d63031", anchor="w")
        else:
            self.text(x0 + 18, y + 52, text=f"+{g.delivery_points()} 点", font=f(24),
                      fill="#e08a00" if home else INK, anchor="w")
        if lost:
            pass
        elif home:
            self.text(x1 - 18, y + 52, text="★×2", font=f(16), fill=HOME_GOLD, anchor="e")
        elif hiyoko.HOME_TIME_RULE and g.turn < hiyoko.MAX_TURNS:
            to_home = hiyoko.HOME_START - g.turn % hiyoko.HOME_PERIOD
            self.text(x1 - 18, y + 52, text=f"おうち時間まで\nあと {to_home} 手", font=f(10, "normal"),
                           fill=SOFT_INK, anchor="e", justify="right")
        # つれているひよこ
        if g.train:
            kinds = set(g.train_colors)
            tag = ""
            if hiyoko.COLOR_RULE and len(kinds) == 1 and len(g.train) >= 2:
                tag = f"{CHICK_NAME[g.train_colors[0]]}そろい ×2"
            elif hiyoko.COLOR_RULE and len(kinds) == len(hiyoko.COLORS):
                tag = "3色そろい +5"
            step = min(26, (SIDE_W - 40) / max(1, len(g.train)))
            for i, c in enumerate(g.train_colors):
                self.draw_chick(x0 + 30 + i * step, y + 88, c, s=0.55)
            if tag:
                self.text(x1 - 16, y + 88, text=tag, font=f(10), fill="#ff6b8b", anchor="e")
        else:
            self.text(x0 + 18, y + 88, text="まだ だれも ついてきていないよ", font=f(10, "normal"),
                           fill=SOFT_INK, anchor="w")
        y += 126

        # 巣の混雑など
        if hiyoko.CROWD_RULE or hiyoko.SCARE_RULE or hiyoko.MORE_CATS_RULE:
            self.card(x0, y, x1, y + 56)
            parts = []
            if hiyoko.CROWD_RULE:
                self.text(x0 + 18, y + 28, text="巣のこみぐあい", font=f(11), fill=SOFT_INK, anchor="w")
                for k in range(hiyoko.CROWD_MAX):
                    cx = x0 + 140 + k * 24
                    cv.create_oval(cx - 9, y + 19, cx + 9, y + 37,
                                   fill="#c99a5b" if k < g.crowd else "#f3eadc", outline="#d9c3a3")
                m = hiyoko.CROWD_MAX + 1
                self.text(x1 - 16, y + 28, text=f"点 ×{m - g.crowd}/{m}", font=f(11), fill=INK, anchor="e")
            if hiyoko.SCARE_RULE:
                parts.append(f"おどかす {g.scares}")
            if hiyoko.MORE_CATS_RULE:
                parts.append(f"ねこ {len(g.cats)}匹")
            if parts:
                self.text(x1 - 16, y + 48, text="  ".join(parts), font=f(9, "normal"), fill=SOFT_INK, anchor="e")
            y += 70

        # メッセージ
        self.card(x0, y, x1, y + 70, fill="#fff0f4", line="#ffd0dc")
        self.text(x0 + 18, y + 22, text=self.msg or " ", font=f(12), fill="#e0557a", anchor="w",
                       width=SIDE_W - 36)
        mode = f"▶ {self.solver[0]} が おさんぽ中（0 でとめる）" if self.solver else "あなたが おさんぽ中"
        self.text(x0 + 18, y + 50, text=mode, font=f(10, "normal"), fill=SOFT_INK, anchor="w")
        y += 84

        # 操作
        help_lines = ["←↑↓→ / WASD  いどう", "スペース  まつ（動けないとき）"]
        if hiyoko.SCARE_RULE:
            help_lines.append("e  おどかす")
        help_lines += ["r やりなおし   n / p  つぎ / まえの seed", "1 2 3  rule / 先読み / mcplan におまかせ",
                       "Esc  タイトルへ"]
        self.text(x0 + 6, y, text="\n".join(help_lines), font=f(10, "normal"), fill=SOFT_INK,
                       anchor="nw", justify="left")

    # ================= タイトル画面 =================
    MENU = [("あそぶ", "play", "y"), ("あそびかた", "howto", "w"), ("おてほんを見る（mcplan）", "demo", "b"),
            ("やめる", "quit", "sleep")]
    # 項目ごとの (ひよこの色, 枠の中の色, 枠の線の色, 文字の色)
    MENU_STYLE = {
        "y": ("y", "#fff4c7", "#f2c230", "#c98a00"),
        "w": ("w", "#f6f3ec", "#cfc6b5", "#8a7d6b"),
        "b": ("b", "#f8e6d3", "#c98b52", "#9a5b25"),
        "sleep": ("y", "#eeeaf8", "#ada1d6", "#6e5fa8"),
    }

    def title_key(self, k) -> None:
        if k in ("Up", "w"):
            self.menu = (self.menu - 1) % len(self.MENU)
        elif k in ("Down", "s"):
            self.menu = (self.menu + 1) % len(self.MENU)
        elif k in ("Left", "a"):
            self.seed = max(0, self.seed - 1)
        elif k in ("Right", "d"):
            self.seed += 1
        elif k in ("Return", "space", "KP_Enter"):
            self.choose(self.MENU[self.menu][1])
        elif k in ("h", "H"):
            self.choose("howto")
        elif k in ("q", "Escape"):
            self.root.destroy()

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
            self.root.destroy()
        elif what == "seed-":
            self.seed = max(0, self.seed - 1)
        elif what == "seed+":
            self.seed += 1
        elif what == "back":
            self.scene = "title"
        elif what == "title":
            self.stop_auto()
            self.scene = "title"
        elif what == "retry":
            self.new_game(self.seed)
        elif what == "nextseed":
            self.new_game(self.seed + 1)
        elif what == "next":
            self.howto_key("Right")
        elif what == "prev":
            self.howto_key("Left")
        self.dirty = True

    def on_click(self, ev) -> None:
        for x0, y0, x1, y1, what in self.buttons:
            if x0 <= ev.x <= x1 and y0 <= ev.y <= y1 and not what.startswith("menu:"):
                self.choose(what)
                return

    def on_motion(self, ev) -> None:
        if self.scene != "title":
            return
        for x0, y0, x1, y1, what in self.buttons:
            if x0 <= ev.x <= x1 and y0 <= ev.y <= y1 and what.startswith("menu:"):
                self.menu = int(what[5:])

    def outlined(self, x, y, text, size, fill, outline="white", w=3, **kw):
        for dx in range(-w, w + 1, w):
            for dy in range(-w, w + 1, w):
                if dx or dy:
                    self.text(x + dx, y + dy, text=text, font=f(size), fill=outline, **kw)
        self.text(x, y, text=text, font=f(size), fill=fill, **kw)

    def meadow(self) -> None:
        """タイトルとあそびかたの背景（空と草はら）。"""
        cv = self.cv
        cv.create_rectangle(0, 0, W, H, fill="#fff3dc", outline="")
        # 雲
        for i, (cx, cy, s) in enumerate([(120, 70, 1.0), (W - 170, 110, 0.8), (W / 2 + 40, 40, 0.6)]):
            cx += 12 * math.sin(self.frame / 90 + i * 2)
            for dx, dy, r in [(-28, 6, 20), (0, 0, 28), (30, 6, 20), (12, 12, 20)]:
                cv.create_oval(cx + (dx - r) * s, cy + (dy - r) * s, cx + (dx + r) * s, cy + (dy + r) * s,
                               fill="white", outline="")
        # おか
        cv.create_oval(-200, H - 190, W * 0.6, H + 260, fill="#cdecb3", outline="")
        cv.create_oval(W * 0.35, H - 160, W + 220, H + 260, fill="#bfe5a1", outline="")
        cv.create_rectangle(0, H - 90, W, H, fill="#b2dd93", outline="")
        for (fx, fy), (col, _, _) in zip([(60, H - 60), (180, H - 40), (W - 90, H - 70), (W - 260, H - 35),
                                          (W / 2 - 60, H - 25), (W / 2 + 140, H - 58)],
                                         list(self.flowers.values())):
            for ox, oy in [(0, -4), (3.8, -1.2), (2.4, 3.4), (-2.4, 3.4), (-3.8, -1.2)]:
                cv.create_oval(fx + ox - 3, fy + oy - 3, fx + ox + 3, fy + oy + 3, fill=col, outline="")
            cv.create_oval(fx - 2, fy - 2, fx + 2, fy + 2, fill="#ffcf4d", outline="")

    def parade(self, y) -> None:
        """にわとりとひよこの行列が画面の下を歩き、ねこがあとをつける。"""
        span = W + 520
        x = (self.frame * 1.6) % span - 120
        for i, c in enumerate("ywbyw"):
            cx = x - 44 * (i + 1)
            hop = -abs(math.sin(self.frame / 6 + i * 0.9)) * 6
            self.draw_chick(cx, y + 6 + hop, c, s=0.8)
        self.draw_hen(x, y - 2 - abs(math.sin(self.frame / 6)) * 5)
        cat_x = x - 44 * 6 - 50
        self.draw_cat(cat_x, y + 2, 0)

    def draw_title(self) -> None:
        cv = self.cv
        self.begin_frame()
        self.buttons = []
        self.meadow()

        # タイトル文字（1文字ずつ ゆらゆら）
        title = "ひよこのおさんぽ"
        size = 44
        step = 56
        x0 = W / 2 - step * (len(title) - 1) / 2
        colors = ["#ff8fab", "#ff8fab", "#ffb627", "#ff8fab", "#ffa53b", "#ffa53b", "#ffa53b", "#ffa53b"]
        for i, ch in enumerate(title):
            dy = 5 * math.sin(self.frame / 12 + i * 0.7)
            self.outlined(x0 + i * step + 3, 118 + dy + 4, ch, size, "#e8cdb0", outline="#e8cdb0", w=3)
            self.outlined(x0 + i * step, 118 + dy, ch, size, colors[i], outline="white", w=3)
        self.text(W / 2, 172, text="まいごのひよこを つれて、巣に帰ろう", font=f(13, "normal"), fill=SOFT_INK)
        # 左右のかざり
        self.draw_chick(W / 2 - 300, 120, "y", s=1.2, face=1)
        self.draw_chick(W / 2 + 300, 120, "b", s=1.2, face=-1)

        # メニュー
        mx0, mx1 = W / 2 - 170, W / 2 + 170
        my = 214
        self.card(mx0, my, mx1, my + 286)
        for i, (label, what, style) in enumerate(self.MENU):
            y = my + 22 + i * 52
            sel = i == self.menu
            chick, bg, line, ink = self.MENU_STYLE[style]
            if sel:
                self.rrect(mx0 + 18, y, mx1 - 18, y + 42, 18, fill=bg, outline=line, width=2)
                if style == "sleep":  # ねむいひよこは ゆっくり ゆれる
                    self.draw_chick(mx0 + 46, y + 23 + math.sin(self.frame / 20), chick, s=0.6, sleepy=True)
                else:
                    bob = 2 * math.sin(self.frame / 5)
                    self.draw_chick(mx0 + 46 + bob, y + 22, chick, s=0.6)
            self.text(W / 2 + 10, y + 21, text=label, font=f(16 if sel else 15, "bold" if sel else "normal"),
                      fill=ink if sel else INK)
            self.buttons.append((mx0 + 18, y, mx1 - 18, y + 42, f"menu:{i}"))
            self.buttons.append((mx0 + 18, y, mx1 - 18, y + 42, what))
        # seed
        sy = my + 236
        cv.create_line(mx0 + 24, sy - 14, mx1 - 24, sy - 14, fill=CARD_LINE, width=2)
        self.text(mx0 + 40, sy + 12, text="seed", font=f(12), fill=SOFT_INK, anchor="w")
        for lx, txt, what in [(W / 2 - 70, "◀", "seed-"), (W / 2 + 50, "▶", "seed+")]:
            cv.create_oval(lx - 14, sy - 2, lx + 14, sy + 26, fill="#fff3cc", outline=HOME_GOLD, width=2)
            self.text(lx, sy + 12, text=txt, font=f(10), fill="#e08a00")
            self.buttons.append((lx - 16, sy - 4, lx + 16, sy + 28, what))
        self.text(W / 2 - 10, sy + 12, text=str(self.seed), font=f(18), fill=INK)
        best = self.best.get(self.seed)
        if best is not None:
            self.text(mx1 - 24, sy + 12, text=f"ベスト {best}", font=f(10), fill="#ff6b8b", anchor="e")

        self.text(W / 2, my + 310, text="↑↓ えらぶ　 Enter けってい　 ←→ seed をかえる　 h あそびかた",
                       font=f(10, "normal"), fill=SOFT_INK)
        self.parade(H - 58)
        self.end_frame()

    # ================= あそびかた =================
    PAGES = 3

    def howto_key(self, k) -> None:
        if k in ("Right", "d", "Return", "space", "KP_Enter"):
            if self.page + 1 < self.PAGES:
                self.page += 1
            elif k in ("Return", "space", "KP_Enter"):
                self.scene = "title"
        elif k in ("Left", "a"):
            self.page = max(0, self.page - 1)
        elif k in ("Escape", "q", "BackSpace"):
            self.scene = "title"

    def draw_howto(self) -> None:
        cv = self.cv
        self.begin_frame()
        self.buttons = []
        self.meadow()
        x0, x1, y0, y1 = 70, W - 70, 40, H - 110
        self.card(x0, y0, x1, y1)
        titles = ["おさんぽの しかた", "巣に帰ると とくてん", "ねこに 気をつけて"]
        self.outlined(W / 2, y0 + 42, titles[self.page], 22, "#ffa53b", outline="#fff3dc", w=2)
        # ページの点
        for i in range(self.PAGES):
            cx = W / 2 - 20 + i * 20
            cv.create_oval(cx - 5, y1 - 26, cx + 5, y1 - 16, fill="#ff9db5" if i == self.page else "#f1dcc4",
                           outline="")
        getattr(self, f"howto_page{self.page}")(x0 + 40, y0 + 90, x1 - 40)
        # ボタン
        bys = y1 - 40
        if self.page > 0:
            self.pill(x0 + 30, bys, x0 + 150, bys + 34, "◀ まえ", "prev")
        if self.page + 1 < self.PAGES:
            self.pill(x1 - 150, bys, x1 - 30, bys + 34, "つぎ ▶", "next")
        else:
            self.pill(x1 - 190, bys, x1 - 30, bys + 34, "タイトルへ", "back")
        self.text(W / 2, H - 70, text="←→ ページ　 Esc タイトルへ", font=f(10, "normal"), fill=SOFT_INK)
        self.parade(H - 30)
        self.end_frame()

    def pill(self, x0, y0, x1, y1, text, what) -> None:
        self.rrect(x0, y0, x1, y1, 16, fill="#ffe6ed", outline="#ff9db5", width=2)
        self.text((x0 + x1) / 2, (y0 + y1) / 2, text=text, font=f(12), fill="#e0557a")
        self.buttons.append((x0, y0, x1, y1, what))

    def bullet(self, x, y, text, width) -> None:
        self.cv.create_oval(x, y - 4, x + 8, y + 4, fill="#ffb627", outline="")
        self.text(x + 18, y, text=text, font=f(13, "normal"), fill=INK, anchor="w", width=width)

    def howto_page0(self, x, y, xr) -> None:
        cv = self.cv
        # 絵: にわとり → まいごを拾う → 列
        bob = math.sin(self.frame / 8) * 3
        self.draw_hen(x + 80, y + 40 + bob)
        for i, c in enumerate("yw"):
            self.draw_chick(x + 30 - i * 40, y + 46, c, s=0.8, num=i + 1, face=1)
        self.text(x + 150, y + 40, text="→", font=f(22), fill=SOFT_INK)
        self.draw_chick(x + 200, y + 44 + bob, "b", s=0.8, lost=True, face=-1)
        self.text(x + 200, y + 84, text="まいご", font=f(10), fill=SOFT_INK)
        self.draw_nest(xr - 90, y + 40)
        self.text(xr - 90, y + 84, text="巣（まん中）", font=f(10), fill=SOFT_INK)
        lines = ["←↑↓→ か WASD で、にわとりが 1マスずつ 歩くよ",
                 "まいごのひよこに さわると、後ろに 1列で ついてくる（+1点）",
                 "自分の列の上は 通れない（いちばん後ろの子の所だけは OK）",
                 "まいごは いつも 4羽。拾うと 別の場所に 1羽あらわれる",
                 f"{hiyoko.MAX_TURNS}手 歩いたら おしまい"]
        for i, t in enumerate(lines):
            self.bullet(x, y + 124 + i * 40, t, xr - x - 20)

    def howto_page1(self, x, y, xr) -> None:
        cv = self.cv
        self.text(x, y + 6, text="つれて帰った数 × つれて帰った数 が とくてん！", font=f(15), fill="#e0557a",
                       anchor="w")
        for i, k in enumerate([1, 2, 3, 4, 5]):
            bx = x + 10 + i * 128
            for j in range(k):
                self.draw_chick(bx + j * 20, y + 56 - (j % 2) * 4, "y", s=0.5)
            self.text(bx + 30, y + 90, text=f"{k}羽 → {k * k}点", font=f(12), fill=INK)
        rows = []
        if hiyoko.COLOR_RULE:
            rows.append(("yyy", "同じ色だけの列（2羽以上）なら ×2"))
            rows.append(("ywb", "3色そろった列なら +5"))
        if hiyoko.HOME_TIME_RULE:
            rows.append(("★", f"おうち時間（{hiyoko.HOME_START}〜{hiyoko.HOME_PERIOD - 1}手目、"
                               f"{hiyoko.HOME_PERIOD + hiyoko.HOME_START}〜{2 * hiyoko.HOME_PERIOD - 1}手目…）に"
                               "帰ると ×2"))
        if hiyoko.CROWD_RULE:
            rows.append(("巣", f"帰るたびに 巣がこむ（最大{hiyoko.CROWD_MAX}）。こみ1つで 点が1/4へる。"
                               f"{hiyoko.CROWD_RECOVER}手ごとに 1つ すく"))
        for i, (icon, text) in enumerate(rows):
            ry = y + 140 + i * 46
            if icon == "★":
                cv.create_oval(x + 4, ry - 16, x + 74, ry + 16, fill=HOME_GOLD, outline="")
                self.text(x + 39, ry, text="★×2", font=f(12), fill="white")
            elif icon == "巣":
                for k in range(3):
                    cv.create_oval(x + 8 + k * 22, ry - 9, x + 26 + k * 22, ry + 9,
                                   fill="#c99a5b" if k < 2 else "#f3eadc", outline="#d9c3a3")
            else:
                for j, c in enumerate(icon):
                    self.draw_chick(x + 14 + j * 24, ry, c, s=0.5)
            self.text(x + 96, ry, text=text, font=f(12, "normal"), fill=INK, anchor="w", width=xr - x - 110)
        self.text(x, y + 140 + len(rows) * 46 + 4, text="→ 長い列で、いいタイミングに 帰るほど 大きく もらえるよ",
                       font=f(12), fill="#e08a00", anchor="w")

    def howto_page2(self, x, y, xr) -> None:
        cv = self.cv
        self.draw_cat(x + 60, y + 36, 0)
        self.text(x + 60, y + 84, text="おきている", font=f(10), fill=SOFT_INK)
        self.draw_cat(x + 200, y + 36, 2)
        # 列を切られる絵
        bx = xr - 300
        self.draw_hen(bx + 250, y + 36)
        for i, c in enumerate("ywby"):
            dx = bx + 200 - i * 44
            if i >= 2:
                dx -= 20 + 6 * math.sin(self.frame / 5 + i)
            self.draw_chick(dx, y + 42, c, s=0.7)
        self.text(bx + 92, y - 4, text="にゃっ!", font=f(12), fill=CAT[1])
        self.text(bx + 120, y + 84, text="ねこが入ったところから 後ろが にげる", font=f(10), fill=SOFT_INK)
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
            self.bullet(x, y + 124 + i * 40, t, xr - x - 20)

    def prewarm(self, all_now: bool = False) -> None:
        """使うフォントを、起動直後に1つずつ用意しておく（初めて使う瞬間の引っかかりをなくす）。"""
        todo = [k for k in USED_FONTS if k not in _FONTS]
        if not todo:
            return
        for key in (todo if all_now else todo[:1]):
            f(*key)
        if not all_now:
            self.root.after(15, self.prewarm)

    # ================= エフェクト =================
    # 1つのエフェクトは dict: kind（種類）, t0（始まる時刻）, dur（長さ秒）と、種類ごとのデータ。
    TIERS = [  # (この点以上, ことば, 色, 紙吹雪の数, 光の輪の数, 後光, 揺れ)
        (100, "でんせつ級！！！", "#ff2e7e", 110, 3, True, 9),
        (50, "さいこう！！！", "#ff4d4d", 75, 3, True, 6),
        (25, "すごい！！", "#ff8c1a", 45, 2, True, 0),
        (10, "グッド！", "#f5a700", 26, 1, False, 0),
        (0, "ナイス！", "#5cb85c", 14, 1, False, 0),
    ]
    CONFETTI = ["#ff6b8b", "#ffd166", "#06d6a0", "#4cc9f0", "#b388eb", "#ff9f1c", "#ffffff"]

    def add_fx(self, kind, dur, delay=0.0, **data) -> None:
        self.fx.append({"kind": kind, "t0": time.perf_counter() + delay, "dur": dur, **data})

    def fx_pick(self, p) -> None:
        x, y = self.center(p)
        self.add_fx("ring", 0.35, x=x, y=y, r=40, color="#ff9db5", width=4)
        self.add_fx("rise", 0.7, x=x, y=y - 30, text="+1 ピヨ♪", color="#ff7aa2", size=13)

    def fx_deliver(self, gained, rows, moved, colors) -> None:
        nx, ny = self.center(hiyoko.NEST)
        tier = next(t for t in self.TIERS if gained >= t[0])
        _, word, color, n_conf, n_ring, rays, shake = tier
        # ひよこが1羽ずつ巣に飛び込む
        hop = 0.07
        for i, (p, c) in enumerate(zip(moved, colors)):
            sx, sy = self.center(p)
            self.add_fx("homing", 0.28, delay=i * hop, sx=sx, sy=sy, tx=nx, ty=ny, color=c)
            self.add_fx("ring", 0.3, delay=i * hop + 0.28, x=nx, y=ny, r=34, color="#fff1a8", width=3)
        land = len(moved) * hop + 0.25
        # 内訳を1行ずつ
        if rows:
            self.add_fx("breakdown", 1.0 + 0.32 * len(rows) + 0.9, delay=0.1, rows=rows, total=gained,
                        color=color, step=0.32)
        # どーん
        for k in range(n_ring):
            self.add_fx("ring", 0.8, delay=land + k * 0.12, x=nx, y=ny, r=150 + 40 * k, color=color, width=10)
        if rays:
            self.add_fx("rays", 1.8, delay=land, x=nx, y=ny, color="#fff2a8")
        if shake:
            self.add_fx("shake", 0.45, delay=land, amp=shake)
        self.add_fx("flash", 0.35, delay=land, color="#fff8d6")
        parts = []
        for _ in range(n_conf):
            ang = self.fxr.uniform(-math.pi, 0)
            sp = self.fxr.uniform(220, 560)
            parts.append((math.cos(ang) * sp, math.sin(ang) * sp - 120, self.fxr.choice(self.CONFETTI),
                          self.fxr.uniform(-12, 12), self.fxr.random() < 0.3))
        self.add_fx("confetti", 1.6, delay=land, x=nx, y=ny, parts=parts)
        self.add_fx("big", 1.6, delay=land, x=nx, y=ny - 90, text=word, color=color, size=30, edge="white")
        self.add_fx("big", 1.6, delay=land + 0.08, x=nx, y=ny - 46, text=f"+{gained}", color=color, size=34,
                    edge="white")
        for i in range(min(8, 2 + gained // 12)):
            self.add_fx("heart", 1.3, delay=land + i * 0.07, x=nx + self.fxr.uniform(-60, 60), y=ny,
                        color=self.fxr.choice(["#ff6b8b", "#ff9db5", "#ffb627"]))

    def fx_cut(self, positions, colors, lost, full, loss) -> None:
        g = self.game
        self.smug_until = time.perf_counter() + 1.5
        cats = [c["pos"] for c in g.cats]
        for p, c in zip(positions, colors):
            x, y = self.center(p)
            cat = min(cats, key=lambda q: hiyoko.dist(p, q))
            cx, cy = self.center(cat)
            dx, dy = x - cx, y - cy
            n = math.hypot(dx, dy) or 1
            dx, dy = dx / n, dy / n
            dx += self.fxr.uniform(-0.4, 0.4)
            self.add_fx("flee", 1.1, x=x, y=y, dx=dx, dy=dy, color=c)
        strong = min(16, 6 + loss * 0.25)
        self.add_fx("shake", 0.55, amp=strong)
        self.add_fx("flash", 0.6, color="#ff3b3b")
        bx, by = BX + BOARD / 2, BY + BOARD / 2
        self.add_fx("big", 1.5, x=bx, y=by - 40, text="にゃーん！！", color="#8e44ad", size=32, edge="white",
                    jitter=True)
        self.add_fx("big", 1.5, delay=0.12, x=bx, y=by + 8, text=f"{lost}羽 にげた…  −{loss}点ぶん",
                    color="#d63031", size=17, edge="white", jitter=True)
        if loss >= 15:
            self.add_fx("big", 1.4, delay=0.35, x=bx, y=by + 42, text=f"あと少しで +{full} 点 だったのに…",
                        color="#6c5b7b", size=13, edge="white")
        self.add_fx("lostcard", 1.6, before=full)

    def draw_fx(self, layer, now) -> None:
        cv = self.cv
        under = {"ring", "rays"}
        for e in self.fx:
            if (e["kind"] in under) != (layer == "under") or now < e["t0"]:
                continue
            p = min(1.0, (now - e["t0"]) / e["dur"])
            t = now - e["t0"]
            k = e["kind"]
            self.group(f"fx{id(e)}")
            if k == "ring":
                r = 14 + (e["r"] - 14) * ease(p)
                w = max(1, e["width"] * (1 - p))
                cv.create_oval(e["x"] - r, e["y"] - r, e["x"] + r, e["y"] + r, outline=e["color"], width=w)
            elif k == "rays":
                grow = ease(min(1, p * 4)) * (1 - max(0, p - 0.7) / 0.3)
                L = 260 * grow
                for i in range(12):
                    a = i * math.pi / 6 + t * 1.2
                    cv.create_polygon(e["x"], e["y"],
                                      e["x"] + L * math.cos(a - 0.11), e["y"] + L * math.sin(a - 0.11),
                                      e["x"] + L * math.cos(a + 0.11), e["y"] + L * math.sin(a + 0.11),
                                      fill=e["color"], outline="", stipple="gray50")
            elif k == "flash":
                st = ["gray75", "gray50", "gray25", "gray12"][min(3, int(p * 4))]
                cv.create_rectangle(BX - 10, BY - 10, BX + BOARD + 10, BY + BOARD + 10, fill=e["color"],
                                    outline="", stipple=st)
            elif k == "homing":
                q = ease(p)
                x = lerp(e["sx"], e["tx"], q)
                y = lerp(e["sy"], e["ty"], q) - 40 * math.sin(math.pi * q)
                self.draw_chick(x, y, e["color"], s=0.9 - 0.4 * q)
            elif k == "confetti":
                for vx, vy, col, spin, round_ in e["parts"]:
                    x = e["x"] + vx * t
                    y = e["y"] + vy * t + 520 * t * t
                    sz = 5 * (1 - p * 0.6)
                    if round_:
                        cv.create_oval(x - sz, y - sz, x + sz, y + sz, fill=col, outline="")
                    else:
                        a = spin * t
                        ca, sa = math.cos(a) * sz, math.sin(a) * sz
                        cv.create_polygon(x - ca * 1.6 + sa * 0.6, y - sa * 1.6 - ca * 0.6,
                                          x + ca * 1.6 + sa * 0.6, y + sa * 1.6 - ca * 0.6,
                                          x + ca * 1.6 - sa * 0.6, y + sa * 1.6 + ca * 0.6,
                                          x - ca * 1.6 - sa * 0.6, y - sa * 1.6 + ca * 0.6,
                                          fill=col, outline="")
            elif k == "heart":
                x = e["x"] + 10 * math.sin(t * 7)
                y = e["y"] - 140 * ease(p)
                s = 9 * (1 - p * 0.5)
                cv.create_oval(x - s, y - s * 0.6, x, y + s * 0.4, fill=e["color"], outline="")
                cv.create_oval(x, y - s * 0.6, x + s, y + s * 0.4, fill=e["color"], outline="")
                cv.create_polygon(x - s * 0.95, y, x + s * 0.95, y, x, y + s * 1.1, fill=e["color"], outline="")
            elif k == "flee":
                d = 190 * ease(p)
                x = e["x"] + e["dx"] * d
                y = e["y"] + e["dy"] * d - 60 * math.sin(math.pi * min(1, p * 1.4)) + 6 * math.sin(t * 40)
                s = 0.9 * (1 - 0.5 * p)
                face = 1 if e["dx"] >= 0 else -1
                for j in range(3):  # 走っている線
                    lx = x - face * (22 + j * 9)
                    cv.create_line(lx, y - 8 + j * 8, lx - face * 12, y - 8 + j * 8, fill="#c8b8a6", width=2)
                self.draw_chick(x, y, e["color"], s=s, face=face)
                ex = x + face * 17 * s * 0.3
                for j in range(2):  # なみだ
                    ty = y - 2 + ((t * 9 + j * 0.5) % 1) * 16
                    cv.create_oval(ex - 2.5, ty, ex + 2.5, ty + 6, fill="#6ec6ff", outline="")
                if p < 0.7:
                    self.text(x, y - 30, text="ピィ〜！", font=f(11), fill="#2c7be5")
            elif k == "rise":
                self.text(e["x"], e["y"] - 40 * ease(p), text=e["text"], font=f(e["size"]), fill=e["color"])
            elif k == "big":
                self.big_text(e, p, t)
            elif k == "breakdown":
                self.draw_breakdown(e, p, t)

    def big_text(self, e, p, t) -> None:
        # 上から落ちてきて ぽよんと弾み、最後は上に消える。
        # （文字の大きさを変えると Tk が描き直しに時間をかけるので、大きさは変えずに位置で動かす）
        if p > 0.9:
            return
        q = min(1.0, t / 0.35)
        drop = -60 * (1 - q) ** 2 + 10 * math.sin(q * math.pi) * (1 - q)
        size = e["size"]
        x, y = e["x"], e["y"] + drop - 30 * max(0, p - 0.7) / 0.2
        if e.get("jitter"):
            x += 5 * math.sin(t * 70) * (1 - p)
        for dx, dy in ((-2, -1), (2, 3)):
            self.text(x + dx, y + dy, text=e["text"], font=f(size), fill=e["edge"])
        self.text(x, y, text=e["text"], font=f(size), fill=e["color"])

    def draw_breakdown(self, e, p, t) -> None:
        rows, step = e["rows"], e["step"]
        shown = [r for i, r in enumerate(rows) if t >= i * step]
        total_at = len(rows) * step
        x0, x1 = BX + BOARD / 2 - 130, BX + BOARD / 2 + 130
        y0 = BY + 14 - 40 * max(0, p - 0.85) / 0.15
        h = 22 + 26 * len(shown) + (34 if t >= total_at else 0)
        self.card(x0, y0, x1, y0 + h, fill="#fffdf5", line=e["color"])
        for i, r in enumerate(shown):
            age = t - i * step
            dx = 30 * (1 - ease(min(1, age / 0.15)))
            self.text(x0 + 20 + dx, y0 + 22 + 26 * i, text=r, font=f(13), fill=INK, anchor="w")
        if t >= total_at:
            age = t - total_at
            size = 18
            ty = y0 + 22 + 26 * len(shown) + 6 - 8 * (1 - ease(min(1, age / 0.2)))
            self.cv.create_line(x0 + 16, ty - 16, x1 - 16, ty - 16, fill=CARD_LINE, width=2)
            self.text(x1 - 20, ty + 2, text=f"= +{e['total']} 点", font=f(size), fill=e["color"], anchor="e")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    root = tk.Tk()
    App(root, args.seed)
    root.mainloop()


if __name__ == "__main__":
    main()
