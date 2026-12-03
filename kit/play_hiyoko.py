"""「ひよこのおさんぽ」を矢印キーで遊ぶ画面（標準ライブラリの curses を使う）。

uv run python play_hiyoko.py [--seed 0]

  矢印キー / WASD : 移動   e : おどかす（B3 が有効なとき）   スペース : まつ（動けないときだけ）
  r : 同じ seed で最初から   n : 次の seed   q : やめる
"""
import argparse
import curses
import locale
from pathlib import Path

from arena import load

GAME_PATH = Path(__file__).resolve().parent / "games" / "hiyoko.py"
hiyoko = load(str(GAME_PATH))

KEYMAP = {
    curses.KEY_UP: "うえ", ord("w"): "うえ",
    curses.KEY_DOWN: "した", ord("s"): "した",
    curses.KEY_LEFT: "ひだり", ord("a"): "ひだり",
    curses.KEY_RIGHT: "みぎ", ord("d"): "みぎ",
    ord(" "): "まつ",
}
if hiyoko.SCARE_RULE:
    KEYMAP[ord("e")] = "おどかす"

# 色の番号
C_HEN, C_YELLOW, C_WHITE, C_BROWN, C_CAT, C_NEST, C_GRASS, C_MSG, C_HOME = range(1, 10)


def init_colors() -> None:
    curses.start_color()
    curses.use_default_colors()
    curses.init_pair(C_HEN, curses.COLOR_BLUE, -1)
    curses.init_pair(C_YELLOW, curses.COLOR_YELLOW, -1)
    curses.init_pair(C_WHITE, curses.COLOR_WHITE, -1)
    curses.init_pair(C_BROWN, curses.COLOR_RED, -1)
    curses.init_pair(C_CAT, curses.COLOR_MAGENTA, -1)
    curses.init_pair(C_NEST, curses.COLOR_CYAN, -1)
    curses.init_pair(C_GRASS, curses.COLOR_GREEN, -1)
    curses.init_pair(C_MSG, curses.COLOR_CYAN, -1)
    curses.init_pair(C_HOME, curses.COLOR_BLACK, curses.COLOR_YELLOW)


CHICK_COLOR = {"y": C_YELLOW, "w": C_WHITE, "b": C_BROWN}


def cell(game, p) -> tuple[str, int]:
    """マス p に表示する文字と色。文字はゲーム側の symbol() と同じ。"""
    ch = game.symbol(p)
    if ch == "N":
        return ch, curses.color_pair(C_HEN) | curses.A_BOLD
    if ch in "Xz":
        return ch, curses.color_pair(C_CAT) | (curses.A_BOLD if ch == "X" else curses.A_DIM)
    if ch.lower() in CHICK_COLOR:
        attr = curses.color_pair(CHICK_COLOR[ch.lower()])
        if ch.isupper():
            attr |= curses.A_BOLD
        elif game.chicks[p][1] is not None and game.chicks[p][1] <= 3:
            attr |= curses.A_UNDERLINE  # もうすぐ帰ってしまうまいご
        return ch, attr
    if ch == "@":
        return ch, curses.color_pair(C_NEST) | curses.A_BOLD
    if ch == '"':
        return ch, curses.color_pair(C_GRASS) | curses.A_BOLD
    return ch, curses.A_DIM


