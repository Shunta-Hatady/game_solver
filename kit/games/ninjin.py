"""試作C「うさぎのにんじんばたけ」（育成 × 収穫のタイミング × 種の経済）

4x4 の畑。1手に1つ、種をまく（種1つ使う）・収穫する・まつ、のどれかをする。
毎手、にんじんは半分の確率で1段育つ（段1〜4）。段4のにんじんは毎手 1/3 の確率でしおれる（0点）。
収穫の点は 段1:1 段2:3 段3:6 段4:10、もらえる種は 段1:0 段2:1 段3:2 段4:2。40手で終わり。

狙い: 収穫すればすぐ点が入るので、直後の得点だけを見ると段1で抜いてしまい、種が尽きる。
育てるほど点と種は増えるが、しおれる危険も増える。種を増やして畑を広げる「投資」の時期の見極めがかぎ。
"""
from api import GameBase

SIZE = 4
MAX_TURNS = 40
START_SEEDS = 3
GROW_P = 0.5
WILT_P = 1 / 3
WILTED = 5
POINTS = {1: 1, 2: 3, 3: 6, 4: 10, WILTED: 0}
SEEDS_BACK = {1: 0, 2: 1, 3: 2, 4: 2, WILTED: 0}


class Game(GameBase):
    def reset(self, seed: int) -> None:
        super().reset(seed)
        self.field = [[0] * SIZE for _ in range(SIZE)]  # 0=空き 1〜4=段 5=しおれ
        self.seeds = START_SEEDS
        self.points = 0
        self.turn = 0

    def legal_actions(self) -> list[str]:
        if self.turn >= MAX_TURNS:
            return []
        acts = ["まつ"]
        for r in range(SIZE):
            for c in range(SIZE):
                v = self.field[r][c]
                if v == 0 and self.seeds > 0:
                    acts.append(f"まく{r}{c}")
                elif v > 0:
                    acts.append(f"ぬく{r}{c}")
        return acts

    def step(self, action: str) -> None:
        if action != "まつ":
            r, c = int(action[-2]), int(action[-1])
            if action.startswith("まく"):
                self.field[r][c] = 1
                self.seeds -= 1
            else:
                v = self.field[r][c]
                self.points += POINTS[v]
                self.seeds += SEEDS_BACK[v]
                self.field[r][c] = 0
        self._grow()
        self.turn += 1

    def _grow(self) -> None:
        for r in range(SIZE):
            for c in range(SIZE):
                v = self.field[r][c]
                if v == 4:
                    if self.rng.random() < WILT_P:
                        self.field[r][c] = WILTED
                elif 1 <= v <= 3 and self.rng.random() < GROW_P:
                    self.field[r][c] = v + 1

    def score(self) -> float:
        return self.points

    def done(self) -> bool:
        return not self.legal_actions()

    def render(self) -> str:
        sym = {0: ".", 1: "1", 2: "2", 3: "3", 4: "4", WILTED: "x"}
        rows = ["🐰 うさぎのにんじんばたけ  (数字=育ち具合 x=しおれ)", "    " + " ".join(str(c) for c in range(SIZE))]
        for r in range(SIZE):
            rows.append(f" {r}  " + " ".join(sym[v] for v in self.field[r]))
        rows.append(f" 得点 {self.points}  種 {self.seeds}  手数 {self.turn}/{MAX_TURNS}")
        return "\n".join(rows)
