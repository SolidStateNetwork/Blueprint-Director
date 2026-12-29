---
name: ssn-director
description: "Direct coherent multi-shot story videos, reels, and serialized episodes (2+ connected shots) with the 8-stage ssn-director v2.1 pipeline: Series Vault lookup and archival, causal STORY.md, character/location reference sheets and storyboard contact-sheet approval, validated 6-line Delta-Motion video prompts, scdet/Audio/color-drift QA with shot-take caching, sidechain-ducked audio mastering, deterministic UTF-8 end-cards, Safe-Zone captions, and dual 1080p plus under-14.5 MiB share MP4 export."
license: MIT
---

# SSN Director v2.1 (8-Stage Frames-First Continuity, Mastering, and Series Vault Pipeline)

Use `ssn-director` whenever creating, re-cutting, or continuing a narrative video with **2 or more connected shots**, or when the user asks which stories are archived. Solve identity, wardrobe, props, lighting, and camera axis in still frames first, validate every video prompt with `validate-prompt` before rendering, reject internal jump cuts and silent takes with `probe-and-extract`, master with sidechain-ducked music, speech-safe cuts, and automatic dual export (`final_story.mp4` + `final_share.mp4`), and archive episodes permanently in the Series Vault.

## Runtime Rules

- **Language:** Converse with the user and write spoken dialogue, end-card headlines, or captions in the requested language. Write visual image and video generation prompts in precise English.
- **Provider-agnostic generation:** Generate assets through whichever tools are available in the active session (connected image/video/music MCP servers, native agent media tools, SDK scripts) or via manual studio drop-in into `workspace/inbox/`. Never automate CAPTCHA-protected web UIs.
- **Visual inspection gate:** Inspect candidate character sheets, keyframes, `storyboard_sheet.jpg`, and `qa/shotXX_strip.jpg` with the active agent's multimodal image viewer before spending paid video-generation credits or advancing to final assembly.
- **Workspace confinement:** Store all source assets, story manifests, segments, exports, and series archives under `./workspace` (or `$SSN_DIRECTOR_WORKSPACE`). Every command below runs from the repository root using the native Blood binary:
  `.blood-bin/ssn-director <subcommand> ...`
  (Bootstrap first with `./scripts/bootstrap-blood.sh` on POSIX or `scripts/bootstrap-blood.ps1` on Windows.)
- **Credit guard:** Pause after Stage 3 and present `storyboard_sheet.jpg` for user sign-off via `.blood-bin/ssn-canvas` or multimodal chat review before rendering paid video shots, unless unattended generation was explicitly requested.

## Stage 0: Series Vault Lookup, Format, and Aspect Ratio Lock

1. Inspect the persistent Series Vault when continuing a series:
   ```bash
   .blood-bin/ssn-director list-series
   .blood-bin/ssn-director show-series --series <series-slug>
   ```
2. Confirm before writing any scene:
   - Target runtime and shot count (aim for **5 to 8 seconds per shot**).
   - Dialogue or narration language and audio strategy (native dialogue + SFX under a sidechain-ducked underscore, optional continuous voiceover, or pure diegetic sound).
   - **One immutable aspect ratio: `"9:16"` or `"16:9"` only** (sequels initialized via `--from-series` inherit and enforce locked aspect ratio and FPS automatically).
3. Initialize the story workspace:
   ```bash
   .blood-bin/ssn-director init --slug <lowercase-hyphen-slug> --aspect <9:16|16:9> --shots <N>
   .blood-bin/ssn-director init --slug <episode-slug> --from-series <series-slug> --shots <N>
   ```

**Done when:** `workspace/out/stories/<slug>/project.json` exists with locked `aspect`, `width`, `height`, and `fps`.

## Stage 1: Causal Story Bible and Shot Manifest (`STORY.md`)

Write `workspace/out/stories/<slug>/STORY.md` containing:

1. **`STYLE_LOCK` (Stage 2 and 3 still images only):** One verbatim visual block built from **concrete optical physics** (focal length like `35mm anamorphic lens`, aperture/depth of field, light source direction, tactile surface texture, color grade). Omit vague buzzwords (`4K`, `8K`, `hyper-realistic`, `ultra-realistic`, `masterpiece`, `best quality`, `photorealistic`) and phrase visual details as positive visible states.
2. **`CHARACTER_LOCK` and `LOCATION_LOCK` (Stage 2 and 3 still images only):** One verbatim physical identity block per character and per primary location.
3. **Causal Beat Sheet (*Therefore / But* rule):** Link every shot `S01..SN` to the next using **`THEREFORE`** or **`BUT`**.
4. **Single-Beat and 180-Degree Continuity Matrix:** Give every `5-8s` shot one physical micro-action, one emotional beat, shot size plus at most 1 camera move, 180-degree eyeline axis, anchor mode (`Mode A: keyframe_cut`, `Mode B: match_cut`, or `Mode C: dual_frame`), and visual bridge carried into the next shot.

