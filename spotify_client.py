"""Spotify Web API client with PKCE OAuth 2.0 and playback control."""

from __future__ import annotations

import base64
import hashlib
import http.server
import json
import os
import random
import re
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from dataclasses import dataclass
from typing import Any, Callable

REDIRECT_URI = "http://127.0.0.1:8888/callback"
SCOPES = "user-modify-playback-state user-read-playback-state"
AUTH_ENDPOINT = "https://accounts.spotify.com/authorize"
TOKEN_ENDPOINT = "https://accounts.spotify.com/api/token"
API_BASE = "https://api.spotify.com/v1"


def parse_track_uri(raw: str) -> str:
    """Convert a Spotify track URL or URI into canonical `spotify:track:<id>`."""
    text = raw.strip()
    if not text:
        raise ValueError("Track link or URI cannot be empty.")
    if re.fullmatch(r"spotify:track:[A-Za-z0-9]+", text):
        return text
    match = re.search(r"open\.spotify\.com/(?:intl-[a-z-]+/)?track/([A-Za-z0-9]+)", text)
    if match:
        return f"spotify:track:{match.group(1)}"
    raise ValueError(f"Unrecognized Spotify track link or URI: {text}")


def generate_pkce_pair() -> tuple[str, str]:
    """Return `(code_verifier, code_challenge)` for S256 PKCE."""
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).decode("ascii").rstrip("=")
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier, challenge


def build_playback_queue(track_uris: list[str], repeat_count: int = 1, shuffle: bool = False) -> list[str]:
    """Expand `track_uris` across `repeat_count` rounds, optionally shuffling each round."""
    cleaned = [parse_track_uri(u) for u in track_uris if u.strip()]
    if not cleaned:
        raise ValueError("At least one valid Spotify track URI is required.")
    rounds = max(1, repeat_count)
    queue: list[str] = []
    for _ in range(rounds):
        batch = list(cleaned)
        if shuffle and len(batch) > 1:
            random.shuffle(batch)
        queue.extend(batch)
    return queue


def compute_volume_steps(
    start_volume: int,
    target_volume: int,
    duration_seconds: int,
    steps: int = 8,
) -> list[tuple[int, float]]:
    """Return `(volume_percent, sleep_seconds)` pairs to ramp volume smoothly."""
    start = max(0, min(100, int(start_volume)))
    target = max(0, min(100, int(target_volume)))
    total_sec = max(1, int(duration_seconds))
    count = max(1, min(steps, total_sec))
    interval = total_sec / count
    result: list[tuple[int, float]] = []
    for i in range(1, count + 1):
        vol = round(start + (target - start) * (i / count))
        result.append((max(0, min(100, vol)), interval))
    return result


@dataclass
class TrackInfo:
    uri: str
    name: str
    artists: str
    duration_ms: int

    @property
    def display_label(self) -> str:
        secs = self.duration_ms // 1000
        return f"{self.name} — {self.artists} ({secs // 60}:{secs % 60:02d})"


