---
name: reels-from-podcast
description: Turn a long recording into short vertical clips. Transcribe with timecodes, pick hooks, cut, re-transcribe every cut to prove it is not broken, then subtitle. Use when asked to make reels, shorts, or clips out of a podcast, stream, webinar or interview.
---

# Reels from a podcast

You have eight tools in `tools/`. They do the mechanical work — extracting, cutting,
recognising, checking. **You do the judgement**: which twenty seconds of a
two-hour recording are worth anyone's attention. No script can decide that, and
this skill does not pretend otherwise.

## The one rule

**Never hand over a clip you have not verified.**

Source timecodes lie. Voice-activity detection merges a pause into the phrase that
follows it, so a segment claims 38 seconds for three words. Cut on that number and
you produce 35 seconds of silence with a punchline stapled to the end — and it
looks fine in the transcript. The only way to know is to transcribe the finished
clip on its own and check that the words are still there.

Measured on a real 25-minute podcast: the bad cut came back with similarity 0.36
and two silence warnings; the good cut came back 0.93 and clean.

## Sequence

### 1. Transcribe the source

```bash
python tools/transcribe.py --src podcast.mp4 --out transcript.json --diarize
```

Audio is extracted locally first, so a 2 GB video uploads as ~12 MB. A 25-minute
recording takes about 100 seconds end to end. `--diarize` adds a speaker timeline —
useful when two people talk over each other and you need to know who lands the line.

### 2. Read it and propose hooks — then stop

Read `transcript.json` yourself. Look for: a claim stated flatly, a number, a
reversal, a short answer to a question the audience already has, an argument that
starts mid-thought. Ignore greetings, logistics and anything that needs context
from ten minutes earlier.

Watch for slips inside a candidate: "oops", "how do I put it", a phrase started twice, a
filler before the point. In a 40-minute stream nobody notices them; in a 30-second clip
the first one is where people swipe away. Move the bounds past it, or name it in the
proposal ("starts with a false start at 0:02 — trim or keep?") — never leave it silently.

Propose **as text, not as video** — cutting first wastes everyone's time:

```
1.  19:46–20:30  (44s)  "If ChatGPT opens on your phone, forget the VPN and the laptop"
2.  13:17–13:57  (40s)  "..."
```

For each: timecode, length, the quote, one line on why it works. **Wait for the
human to choose.** Cutting is cheap; their attention is not.

### 3. Cut what they picked — as drafts

```bash
python tools/cut.py --src podcast.mp4 --start 1186.6 --end 1230.1 \
    --out clips/01.mp4 --pad 0.3 --quality draft
```

Always from the original file — never from a previous cut. `--pad` adds breathing
room on both sides; 0.3–0.5s usually stops a clip from starting mid-syllable.

**Always draft during review.** On a 4K source a draft takes 3.9s and 0.6 MB where a
final takes 54s and 46 MB — and review costs several rounds. The draft still verifies
correctly, because verification listens to the audio and the audio stays good.

### 4. Verify every clip

```bash
python tools/verify.py --clip clips/01.mp4 --expect-from transcript.json \
    --start 1186.6 --end 1230.1 --out clips/01.verify.json
```

Exit code 0 means clean. Non-zero means fix it, and the report says how:

| Code | What it means | What you do |
|---|---|---|
| `silence_head` | speech starts too late | move `--start` forward by that many seconds |
| `silence_tail` | dead air at the end | move `--end` back |
| `text_drift` | the words are not the expected ones | the source timecode was wrong — re-read the transcript and pick real bounds |
| `empty` | no speech at all | wrong window entirely |

Re-cut with corrected bounds and verify again. Do not "fix" a clip by trimming the
already-cut file — go back to the original.

### 5. Show the clips, take corrections

Now the human watches. Expect instructions in seconds: "drop the first one", "give
me two more seconds at the front", "cut it right after he says the number". Apply
by re-cutting from the original with new bounds, then verify again. Every round
trip is a fresh cut, so quality never degrades no matter how many passes.

### 6. Render the approved ones properly