## Stage 2: Asset Passports (Master Character Sheets and Location Plates)

On sequel episodes initialized with `--from-series`, reuse frozen `workspace/out/series/<series>/assets/...` paths directly and generate sheets only for newly introduced characters, locations, or props. Record verified paths under `workspace/inbox/`, `workspace/media/`, or `workspace/out/series/...` in `STORY.md`.

## Stage 3: Frames-First Storyboard and Approval Gate

1. Generate start keyframes `K_i` conditioned on the Master Character Sheet(s) and Location Plate together.
2. Render one numbered contact sheet:
   ```bash
   .blood-bin/ssn-director storyboard-sheet --slug <slug> --aspect <9:16|16:9> --images <K_01> <K_02> ... <K_N>
   ```
3. Confirm empty `aspect_warnings`, present `workspace/out/stories/<slug>/storyboard_sheet.jpg` for sign-off via `.blood-bin/ssn-canvas` or multimodal chat review before spending video-generation credits.

## Stage 4: Validated 6-Line Delta-Motion Video Generation

Generate clips sequentially (`S01 -> SN`), one clip at a time, using the 6-line Delta-Motion I2V contract (`<= 120` non-dialogue words):

```text
Single continuous unbroken shot, no scene cuts.
Use the attached image as the exact opening frame.
Camera: 35mm medium shot on a locked-off tripod. (or ONE smooth move)
Action: [0-3s] <physical cause>. [3-7s] When <trigger>, <single subject reaction and optional quoted dialogue>.
Background, lighting, and wardrobe remain completely still and unchanged.
Sound design: <specific room tone, physical foley, and dialogue or No dialogue>. No background music.
```

Validate every prompt before calling a video generator:

```bash
.blood-bin/ssn-director validate-prompt --mode i2v --prompt "<exact 6-line prompt>"
```

Proceed only when exit code is `0` (`"ok": true`). If exit code is `2`, apply `rewrite_hints` and re-validate.

## Stage 5: `scdet`, Audio QA, Color-Drift Guard, Filmstrip & Take Registry

```bash
.blood-bin/ssn-director probe-and-extract \
  --slug <slug> --shot <i> --video <clip_path> --aspect <9:16|16:9> \
  [--expect-speech] [--ref-image <K_i_or_prev_last_frame>]
```

Confirm `unwanted_subcut_detected: false`, non-silent and non-clipping audio when `--expect-speech` is set, and check `color_drift_detected` with `--ref-image`. Inspect `qa/shotXX_strip.jpg` visually. Clean takes are recorded in `project.json` (`take_registered: true`).

## Stage 6: Ducking, Speech-Safe Cut-on-Action, Brand End-Card, Captions & Dual Export

```bash
.blood-bin/ssn-director render-end-card \
  --slug <slug> --aspect <9:16|16:9> \
  --headline "<Exact headline text>" [--subheadline "<Subtitle>"] [--cta "<example.com>"] \
  [--bg-color "#0E1013"] [--accent-color "#C9410C"]

.blood-bin/ssn-director assemble \
  --slug <slug> --aspect <9:16|16:9> \
  --music <soundtrack_path> \
  --cut-on-action --film-grain --color-match \
  [--end-card workspace/out/stories/<slug>/end_card.png --end-card-seconds 2.5] \
  [--voiceover <vo_track>] [--captions-file <cues.json> --burn-captions]

.blood-bin/ssn-director render-captions \
  --slug <slug> --aspect <9:16|16:9> \
  --captions-json '[{"shot": 1, "text": "..."}]' \
  [--burn-into workspace/out/stories/<slug>/final_story.mp4]
```

Verify `ok: true`, `has_audio: true`, and `final_share.mp4 <= 14.5 MiB`. Unchanged shots reuse cached `norm/seg_XX.mp4` segments automatically.

## Stage 7: Archive Episode in the Persistent Series Vault

```bash
.blood-bin/ssn-director archive-episode \
  --series <series-slug> --story-slug <slug> \
  --title "<Episode Title>" \
  --summary "<1-2 sentence plot recap>" \
  --cliffhanger "<open hook for next episode>" \
  [--characters hero=<path>] [--locations office=<path>]
```

**Done when:** `archive-episode` returns `ok: true` with `series_bible_md` and `index_md` updated under `workspace/out/series/<series-slug>/`.
