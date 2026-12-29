---
name: ssn-director
description: "Direct coherent multi-shot story videos, reels, and serialized episodes (2+ connected shots) with the 8-stage ssn-director v2.1 pipeline: Series Vault lookup and archival, causal STORY.md, character/location reference sheets and storyboard contact-sheet approval, validated 6-line Delta-Motion video prompts, scdet/Audio/color-drift QA with shot-take caching, sidechain-ducked audio mastering, deterministic UTF-8 end-cards, Safe-Zone captions, and dual 1080p plus under-14.5 MiB share MP4 export."
license: MIT
---

# SSN Director v2.1 (8-Stage Frames-First Continuity, Mastering, and Series Vault Pipeline)

Use `ssn-director` whenever creating, re-cutting, or continuing a narrative video with **2 or more connected shots**, or when the user asks which stories are archived. Solve identity, wardrobe, props, lighting, and camera axis in still frames first, validate every video prompt with `validate-prompt` before rendering, reject internal jump cuts and silent takes with `probe-and-extract`, master with sidechain-ducked music, speech-safe cuts, and automatic dual export (`final_story.mp4` + `final_share.mp4`), and archive episodes permanently in the Series Vault.

## Runtime Rules

- **Language:** Converse with the user and write spoken dialogue, end-card headlines, or captions in the requested language. Write visual image and video generation prompts in precise English.
- **Provider-agnostic generation:** Generate assets through whichever tools are available in the active session (connected image/video/music MCP servers, native agent media tools, SDK scripts) or via manual studio drop-in into `workspace/inbox/` (for example Google Flow, Runway, Kling, Higgsfield, Veo / Gemini Omni, Nano Banana, Midjourney, Lyria, Udio, or Suno). Never automate CAPTCHA-protected web UIs.
- **Visual inspection gate:** Inspect candidate character sheets, keyframes, `storyboard_sheet.jpg`, and `qa/shotXX_strip.jpg` with the active agent's multimodal image viewer before spending paid video-generation credits or advancing to final assembly.
- **Workspace confinement:** Store all source assets, story manifests, segments, exports, and series archives under `./workspace` (or `$SSN_DIRECTOR_WORKSPACE`). Every command below runs from the repository root using:
  `python3 .agents/skills/ssn-director/scripts/ssn_director_media.py <subcommand> ...`
  (On Windows, replace `python3` with `py -3` or `python` if needed.)
- **Credit guard:** Pause after Stage 3 and present `storyboard_sheet.jpg` for user sign-off before rendering paid video shots, unless unattended generation was explicitly requested.

## Stage 0: Series Vault Lookup, Format, and Aspect Ratio Lock

1. When the user asks which stories are archived or wants a sequel/continuation, inspect the persistent Series Vault first:
   ```bash
   python3 .agents/skills/ssn-director/scripts/ssn_director_media.py list-series
   python3 .agents/skills/ssn-director/scripts/ssn_director_media.py show-series --series <series-slug>
   ```
2. Confirm before writing any scene:
   - Target runtime and shot count (aim for **5 to 8 seconds per shot**).
   - Dialogue or narration language and audio strategy (native dialogue + SFX under a sidechain-ducked underscore, optional continuous voiceover, or pure diegetic sound).
   - **One immutable aspect ratio: `"9:16"` or `"16:9"` only** (sequels initialized via `--from-series` inherit and enforce locked aspect ratio and FPS automatically).
3. Initialize the story workspace:
   - **New story:**
     ```bash
     python3 .agents/skills/ssn-director/scripts/ssn_director_media.py init \
       --slug <lowercase-hyphen-slug> --aspect <9:16|16:9> --shots <N>
     ```
   - **Sequel episode from archived series:**
     ```bash
     python3 .agents/skills/ssn-director/scripts/ssn_director_media.py init \
       --slug <episode-slug> --from-series <series-slug> --shots <N>
     ```

**Done when:** `workspace/out/stories/<slug>/project.json` exists with locked `aspect`, `width`, `height`, and `fps`.

## Stage 1: Causal Story Bible and Shot Manifest (`STORY.md`)

Write `workspace/out/stories/<slug>/STORY.md` containing:

