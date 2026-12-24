import { AbsoluteFill, Img, Sequence, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { FPS, PLAY, PlayScene, RESULT, TITLE } from "./scenes";

const FONT = '"Noto Sans CJK JP", "Noto Sans JP", sans-serif';
const BG = "#fff7e8";
const INK = "#5a3e2b";
const PINK = "#ff6b8b";
const s2f = (s: number) => Math.round(s * FPS);

export const totalFrames = () => s2f(TITLE.seconds) + PLAY.reduce((a, p) => a + s2f(p.seconds), 0) + s2f(RESULT.seconds);

const pop = (frame: number, fps: number, delay = 0) => spring({ frame: frame - delay, fps, config: { damping: 12 } });

const Title: React.FC = () => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  return (
    <AbsoluteFill style={{ background: BG, justifyContent: "center", alignItems: "center", fontFamily: FONT, color: INK }}>
      <div style={{ fontSize: 150, fontWeight: 900, transform: `scale(${pop(f, fps)})` }}>🐔 {TITLE.title}</div>
      <div style={{ fontSize: 56, marginTop: 40, opacity: interpolate(f, [15, 30], [0, 1], { extrapolateRight: "clamp" }) }}>
        {TITLE.tagline}
      </div>
    </AbsoluteFill>
  );
};

const Play: React.FC<{ p: PlayScene }> = ({ p }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const n = String(p.from + f).padStart(5, "0");
  return (
    <AbsoluteFill style={{ background: BG, fontFamily: FONT, color: INK, flexDirection: "row", alignItems: "center" }}>
      <Img src={staticFile(`clips/${p.clip}/${n}.png`)} style={{ height: 940, marginLeft: 40, borderRadius: 24, boxShadow: "0 8px 30px #0002" }} />
      <div style={{ flex: 1, padding: "0 50px", transform: `translateX(${(1 - pop(f, fps)) * 200}px)`, opacity: pop(f, fps) }}>
        <div style={{ fontSize: 72, fontWeight: 900, lineHeight: 1.3, color: PINK }}>{p.caption}</div>
        {p.sub && <div style={{ fontSize: 46, marginTop: 30, lineHeight: 1.4 }}>{p.sub}</div>}
      </div>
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
          const g = pop(f, fps, 15 + i * 12);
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

export const HiyokoPV: React.FC = () => {
  let t = 0;
  const seq = (len: number, el: React.ReactNode, key: string) => {
    const s = <Sequence key={key} from={t} durationInFrames={len}>{el}</Sequence>;
    t += len;
    return s;
  };
  return (
    <AbsoluteFill>
      {seq(s2f(TITLE.seconds), <Title />, "title")}
      {PLAY.map((p, i) => seq(s2f(p.seconds), <Play p={p} />, `play${i}`))}
      {seq(s2f(RESULT.seconds), <Result />, "result")}
    </AbsoluteFill>
  );
};