Only once the human is happy, and with the exact bounds that were verified:

```bash
python tools/cut.py --src podcast.mp4 --start 1186.6 --end 1230.1 \
    --out final/01.mp4 --pad 0.3 --quality final
```

Full resolution, from the original. Nothing is upscaled from the draft.

### 7. Subtitles

```bash
python tools/transcribe.py --src clips/01.mp4 --out clips/01.json --words
python tools/srt.py --transcript clips/01.json --out clips/01.srt
```

Transcribe the clip rather than slicing the source transcript — the timecodes then
start at zero and the recogniser has already seen exactly what the viewer will hear.
Captions are split at word boundaries to about 42 characters, which reads on a phone.

`--words` also returns the start and end of every **word**. Ask for it whenever the
captions might get burned in: without it the burner has nothing to sync to.

The `.srt` drops straight into CapCut, Premiere or Resolve. Burn them in only if
asked — a sidecar file leaves the editor free to restyle.

### 7b. Burn them in, if the clip ships as-is

```bash
python tools/burn.py --src final/01_vertical.mp4 --timing clips/01.json \
    --out final/01_captioned.mp4
```

Most of the audience watches muted, and a sidecar file nobody loads shows nothing.
`--style karaoke` (the default) puts one line on screen and fills it word by word
as it is spoken; `--style word` highlights and enlarges a single word at a time;
`--style plain` renders the `.srt` unchanged and is the only style that does not
need `--timing`.

Word timings come from the recogniser, not from arithmetic. There is no estimating
fallback on purpose — guessing word length from letter count drifts by about half a
second, which is exactly long enough to look broken.

### 8. Vertical, if the source is landscape

```bash
python tools/reframe.py --src podcast.mp4 --out final/01_vertical.mp4 --quality final
```

**Check the aspect ratio before running this at all** — on an already-vertical source
it does nothing but re-encode.

`--mode crop` (default) follows motion, so on a talking head it tracks the speaker.
On footage where the subject is still and something else moves, use
`--anchor center|left|right` and crop statically. `--plan-only` prints the camera path
without rendering, which is the cheap way to check it before committing.

For **slides and diagrams a crop is wrong** — it slices the picture in half. Use
`--mode pad`: the whole frame at full width on a solid background, shifted up so the
captions have somewhere to sit. `--mode fit` does the same with a blurred copy behind
it; on a wide slide that blur takes over half the screen and looks like a video posted
without looking at it.

### 9. Check the pauses before calling it done

```bash
python tools/pauses.py --src final/01.mp4 --timing clips/01.json
```

Silence is not automatically dead air: a speaker who stops talking while the slide
changes is worth watching. This lists every pause and says what the picture was doing
during it, so dead stretches can be removed by **moving the clip bounds** and cutting
again — not by cutting a hole in the middle, which would shift every later word timing
and desync the captions.

It reports and never edits. And read it rather than acting on it: a word the recogniser
dropped is indistinguishable from silence here.

## When the source is a pile of phone takes, not one recording

A shooting day gives you thirty files of 5–120 seconds: false starts, the same line five
times, a song in the middle. The sequence above still holds, with one step added before
step 2 — **map the takes**:

1. Transcribe every file (short `--max-block`, so phrases do not merge).
2. Build one table: *phrase → file, start–end, how many takes, slips/laughs/cut-offs*.
   Keep a separate list of good improvisations — they are often the best lines.
3. Propose the edit from the table, not from memory of the files.

Then, in the edit:

- **Singing and loud music break verification.** The recogniser mishears sung words,
  so `verify` reports `text_drift` on a perfectly good cut. For those pieces, set bounds
  by the neighbouring spoken/sung lines and let the human judge by ear — say so.
- **Offer choices as previews, not timecodes.** "Give me options" means: cut 5–10 numbered
  540p clips (`-preset veryfast`, original colour, no graphics) into one folder and send a
  table *number → file:seconds → quote*. Choosing by ear takes a minute; choosing from a
  list of timecodes does not work.