1. **`STYLE_LOCK` (Stage 2 and 3 still images only):** One verbatim visual block built from **concrete optical physics** (focal length like `35mm anamorphic lens`, aperture/depth of field, light source direction, tactile surface texture, color grade). Omit vague buzzwords (`4K`, `8K`, `hyper-realistic`, `ultra-realistic`, `masterpiece`, `best quality`, `photorealistic`) and phrase visual details as positive visible states.
2. **`CHARACTER_LOCK` and `LOCATION_LOCK` (Stage 2 and 3 still images only):** One verbatim physical identity block per character and per primary location. Repeat verbatim inside still-image prompts; on image-to-video generation with a start frame attached, use the compact Stage 4 Delta-Motion rule instead.
3. **Causal Beat Sheet (*Therefore / But* rule):** Link every shot `S01..SN` to the next using **`THEREFORE`** (direct consequence) or **`BUT`** (obstacle, twist, or reversal). Replace disconnected "and then" jumps with explicit cause-and-reaction bridge shots.
4. **Single-Beat and 180-Degree Continuity Matrix:** Give every `5-8s` shot one physical micro-action, one emotional beat, shot size plus at most 1 camera move, 180-degree eyeline axis, anchor mode (`Mode A: keyframe_cut`, `Mode B: match_cut`, or `Mode C: dual_frame`), and visual bridge carried into the next shot.

**Done when:** `STORY.md` records optical-physics `STYLE_LOCK`, every `CHARACTER_LOCK` and `LOCATION_LOCK`, and all `N` shots with `THEREFORE`/`BUT` causality.

## Stage 2: Asset Passports (Master Character Sheets and Location Plates)

On sequel episodes initialized with `--from-series`, reuse frozen `workspace/out/series/<series>/assets/...` paths directly and generate sheets only for newly introduced characters, locations, or props.

1. Generate (or collect in `workspace/inbox/`) one **Master Character Sheet** per new lead character and one empty **Master Location Plate** per new setting in the locked aspect ratio.
2. Inspect each candidate visually; discard identity or wardrobe drifts and regenerate.
3. Record verified paths under `workspace/inbox/`, `workspace/media/`, or `workspace/out/series/...` in `STORY.md`.

**Done when:** Every lead character and primary location has a visually verified master reference image in the locked aspect ratio recorded in `STORY.md`.

## Stage 3: Frames-First Storyboard and Approval Gate

1. For every `Mode A` shot, generate (or drop into `workspace/inbox/`) start keyframe `K_i` conditioned on the Master Character Sheet(s) and Location Plate together.
2. Audit all master sheets and keyframes visually for face, wardrobe, prop, and lighting consistency; regenerate drifting frames before advancing.
3. Render one numbered contact sheet:
   ```bash
   python3 .agents/skills/ssn-director/scripts/ssn_director_media.py storyboard-sheet \
     --slug <slug> --aspect <9:16|16:9> --images <K_01> <K_02> ... <K_N>
   ```
4. Confirm empty `aspect_warnings`, present `workspace/out/stories/<slug>/storyboard_sheet.jpg` to the user, and pause for approval before spending video-generation credits (unless unattended production was pre-approved).

**Done when:** `storyboard_sheet.jpg` passes visual review with zero aspect warnings and receives user approval.

## Stage 4: Validated 6-Line Delta-Motion Video Generation

Generate clips sequentially (`S01 -> SN`), one clip at a time.

- **Mandatory 6-Line Delta-Motion I2V Contract (`<= 120` non-dialogue words):**
  ```text
  Single continuous unbroken shot, no scene cuts.
  Use the attached image as the exact opening frame.
  Camera: 35mm medium shot on a locked-off tripod. (or ONE smooth move)
  Action: [0-3s] <physical cause>. [3-7s] When <trigger>, <single subject reaction and optional quoted dialogue>.
  Background, lighting, and wardrobe remain completely still and unchanged.
  Sound design: <specific room tone, physical foley, and dialogue or No dialogue>. No background music.
  ```
- **Mandatory pre-flight compiler gate:** Validate every prompt before calling a video generator:
  ```bash
  python3 .agents/skills/ssn-director/scripts/ssn_director_media.py validate-prompt \
    --mode i2v --prompt "<exact 6-line prompt>"
  ```
  Proceed only when exit code is `0` (`"ok": true`). If exit code is `2`, apply `rewrite_hints` and re-validate.
- **Anchor modes:**
  - **Mode A (`keyframe_cut`):** Use approved start keyframe `K_i` as `first_frame`.
  - **Mode B (`match_cut`):** Use Stage 5 verified `frames/shot<prev>_last_frame.png` as `first_frame`.
  - **Mode C (`dual_frame`, optional):** Use `first_frame` plus `last_frame` landing on `K_{i+1}` when supported by your video provider.

**Done when:** Every shot prompt passes `validate-prompt` (`ok: true`, exit `0`) and renders from a verified anchor frame in the locked aspect ratio.

## Stage 5: `scdet`, Audio QA, Color-Drift Guard, Filmstrip & Take Registry

Immediately after each clip finishes (or lands in `workspace/inbox/`), run:

```bash
python3 .agents/skills/ssn-director/scripts/ssn_director_media.py probe-and-extract \
  --slug <slug> --shot <i> --video <clip_path> --aspect <9:16|16:9> \
  [--expect-speech] [--ref-image <K_i_or_prev_last_frame>]
```

