"""ゲーム「ひよこのおさんぽ」

7x7 の庭をにわとりが歩き、まいごのひよこを拾うと後ろに一列でついてくる（拾うと1点）。
巣に帰ると、連れているひよこの数 k に対して k*k 点（色やタイミングで倍率がかかる）。
ねこが列に触れると、そのひよこから後ろが全員逃げる。80手で終わり。

追加ルール（下のスイッチで1つずつオン・オフできる。いま有効なのは A1・A3・B1・B2・C2・D）
  A1 色ひよこ     : ひよこは3色。列が1色だけなら×2、3色そろっていれば+5
  A2 巣の混雑     : 帰るたびに巣が混む（最大3）。混雑1につき帰ったときの点が1/4減る。5手ごとに1下がる
  A3 おうち時間   : 20手ごとの後半5手（15〜19手目、35〜39手目…）に帰ると×2
  B1 ねこが増える : 30手目にねこが1匹増える（最大2匹。60手目にも増やすと3匹）
  B2 ねこが眠る   : 起きているねこは毎手 10% で3手眠る。眠っている間は動かない
  B3 おどかす     : 隣のねこを2マス遠ざける（1ゲーム3回まで。1手使う）
  C1 草むら       : 草むらにいる列のひよこは、ねこに見つからない（切られない）
  C2 まいごの時間切れ : まいごのひよこは12〜20手で家に帰ってしまう（別の場所に新しいまいごが出る）
  D  アイテム     : 10・25・40・55手目に庭のどこかにアイテムが出る（12手で消える）。拾うと持っておけて、
                    好きなときに1手使って使える（1種類2個まで）。
                      ベル    : そのあと3手が「おうち時間」になる（本物と重なっても ×4 にはならない）
                      ねむり草: ねこを全員、そのあと3手 眠らせる
"""
from api import GameBase

# ---- 追加ルールのスイッチ（検証のときに False にして効き目を比べる） ----
COLOR_RULE = True      # A1
CROWD_RULE = False     # A2（2026-12-24 外した。帰るまでに混雑が戻り、点がほぼ変わらなかった）
HOME_TIME_RULE = True  # A3
MORE_CATS_RULE = True   # B1
SLEEP_RULE = True      # B2
SCARE_RULE = False      # B3
GRASS_RULE = False      # C1
TIMEOUT_RULE = True     # C2
ITEM_RULE = True        # D

# ---- 数値 ----
SIZE = 7
NEST = (3, 3)
MAX_TURNS = 80
N_CHICKS = 4
COLORS = "ywb"  # y=きいろ w=しろ b=ちゃいろ
SAME_COLOR_MULT = 2
RAINBOW_BONUS = 5
CROWD_MAX = 3
CROWD_RECOVER = 5
HOME_PERIOD = 20
HOME_START = 15
CAT_ADD_TURNS = (30,)
CHASE_P = 0.8  # 列があるとき、ねこが列のまん中に近づく確率
SLEEP_P = 0.1
SLEEP_LEN = 3
SCARES = 3
SCARE_DIST = 2
N_GRASS = 6
CHICK_LIFE = (12, 20)
ITEMS = ("ベル", "ねむり草")   # アイテムの名前が、そのまま「使う」手の名前になる
ITEM_TURNS = (10, 25, 40, 55)  # この手数になったとき庭にアイテムが出る
ITEM_LIFE = 12                 # 拾われないと この手数で消える
ITEM_MAX = 2                   # 1種類あたり持てる数
BELL_LEN = 3                   # ベル: おうち時間になる手数
NAP_LEN = 3                    # ねむり草: ねこが眠る手数

MOVES = {"うえ": (-1, 0), "した": (1, 0), "ひだり": (0, -1), "みぎ": (0, 1)}


def dist(p, q) -> int:
    return abs(p[0] - q[0]) + abs(p[1] - q[1])


def inside(p) -> bool:
    return 0 <= p[0] < SIZE and 0 <= p[1] < SIZE


