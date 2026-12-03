"""試作D「ペンギンのおすしやさん」（見えている未来 × 締め切りの割り振り）

回転レーンに皿が流れてくる（先頭から6皿先まで見える）。先頭の皿を、3羽のペンギンのお客の誰かにあげるか、見送る。
お客は欲しいおすしの注文（2〜4皿）と、待てる手数を持つ。注文が全部そろうと 注文数の2乗×5点＋残りの待ち手数。
待ち手数が0になったお客は怒って帰り、ハートが1つ減る（3つで終わり）。皿80枚で終わり。注文に入っている皿をあげると1点。

狙い: あげると1点入るので、直後の得点だけを見ると近いお客に手当たりしだいにあげる。
先の皿が見えているので、「どのお客を優先して完成させるか」「誰を見捨てるか」を計画できる人ほど強い。
"""
from api import GameBase

TYPES = "またえい"  # まぐろ・たまご・えび・いくら
LANE = 6
N_SEATS = 3
N_PLATES = 80
HEARTS = 3


class Game(GameBase):
    def reset(self, seed: int) -> None:
        super().reset(seed)
        self.lane = [self.rng.choice(TYPES) for _ in range(LANE)]
        self.seats = [self._new_customer() for _ in range(N_SEATS)]
        self.points = 0
        self.hearts = HEARTS
        self.used = 0

    def _new_customer(self) -> dict:
        n = self.rng.choice([2, 2, 3, 3, 4])
        order = sorted(self.rng.choice(TYPES) for _ in range(n))
        return {"want": order, "size": n, "wait": 6 + 3 * n}

    def legal_actions(self) -> list[str]:
        if self.used >= N_PLATES or self.hearts <= 0:
            return []
        front = self.lane[0]
        acts = [f"あげる{i}" for i, s in enumerate(self.seats) if front in s["want"]]
        acts.append("みおくる")
        return acts

    def step(self, action: str) -> None:
        plate = self.lane.pop(0)
        self.lane.append(self.rng.choice(TYPES))
        self.used += 1
        if action.startswith("あげる"):
            i = int(action[-1])
            s = self.seats[i]
            s["want"].remove(plate)
            self.points += 1
            if not s["want"]:
                self.points += s["size"] ** 2 * 5 + s["wait"]
                self.seats[i] = self._new_customer()
        for i, s in enumerate(self.seats):
            s["wait"] -= 1
            if s["wait"] <= 0:
                self.hearts -= 1
                self.seats[i] = self._new_customer()

    def score(self) -> float:
        return self.points

    def done(self) -> bool:
        return not self.legal_actions()

    def render(self) -> str:
        rows = ["🐧 ペンギンのおすしやさん  (ま=まぐろ た=たまご え=えび い=いくら)"]
        rows.append(" レーン: [" + self.lane[0] + "] " + " ".join(self.lane[1:]) + "  ← 左が先頭")
        for i, s in enumerate(self.seats):
            rows.append(f" お客{i}: ほしい {''.join(s['want']):<4}  あと {s['wait']:>2} 手で帰る")
        rows.append(f" 得点 {self.points}  ハート {'♥' * self.hearts}  のこり {N_PLATES - self.used} 皿")
        return "\n".join(rows)
