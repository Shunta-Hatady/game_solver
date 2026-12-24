import { Composition } from "remotion";
import { HiyokoPV, totalFrames } from "./HiyokoPV";
import { FPS } from "./scenes";

export const Root: React.FC = () => (
  <Composition id="HiyokoPV" component={HiyokoPV} durationInFrames={totalFrames()} fps={FPS} width={1920} height={1080} />
);