class Game(GameBase):
    def reset(self, seed: int) -> None:
        super().reset(seed)
        self.hen = (3, 1)
        self.train: list[tuple[int, int]] = []   # 列の位置。0番がにわとりのすぐ後ろ
        self.train_colors: list[str] = []         # 列のひよこの色（train と同じ並び）
        self.cats: list[dict] = [{"pos": (0, 6), "sleep": 0}]
        self.chicks: dict[tuple[int, int], list] = {}  # 位置 -> [色, 残り手数]
        self.points = 0
        self.turn = 0
        self.crowd = 0
        self.crowd_timer = 0
        self.scares = SCARES if SCARE_RULE else 0
        self.grass: set[tuple[int, int]] = set()
        self.item = None                          # 庭に落ちているアイテム {"pos", "kind", "life"}
        self.bag = {k: 0 for k in ITEMS}          # 持っているアイテムの数
        self.bell = 0                             # ベルの おうち時間 のこり手数
        if GRASS_RULE:
            occ = self._occupied()
            free = [(r, c) for r in range(SIZE) for c in range(SIZE) if (r, c) not in occ]
            self.grass = set(self.rng.sample(free, N_GRASS))
        for _ in range(N_CHICKS):
            self._spawn_chick()

    # ---------- 補助 ----------
    def _occupied(self) -> set:
        occ = {self.hen, NEST, *self.train, *self.chicks, *(c["pos"] for c in self.cats)}
        if self.item is not None:
            occ.add(self.item["pos"])
        return occ

    def _spawn_chick(self) -> None:
        occ = self._occupied()
        free = [(r, c) for r in range(SIZE) for c in range(SIZE) if (r, c) not in occ]
        if not free:
            return
        p = self.rng.choice(free)
        color = self.rng.choice(COLORS) if COLOR_RULE else COLORS[0]
        life = self.rng.randint(*CHICK_LIFE) if TIMEOUT_RULE else None
        self.chicks[p] = [color, life]

    def _adjacent_cats(self) -> list[int]:
        return [i for i, c in enumerate(self.cats) if dist(c["pos"], self.hen) == 1]

    def is_home_time(self) -> bool:
        """これから打つ手が「おうち時間」か。"""
        return (HOME_TIME_RULE and self.turn % HOME_PERIOD >= HOME_START) or self.bell > 0

    def delivery_points(self) -> int:
        """いま巣に帰ったら何点入るか。"""
        k = len(self.train)
        if k == 0:
            return 0
        pts = k * k
        if COLOR_RULE:
            kinds = set(self.train_colors)
            if len(kinds) == 1 and k >= 2:
                pts *= SAME_COLOR_MULT
            elif len(kinds) == len(COLORS):
                pts += RAINBOW_BONUS
        if self.is_home_time():
            pts *= 2
        if CROWD_RULE:
            pts = pts * (CROWD_MAX + 1 - self.crowd) // (CROWD_MAX + 1)
        return pts

    def _cut_train_at(self, p) -> None:
        i = self.train.index(p)
        self.train = self.train[:i]
        self.train_colors = self.train_colors[:i]

    def _cat_can_enter(self, p, me: int) -> bool:
        if not inside(p) or p == self.hen or p == NEST or p in self.chicks:
            return False
        if self.item is not None and p == self.item["pos"]:
            return False  # ねこはアイテムのマスに入らない
        if any(j != me and c["pos"] == p for j, c in enumerate(self.cats)):
            return False
        if GRASS_RULE and p in self.grass and p in self.train:
            return False  # 草むらに隠れたひよこは見つからない
        return True

    # ---------- 共通API ----------
    def legal_actions(self) -> list[str]:
        if self.turn >= MAX_TURNS:
            return []
        blocked = set(self.train[:-1]) | {c["pos"] for c in self.cats}  # 最後尾は動くので通れる
        acts = []
        for name, (dr, dc) in MOVES.items():
            p = (self.hen[0] + dr, self.hen[1] + dc)
            if inside(p) and p not in blocked:
                acts.append(name)
        if self.scares > 0 and self._adjacent_cats():
            acts.append("おどかす")
        acts += [k for k in ITEMS if self.bag[k] > 0]
        return acts or ["まつ"]

    def step(self, action: str) -> None:
        scared = set()
        bell_running = self.bell > 0  # この手が ベルのおうち時間か（手の終わりに1減らす）
        if action in ITEMS:
            self.bag[action] -= 1
            if action == "ベル":
                self.bell = BELL_LEN
                bell_running = False
            else:  # ねむり草：この手で1減るので +1 しておく
                for c in self.cats:
                    c["sleep"] = max(c["sleep"], NAP_LEN + 1)
        elif action == "おどかす":
            self.scares -= 1
            for i in self._adjacent_cats():
                self._push_cat(i)
                scared.add(i)
        elif action != "まつ":
            self._move_hen(action)

        self._tick_chicks()
        for i in range(len(self.cats)):
            if i not in scared:
                self._move_cat(i)

        if CROWD_RULE and self.crowd > 0:
            self.crowd_timer += 1
            if self.crowd_timer >= CROWD_RECOVER:
                self.crowd -= 1
                self.crowd_timer = 0

        if bell_running:
            self.bell -= 1
        if self.item is not None:
            self.item["life"] -= 1
            if self.item["life"] <= 0:
                self.item = None

        self.turn += 1
        if MORE_CATS_RULE and self.turn in CAT_ADD_TURNS:
            self._add_cat()
        if ITEM_RULE and self.turn in ITEM_TURNS:
            self._spawn_item()

    def _spawn_item(self) -> None:
        occ = self._occupied()
        free = [(r, c) for r in range(SIZE) for c in range(SIZE)
                if (r, c) not in occ and dist((r, c), self.hen) >= 2]
        if free:
            self.item = {"pos": self.rng.choice(free), "kind": self.rng.choice(ITEMS), "life": ITEM_LIFE}

    def _move_hen(self, action: str) -> None:
        dr, dc = MOVES[action]
        old = self.hen
        new = (old[0] + dr, old[1] + dc)
        self.hen = new
        if self.item is not None and new == self.item["pos"]:
            kind = self.item["kind"]
            self.bag[kind] = min(ITEM_MAX, self.bag[kind] + 1)
            self.item = None
        if new in self.chicks:
            color, _ = self.chicks.pop(new)
            self.train = [old] + self.train
            self.train_colors = [color] + self.train_colors
            self.points += 1
            self._spawn_chick()
        elif self.train:
            self.train = [old] + self.train[:-1]
        if new == NEST and self.train:
            self.points += self.delivery_points()
            self.train = []
            self.train_colors = []
            if CROWD_RULE:
                self.crowd = min(CROWD_MAX, self.crowd + 1)
                self.crowd_timer = 0

    def _tick_chicks(self) -> None:
        if not TIMEOUT_RULE:
            return
        gone = []
        for p, info in self.chicks.items():
            info[1] -= 1
            if info[1] <= 0:
                gone.append(p)
        for p in gone:
            del self.chicks[p]
        for _ in gone:
            self._spawn_chick()

    def _push_cat(self, i: int) -> None:
        cat = self.cats[i]
        dr, dc = cat["pos"][0] - self.hen[0], cat["pos"][1] - self.hen[1]
        for _ in range(SCARE_DIST):
            p = (cat["pos"][0] + dr, cat["pos"][1] + dc)
            if not self._cat_can_enter(p, i) or p in self.train:
                break
            cat["pos"] = p

    def _move_cat(self, i: int) -> None:
        cat = self.cats[i]
        if cat["sleep"] > 0:
            cat["sleep"] -= 1
            return
        if SLEEP_RULE and self.rng.random() < SLEEP_P:
            cat["sleep"] = SLEEP_LEN
            return
        opts = []
        for dr, dc in MOVES.values():
            p = (cat["pos"][0] + dr, cat["pos"][1] + dc)
            if self._cat_can_enter(p, i):
                opts.append(p)
        if not opts:
            return
        # ねこは CHASE_P の確率で列のまん中に寄ってくる
        if self.train and self.rng.random() < CHASE_P:
            target = self.train[len(self.train) // 2]
            cat["pos"] = min(opts, key=lambda p: dist(p, target))
        else:
            cat["pos"] = self.rng.choice(opts)
        if cat["pos"] in self.train:
            self._cut_train_at(cat["pos"])

    def _add_cat(self) -> None:
        occ = self._occupied()
        free = [(r, c) for r in range(SIZE) for c in range(SIZE)
                if (r, c) not in occ and dist((r, c), self.hen) >= 3]
        if free:
            self.cats.append({"pos": self.rng.choice(free), "sleep": 0})

    def score(self) -> float:
        return self.points

    def done(self) -> bool:
        return not self.legal_actions()

    def symbol(self, p) -> str:
        """マス p の表示文字。play_hiyoko.py でも使う。"""
        if p == self.hen:
            return "N"
        for c in self.cats:
            if c["pos"] == p:
                return "z" if c["sleep"] > 0 else "X"
        if p in self.train:
            return self.train_colors[self.train.index(p)].upper()
        if p in self.chicks:
            return self.chicks[p][0]
        if p == NEST:
            return "@"
        if p in self.grass:
            return '"'
        if self.item is not None and p == self.item["pos"]:
            return "!" if self.item["kind"] == "ベル" else "*"
        return "."

    def render(self) -> str:
        rows = ["🐔 ひよこのおさんぽ"]
        for r in range(SIZE):
            rows.append(" " + " ".join(self.symbol((r, c)) for c in range(SIZE)))
        rows.append(" N=にわとり Y/W/B=ついてくるひよこ y/w/b=まいご X=ねこ z=ねむりねこ @=巣"
                    + (' "=草むら' if GRASS_RULE else "") + (" !=ベル *=ねむり草" if ITEM_RULE else ""))
        home = "  ★おうち時間（×2）" if self.is_home_time() else ""
        rows.append(f" 得点 {self.points}  つれている {len(self.train)}羽 {''.join(self.train_colors).upper()}"
                    f"  いま帰ると +{self.delivery_points()}{home}")
        info = f" 手数 {self.turn}/{MAX_TURNS}"
        if CROWD_RULE:
            info += f"  巣の混雑 {self.crowd}/{CROWD_MAX}"
        if SCARE_RULE:
            info += f"  おどかす のこり {self.scares}"
        if MORE_CATS_RULE:
            info += f"  ねこ {len(self.cats)}匹"
        if ITEM_RULE:
            info += f"  もちもの ベル{self.bag['ベル']} ねむり草{self.bag['ねむり草']}"
            if self.bell:
                info += f"（ベル あと{self.bell}手）"
        rows.append(info)
        return "\n".join(rows)
