// Inter (SIL OFL 1.1, via @fontsource/inter 5.3.0). Listed in promo/credits.txt.
// Loaded here, once, for the whole render. The render waits until all three weights are ready,
// so no frame is captured in the fallback font. If a weight fails to load, the render stops with an error.
import "@fontsource/inter/400.css";
import "@fontsource/inter/600.css";
import "@fontsource/inter/700.css";
import { cancelRender, continueRender, delayRender } from "remotion";

const handle = delayRender("Loading Inter (400, 600, 700)");
Promise.all([
  document.fonts.load('400 40px "Inter"'),
  document.fonts.load('600 40px "Inter"'),
  document.fonts.load('700 40px "Inter"'),
])
  .then((faces) => {
    const missing = faces.filter((f) => f.length === 0).length;
    if (missing > 0) {
      cancelRender(new Error(`Inter: ${missing} weight(s) matched no font face`));
      return;
    }
    if (!document.fonts.check('700 40px "Inter"')) {
      cancelRender(new Error("Inter 700 is not available after loading"));
      return;
    }
    continueRender(handle);
  })
  .catch((err) => cancelRender(err));
