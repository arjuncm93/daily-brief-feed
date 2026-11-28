import base64
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import generate_charon as voice


class AudioPublishingTests(unittest.TestCase):
    def edition(self):
        return {"date": "2026-11-27", "sections": [
            {"id": sid, "name": sid.title(), "items": ([{
                "title": "A headline", "source": "Publisher", "time": "27 Nov",
                "summary": "Saved summary", "takeaway": "Useful context"
            }] if sid == "kerala" else [])} for sid in voice.IDS]}

    def prepare(self, root):
        feed = root / "feed"
        (feed / "editions").mkdir(parents=True)
        (feed / "index.json").write_text('[{"date":"2026-11-27"}]')
        (feed / "editions/2026-11-27.json").write_text(json.dumps(self.edition()))

    def test_same_text_is_generated_once_and_edits_get_new_audio(self):
        response = json.dumps({"audioContent": base64.b64encode(b"ID3" + b"0" * 120).decode()}).encode()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.prepare(root)
            with patch.object(voice.urllib.request, "urlopen", side_effect=lambda *a, **k: io.BytesIO(response)) as calls:
                voice.generate(root, "test-token")
                self.assertEqual(calls.call_count, 4)
                voice.generate(root, "test-token")
                self.assertEqual(calls.call_count, 4)
                edition = self.edition()
                edition["sections"][0]["items"][0]["summary"] = "An edited summary"
                (root / "feed/editions/2026-11-27.json").write_text(json.dumps(edition))
                voice.generate(root, "test-token")
                self.assertEqual(calls.call_count, 5)

    def test_monthly_cap_stops_requests(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.prepare(root)
            with patch.object(voice, "MONTHLY_CAP", 1), patch.object(voice.urllib.request, "urlopen") as calls:
                voice.generate(root, "test-token")
                calls.assert_not_called()

    def test_failure_preserves_existing_audio_and_reserves_usage(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.prepare(root)
            directory = root / "feed/audio/charon"
            directory.mkdir(parents=True)
            existing = directory / (voice.key("Kerala. A headline") + ".mp3")
            existing.write_bytes(b"ID3" + b"0" * 120)
            with patch.object(voice.urllib.request, "urlopen", side_effect=OSError("network")):
                with self.assertRaises(RuntimeError):
                    voice.generate(root, "test-token")
            self.assertTrue(existing.exists())
            self.assertGreater(sum(json.loads((directory / "usage.json").read_text()).values()), 0)

    def test_headline_and_card_text_match_android_contract(self):
        self.assertEqual(voice.lines(self.edition()), ["Kerala. A headline",
            "Kerala. Publisher. 27 Nov. A headline", "Saved summary", "Why it matters. Useful context"])


if __name__ == "__main__":
    unittest.main()
