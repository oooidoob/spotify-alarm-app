"""Unit tests for Spotify Alarm App core logic."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from scheduler import build_schtasks_create_args, task_name_for
from spotify_client import generate_pkce_pair, parse_track_uri
from storage import ALL_DAYS, Alarm, AppConfig, ConfigStore


class TestSpotifyClientHelpers(unittest.TestCase):
    def test_parse_track_uri_variants(self) -> None:
        expected = "spotify:track:1wUnuiXMMvhudmzvcCtlZP"
        self.assertEqual(parse_track_uri(expected), expected)
        self.assertEqual(
            parse_track_uri("https://open.spotify.com/track/1wUnuiXMMvhudmzvcCtlZP?si=abc123"),
            expected,
        )
        self.assertEqual(
            parse_track_uri("https://open.spotify.com/intl-zh/track/1wUnuiXMMvhudmzvcCtlZP"),
            expected,
        )

    def test_parse_track_uri_invalid(self) -> None:
        with self.assertRaises(ValueError):
            parse_track_uri("")
        with self.assertRaises(ValueError):
            parse_track_uri("https://example.com/song/123")

    def test_generate_pkce_pair(self) -> None:
        verifier, challenge = generate_pkce_pair()
        self.assertGreaterEqual(len(verifier), 43)
        self.assertNotIn("=", verifier)
        self.assertNotIn("=", challenge)
        self.assertNotEqual(verifier, challenge)


class TestStorageAndScheduler(unittest.TestCase):
    def test_config_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = ConfigStore(Path(tmp) / "config.json")
            alarm = Alarm(
                id="alarm001",
                time="08:00",
                track_uri="spotify:track:1wUnuiXMMvhudmzvcCtlZP",
                track_name="Get Up",
                artist_name="NewJeans",
                repeat_count=2,
            )
            cfg = AppConfig(client_id="cid123", refresh_token="rt456", alarms=[alarm])
            store.save(cfg)

            loaded = store.load()
            self.assertEqual(loaded.client_id, "cid123")
            self.assertEqual(loaded.refresh_token, "rt456")
            self.assertEqual(len(loaded.alarms), 1)
            self.assertEqual(loaded.alarms[0].track_name, "Get Up")
            self.assertEqual(loaded.alarms[0].schedule_label(), "每天")

    def test_schtasks_args_daily_vs_weekly(self) -> None:
        daily = Alarm(id="a1", time="08:00", days=list(ALL_DAYS))
        daily_cmd = build_schtasks_create_args(daily, app_script=Path("C:/app/app.py"))
        self.assertIn("DAILY", daily_cmd)
        self.assertIn(task_name_for("a1"), daily_cmd)

        weekly = Alarm(id="a2", time="09:30", days=["MON", "FRI"])
        weekly_cmd = build_schtasks_create_args(weekly, app_script=Path("C:/app/app.py"))
        self.assertIn("WEEKLY", weekly_cmd)
        self.assertIn("MON,FRI", weekly_cmd)


if __name__ == "__main__":
    unittest.main()