def draw(scr, game, seed: int, msg: str) -> None:
    scr.erase()
    scr.addstr(0, 0, f"ひよこのおさんぽ  seed {seed}", curses.A_BOLD)
    top = 2
    for r in range(hiyoko.SIZE):
        for c in range(hiyoko.SIZE):
            ch, attr = cell(game, (r, c))
            scr.addstr(top + r, 2 + 2 * c, ch, attr)
    y = top + hiyoko.SIZE + 1
    colors = "".join(game.train_colors).upper() or "-"
    scr.addstr(y, 0, f"得点 {game.points}   つれている {len(game.train)}羽 ({colors})"
                     f"   手数 {game.turn}/{hiyoko.MAX_TURNS}")
    scr.addstr(y + 1, 0, f"いま巣に帰ると +{game.delivery_points()} 点")
    if game.is_home_time():
        scr.addstr(y + 1, 24, " ★おうち時間 ×2 ", curses.color_pair(C_HOME) | curses.A_BOLD)
    info = []
    if hiyoko.CROWD_RULE:
        info.append(f"巣の混雑 {game.crowd}/{hiyoko.CROWD_MAX}")
    if hiyoko.SCARE_RULE:
        info.append(f"おどかす のこり {game.scares}回")
    if hiyoko.MORE_CATS_RULE:
        info.append(f"ねこ {len(game.cats)}匹")
    scr.addstr(y + 2, 0, "   ".join(info))
    scr.addstr(y + 4, 0, "N にわとり  Y/W/B ついてくるひよこ  y/w/b まいご"
                         + ("(下線=もうすぐ帰る)" if hiyoko.TIMEOUT_RULE else ""))
    scr.addstr(y + 5, 0, "X ねこ  z ねむりねこ  @ 巣" + ('  " 草むら' if hiyoko.GRASS_RULE else ""))
    scr.addstr(y + 6, 0, "矢印/WASD 移動" + ("  e おどかす" if hiyoko.SCARE_RULE else "")
                         + "  スペース まつ  r やりなおし  n 次のseed  q やめる")
    if msg:
        scr.addstr(y + 8, 0, msg, curses.color_pair(C_MSG) | curses.A_BOLD)
    scr.refresh()


ARROW_TAIL = {ord("A"): curses.KEY_UP, ord("B"): curses.KEY_DOWN,
              ord("C"): curses.KEY_RIGHT, ord("D"): curses.KEY_LEFT}


def read_key(scr) -> int:
    """1キー読む。curses が解釈できなかった矢印キー（ESC [ A や ESC O A）もここで読み取る。"""
    key = scr.getch()
    if key != 27:
        return key
    scr.nodelay(True)
    try:
        second, third = scr.getch(), scr.getch()
    finally:
        scr.nodelay(False)
    if second in (ord("["), ord("O")) and third in ARROW_TAIL:
        return ARROW_TAIL[third]
    return -1


def main(scr, seed: int) -> None:
    curses.curs_set(0)
    init_colors()
    game = hiyoko.Game()
    game.reset(seed)
    msg = ""
    while True:
        if game.done():
            msg = f"おしまい！ 得点 {game.points} 点   r: もう一度  n: 次のseed  q: やめる"
        draw(scr, game, seed, msg)
        key = read_key(scr)
        if key == ord("q"):
            return
        if key in (ord("r"), ord("n")):
            if key == ord("n"):
                seed += 1
            game = hiyoko.Game()
            game.reset(seed)
            msg = ""
            continue
        if game.done() or key not in KEYMAP:
            continue
        action = KEYMAP[key]
        if action not in game.legal_actions():
            msg = {"まつ": "動けるときは待てないよ",
                   "おどかす": "となりにねこがいないか、おどかす回数がないよ"}.get(action, "そっちには進めないよ")
            continue
        before_points, before_train, before_cats = game.points, len(game.train), len(game.cats)
        game.step(action)
        gained = game.points - before_points
        if gained > 1:
            msg = f"巣に帰った！ +{gained} 点"
        elif gained == 1:
            msg = "ひよこを拾った！ +1 点"
        elif len(game.train) < before_train:
            msg = f"ねこにおどろいて {before_train - len(game.train)} 羽にげた…"
        elif action == "おどかす":
            msg = "シャーッ！ ねこをおどかした"
        else:
            msg = ""
        if len(game.cats) > before_cats:
            msg += "  ねこが増えた！"


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    locale.setlocale(locale.LC_ALL, "")
    curses.wrapper(main, args.seed)
