"""試作A「くまのはちみつびん」（詰め込み × 溜めて伸ばす）

はちみつのしずく（量1〜4、味4種）が1つずつ落ちてくる。3つのびん（容量10）のどれかに入れるか、捨てる。
びんはいつでも「ふた」をして出荷でき、量の2乗点。中身が1種類の味だけなら2倍。
捨てるとハートが1つ減る（3つで終わり）。しずく60個を使い切るか、ハートが0で終わり。

狙い: 出荷すればすぐ点が入るので、直後の得点だけを見るとすぐ出荷してしまう（小さいびんばかり）。
2乗なので満タンまで待つほうが強いが、味4種に対してびんは3つしかなく、待つと詰まって捨てることになる。
"""
from api import GameBase

N_JARS = 3
CAPACITY = 10
N_DROPS = 60
HEARTS = 3
FLAVORS = "れさみく"  # れんげ・さくら・みかん・くり
SIZE_WEIGHTS = {1: 3, 2: 3, 3: 2, 4: 1}


class Game(GameBase):
    def reset(self, seed: int) -> None:
        super().reset(seed)
        self.jars: list[list[tuple[str, int]]] = [[] for _ in range(N_JARS)]
        self.points = 0
        self.hearts = HEARTS
        self.used = 0
        self.drop = self._draw()
        self.next_drop = self._draw()

    def _draw(self) -> tuple[str, int]:
        size = self.rng.choices(list(SIZE_WEIGHTS), weights=list(SIZE_WEIGHTS.values()))[0]
        return (self.rng.choice(FLAVORS), size)

    def _fill(self, i: int) -> int:
        return sum(s for _, s in self.jars[i])

    def legal_actions(self) -> list[str]:
        if self.used >= N_DROPS or self.hearts <= 0:
            return []
        acts = [f"いれる{i}" for i in range(N_JARS) if self._fill(i) + self.drop[1] <= CAPACITY]
        acts += [f"ふた{i}" for i in range(N_JARS) if self.jars[i]]
        acts.append("すてる")
        return acts

    def step(self, action: str) -> None:
        if action == "すてる":
            self.hearts -= 1
            self._next()
        elif action.startswith("いれる"):
            self.jars[int(action[-1])].append(self.drop)
            self._next()
        else:  # ふた
            i = int(action[-1])
            fill = self._fill(i)
            mult = 2 if len({f for f, _ in self.jars[i]}) == 1 else 1
            self.points += fill * fill * mult
            self.jars[i] = []

    def _next(self) -> None:
        self.used += 1
        self.drop, self.next_drop = self.next_drop, self._draw()

    def score(self) -> float:
        return self.points

    def done(self) -> bool:
        return not self.legal_actions()

    def render(self) -> str:
        rows = ["🐻 くまのはちみつびん"]
        for i, jar in enumerate(self.jars):
            body = "".join(f * s for f, s in jar)
            rows.append(f" びん{i} [{body:<{CAPACITY}}] {self._fill(i):>2}/{CAPACITY}")
        f, s = self.drop
        nf, ns = self.next_drop
        rows.append(f" いまのしずく: {f * s}   つぎ: {nf * ns}")
        rows.append(f" 得点 {self.points}  ハート {'♥' * self.hearts}  のこり {N_DROPS - self.used} しずく")
        return "\n".join(rows)
