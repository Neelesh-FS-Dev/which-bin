// Cursor helpers for the promo capture. Every pointer move is a real page.mouse.move with small steps,
// along a curved path with ease-in-out timing, so the cursor never jumps. Clicks come after a 150 ms hover.
// Every move and click is logged with its time, in seconds from the start of the capture.

const ease = (p) => (p < 0.5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2);
const r1 = (n) => Math.round(n * 10) / 10;
const r3 = (n) => Math.round(n * 1000) / 1000;
const sleep = (ms) => new Promise((res) => setTimeout(res, ms));

export function createCursor(page, clock) {
  const events = [];
  let pos = { x: 195, y: 422 }; // start near the centre of the 390 x 844 viewport
  const now = () => r3(clock());

  async function setOverlay(x, y) {
    await page.evaluate(([px, py]) => window.__pcMove && window.__pcMove(px, py), [x, y]);
  }

  // Move along a quadratic Bezier with a random bow. Step size stays at or under about 10 px.
  async function moveTo(target, minMs = 380, maxMs = 1100) {
    const from = { ...pos };
    const dx = target.x - from.x;
    const dy = target.y - from.y;
    const dist = Math.hypot(dx, dy);
    if (dist < 1) return;
    const nx = -dy / dist;
    const ny = dx / dist;
    const bow = (0.08 + Math.random() * 0.14) * dist * (Math.random() < 0.5 ? -1 : 1);
    const cx = (from.x + target.x) / 2 + nx * bow;
    const cy = (from.y + target.y) / 2 + ny * bow;
    const durMs = Math.min(maxMs, Math.max(minMs, 300 + dist * 1.1));
    const steps = Math.max(12, Math.ceil(dist / 9), Math.round(durMs / 16));
    const stepMs = durMs / steps;
    for (let i = 1; i <= steps; i++) {
      const p = ease(i / steps);
      const x = (1 - p) * (1 - p) * from.x + 2 * (1 - p) * p * cx + p * p * target.x;
      const y = (1 - p) * (1 - p) * from.y + 2 * (1 - p) * p * cy + p * p * target.y;
      await page.mouse.move(x, y);
      await setOverlay(x, y);
      events.push({ t: now(), type: "move", x: r1(x), y: r1(y) });
      pos = { x, y };
      await sleep(stepMs);
    }
    pos = { ...target };
  }

  // Find the element, move to its centre, hover 150 ms, then click with a real mouse press.
  async function tap(locator, label) {
    await locator.first().waitFor({ state: "visible", timeout: 20000 });
    await locator.first().scrollIntoViewIfNeeded();
    const box = await locator.first().boundingBox();
    if (!box) throw new Error(`no bounding box for ${label}`);
    const target = { x: box.x + box.width / 2, y: box.y + box.height / 2 };
    await moveTo(target);
    await sleep(150); // hover before the click
    await setOverlay(target.x, target.y);
    await page.evaluate(() => window.__pcDown && window.__pcDown());
    const t = now();
    await page.mouse.down();
    await page.mouse.up();
    events.push({ t, type: "click", x: r1(target.x), y: r1(target.y), label, rect: { x: r1(box.x), y: r1(box.y), w: r1(box.width), h: r1(box.height) } });
    await page.evaluate(() => window.__pcUp && window.__pcUp());
  }

  async function pause(ms) {
    await sleep(ms);
  }

  return { events, tap, pause, moveTo, now, get pos() { return pos; } };
}

// Overlay script, injected before the app loads. It is the cursor that appears in the raw clip.
export const OVERLAY_INIT = `
(() => {
  const el = document.createElement('div');
  el.id = '__pc';
  el.style.cssText = 'position:fixed;left:195px;top:422px;width:26px;height:26px;pointer-events:none;z-index:2147483647;transform:translate(-3px,-2px);transition:transform 90ms ease-out;';
  el.innerHTML = '<svg width="26" height="26" viewBox="0 0 24 24"><path d="M3 2 L3 19 L8 14.5 L11.2 21.5 L14 20.2 L10.9 13.4 L17.5 13.4 Z" fill="#fff" stroke="#14201B" stroke-width="1.4" stroke-linejoin="round"/></svg>';
  const attach = () => document.documentElement.appendChild(el);
  if (document.documentElement) attach(); else document.addEventListener('DOMContentLoaded', attach);
  window.__pcMove = (x, y) => { el.style.left = x + 'px'; el.style.top = y + 'px'; };
  window.__pcDown = () => { el.style.transform = 'translate(-3px,-2px) scale(0.86)'; };
  window.__pcUp = () => { el.style.transform = 'translate(-3px,-2px) scale(1)'; };
})();
`;