1. Check the JSON report:
   - `unwanted_subcut_detected` must be `false` (`internal_cuts_count == 0`).
   - With `--expect-speech`, confirm `audio_levels.is_silent` is `false` and `is_clipping` is `false`.
   - With `--ref-image`, check `color_drift_detected`; if true on a `Mode B` chain, either re-roll or enable `--color-match` in Stage 6.
   - Clean takes are automatically recorded in `project.json` (`take_registered: true`), so Stage 6 can re-cut single shots without re-passing all clip paths.
2. Inspect `qa/shotXX_strip.jpg` alongside the master character sheet (plus `qa/shotXX_end.jpg` ahead of a `Mode B` match-cut). Re-roll up to 2 times if defects appear (use `--no-register-take` for throwaway tests).

**Done when:** All `N` shots pass `ffprobe`, `scdet`, Audio QA, and visual filmstrip inspection and are registered in `project.json`.

## Stage 6: Ducking, Speech-Safe Cut-on-Action, Brand End-Card, Captions & Dual Export

1. Supply **one continuous instrumental soundtrack** (optional; skip for pure diegetic silence).
2. Optionally render a **deterministic UTF-8 brand end-card** (`$0` API cost, `< 1s`):
   ```bash
   python3 .agents/skills/ssn-director/scripts/ssn_director_media.py render-end-card \
     --slug <slug> --aspect <9:16|16:9> \
     --headline "<Exact headline text>" [--subheadline "<Subtitle>"] [--cta "<example.com>"] \
     [--bg-color "#0E1013"] [--accent-color "#C9410C"]
   ```
3. Master **both** the `1080p` studio master (`final_story.mp4`) and the inline-playable share copy (`final_share.mp4`, `<= 14.5 MiB`) directly from the `project.json` take registry (unchanged shots reuse cached `norm/seg_XX.mp4` segments automatically):
   ```bash
   python3 .agents/skills/ssn-director/scripts/ssn_director_media.py assemble \
     --slug <slug> --aspect <9:16|16:9> \
     --music <soundtrack_path> \
     --cut-on-action --film-grain --color-match \
     [--end-card workspace/out/stories/<slug>/end_card.png --end-card-seconds 2.5] \
     [--voiceover <vo_track>] [--captions-file <cues.json> --burn-captions]
   ```
   - Sidechain music ducking (`--duck-music`, default ON) keeps music livelier (`--music-unducked-db -8.5`) in quiet reveals and ducks it smoothly under dialogue or voiceover; pass `--no-duck-music` for a flat `--music-db -14` bed.
   - Speech-safe `--cut-on-action` checks head/tail peak levels (`--speech-guard-db -28`) and skips trimming any edge where speech is active.
   - On single-shot revisions (for example re-rolling only shot 4), run `probe-and-extract --shot 4 --video <new_clip>` and re-run `assemble --slug <slug> ...` without `--clips` (`cached_segments` skips re-encoding untouched shots).
4. Optional standalone Safe-Zone subtitles (`.srt` + `.ass` with vertical `9:16` button clearance `MarginL=84, MarginR=130, MarginV=340` and optional burn-in):
   ```bash
   python3 .agents/skills/ssn-director/scripts/ssn_director_media.py render-captions \
     --slug <slug> --aspect <9:16|16:9> \
     --captions-json '[{"shot": 1, "text": "..."}]' \
     [--burn-into workspace/out/stories/<slug>/final_story.mp4]
   ```
5. Deliver **`final_share.mp4`** (`<= 14.5 MiB`) for fast preview/chat sharing and report the path to `final_story.mp4` (and `final_captioned.mp4` if generated).

**Done when:** `final_story.mp4` and `final_share.mp4` pass automated verification (`ok: true`, `has_audio: true`, `final_share.mp4 <= 14.5 MiB`) and are handed to the user.

## Stage 7: Archive Episode in the Persistent Series Vault

Freeze canonical sheets, plates, props, theme audio, `STORY.md`, `SERIES_BIBLE.md`, `storyboard_sheet.jpg`, and the final cliffhanger frame permanently under `workspace/out/series/<series-slug>/`:

```bash
python3 .agents/skills/ssn-director/scripts/ssn_director_media.py archive-episode \
  --series <series-slug> --story-slug <slug> \
  --title "<Episode Title>" \
  --summary "<1-2 sentence plot recap>" \
  --cliffhanger "<open hook for next episode>" \
  [--characters hero=<path>] [--locations office=<path>] [--props briefcase=<path>] \
  [--music-theme <track_path>] [--include-final-video]
```

**Done when:** `archive-episode` returns `ok: true` with `series_bible_md` and `index_md` updated and frozen assets verified under `workspace/out/series/<series-slug>/assets/`.
