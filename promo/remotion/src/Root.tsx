import React from "react";
import { Composition } from "remotion";
import { Promo, type PromoProps } from "./Promo";
import { FPS, TOTAL_FRAMES } from "./timing";
import { Thumbnail } from "./Thumbnail";

// Two formats from one design: 4:5 for the LinkedIn feed, and 16:9. Both show the same 1080 x 1080 stage.
export const RemotionRoot: React.FC = () => (
  <>
    <Composition
      id="Vertical1080x1350"
      component={Promo}
      durationInFrames={TOTAL_FRAMES}
      fps={FPS}
      width={1080}
      height={1350}
      defaultProps={{ reducedMotion: false, format: "vertical" } satisfies PromoProps}
    />
    <Composition
      id="Landscape1920x1080"
      component={Promo}
      durationInFrames={TOTAL_FRAMES}
      fps={FPS}
      width={1920}
      height={1080}
      defaultProps={{ reducedMotion: false, format: "landscape" } satisfies PromoProps}
    />
    <Composition id="Thumbnail1280x720" component={Thumbnail} durationInFrames={1} fps={FPS} width={1280} height={720} />
  </>
);
