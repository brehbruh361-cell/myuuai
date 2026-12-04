import sys
import tempfile
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import autopilot


class AutopilotAudioTests(unittest.TestCase):
    def test_generator_health_detects_local_fallbacks(self):
        status = autopilot.generator_health_check()
        self.assertTrue(status["ffmpeg"])
        self.assertTrue(status["ffprobe"])
        self.assertTrue(status["edge_neural_tts"] or status["piper"] or status["espeak"])

    def test_subtitle_wrap_is_kept_inside_vertical_safe_width(self):
        text = "Raka berlari mengejar kereta misterius ketika lampu stasiun mulai padam satu demi satu"
        wrapped, font_size = autopilot._subtitle_layout(text, max_width=620)
        lines = wrapped.split(r"\N")
        self.assertLessEqual(len(lines), 3)
        subtitle_font = autopilot.font(font_size, True)
        self.assertTrue(all(subtitle_font.getlength(line) <= 620 for line in lines))

    def test_ass_subtitles_use_real_word_boundaries_and_font_override(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            metadata = root / "words.jsonl"
            ass_path = root / "captions.ass"
            events = [
                {"type": "WordBoundary", "offset": 0, "duration": 2500000, "text": "Raka"},
                {"type": "WordBoundary", "offset": 2500000, "duration": 2500000, "text": "berlari"},
                {"type": "WordBoundary", "offset": 5000000, "duration": 3000000, "text": "cepat."},
            ]
            metadata.write_text("\\n".join(__import__("json").dumps(x) for x in events), encoding="utf-8")
            autopilot.make_ass(
                {"beats": [{"narration": "Raka berlari cepat.", "caption": "Raka berlari"}]},
                [8.0], ass_path, metadata_path=metadata,
            )
            subtitle = ass_path.read_text(encoding="utf-8")
            self.assertIn("Raka berlari cepat.", subtitle)
            self.assertIn(r"{\\fs", subtitle)
            self.assertIn("0:00:00.00", subtitle)

    def test_offline_fallback_story_has_eight_scenes_and_long_narration(self):
        series = {
            "title": "Misteri Stasiun Terakhir",
            "plot_key": "midnight_station",
            "max_episodes": 10,
            "recap": "Awal cerita.",
        }
        plan = autopilot.fallback_story_plan(series, 1)
        self.assertEqual(len(plan["beats"]), 8)
        self.assertGreaterEqual(len(plan["narration"].split()), 120)

    def test_sound_director_writes_valid_non_silent_wav(self):
        plan = {
            "beats": [
                {"duration_seconds": 1, "caption": "Pintu terbuka", "narration": "Pintu terbuka"},
                {"duration_seconds": 1, "caption": "Raka berlari", "narration": "Raka berlari"},
            ]
        }
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "effects.wav"
            autopilot.make_sound_effect_track(plan, 2.0, output)
            self.assertTrue(output.exists())
            with wave.open(str(output), "rb") as audio:
                self.assertEqual(audio.getframerate(), 24000)
                self.assertEqual(audio.getnchannels(), 1)
                self.assertEqual(audio.getnframes(), 48000)
                frames = audio.readframes(audio.getnframes())
                self.assertTrue(any(byte != 0 for byte in frames))


if __name__ == "__main__":
    unittest.main()
