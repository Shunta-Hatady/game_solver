import { AbsoluteFill, Img, Sequence, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { CLIPS, FPS, OUTRO, PlayScene, RESULT, SCENES, Scene, TITLE, VersusScene } from "./scenes";

const FONT = '"Noto Sans CJK JP", "Noto Sans JP", sans-serif';
const BG = "#fff7e8";
const INK = "#5a3e2b";
const PINK = "#ff6b8b";
const s2f = (s: number) => Math.round(s * FPS);

export const totalFrames = () =>
  s2f(TITLE.seconds) + SCENES.reduce((a, p) => a + s2f(p.seconds), 0) + s2f(RESULT.seconds) + s2f(OUTRO.seconds);

const pop = (frame: number, fps: number, delay = 0) => spring({ frame: frame - delay, fps, config: { damping: 12 } });

// 録画の何コマ目を出すか（早送りと、最後のコマで止める）
const clipSrc = (clip: string, from: number, f: number, speed = 1) => {
  const last = (CLIPS[clip] ?? 1e9) - 1;
  const n = Math.min(last, from + Math.floor(f * speed));
  return staticFile(`frames/${clip}/${String(n).padStart(5, "0")}.jpg`);  // pack_frames.py が書き出したコマ
};

// ---- 飾り（ゲームのキャラクターの絵は public/sprites/。video/make_sprites.py で書き出す） ----
const Sprite: React.FC<{ name: string; size: number; style?: React.CSSProperties }> = ({ name, size, style }) => (
  <Img src={staticFile(`sprites/${name}.png`)} style={{ width: size, position: "absolute", ...style }} />
);

// 5まいの花びらの花（ゲームの庭の花と同じ形）
const Flower: React.FC<{ x: number; y: number; size: number; color: string }> = ({ x, y, size, color }) => (
  <svg width={size} height={size} viewBox="-10 -10 20 20" style={{ position: "absolute", left: x, top: y }}>
    {[0, 72, 144, 216, 288].map((a) => (
      <circle key={a} cx={4.2 * Math.sin((a * Math.PI) / 180)} cy={-4.2 * Math.cos((a * Math.PI) / 180)} r={3.6} fill={color} />
    ))}
    <circle r={2.4} fill="#ffcf4d" />
  </svg>
);

const FLOWER_COLORS = ["#ff9db5", "#ffffff", "#ffd166", "#a0c4ff"];
// 位置は固定（毎回同じ絵にするため、乱数は使わない）
const SKY_FLOWERS = [
  [90, 80, 46], [300, 170, 30], [1650, 90, 50], [1820, 230, 32], [1480, 40, 28], [520, 60, 26], [1240, 150, 24], [140, 330, 28], [1760, 420, 26],
];
const DOTS = [
  [220, 120, 60], [1550, 260, 80], [760, 110, 40], [1100, 60, 50], [60, 520, 70], [1860, 600, 60], [420, 380, 36], [1380, 420, 44],
];

// 庭：上は水玉と花、下は芝のマス目（ゲームと同じ色）
const Garden: React.FC = () => {
  const f = useCurrentFrame();
  const tile = 120;
  const top = 1080 - tile * 3;
  return (
    <AbsoluteFill style={{ background: BG }}>
      {DOTS.map(([x, y, r], i) => (
        <div key={i} style={{ position: "absolute", left: x, top: y + 6 * Math.sin(f / 20 + i), width: r, height: r, borderRadius: "50%", background: ["#ffe3ea", "#fff0c2", "#dff3d2", "#e4ecff"][i % 4] }} />
      ))}
      {SKY_FLOWERS.map(([x, y, sz], i) => (
        <div key={i} style={{ position: "absolute", left: 0, top: 0, transform: `rotate(${f * 0.6 + i * 40}deg)`, transformOrigin: `${x + sz / 2}px ${y + sz / 2}px` }}>
          <Flower x={x} y={y} size={sz} color={FLOWER_COLORS[i % 4]} />
        </div>
      ))}
      {Array.from({ length: 3 * 16 }, (_, k) => {
        const r = Math.floor(k / 16), c = k % 16;
        return (
          <div key={k} style={{ position: "absolute", left: c * tile + 4, top: top + r * tile + 4, width: tile - 8, height: tile - 8, borderRadius: 18, background: (r + c) % 2 ? "#bce3a2" : "#c8eab0" }} />
        );
      })}
      {[[60, 0], [330, 1], [700, 2], [1010, 3], [1290, 0], [1590, 1], [1830, 2], [180, 2], [880, 1], [1460, 3]].map(([x, ci], i) => (
        <Flower key={i} x={x} y={top + [40, 150, 270][i % 3]} size={28} color={FLOWER_COLORS[ci]} />
      ))}
    </AbsoluteFill>
  );
};

// にわとりを先頭に、ひよこが一列でついて歩く（ゲームの列と同じ）。x は先頭の位置
const Train: React.FC<{ x: number; y: number; cat?: boolean }> = ({ x, y, cat }) => {
  const f = useCurrentFrame();
  const chicks = ["y", "w", "b", "y", "w"];
  const hop = (i: number) => -Math.abs(Math.sin((f + i * 5) / 4)) * 14;
  return (
    <>
      <Sprite name="hen_r" size={190} style={{ left: x, top: y - 40 + hop(0) }} />
      {chicks.map((c, i) => (
        <Sprite key={i} name={`chick_${c}_r`} size={130} style={{ left: x - 120 - i * 115, top: y + hop(i + 1) }} />
      ))}
      {cat && <Sprite name="cat" size={190} style={{ left: x - 120 - chicks.length * 115 - 140, top: y - 45 + hop(9) * 0.6 }} />}
    </>
  );
};

const ChickIcon: React.FC<{ size: number }> = ({ size }) => {
  const f = useCurrentFrame();
  return (
    <Img src={staticFile("sprites/chick_y_r.png")}
      style={{ width: size, verticalAlign: "middle", marginRight: size * 0.1, transform: `translateY(${-Math.abs(Math.sin(f / 6)) * size * 0.12}px) rotate(${Math.sin(f / 6) * 6}deg)` }} />
  );
};

const Title: React.FC = () => {
  const f = useCurrentFrame();
  const { fps, width } = useVideoConfig();
  const len = s2f(TITLE.seconds);
  return (
    <AbsoluteFill style={{ fontFamily: FONT, color: INK }}>
      <Garden />
      <Sprite name="nest" size={300} style={{ left: 1540, top: 650 }} />
      <Train x={interpolate(f, [0, len], [-100, width * 0.62])} y={680} cat />
      <AbsoluteFill style={{ justifyContent: "center", alignItems: "center", paddingBottom: 380 }}>
        <div style={{ fontSize: 150, fontWeight: 900, transform: `scale(${pop(f, fps)})`, whiteSpace: "nowrap", textShadow: "0 6px 0 #fff, 0 10px 24px #0001" }}>
          <ChickIcon size={170} />
          {TITLE.title}
        </div>
        <div style={{ fontSize: 56, marginTop: 30, background: "#ffffffcc", borderRadius: 40, padding: "10px 40px", opacity: interpolate(f, [12, 24], [0, 1], { extrapolateRight: "clamp" }) }}>
          {TITLE.tagline}
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

const Play: React.FC<{ p: PlayScene }> = ({ p }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const g = pop(f, fps);
  const g2 = pop(f, fps, 18);
  return (
    <AbsoluteFill style={{ background: BG, fontFamily: FONT, color: INK, flexDirection: "row", alignItems: "center" }}>
      <Img src={clipSrc(p.clip, p.from, f, p.speed)} style={{ height: 960, marginLeft: 40, flexShrink: 0, borderRadius: 24, boxShadow: "0 8px 30px #0002" }} />
      <div style={{ flex: 1, padding: "0 30px", textAlign: "center" }}>
        <div style={{ fontSize: 68, fontWeight: 900, lineHeight: 1.35, color: PINK, whiteSpace: "pre-line", transform: `translateX(${(1 - g) * 200}px)`, opacity: Math.min(1, g) }}>
          {p.caption}
        </div>
        {p.sub && (
          <div style={{ fontSize: 46, marginTop: 30, lineHeight: 1.45, whiteSpace: "pre-line", transform: `translateX(${(1 - g2) * 200}px)`, opacity: Math.min(1, g2) }}>
            {p.sub}
          </div>
        )}
      </div>
    </AbsoluteFill>
  );
};

const Versus: React.FC<{ v: VersusScene }> = ({ v }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const side = (c: { clip: string; label: string }, color: string) => (
    <div style={{ display: "flex", flexDirection: "column", alignItems: "center" }}>
      <div style={{ fontSize: 52, fontWeight: 900, color, marginBottom: 16 }}>{c.label}</div>
      <Img src={clipSrc(c.clip, v.from, f, v.speed)} style={{ width: 880, borderRadius: 20, boxShadow: "0 8px 30px #0002" }} />
    </div>
  );
  return (
    <AbsoluteFill style={{ background: BG, fontFamily: FONT, color: INK, alignItems: "center" }}>
      <div style={{ fontSize: 72, fontWeight: 900, marginTop: 50, color: PINK, transform: `scale(${pop(f, fps)})` }}>{v.caption}</div>
      <div style={{ display: "flex", gap: 60, marginTop: 40 }}>
        {side(v.left, "#c9971a")}
        {side(v.right, PINK)}
      </div>
      {v.speed && v.speed > 1 && <div style={{ position: "absolute", bottom: 30, right: 50, fontSize: 36, opacity: 0.6 }}>▶▶ {v.speed}倍速</div>}
    </AbsoluteFill>
  );
};

const Result: React.FC = () => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const max = Math.max(...RESULT.bars.map((b) => b.score));
  return (
    <AbsoluteFill style={{ background: BG, fontFamily: FONT, color: INK, padding: "80px 140px" }}>
      <div style={{ fontSize: 96, fontWeight: 900, color: PINK, transform: `scale(${pop(f, fps)})`, transformOrigin: "left" }}>{RESULT.title}</div>
      <div style={{ marginTop: 60 }}>
        {RESULT.bars.map((b, i) => {
          const g = pop(f, fps, 10 + i * 10);
          return (
            <div key={b.file} style={{ display: "flex", alignItems: "center", margin: "36px 0" }}>
              <div style={{ width: 620, flexShrink: 0, fontSize: 44, whiteSpace: "nowrap" }}>
                {b.name}
                <div style={{ fontSize: 28, opacity: 0.6 }}>{b.file}</div>
              </div>
              <div style={{ height: 90, flexShrink: 0, width: (b.score / max) * 780 * g, background: ["#ffd166", "#4cc9f0", PINK][i], borderRadius: 16 }} />
              <div style={{ fontSize: 64, fontWeight: 900, marginLeft: 24, opacity: Math.min(1, g), whiteSpace: "nowrap" }}>{(b.score * g).toFixed(0)}点</div>
            </div>
          );
        })}
      </div>
      <div style={{ fontSize: 34, opacity: 0.6 }}>{RESULT.note}</div>
    </AbsoluteFill>
  );
};

// 締め：庭をにわとりとひよこの列が横切って、問いかけとタイトル。最後は暗くなる
const Outro: React.FC = () => {
  const f = useCurrentFrame();
  const { fps, width } = useVideoConfig();
  const len = s2f(OUTRO.seconds);
  const g = pop(f, fps, 6);
  const g2 = pop(f, fps, 24);
  const fade = interpolate(f, [len - 12, len], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (
    <AbsoluteFill style={{ fontFamily: FONT, color: INK }}>
      <Garden />
      <Sprite name="bell" size={190} style={{ left: 110, top: 90 + Math.sin(f / 7) * 12, transform: `rotate(${Math.sin(f / 4) * 12}deg)` }} />
      <Sprite name="nap" size={190} style={{ left: 1620, top: 80 + Math.cos(f / 7) * 12 }} />
      <Sprite name="chick_w_r" size={150} style={{ left: 170, top: 400 - Math.abs(Math.sin(f / 5)) * 30 }} />
      <Sprite name="chick_b_l" size={150} style={{ left: 1600, top: 400 - Math.abs(Math.sin(f / 5 + 1)) * 30 }} />
      <Train x={interpolate(f, [0, len], [-150, width + 750])} y={680} />
      <AbsoluteFill style={{ justifyContent: "center", alignItems: "center", paddingBottom: 380 }}>
        <div style={{ fontSize: 110, fontWeight: 900, color: PINK, transform: `scale(${g})`, textShadow: "0 6px 0 #fff, 0 10px 24px #0001" }}>{OUTRO.question}</div>
        <div style={{ fontSize: 72, fontWeight: 900, marginTop: 40, opacity: Math.min(1, g2), whiteSpace: "nowrap" }}>
          <ChickIcon size={90} />
          {TITLE.title}
        </div>
      </AbsoluteFill>
      <AbsoluteFill style={{ background: "#000", opacity: fade }} />
    </AbsoluteFill>
  );
};

const renderScene = (s: Scene) => (s.kind === "play" ? <Play p={s} /> : <Versus v={s} />);

export const HiyokoPV: React.FC = () => {
  let t = 0;
  const seq = (len: number, el: React.ReactNode, key: string) => {
    const s = (
      <Sequence key={key} from={t} durationInFrames={len}>
        {el}
      </Sequence>
    );
    t += len;
    return s;
  };
  return (
    <AbsoluteFill>
      {seq(s2f(TITLE.seconds), <Title />, "title")}
      {SCENES.map((s, i) => seq(s2f(s.seconds), renderScene(s), `scene${i}`))}
      {seq(s2f(RESULT.seconds), <Result />, "result")}
      {seq(s2f(OUTRO.seconds), <Outro />, "outro")}
    </AbsoluteFill>
  );
};