class SpotifyClient:
    """Handles Spotify PKCE auth, token refresh, track lookup, and playback."""

    def __init__(
        self,
        client_id: str = "",
        refresh_token: str = "",
        on_token_update: Callable[[str], None] | None = None,
    ) -> None:
        self.client_id = client_id.strip()
        self.refresh_token = refresh_token.strip()
        self._access_token: str = ""
        self._token_expires_at: float = 0.0
        self._on_token_update = on_token_update

    @property
    def is_authorized(self) -> bool:
        return bool(self.client_id and self.refresh_token)

    def authorize_pkce(self, client_id: str, timeout_seconds: int = 180) -> str:
        """Run interactive browser PKCE login and return the new refresh_token."""
        client_id = client_id.strip()
        if not client_id:
            raise ValueError("Client ID is required.")

        verifier, challenge = generate_pkce_pair()
        state = secrets.token_hex(16)
        params = urllib.parse.urlencode(
            {
                "client_id": client_id,
                "response_type": "code",
                "redirect_uri": REDIRECT_URI,
                "scope": SCOPES,
                "state": state,
                "code_challenge_method": "S256",
                "code_challenge": challenge,
            }
        )
        auth_url = f"{AUTH_ENDPOINT}?{params}"

        result: dict[str, Any] = {}

        class CallbackHandler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                parsed = urllib.parse.urlparse(self.path)
                if parsed.path != "/callback":
                    self.send_response(404)
                    self.end_headers()
                    return
                query = urllib.parse.parse_qs(parsed.query)
                code = query.get("code", [""])[0]
                returned_state = query.get("state", [""])[0]
                err = query.get("error", [""])[0]

                if err or returned_state != state or not code:
                    result["error"] = err or "state mismatch"
                    self._write_html(400, f"<h2>授權失敗</h2><p>{result['error']}</p>")
                    return

                try:
                    token_data = SpotifyClient._post_form(
                        TOKEN_ENDPOINT,
                        {
                            "grant_type": "authorization_code",
                            "code": code,
                            "redirect_uri": REDIRECT_URI,
                            "client_id": client_id,
                            "code_verifier": verifier,
                        },
                    )
                    refresh = token_data.get("refresh_token", "")
                    if not refresh:
                        raise RuntimeError("Spotify 未回傳 refresh_token")
                    result["token_data"] = token_data
                    self._write_html(
                        200,
                        "<h2 style='color:#1DB954'>Spotify 授權成功！</h2>"
                        "<p>你可以關閉此分頁並返回 Spotify 音樂鬧鐘。</p>",
                    )
                except Exception as exc:
                    result["error"] = str(exc)
                    self._write_html(500, f"<h2>授權交換失敗</h2><p>{exc}</p>")

            def _write_html(self, status_code: int, inner_html: str) -> None:
                self.send_response(status_code)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                body = (
                    "<html><body style='font-family:sans-serif;background:#121212;color:#fff;"
                    "display:flex;align-items:center;justify-content:center;height:100vh'>"
                    f"<div style='text-align:center'>{inner_html}</div></body></html>"
                )
                self.wfile.write(body.encode("utf-8"))

            def log_message(self, format: str, *args: Any) -> None:
                return

        server = http.server.HTTPServer(("127.0.0.1", 8888), CallbackHandler)
        server.timeout = 1.0
        try:
            webbrowser.open(auth_url)
            deadline = time.monotonic() + timeout_seconds
            while not result and time.monotonic() < deadline:
                server.handle_request()
        finally:
            server.server_close()

        if not result:
            raise TimeoutError("Spotify 授權逾時，請重新嘗試。")
        if "error" in result:
            raise RuntimeError(f"Spotify 授權失敗：{result['error']}")

        token_data = result["token_data"]
        refresh = token_data["refresh_token"]

        self.client_id = client_id
        self.refresh_token = refresh
        self._access_token = token_data.get("access_token", "")
        self._token_expires_at = time.monotonic() + int(token_data.get("expires_in", 3600)) - 60
        if self._on_token_update:
            self._on_token_update(refresh)
        return refresh

    def ensure_access_token(self) -> str:
        """Return a valid access token, refreshing via refresh_token when needed."""
        if not self.is_authorized:
            raise RuntimeError("Spotify account is not authorized yet.")
        if self._access_token and time.monotonic() < self._token_expires_at:
            return self._access_token

        data = self._post_form(
            TOKEN_ENDPOINT,
            {
                "grant_type": "refresh_token",
                "refresh_token": self.refresh_token,
                "client_id": self.client_id,
            },
        )
        self._access_token = data["access_token"]
        self._token_expires_at = time.monotonic() + int(data.get("expires_in", 3600)) - 60
        new_refresh = data.get("refresh_token")
        if new_refresh and new_refresh != self.refresh_token:
            self.refresh_token = new_refresh
            if self._on_token_update:
                self._on_token_update(new_refresh)
        return self._access_token

    def get_track_info(self, track_link_or_uri: str) -> TrackInfo:
        uri = parse_track_uri(track_link_or_uri)
        track_id = uri.split(":")[-1]
        data = self._api_request("GET", f"/tracks/{track_id}")
        artists = ", ".join(a["name"] for a in data.get("artists", []))
        return TrackInfo(
            uri=uri,
            name=data.get("name", "Unknown Track"),
            artists=artists or "Unknown Artist",
            duration_ms=int(data.get("duration_ms", 0)),
        )

    def search_tracks(self, query: str, limit: int = 8) -> list[TrackInfo]:
        q = query.strip()
        if not q:
            return []
        encoded = urllib.parse.urlencode({"q": q, "type": "track", "limit": limit})
        data = self._api_request("GET", f"/search?{encoded}")
        items = data.get("tracks", {}).get("items", [])
        results: list[TrackInfo] = []
        for item in items:
            artists = ", ".join(a["name"] for a in item.get("artists", []))
            results.append(
                TrackInfo(
                    uri=item["uri"],
                    name=item.get("name", ""),
                    artists=artists,
                    duration_ms=int(item.get("duration_ms", 0)),
                )
            )
        return results

    def get_devices(self) -> list[dict[str, Any]]:
        data = self._api_request("GET", "/me/player/devices")
        return list(data.get("devices", []))

    def set_volume(self, volume_percent: int, device_id: str = "") -> None:
        """Set playback volume (0-100) on the target device, ignoring unsupported-device errors."""
        vol = max(0, min(100, int(volume_percent)))
        params: dict[str, Any] = {"volume_percent": vol}
        if device_id:
            params["device_id"] = device_id
        query = urllib.parse.urlencode(params)
        try:
            self._api_request("PUT", f"/me/player/volume?{query}")
        except RuntimeError:
            pass

    def play_tracks(
        self,
        track_uris: list[str],
        repeat_count: int = 2,
        shuffle: bool = False,
        device_id: str = "",
        fade_in_enabled: bool = False,
        fade_in_start: int = 10,
        fade_in_target: int = 80,
        fade_in_seconds: int = 15,
    ) -> str:
        """Start playback of `track_uris` queued `repeat_count` times with optional shuffle and volume fade-in."""
        queue = build_playback_queue(track_uris, repeat_count=repeat_count, shuffle=shuffle)
        devices = self.get_devices()
        target = self._pick_device(devices, device_id)

        if target is None and os.name == "nt":
            os.startfile("spotify:")
            deadline = time.monotonic() + 25
            while time.monotonic() < deadline:
                time.sleep(2)
                devices = self.get_devices()
                target = self._pick_device(devices, device_id)
                if target is not None:
                    break

        if target is None:
            raise RuntimeError("No active Spotify device found. Please open Spotify on your computer or phone.")

        dev_id = target["id"]
        query = urllib.parse.urlencode({"device_id": dev_id})
        for endpoint in (
            f"/me/player/shuffle?state=false&{query}",
            f"/me/player/repeat?state=off&{query}",
        ):
            try:
                self._api_request("PUT", endpoint)
            except RuntimeError:
                pass

        if fade_in_enabled:
            self.set_volume(fade_in_start, dev_id)

        self._api_request("PUT", f"/me/player/play?{query}", body={"uris": queue})

        if fade_in_enabled:
            for vol, delay in compute_volume_steps(fade_in_start, fade_in_target, fade_in_seconds):
                time.sleep(delay)
                self.set_volume(vol, dev_id)

        return target.get("name", "Spotify Device")

    def play_track(self, track_uri: str, repeat_count: int = 2, device_id: str = "") -> str:
        """Start playback of a single `track_uri` queued `repeat_count` times."""
        return self.play_tracks([track_uri], repeat_count=repeat_count, device_id=device_id)

    @staticmethod
    def _pick_device(devices: list[dict[str, Any]], preferred_id: str) -> dict[str, Any] | None:
        if not devices:
            return None
        if preferred_id:
            for dev in devices:
                if dev.get("id") == preferred_id:
                    return dev
        for dev in devices:
            if dev.get("is_active"):
                return dev
        for dev in devices:
            if dev.get("type") == "Computer":
                return dev
        return devices[0]

    def _api_request(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        token = self.ensure_access_token()
        url = f"{API_BASE}{path}"
        raw_body = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Authorization": f"Bearer {token}"}
        if raw_body is not None:
            headers["Content-Type"] = "application/json"

        req = urllib.request.Request(url, data=raw_body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                if resp.status == 204:
                    return {}
                payload = resp.read().decode("utf-8", errors="replace").strip()
                if not payload:
                    return {}
                try:
                    return json.loads(payload)
                except json.JSONDecodeError:
                    return {}
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Spotify API error ({exc.code}): {detail}") from exc

    @staticmethod
    def _post_form(url: str, form: dict[str, str]) -> dict[str, Any]:
        encoded = urllib.parse.urlencode(form).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=encoded,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Spotify OAuth error ({exc.code}): {detail}") from exc
