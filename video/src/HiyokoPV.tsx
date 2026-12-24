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
  return staticFile(`clips/${clip}/${String(n).padStart(5, "0")}.png`);
};

const Title: React.FC = () => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  return (
    <AbsoluteFill style={{ background: BG, justifyContent: "center", alignItems: "center", fontFamily: FONT, color: INK }}>
      <div style={{ fontSize: 150, fontWeight: 900, transform: `scale(${pop(f, fps)})` }}>🐥 {TITLE.title}</div>
      <div style={{ fontSize: 56, marginTop: 40, opacity: interpolate(f, [12, 24], [0, 1], { extrapolateRight: "clamp" }) }}>
        {TITLE.tagline}
      </div>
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

// 2. 締め：にわとりとひよこの列が横切って、問いかけとタイトル。最後は暗くなる
const Outro: React.FC = () => {
  const f = useCurrentFrame();
  const { fps, width } = useVideoConfig();
  const len = s2f(OUTRO.seconds);
  const x = interpolate(f, [0, len], [-900, width + 100]);
  const g = pop(f, fps, 8);
  const g2 = pop(f, fps, 30);
  const fade = interpolate(f, [len - 12, len], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (
    <AbsoluteFill style={{ background: BG, fontFamily: FONT, color: INK, justifyContent: "center", alignItems: "center" }}>
      <div style={{ position: "absolute", top: 150, left: x, fontSize: 110, whiteSpace: "nowrap" }}>
        🐥🐥🐥🐥
        <span style={{ display: "inline-block", transform: "scaleX(-1)" }}>🐔</span>
      </div>
      <div style={{ fontSize: 96, fontWeight: 900, color: PINK, marginTop: 120, transform: `scale(${g})` }}>{OUTRO.question}</div>
      <div style={{ fontSize: 64, fontWeight: 900, marginTop: 50, opacity: Math.min(1, g2) }}>🐥 {TITLE.title}</div>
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