- **Leave a tail.** Before a title card or the next clip, keep 0.3–0.6 s after the last word,
  or put a short flash. Cutting 0.05 s after the word reads as "cut off mid-sentence".
- **Keep the song going under title cards.** The audio under a card should continue the
  track of the clip before it, not jump to another song. People hear the jump at once.
- **Captions: keep a number with its unit** ("4 YEARS", "9 OCTOBER") on one line — set
  word groups by hand when the automatic split tears them. If the human asks for caption
  text that differs from the speech (an added word), do it, and note the mismatch.
- **Show a still before rendering a design.** A new plate or hook style is approved on a
  single composited frame; render the video only after "ok".
- **Render each piece once, assemble variants by concatenation.** Three reels × three
  endings is nine files, but only ~13 distinct pieces: render those, then join. Nine finished
  reels took two minutes this way.
- **Check every joint of an assembled reel as a picture** before the human watches it:

  ```bash
  python tools/transcribe.py --src reel.mp4 --out reel.json --words
  python tools/seams.py --src reel.mp4 --parts p1.mp4 p2.mp4 p3.mp4 --timing reel.json --out seams
  ```
  One row per joint: frame before and after, waveform ±1.5 s with a red line, the words
  around it. Red rows: a word across the joint, a pause over 1.5 s, words with no gap.
  A step in the waveform is a click or a loudness jump. `--at 12.4 25.06` instead of
  `--parts` when the joints are known as times. A single `cut.py` clip has no joints —
  `verify` is enough there.
- **Never overwrite a delivered file.** Every iteration gets a new name (`v6`, `v7_final`,
  `_long`); the human compares versions and goes back to old ones.
- **iPhone footage is often HLG HDR** (`ffprobe` shows `color_transfer=arib-std-b67`).
  Showing it as-is (tag as bt709, no tone mapping) looks like the phone. Tone mapping with
  a saturation boost turned stage LEDs acid-red — the human rejected it. Do not "correct"
  colour nobody asked about.
- **If cloud recognition is down** and captions need word timings: re-transcribe the clip
  locally in ~1-second blocks (split on measured silence) and place words inside each block.
  That keeps the error under ~0.2 s, unlike letter-count guessing. Tell the human the timings
  are approximate and ask them to watch the highlight.

## Running as an MCP server

`tools/mcp_server.py` exposes the whole pipeline — `transcribe`, `cut`, `verify`,
`subtitles`, `reframe`, `burn`, `pauses` — as typed MCP tools, so you call them
directly instead of shelling out and parsing stdout:

```bash
claude mcp add reels -- python /path/to/tools/mcp_server.py
```

Same rules apply — verify before handing anything over, draft before final.

## After every batch: lessons

The human's corrections are the most valuable output of a run, and they vanish if they stay
in the chat. When the clips are accepted, sort every correction:

- **This recording only** (drop clip 3, two more seconds at the front) — done, nowhere.
- **This author or channel** (caption style and size, which hooks they reject, words that
  must not appear, how long a tail they like) — append to `lessons.md` next to the project
  files and read it before the next batch for the same channel.
- **The method** (a threshold that was wrong, a check that missed something) — propose a
  change to this skill: the rule, the number, the case it came from.

Write the reason with the rule ("tail 0.5 s after the last word, not 0.05 — at 0.05 it read
as cut off, reel 2 of the October shoot"). Do not make the human repeat a correction twice.

## What this skill deliberately does not do

**Choosing hooks for you.** That is the part where taste lives.

## Setup

Needs `ffmpeg` in PATH and a token: send `/app` to `@stereo_dictator_bot`, put it in
`.env` as `DICTATOR_TOKEN` — at the skill root once (found from any folder), or in the
folder you run from (wins if both exist). Recognition runs in the cloud (GigaAM v3 behind the
STEREO Dictator gateway) — nothing heavy is installed locally, and no model is downloaded.

`--words` and `--diarize` do not combine: with both, word timings are replaced by a
`words_error`. Transcribe clips for captions without `--diarize`.
