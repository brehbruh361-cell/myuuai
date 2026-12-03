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
        self.assertTrue(status["piper"] or status["espeak"])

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
