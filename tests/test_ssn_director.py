#!/usr/bin/env python3
"""Unit and FFmpeg integration tests for the portable ssn-director v2.1 skill."""
from __future__ import annotations

import importlib.util
import io
import json
import os
import pathlib
import shutil
import stat
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
MEDIA_SCRIPT = REPO_ROOT / ".agents" / "skills" / "ssn-director" / "scripts" / "ssn_director_media.py"
SKILL_MD = REPO_ROOT / ".agents" / "skills" / "ssn-director" / "SKILL.md"


def load_director_module(alias: str = "ssn_director_media_test"):
    spec = importlib.util.spec_from_file_location(alias, MEDIA_SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class SsnDirectorTests(unittest.TestCase):
    def test_skill_frontmatter_and_stage_markers(self) -> None:
        text = SKILL_MD.read_text(encoding="utf-8")
        self.assertNotIn("\r\n", text)
        self.assertNotIn("\u2014", text)
        self.assertTrue(text.startswith("---\n"))
        end_fm = text.find("\n---\n", 4)
        self.assertGreater(end_fm, 4)
        fm = {}
        for line in text[4:end_fm].splitlines():
            k, v = line.split(":", 1)
            fm[k.strip()] = v.strip().strip('"')
        self.assertEqual(fm["name"], "ssn-director")
        self.assertLessEqual(len(fm["description"]), 1024)
        self.assertNotIn("<", fm["description"])
        self.assertNotIn(">", fm["description"])

        for marker in (
            "Stage 0:", "Stage 1:", "Stage 2:", "Stage 3:",
            "Stage 4:", "Stage 5:", "Stage 6:", "Stage 7:",
            "STORY.md", "storyboard-sheet", "validate-prompt",
            "probe-and-extract", "render-end-card", "render-captions",
            "assemble", "archive-episode", "list-series", "show-series",
            "--from-series", "--cut-on-action", "--film-grain",
            "--duck-music", "--color-match", "--expect-speech",
            "final_story.mp4", "final_share.mp4", "No background music",
        ):
            self.assertIn(marker, text)

    def test_filtergraph_planner_and_scdet_parser(self) -> None:
        mod = load_director_module("ssn_dir_plan")
        p1 = mod.build_storyboard_plan(1, "9:16", has_font=False)
        self.assertNotIn("xstack", p1["filter_complex"])
        self.assertEqual(p1["filler_count"], 0)
        p3 = mod.build_storyboard_plan(3, "9:16", has_font=True, font_path="C:/Windows/Fonts/arialbd.ttf")
        self.assertIn("xstack=inputs=3", p3["filter_complex"])
        self.assertIn("drawtext=fontfile='C\\:/Windows/Fonts/arialbd.ttf'", p3["filter_complex"])
        p5 = mod.build_storyboard_plan(5, "9:16", has_font=False)
        self.assertEqual((p5["cols"], p5["rows"], p5["filler_count"]), (4, 2, 3))
        p8 = mod.build_storyboard_plan(8, "16:9", has_font=False)
        self.assertEqual((p8["cols"], p8["rows"], p8["filler_count"]), (3, 3, 1))

        fake_stderr = (
            "[scdet @ 0x1] lavfi.scd.score: 18.500, lavfi.scd.time: 0.04\n"
            "[scdet @ 0x1] lavfi.scd.score: 22.125, lavfi.scd.time: 1.84\n"
            "[scdet @ 0x1] lavfi.scd.score: 24.000, lavfi.scd.time: 1.85\n"
        )
        cuts = mod.parse_scdet_output(fake_stderr)
        self.assertEqual(len(cuts), 1)
        self.assertEqual((cuts[0]["time"], cuts[0]["score"]), (1.85, 24.0))

    def test_workspace_confinement_and_slug_validation(self) -> None:
        mod = load_director_module("ssn_dir_confine")
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            ws = base / "workspace"
            inbox = ws / "inbox"
            inbox.mkdir(parents=True)
            ok_clip = inbox / "clip1.mp4"
            ok_clip.write_bytes(b"MP4DATA")
            outside = base / "outside.mp4"
            outside.write_bytes(b"SECRET")
            evil_link = inbox / "evil.mp4"
            os.symlink(str(outside), str(evil_link))

            self.assertEqual(mod.resolve_input_media(str(ok_clip), ws.resolve()), ok_clip.resolve())
            self.assertEqual(mod.resolve_input_media("inbox/clip1.mp4", ws.resolve()), ok_clip.resolve())
            for bad_path in (str(outside), str(evil_link), "../outside.mp4", ""):
                with self.assertRaises(ValueError):
                    mod.resolve_input_media(bad_path, ws.resolve())
            for bad_slug in ("../evil", "UPPER", "-bad", "a/b"):
                with self.assertRaises(ValueError):
                    mod._validate_slug(bad_slug)

            with redirect_stdout(io.StringIO()):
                rc = mod.main(["init", "--workspace-root", str(ws), "--slug", "demo-reel", "--aspect", "9:16", "--shots", "3"])
            self.assertEqual(rc, 0)
            story_dir = ws / "out" / "stories" / "demo-reel"
            self.assertTrue((story_dir / "project.json").is_file())
            self.assertTrue((story_dir / "STORY.md").is_file())
            with self.assertRaises(ValueError):
                mod._confine_out_target(str(base / "escape.png"), story_dir, "end_card.png")

    def test_prompt_compiler_and_series_vault_lifecycle(self) -> None:
        mod = load_director_module("ssn_dir_vault")
        vault = mod.vault
        good_prompt = (
            "Single continuous unbroken shot, no scene cuts.\n"
            "Use the attached image as the exact opening frame.\n"
            "Camera: 35mm medium shot on a locked-off tripod.\n"
            "Action: [0-3s] The mechanic lowers the brass key. [3-6s] When the green LED blinks, he whispers "
            "\u201eStep back! Do not touch that cabinet, never look down!\u201c\n"
            "Background, lighting, and wardrobe remain completely still and unchanged.\n"
            "Sound design: faint hum, relay click, and muffled voice. No background music."
        )
        self.assertTrue(vault.validate_video_prompt(good_prompt, mode="i2v")["ok"])
        with redirect_stdout(io.StringIO()):
            self.assertEqual(mod.main(["validate-prompt", "--mode", "i2v", "--prompt", good_prompt]), 0)

        bad_cases = [
            good_prompt.replace("Single continuous unbroken shot, no scene cuts.\n", ""),
            "<FIRST_FRAME> " + good_prompt,
            good_prompt.replace("Background, lighting, and wardrobe remain completely still and unchanged.", "Do not open the briefcase and no people in room."),
            good_prompt.replace("35mm medium shot", "8K hyper-realistic masterpiece medium shot"),
            good_prompt.replace("locked-off tripod.", "locked-off tripod with fast dolly push-in."),
            good_prompt + " " + " ".join(["texture"] * 130),
            good_prompt.replace("Sound design: faint hum, relay click, and muffled voice. No background music.", "Soft ambient humming."),
        ]
        for bad in bad_cases:
            self.assertFalse(vault.validate_video_prompt(bad, mode="i2v")["ok"])
        with redirect_stdout(io.StringIO()):
            self.assertEqual(mod.main(["validate-prompt", "--mode", "i2v", "--prompt", bad_cases[0]]), 2)

        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            ws = base / "workspace"
            inbox = ws / "inbox"
            inbox.mkdir(parents=True)
            hero = inbox / "hero.png"
            loc = inbox / "office.png"
            hero.write_bytes(b"PNG_HERO")
            loc.write_bytes(b"PNG_OFFICE")
            outside = base / "outside.png"
            outside.write_bytes(b"SECRET")
            evil = inbox / "evil.png"
            os.symlink(str(outside), str(evil))

            with redirect_stdout(io.StringIO()):
                self.assertEqual(mod.main(["init", "--workspace-root", str(ws), "--slug", "ep-one", "--aspect", "9:16", "--shots", "2"]), 0)
            story_dir = ws / "out" / "stories" / "ep-one"
            empty_harvest = vault.harvest_story_md(story_dir / "STORY.md", ws_root=ws.resolve())
            self.assertEqual((empty_harvest["characters"], empty_harvest["locations"]), ({}, {}))

            (story_dir / "STORY.md").write_text(
                "# STORY BIBLE: ep-one\n\n"
                "## STYLE_LOCK\n35mm anamorphic lens, tungsten key light, damp concrete.\n\n"
                "## CHARACTER_LOCK & LOCATION_LOCK\n- `CHAR_HERO`: dark coat mechanic\n- `LOC_OFFICE`: narrow workshop\n\n"
                "## Master Reference Paths\n"
                "- `LOC_OFFICE`: `inbox/office.png`\n",
                encoding="utf-8",
            )
            (story_dir / "frames" / "shot02_last_frame.png").write_bytes(b"PNG_CLIFF")

            with self.assertRaises(ValueError):
                vault.archive_episode(
                    ws.resolve(), mod.resolve_input_media,
                    series_slug="noir-series", story_slug="ep-one", characters=[f"evil={evil}"],
                )

            with redirect_stdout(io.StringIO()):
                self.assertEqual(
                    mod.main([
                        "archive-episode", "--workspace-root", str(ws),
                        "--series", "noir-series", "--story-slug", "ep-one",
                        "--title", "Pilot", "--summary", "The vault opens.",
                        "--cliffhanger", "Green LED blinks twice.",
                        "--characters", f"hero={hero}",
                    ]),
                    0,
                )

            # Simulate source deletion -> frozen vault copies survive
            hero.unlink()
            loc.unlink()
            frozen_hero = ws / "out" / "series" / "noir-series" / "assets" / "characters" / "hero.png"
            frozen_loc = ws / "out" / "series" / "noir-series" / "assets" / "locations" / "loc_office.png"
            self.assertEqual(frozen_hero.read_bytes(), b"PNG_HERO")
            self.assertEqual(frozen_loc.read_bytes(), b"PNG_OFFICE")
            self.assertEqual(vault.list_series(ws.resolve())["count"], 1)

            with redirect_stdout(io.StringIO()):
                self.assertEqual(mod.main(["init", "--workspace-root", str(ws), "--slug", "ep-two", "--from-series", "noir-series", "--shots", "3"]), 0)
            ep2_md = (ws / "out" / "stories" / "ep-two" / "STORY.md").read_text(encoding="utf-8")
            self.assertIn("Green LED blinks twice.", ep2_md)
            self.assertIn(str(frozen_hero), ep2_md)
            with self.assertRaises(SystemExit) as cm:
                mod.main(["init", "--workspace-root", str(ws), "--slug", "ep-bad", "--from-series", "noir-series", "--aspect", "16:9"])
            self.assertEqual(cm.exception.code, 1)

    def test_v2_1_helpers_audio_color_registry_cache_captions_share(self) -> None:
        mod = load_director_module("ssn_dir_v21")
        titles = mod.titles

        empty_vd = titles.parse_volumedetect_output("[Parsed_volumedetect_0] n_samples: 0\n")
        self.assertEqual((empty_vd["mean_db"], empty_vd["max_db"], empty_vd["is_silent"]), (-91.0, -91.0, True))
        speech_vd = titles.parse_volumedetect_output("n_samples: 48000\nmean_volume: -18.5 dB\nmax_volume: -2.1 dB\n")
        self.assertEqual((speech_vd["is_silent"], speech_vd["is_clipping"]), (False, False))
        clip_vd = titles.parse_volumedetect_output("n_samples: 48000\nmean_volume: -6.0 dB\nmax_volume: 0.0 dB\n")
        self.assertTrue(clip_vd["is_clipping"])
        with mock.patch.object(titles, "_run_ffmpeg") as mock_ff:
            no_audio = titles.probe_audio_levels(pathlib.Path("/nonexistent.mp4"), has_audio=False)
            self.assertEqual((no_audio["mean_db"], no_audio["is_silent"]), (-91.0, True))
            mock_ff.assert_not_called()

        self.assertEqual(
            titles.parse_signalstats_output("lavfi.signalstats.YAVG=190.25\nlavfi.signalstats.SATAVG=12.50\n"),
            {"yavg": 190.25, "satavg": 12.5},
        )
        self.assertEqual(titles.compute_color_match_eq(120.0, 40.0, 121.0, 40.2), "")
        self.assertEqual(titles.compute_color_match_eq(240.0, 10.0, 40.0, 80.0), "eq=brightness=-0.080:saturation=1.120")

        self.assertEqual(titles.validate_hex_color("#c9410c"), "C9410C")
        self.assertEqual(titles.hex_to_ffmpeg_rgb("#c9410c"), "0xC9410C")
        self.assertEqual(titles.hex_to_ass_bgr("#C9410C"), "&H000C41C9")
        self.assertEqual(titles.sanitize_ass_text("Hi {tag}\nline2"), "Hi (tag)\\Nline2")

        with tempfile.TemporaryDirectory() as td:
            sdir = pathlib.Path(td) / "story"
            sdir.mkdir(mode=0o770)
            proj = sdir / "project.json"
            for i in range(12):
                titles.register_shot_take(proj, 1, {"video": f"/v/s1_{i}.mp4", "take": i})
            saved = json.loads(proj.read_text(encoding="utf-8"))
            self.assertEqual(len(saved["take_history"]["01"]), 10)
            self.assertEqual(saved["approved_shots"]["01"]["video"], "/v/s1_11.mp4")

            titles.register_shot_take(proj, 3, {"video": "/v/s3_0.mp4", "take": 0})
            with self.assertRaises(ValueError):
                titles.resolve_registered_clips(proj, allow_partial=False)
            self.assertEqual(titles.resolve_registered_clips(proj, allow_partial=True), ["/v/s1_11.mp4", "/v/s3_0.mp4"])
            titles.register_shot_take(proj, 2, {"video": "/v/s2_0.mp4", "take": 0})
            self.assertEqual(titles.resolve_registered_clips(proj, allow_partial=False), ["/v/s1_11.mp4", "/v/s2_0.mp4", "/v/s3_0.mp4"])

            seg = sdir / "seg_01.mp4"
            meta = sdir / "seg_01.meta.json"
            seg.write_bytes(b"MP4SEG")
            titles.write_segment_cache(meta, {"cache_key": ["fp1", ""], "duration": 2.4})
            self.assertIsNotNone(titles.check_segment_cache(seg, meta, ["fp1", ""]))
            self.assertIsNone(titles.check_segment_cache(seg, meta, ["fp1", "eq=brightness=-0.040:saturation=1.020"]))

            cap_res = titles.render_captions_files(
                sdir, "9:16", [{"start": 0.0, "end": 2.1, "text": "Pr\u00fcfung f\u00fcr \u00e4ltere Ger\u00e4te"}]
            )
            self.assertIn(",84,130,340,1", pathlib.Path(cap_res["ass_path"]).read_text(encoding="utf-8"))
            self.assertIn("Pr\u00fcfung f\u00fcr \u00e4ltere Ger\u00e4te", pathlib.Path(cap_res["srt_path"]).read_text(encoding="utf-8"))

            master = sdir / "final_story.mp4"
            share = sdir / "final_share.mp4"
            master.write_bytes(b"SMALL_MP4")
            exp = titles.export_share_copy(master, share, duration=3.0, aspect="9:16", max_mb=14.5)
            self.assertEqual(exp["method"], "copy")
            self.assertEqual(share.read_bytes(), b"SMALL_MP4")
            if os.name == "posix":
                self.assertEqual(stat.S_IMODE(share.stat().st_mode), 0o660)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg/ffprobe not installed")
    def test_end_to_end_ffmpeg_mastering_pipeline(self) -> None:
        mod = load_director_module("ssn_dir_e2e")

        def run_json(args: list[str]) -> dict:
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = mod.main(args)
            self.assertEqual(rc, 0, f"CLI failed for {args}: {buf.getvalue()}")
            return json.loads(buf.getvalue())

        def ff(args: list[str]) -> None:
            subprocess.run(
                ["ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error"] + args,
                check=True,
            )

        with tempfile.TemporaryDirectory() as td:
            ws = pathlib.Path(td) / "workspace"
            inbox = ws / "inbox"
            inbox.mkdir(parents=True)
            k1, k2 = inbox / "k1.png", inbox / "k2.png"
            c_speech = inbox / "c_speech.mp4"
            c_quiet = inbox / "c_quiet.mp4"
            c_reroll = inbox / "c_reroll.mp4"
            c_noaudio = inbox / "c_noaudio.mp4"
            score = inbox / "score.mp3"

            ff(["-f", "lavfi", "-i", "color=c=0x141820:s=360x640:d=1", "-frames:v", "1", str(k1)])
            ff(["-f", "lavfi", "-i", "color=c=0xD0D0D0:s=360x640:d=1", "-frames:v", "1", str(k2)])
            ff(["-f", "lavfi", "-i", "color=c=0x141820:s=360x640:d=2.4", "-f", "lavfi", "-i", "sine=frequency=440:duration=2.4", "-af", "volume=+6dB", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(c_speech)])
            ff(["-f", "lavfi", "-i", "color=c=0xD0D0D0:s=360x640:d=2.4", "-f", "lavfi", "-i", "sine=frequency=330:duration=2.4", "-af", "volume=-45dB", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(c_quiet)])
            ff(["-f", "lavfi", "-i", "color=c=0xD0D0D0:s=360x640:d=2.6", "-f", "lavfi", "-i", "sine=frequency=330:duration=2.6", "-af", "volume=-45dB", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(c_reroll)])
            ff(["-f", "lavfi", "-i", "color=c=0x404040:s=360x640:d=1.6", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an", str(c_noaudio)])
            ff(["-f", "lavfi", "-i", "sine=frequency=220:duration=3.5", "-c:a", "libmp3lame", str(score)])

            run_json(["init", "--workspace-root", str(ws), "--slug", "e2e-reel", "--aspect", "9:16", "--shots", "2"])
            run_json(["storyboard-sheet", "--workspace-root", str(ws), "--slug", "e2e-reel", "--aspect", "9:16", "--images", str(k1), str(k2)])

            r99 = run_json(["probe-and-extract", "--workspace-root", str(ws), "--slug", "e2e-reel", "--shot", "99", "--video", str(c_noaudio), "--aspect", "9:16", "--expect-speech", "--no-register-take"])
            self.assertTrue(r99["audio_levels"]["is_silent"])
            self.assertEqual(r99["audio_levels"]["mean_db"], -91.0)
            self.assertFalse(r99["take_registered"])

            r1 = run_json(["probe-and-extract", "--workspace-root", str(ws), "--slug", "e2e-reel", "--shot", "1", "--video", str(c_speech), "--aspect", "9:16", "--expect-speech"])
            self.assertFalse(r1["audio_levels"]["is_silent"])
            self.assertTrue(r1["take_registered"])

            r2 = run_json(["probe-and-extract", "--workspace-root", str(ws), "--slug", "e2e-reel", "--shot", "2", "--video", str(c_quiet), "--aspect", "9:16", "--ref-image", r1["qa_start"]])
            self.assertTrue(r2["color_drift_detected"])
            self.assertTrue(r2["take_registered"])

            ec = run_json([
                "render-end-card", "--workspace-root", str(ws), "--slug", "e2e-reel", "--aspect", "9:16",
                "--headline", "Pr\u00fcfung f\u00fcr \u00e4ltere Ger\u00e4te",
                "--subheadline", "Gr\u00f6\u00dfe & Qualit\u00e4t",
                "--cta", "example.com",
            ])
            self.assertEqual((ec["width"], ec["height"]), (1080, 1920))

            a1 = run_json([
                "assemble", "--workspace-root", str(ws), "--slug", "e2e-reel", "--aspect", "9:16",
                "--music", str(score), "--cut-on-action", "--film-grain", "--color-match",
                "--end-card", ec["output"], "--end-card-seconds", "2.0",
            ])
            self.assertTrue(a1["used_take_registry"])
            self.assertEqual(a1["cached_segments"], 0)
            self.assertEqual(a1["speech_guarded_segments"], 1)
            self.assertEqual(a1["cut_on_action_trimmed_segments"], 1)
            self.assertTrue(a1["color_match_applied"])
            self.assertTrue(a1["ducking_applied"])
            self.assertTrue(a1["end_card_applied"])
            self.assertLessEqual(a1["share_copy"]["size_mb"], 14.5)
            self.assertTrue(pathlib.Path(a1["share_copy"]["path"]).is_file())

            run_json(["probe-and-extract", "--workspace-root", str(ws), "--slug", "e2e-reel", "--shot", "2", "--video", str(c_reroll), "--aspect", "9:16"])
            a2 = run_json([
                "assemble", "--workspace-root", str(ws), "--slug", "e2e-reel", "--aspect", "9:16",
                "--music", str(score), "--cut-on-action", "--film-grain", "--color-match",
                "--end-card", ec["output"], "--end-card-seconds", "2.0",
            ])
            self.assertEqual(a2["cached_segments"], 1)

            cap = run_json([
                "render-captions", "--workspace-root", str(ws), "--slug", "e2e-reel", "--aspect", "9:16",
                "--captions-json", json.dumps([{"shot": 1, "text": "Pr\u00fcfung l\u00e4uft."}, {"shot": 2, "text": "System gr\u00fcn."}]),
                "--burn-into", a2["output"],
            ])
            self.assertTrue(pathlib.Path(cap["srt_path"]).is_file())
            self.assertTrue(pathlib.Path(cap["ass_path"]).is_file())
            self.assertTrue(pathlib.Path(cap["captioned_video"]).is_file())


if __name__ == "__main__":
    unittest.main()
