# Storyboard: Which Bin promo (40 s, English, neural voice)

Written for: the project owner, to check the script, timing and what is still missing before publishing.

Status: **internal review build, not publishable.** The live-app beat is recorded from a local stand-in: the app's web build served on 127.0.0.1, with the Guildford rule for "tin" (`metal-can`) approved by Neelesh Yadav in a local database. No live URL exists, so the end card's app link is a placeholder. The Guildford rules shown are not cleared for publication (see `facts.json` F21 and blocker B2).

Source of truth: `script.json` (text and holds), `audio/vo/durations.json` (measured narration), `build/timeline.json` (timeline), `build/captions.py` (captions).

Voice: `en-US-AndrewMultilingualNeural`, edge-tts, rate -5%. Frame rate 30 fps. Stage: all key content sits inside the central 1080 x 1080 square, so the 1080 x 1350 and 1920 x 1080 renders show the same content.

Transitions: whip-pan slide, 0.37 s (11 frames), with a whoosh on the first frame of each cut. One fade, into the end card, with a chime. Two transition styles in total. Reduced motion turns whip-pans into fades and removes the ripple scaling.

## Shot list

| # | Time (s) | On screen | Cursor | Caption (= narration) | Sound |
|---|---|---|---|---|---|
| 1 | 0.00 to 3.00 | Logo reveal: app icon and "Which Bin" wordmark on the stage background, with a blue bloom behind the icon. The icon scales in over 1.2 s. | None | "Which Bin." (VO 0.30 to 2.17 s) | Rising tone (`sfx/rise.wav`) from 0.00 s, ending at the 1.2 s flash |
| 2 | 3.00 to 7.00 | Hook: "Which bin does it go in?" in large type, words staggered 6 frames apart, blue underline grows. Brand mark top left. | None | "Which bin does it go in? It depends on where you live." (VO 3.30 to 6.23 s) | Whoosh on the first frame, 3.00 s |
| 3a | 7.00 to 16.28 | **Flow A: search.** Search "tin", result "Green recycling bin", open "Tins, cans and cartons", read "Before you put it in", scroll to the source, go back. Recorded. | Curved, eased moves. Taps at 8.83 s (open search), 10.73 s (search box), 12.97 s (open result) | "Search "tin". The answer: Green recycling bin." (VO 7.30 to 11.07 s) | Whoosh at 7.00 s. Clicks at 8.83 s, 10.73 s and 12.97 s |
| 3b | 16.28 to 20.89 | **Flow B: offline.** Network off. The offline banner "You're offline. Answers come from the rules saved for your council." appears above the same answer. Recorded. | Tap the search box at 18.53 s | "Offline? Same answer, from rules on your phone." (VO 16.57 to 20.50 s) | Click at 18.53 s |
| 3c | 20.89 to 26.00 | **Flow C: unknown item.** Search "xyzzy", "We don't know this one yet", no bin shown. Tap "Tell us about it" and show the report form. Recorded. | Tap the search box at 21.03 s, then "Tell us about it" at 23.90 s | "Unknown item? It says it does not know. It does not guess." (VO 21.20 to 25.10 s) | Clicks at 21.03 s and 23.90 s |
| 4 | 26.00 to 33.00 | Features: headline "Three things", three cards staggered 0.1 s, each with an icon, a title and one line: Approved rules / Works offline / Shows its source. | None | "Only approved rules. Works offline. Shows its source." (VO 26.30 to 30.60 s) | Whoosh on the first frame, 26.00 s |
| 5 | 33.00 to 37.00 | Built with: headline, five stack chips (Expo SDK 58, React Native 0.88, FastAPI, PostgreSQL 16, Redis 7). | None | "Built with Expo and FastAPI." (VO 33.30 to 35.93 s) | Whoosh on the first frame, 33.00 s |
| 6 | 37.00 to 40.00 | End card: "Which Bin", "Live app" with the app link (**placeholder: no live URL**), "Code" with the repo link. Fades in. | None | "Try the app. Read the code." (VO 37.30 to 39.47 s) | Chime at 37.20 s. No whoosh (this cut is a fade) |

Flow starts for beat 3 are **measured** from the stand-in recording (`raw/live-meta.json`, kept with the review files in `outputs/_work/internal-review/recording/`). On the video timeline they are A 7.00 s, B 16.28 s and C 20.89 s, which is 0.00, 9.28 and 13.89 s into the 19.0 s clip. Captions and narration follow those starts.

## Sound cues

Cues sit on exact frames (30 fps) in `build/timeline.json` (`sfx_cues`).

| Cue | Time (s) | File and source |
|---|---|---|
| rise | 0.00 | `sfx/rise.wav`, Freesound CC0 (Openverse record in `sfx/sources.json`) |
| whoosh | 3.00, 7.00, 26.00, 33.00 | `sfx/whoosh.wav`, Freesound CC0 |
| click | 8.83, 10.73, 12.97, 18.53, 21.03, 23.90 (the six recorded taps) | `sfx/click.wav`, Freesound CC0. Not auditioned. |
| chime | 37.20 | `sfx/chime.wav`, Freesound CC0 |
| music | 0.00 to 40.00 | `audio/music/local-forecast.mp3`, Incompetech, CC BY 4.0 (credit in `credits.txt`) |

## Levels

- Narration: -16 LUFS integrated (measured on the narration bus in the draft mix: -16.5 LUFS).
- Sound effects: peaks at -12 dBFS, under the narration.
- Music: -22 LUFS integrated, faded in over 1 s and out over 2 s. Ducked 10 dB (to about -32 LUFS) while any narration line plays, with 0.15 s ramps.
- Final mix of the internal review files: -17.6 LUFS integrated, loudness range 7.5 LU, true peak -1.4 dBFS (limiter at -1.4 dBFS, so the peak stays below -1 dBFS).

## Captions

From `build/captions.py`, rebuilt from the measured flow starts. Each caption starts when its narration line starts, and stays up long enough to read at no more than 16 characters per second (the limit is under 17). Max 42 characters per line, two lines per caption. Measured reading speed: 4.8 to 16.0 characters per second (with spaces).

## What is still missing

1. **A live URL.** There is none. Without one, the live beat is a stand-in recording, the end card's app link is a placeholder, and the LinkedIn post has no app link. `build/render.py` refuses to make the final MP4s without `links.json` `appUrl`.
2. **Publication of the Guildford rules (B2).** The live beat shows Guildford rule results, and the end card and LinkedIn post link to the app. `docs/licensing.md` says the Guildford dataset must not be published until written reuse is confirmed or an open licence applies. The internal review files must not be posted.
3. **Listening checks.** The narration, music and effects were checked by level and timing only. Nobody has listened to them yet.
4. **The stand-in recording.** It is a Chromium web build at 390 x 844, not a device. Offline is simulated by failing the API calls, not by a real network drop.
5. **The 16:9 encoder fringe.** About three frames of faint brightness at each whip-pan cut, on the left edge. Not removed.
