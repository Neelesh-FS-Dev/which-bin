// The three flows in the live beat. They mirror the repo's Maestro specs (mobile/e2e/maestro/*.yaml):
//   A. first run and search: "tin" -> "Green recycling bin" -> "Tins, cans and cartons" -> "Before you put it in"
//   B. offline search: network off, the same search still answers, with the offline banner
//   C. unknown item: "xyzzy" -> "We don't know this one yet" -> "Tell us about it" (no bin is shown)
// Every step is a real interaction through cursor.tap / keyboard / wheel. Nothing is faked on screen.
// Pacing: flow B starts when flow A ends, and flow C starts 4.6 s after flow B. The measured starts are written to
// raw/live-meta.json, and promo/build/timeline.py places the narration from them.

// Native controls are buttons; the web build renders the same controls as links (Expo Router <Link>).
// Match either role, so the same steps run on the native app and on the web stand-in.
const control = (page, name) => page.getByRole("button", { name }).or(page.getByRole("link", { name }));

// rel() counts seconds from the trim mark, which is the start of the trimmed clip.
export async function runFlows({ page, context, cursor, markTrim, rel, recordFlow, targetS }) {
  // Offline means the API cannot be reached, as in the Maestro spec (which stops the API). On the web stand-in,
  // setOffline alone is not enough: Chrome's HTTP cache answers a repeat search from the earlier online response
  // (the API sends max-age=60), so the app never sees a network failure. So API calls are routed here:
  // online they pass through with no-store, offline they fail like a dead connection.
  let apiDown = false;
  await page.route("**/v1/**", async (route) => {
    if (apiDown) return route.abort("internetdisconnected");
    const response = await route.fetch();
    await route.fulfill({ response, headers: { ...response.headers(), "cache-control": "no-store" } });
  });
  // Setup, before the trim mark: reach the home screen. Choosing the council is the app's own first-run step.
  await page.waitForFunction(() => document.body && document.body.innerText.length > 0, null, { timeout: 30000 });
  // Wait for whichever first screen renders: onboarding ("Find out which bin") or home ("Which bin?").
  // A web bundle can still be rendering when the body first has text, so checking once is not enough.
  await page.getByText(/Find out which bin|Which bin\?/).first().waitFor({ timeout: 30000 });
  if (await page.getByText("Find out which bin").first().isVisible().catch(() => false)) {
    await cursor.tap(control(page, "Choose Guildford Borough Council"), "choose council");
  }
  await page.getByText("Which bin?").first().waitFor({ timeout: 30000 });

  // Flow A starts here. The clip is trimmed to this moment.
  markTrim();
  recordFlow("A", rel());
  await cursor.pause(600);
  await cursor.tap(control(page, "Search for an item"), "open search");
  const input = page.getByRole("textbox", { name: /Search for an item/ });
  await input.first().waitFor({ timeout: 15000 });
  await cursor.tap(input, "search box");
  await page.keyboard.type("tin", { delay: 160 });
  await page.keyboard.press("Enter");
  await page.getByText("Green recycling bin").first().waitFor({ timeout: 15000 });
  await cursor.pause(600);
  await cursor.tap(control(page, /Tins, cans and cartons/), "open tins result");
  await page.getByText("Before you put it in").first().waitFor({ timeout: 15000 });
  await cursor.pause(500);
  await cursor.moveTo({ x: 195, y: 560 }, 500, 900);
  await page.mouse.wheel(0, 320);
  await page.getByText(/Checked on/).first().waitFor({ timeout: 15000 });
  await cursor.pause(700);
  await page.goBack();
  await input.first().waitFor({ timeout: 15000 });

  // Flow B starts as soon as flow A has finished. Its start is measured, not gated.
  const bStart = rel();
  recordFlow("B", bStart);
  apiDown = true;
  await context.setOffline(true);
  await cursor.pause(500);
  await cursor.tap(input, "search box (offline)");
  await page.keyboard.press("ControlOrMeta+A");
  await page.keyboard.type("tin", { delay: 160 });
  await page.keyboard.press("Enter");
  await page.getByText(/You.re offline/).first().waitFor({ timeout: 15000 });
  await page.getByText("Green recycling bin").first().waitFor({ timeout: 15000 });
  await cursor.pause(1100);

  // Flow C starts 4.6 s after flow B. B's narration is 3.9 s, plus 0.3 s before and after, so it needs 4.5 s of clip.
  await waitUntil(rel, bStart + 4.6);
  recordFlow("C", rel());
  // Flow C is the unknown-item case, not an offline one. Reconnect here, so "Tell us about it" can load its form.
  apiDown = false;
  await context.setOffline(false);
  await cursor.tap(input, "search box (unknown)");
  await page.keyboard.press("ControlOrMeta+A");
  await page.keyboard.type("xyzzy", { delay: 160 });
  await page.keyboard.press("Enter");
  await page.getByText("We don't know this one yet").first().waitFor({ timeout: 15000 });
  await cursor.pause(800);
  await cursor.tap(control(page, "Tell us about it"), "tell us about it");
  await page.getByText("Report a problem").first().waitFor({ timeout: 15000 }).catch(() => {});
  await waitUntil(rel, targetS);
}

async function waitUntil(rel, s) {
  while (rel() < s) {
    await new Promise((r) => setTimeout(r, 50));
  }
}
