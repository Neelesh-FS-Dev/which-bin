# promo/

A 40-second promo for Which Bin: a 4:5 video (LinkedIn feed) and a 16:9 video, with English neural narration, captions and a music bed. Built from the repo's own facts. See `storyboard.md` and `facts.json`.

## Status

Checked 2026-12-05.

| Part | State |
|---|---|
| Storyboard, script, facts, captions, credits, LinkedIn draft | Done. In `outputs/` and at the top of this folder. |
| Narration (edge-tts, en-US-AndrewMultilingualNeural, rate -5%) | Done, then the audio was deleted in the cleanup. Re-run `build/tts.py` to regenerate it. Microsoft's terms for commercial use of this voice are **not verified** (see `credits.txt`). |
| Captions | Done (`outputs/captions.srt`, `outputs/captions.vtt`). 8 cues, 4.8 to 16.0 characters per second. |
| Sound effects | Sourced (Freesound CC0 via Openverse). The WAVs were deleted in the cleanup; `sfx/sources.json` holds every URL and licence, and `build/sfx_prepare.py` re-downloads them. **Never auditioned by ear.** |
| Music bed | Sourced ("Local Forecast", Kevin MacLeod, CC BY 4.0). The MP3 was deleted in the cleanup; the URL and credit line are in `credits.txt`. **Never auditioned by ear.** |
| Mix | Was 40.00 s, -17.6 LUFS integrated, true peak -1.4 dBFS. Levels and timing only; nobody has listened to it. |
| Facts check | Passes. 28 claims mapped to 24 facts; every repo `path:line` source resolves (`build/facts_check.py`). |
| Motion design (Remotion) | Done for all beats. Known issue: a faint encoder fringe at the 16:9 whip-pan cuts (about 3 frames per cut). Not removed. |
| Video files | `outputs/INTERNAL-REVIEW-NOT-FOR-PUBLICATION-1080x1350.mp4` and `-1920x1080.mp4`, 40.00 s each. **Not in git, and not publishable:** no live URL, and B2 is open. The end card shows a placeholder where the app link belongs. |
| Final renders | **Blocked** on two things: (1) a live URL for the recording and the app link (`links.json` `appUrl`); (2) the B2 decision. `build/render.py` refuses to run without the app link. |
| Publishing the live demo and CTA | **Blocked (B2).** The live beat shows Guildford rule results, and Guildford rules are not cleared for publication (`facts.json` F21, `docs/licensing.md`). |

## What this folder does and does not hold

Committed: the pipeline (`build/`, `recorder/`, `remotion/src`), the source of truth (`script.json`, `facts.json`, `links.json`), the documents (`storyboard.md`, `credits.txt`, `outputs/*.srt`, `outputs/*.vtt`, `outputs/linkedin-post.txt`), and the provenance files (`sfx/sources.json`).

Not committed, deleted in the 2026-12-05 cleanup, and regenerable: `audio/` (narration, music, mix), `sfx/*.wav`, `.venv/`, `node_modules/`, `build/web/` (the Expo web export), `outputs/_work/` (the stand-in recording), and `archive/` (the earlier Hinglish cut). The two MP4s are still on disk but are git-ignored.

## Rebuild from nothing

```bash
python3 -m venv promo/.venv && promo/.venv/bin/pip install edge-tts numpy pillow
cd promo/remotion && npm install && cd ../recorder && npm install && npx playwright install chromium

promo/.venv/bin/python promo/build/tts.py          # narration, from script.json
promo/.venv/bin/python promo/build/sfx_prepare.py  # re-download the CC0 effects
# the music bed: download the URL in credits.txt to promo/audio/music/local-forecast.mp3
python3 promo/build/facts_check.py                 # every claim maps to a fact

cd promo/recorder && LIVE_WEB_URL="https://..." node record.mjs   # needs a live URL
python3 promo/build/render.py                      # refuses until links.json appUrl is set
```

`build/timeline.py` writes `build/timeline.json` from the measured narration and the measured flow starts. `build/mix.py`, `build/captions.py` and `build/sync_remotion.py` all read that timeline, so the audio, captions and picture cannot drift apart. `build/render.py` runs the chain and refuses to render if the timeline reports problems.

## Local stand-in (review only)

Used to check the pipeline when no live URL exists. It is not the live app, and nothing from it may be published as the live demo.

`promo/build/stand_in.sh` does the backend and server steps:

1. `stand_in.sh setup`: creates the throwaway database `whichbin_promo`, migrates, loads the items, and imports the Guildford rules as pending.
2. `stand_in.sh approve "Reviewer Name"`: approves the `metal-can` rule (the "tin" answer) as a named reviewer, then publishes the region locally with the development-only flag. It refuses `seed-import`, because the repo requires two-person review. The name must be a real reviewer who has checked the rule.
3. `stand_in.sh serve`: starts the API on port 8000 and the web build on port 8081. The web build comes from `expo export --platform web --output-dir ../promo/build/web`, run from `mobile/` with `EXPO_PUBLIC_API_URL=http://127.0.0.1:8000`.
4. `LIVE_WEB_URL=http://127.0.0.1:8081 node record.mjs` from `promo/recorder/`, then `python3 promo/build/render.py --draft --out-dir <folder>`.
5. `stand_in.sh stop`, then `stand_in.sh teardown` to drop the database.

Recorder notes: the flows accept buttons or links (the web build renders links where the native app renders buttons); API calls are routed through Playwright so the offline step fails as it does in the Maestro spec (Chrome's HTTP cache otherwise answered the repeat search from the earlier online response); the clock starts when the page is created, so the clip and the cursor path line up; flow B starts when flow A ends, and flow C starts 4.6 s after flow B.

## Notes

- The app source is untouched. `mobile/assets/icon.png` is copied (not moved) into `remotion/public/brand/`.
- The two MP4s are git-ignored on purpose. This repository is public, so committing them would publish Guildford rule content, which is what blocker B2 forbids.
- The Guildford rules are not cleared for public release (`docs/licensing.md`). See the blockers in `facts.json`.
