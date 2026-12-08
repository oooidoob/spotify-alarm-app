"""Persistent storage for Spotify Alarm App settings, alarms, and logs."""

from __future__ import annotations

import json
import os
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

ALL_DAYS = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]


def get_app_data_dir() -> Path:
    """Return `%LOCALAPPDATA%\\SpotifyAlarmApp` (or fallback under home)."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        base = Path(local_app_data)
    else:
        base = Path.home() / ".spotify-alarm-app"
    target = base / "SpotifyAlarmApp"
    target.mkdir(parents=True, exist_ok=True)
    return target


@dataclass
class Alarm:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    time: str = "08:00"
    track_uri: str = ""
    track_name: str = ""
    artist_name: str = ""
    tracks: list[dict[str, str]] = field(default_factory=list)
    repeat_count: int = 2
    shuffle: bool = False
    fade_in_enabled: bool = False
    fade_in_start_volume: int = 10
    fade_in_target_volume: int = 80
    fade_in_seconds: int = 15
    days: list[str] = field(default_factory=lambda: list(ALL_DAYS))
    device_id: str = ""
    device_name: str = "自动选择设备"
    enabled: bool = True

    def __post_init__(self) -> None:
        if not self.tracks and self.track_uri:
            self.tracks = [
                {
                    "uri": self.track_uri,
                    "name": self.track_name or self.track_uri,
                    "artist": self.artist_name,
                }
            ]
        elif self.tracks and not self.track_uri:
            first = self.tracks[0]
            self.track_uri = first.get("uri", "")
            self.track_name = first.get("name", "")
            self.artist_name = first.get("artist", "")

    def get_track_uris(self) -> list[str]:
        if self.tracks:
            return [t["uri"] for t in self.tracks if t.get("uri")]
        return [self.track_uri] if self.track_uri else []

    def tracks_summary(self) -> str:
        if not self.tracks:
            return self.track_name or self.track_uri
        first = self.tracks[0]
        first_label = first.get("name") or first.get("uri", "")
        if first.get("artist"):
            first_label = f"{first_label} — {first['artist']}"
        if len(self.tracks) == 1:
            return first_label
        return f"{first_label} 等 {len(self.tracks)} 首"

    def schedule_label(self) -> str:
        day_set = set(self.days)
        if day_set == set(ALL_DAYS) or not day_set:
            return "每天"
        if day_set == {"MON", "TUE", "WED", "THU", "FRI"}:
            return "工作日 (周一至五)"
        if day_set == {"SAT", "SUN"}:
            return "周末 (周六、日)"
        names = {
            "MON": "一",
            "TUE": "二",
            "WED": "三",
            "THU": "四",
            "FRI": "五",
            "SAT": "六",
            "SUN": "日",
        }
        ordered = [names[d] for d in ALL_DAYS if d in day_set]
        return "周" + "、".join(ordered)


@dataclass
class AppConfig:
    client_id: str = ""
    refresh_token: str = ""
    alarms: list[Alarm] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AppConfig:
        raw_alarms = data.get("alarms", [])
        alarms = [Alarm(**item) for item in raw_alarms]
        return cls(
            client_id=data.get("client_id", ""),
            refresh_token=data.get("refresh_token", ""),
            alarms=alarms,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "client_id": self.client_id,
            "refresh_token": self.refresh_token,
            "alarms": [asdict(a) for a in self.alarms],
        }


class ConfigStore:
    """Loads and saves `AppConfig` as JSON."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (get_app_data_dir() / "config.json")

    def load(self) -> AppConfig:
        if not self.path.exists():
            return AppConfig()
        data = json.loads(self.path.read_text(encoding="utf-8"))
        return AppConfig.from_dict(data)

    def save(self, config: AppConfig) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(config.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )


def append_log(message: str, log_path: Path | None = None) -> None:
    target = log_path or (get_app_data_dir() / "alarm.log")
    target.parent.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with target.open("a", encoding="utf-8") as fh:
        fh.write(f"[{ts}] {message}\n")
