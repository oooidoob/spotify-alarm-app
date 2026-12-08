"""Spotify Music Alarm — Windows Desktop Application."""

from __future__ import annotations

import argparse
import ctypes
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk
import webbrowser

from scheduler import delete_alarm_task, sync_alarm_task
from spotify_client import REDIRECT_URI, SpotifyClient, TrackInfo, parse_track_uri
from storage import ALL_DAYS, Alarm, AppConfig, ConfigStore, append_log

BG = "#121212"
SURFACE = "#181818"
SURFACE_ALT = "#242424"
BORDER = "#2E2E2E"
GREEN = "#1DB954"
GREEN_HOVER = "#1ED760"
TEXT = "#FFFFFF"
MUTED = "#B3B3B3"
DANGER = "#E5534B"

DAY_LABELS = [
    ("MON", "一"),
    ("TUE", "二"),
    ("WED", "三"),
    ("THU", "四"),
    ("FRI", "五"),
    ("SAT", "六"),
    ("SUN", "日"),
]


def enable_dpi_awareness() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def make_button(
    parent: tk.Misc,
    text: str,
    command,
    bg: str = SURFACE_ALT,
    fg: str = TEXT,
    padx: int = 14,
    pady: int = 7,
    bold: bool = False,
) -> tk.Button:
    font = ("Microsoft YaHei UI", 9, "bold" if bold else "normal")
    return tk.Button(
        parent,
        text=text,
        command=command,
        bg=bg,
        fg=fg,
        activebackground=GREEN_HOVER if bg == GREEN else "#333333",
        activeforeground="#000000" if bg == GREEN else TEXT,
        relief="flat",
        bd=0,
        cursor="hand2",
        font=font,
        padx=padx,
        pady=pady,
    )


class SetupDialog(tk.Toplevel):
    """Guides the user through entering Client ID and completing PKCE OAuth."""

    def __init__(self, parent: tk.Tk, app: "SpotifyAlarmApp") -> None:
        super().__init__(parent)
        self.app = app
        self.title("連接 Spotify 帳號")
        self.configure(bg=BG)
        self.geometry("520x420")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        wrap = tk.Frame(self, bg=BG, padx=24, pady=20)
        wrap.pack(fill="both", expand=True)

        tk.Label(
            wrap,
            text="連接你的 Spotify 帳號",
            bg=BG,
            fg=TEXT,
            font=("Microsoft YaHei UI", 14, "bold"),
            anchor="w",
        ).pack(fill="x")

        steps_text = (
            "1. 開啟 Spotify Developer Dashboard 並登入，點擊 Create app\n"
            "2. Redirect URIs 必須填寫下方回呼網址，APIs 勾選 Web API\n"
            "3. 建立後在 Settings 複製 Client ID 貼到下方，點擊授權即可"
        )
        tk.Label(
            wrap,
            text=steps_text,
            bg=BG,
            fg=MUTED,
            justify="left",
            font=("Microsoft YaHei UI", 9),
            anchor="w",
        ).pack(fill="x", pady=(10, 12))

        link_row = tk.Frame(wrap, bg=BG)
        link_row.pack(fill="x", pady=(0, 12))
        make_button(
            link_row,
            "開啟 Spotify Developer Dashboard",
            lambda: webbrowser.open("https://developer.spotify.com/dashboard"),
        ).pack(side="left")

        uri_box = tk.Frame(wrap, bg=SURFACE, padx=12, pady=10, highlightthickness=1, highlightbackground=BORDER)
        uri_box.pack(fill="x", pady=(0, 14))
        tk.Label(uri_box, text="回呼網址 (Redirect URI):", bg=SURFACE, fg=MUTED, font=("Microsoft YaHei UI", 8)).pack(
            anchor="w"
        )
        uri_inner = tk.Frame(uri_box, bg=SURFACE)
        uri_inner.pack(fill="x", pady=(4, 0))
        tk.Label(uri_inner, text=REDIRECT_URI, bg=SURFACE, fg=GREEN, font=("Consolas", 10, "bold")).pack(side="left")
        make_button(
            uri_inner,
            "複製網址",
            self._copy_redirect,
            padx=10,
            pady=3,
        ).pack(side="right")

        tk.Label(wrap, text="Spotify Client ID", bg=BG, fg=TEXT, font=("Microsoft YaHei UI", 9, "bold")).pack(
            anchor="w"
        )
        self.client_id_var = tk.StringVar(value=self.app.config.client_id)
        entry = tk.Entry(
            wrap,
            textvariable=self.client_id_var,
            bg=SURFACE_ALT,
            fg=TEXT,
            insertbackground=TEXT,
            relief="flat",
            font=("Consolas", 10),
        )
        entry.pack(fill="x", ipady=8, pady=(6, 14))

        self.status_var = tk.StringVar(value="")
        tk.Label(
            wrap,
            textvariable=self.status_var,
            bg=BG,
            fg=MUTED,
            font=("Microsoft YaHei UI", 9),
            wraplength=460,
            justify="left",
        ).pack(anchor="w", pady=(0, 8))

        btn_row = tk.Frame(wrap, bg=BG)
        btn_row.pack(fill="x", side="bottom")
        self.auth_btn = make_button(
            btn_row,
            "前往瀏覽器授權",
            self._start_auth,
            bg=GREEN,
            fg="#000000",
            bold=True,
        )
        self.auth_btn.pack(side="right")
        make_button(btn_row, "取消", self.destroy).pack(side="right", padx=(0, 8))

    def _copy_redirect(self) -> None:
        self.clipboard_clear()
        self.clipboard_append(REDIRECT_URI)
        self.status_var.set("已複製回呼網址到剪貼簿。")

    def _start_auth(self) -> None:
        client_id = self.client_id_var.get().strip()
        if not client_id:
            messagebox.showwarning("提示", "請先輸入 Spotify Client ID。", parent=self)
            return
        self.auth_btn.configure(state="disabled")
        self.status_var.set("正在開啟瀏覽器，請在頁面中點擊 Agree 同意授權...")

        def worker() -> None:
            try:
                refresh = self.app.client.authorize_pkce(client_id)
                self.app.root.after(0, lambda: self._on_auth_success(client_id, refresh))
            except Exception as exc:
                err_msg = str(exc)
                self.app.root.after(0, lambda m=err_msg: self._on_auth_error(m))

        threading.Thread(target=worker, daemon=True).start()

    def _on_auth_success(self, client_id: str, refresh_token: str) -> None:
        self.app.config.client_id = client_id
        self.app.config.refresh_token = refresh_token
        self.app.save_config()
        self.app.refresh_ui()
        if self.winfo_exists():
            messagebox.showinfo("授權成功", "Spotify 帳號已連接，現在可以建立音樂鬧鐘了！", parent=self)
            self.destroy()
        else:
            messagebox.showinfo("授權成功", "Spotify 帳號已連接，現在可以建立音樂鬧鐘了！", parent=self.app.root)

    def _on_auth_error(self, message: str) -> None:
        if self.winfo_exists():
            self.auth_btn.configure(state="normal")
            self.status_var.set(f"授權失敗：{message}")
            messagebox.showerror("授權失敗", message, parent=self)
        else:
            messagebox.showerror("授權失敗", message, parent=self.app.root)


class AlarmEditorDialog(tk.Toplevel):
    """Dialog for creating or editing a Spotify alarm with multi-track, shuffle, and fade-in."""

    def __init__(self, parent: tk.Tk, app: "SpotifyAlarmApp", existing: Alarm | None = None) -> None:
        super().__init__(parent)
        self.app = app
        self.existing = existing
        self.title("編輯鬧鐘" if existing else "新增 Spotify 鬧鐘")
        self.configure(bg=BG)
        self.geometry("580x740")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        self._search_results: list[TrackInfo] = []
        self._devices: list[dict] = []
        self._selected_tracks: list[dict[str, str]] = [dict(t) for t in existing.tracks] if existing else []

        wrap = tk.Frame(self, bg=BG, padx=22, pady=16)
        wrap.pack(fill="both", expand=True)

        # Time & Repeat row
        top_row = tk.Frame(wrap, bg=BG)
        top_row.pack(fill="x", pady=(0, 10))

        time_frame = tk.Frame(top_row, bg=BG)
        time_frame.pack(side="left")
        tk.Label(time_frame, text="響鈴時間", bg=BG, fg=MUTED, font=("Microsoft YaHei UI", 9)).pack(anchor="w")
        spin_row = tk.Frame(time_frame, bg=BG)
        spin_row.pack(anchor="w", pady=(4, 0))
        hh, mm = (existing.time.split(":") if existing else ("08", "00"))
        self.hour_var = tk.StringVar(value=hh)
        self.min_var = tk.StringVar(value=mm)
        tk.Spinbox(
            spin_row,
            from_=0,
            to=23,
            format="%02.0f",
            textvariable=self.hour_var,
            width=4,
            font=("Consolas", 13, "bold"),
            bg=SURFACE_ALT,
            fg=TEXT,
            buttonbackground=SURFACE_ALT,
            relief="flat",
        ).pack(side="left")
        tk.Label(spin_row, text=" : ", bg=BG, fg=TEXT, font=("Consolas", 13, "bold")).pack(side="left")
        tk.Spinbox(
            spin_row,
            from_=0,
            to=59,
            format="%02.0f",
            textvariable=self.min_var,
            width=4,
            font=("Consolas", 13, "bold"),
            bg=SURFACE_ALT,
            fg=TEXT,
            buttonbackground=SURFACE_ALT,
            relief="flat",
        ).pack(side="left")

        rep_frame = tk.Frame(top_row, bg=BG)
        rep_frame.pack(side="left", padx=(28, 0))
        tk.Label(rep_frame, text="循環輪數", bg=BG, fg=MUTED, font=("Microsoft YaHei UI", 9)).pack(anchor="w")
        self.repeat_var = tk.IntVar(value=existing.repeat_count if existing else 2)
        tk.Spinbox(
            rep_frame,
            from_=1,
            to=10,
            textvariable=self.repeat_var,
            width=4,
            font=("Consolas", 13, "bold"),
            bg=SURFACE_ALT,
            fg=TEXT,
            buttonbackground=SURFACE_ALT,
            relief="flat",
        ).pack(anchor="w", pady=(4, 0))

        self.shuffle_var = tk.BooleanVar(value=existing.shuffle if existing else False)
        tk.Checkbutton(
            top_row,
            text="多首歌隨機播放",
            variable=self.shuffle_var,
            bg=BG,
            fg=TEXT,
            selectcolor=SURFACE_ALT,
            activebackground=BG,
            activeforeground=TEXT,
            font=("Microsoft YaHei UI", 9, "bold"),
        ).pack(side="left", padx=(24, 0), pady=(18, 0))

        # Search Spotify
        tk.Label(wrap, text="搜尋 Spotify 歌曲（雙擊或點「加入歌單」）", bg=BG, fg=MUTED, font=("Microsoft YaHei UI", 9)).pack(
            anchor="w"
        )
        search_row = tk.Frame(wrap, bg=BG)
        search_row.pack(fill="x", pady=(4, 6))
        self.search_var = tk.StringVar()
        search_entry = tk.Entry(
            search_row,
            textvariable=self.search_var,
            bg=SURFACE_ALT,
            fg=TEXT,
            insertbackground=TEXT,
            relief="flat",
            font=("Microsoft YaHei UI", 10),
        )
        search_entry.pack(side="left", fill="x", expand=True, ipady=5, padx=(0, 8))
        search_entry.bind("<Return>", lambda _e: self._do_search())
        make_button(search_row, "搜尋", self._do_search, bg=GREEN, fg="#000000", bold=True, pady=4).pack(side="left")
        make_button(search_row, "+ 加入歌單", self._add_selected_search_result, pady=4).pack(side="left", padx=(6, 0))

        self.results_list = tk.Listbox(
            wrap,
            height=4,
            bg=SURFACE,
            fg=TEXT,
            selectbackground=GREEN,
            selectforeground="#000000",
            relief="flat",
            highlightthickness=1,
            highlightbackground=BORDER,
            font=("Microsoft YaHei UI", 9),
        )
        self.results_list.pack(fill="x", pady=(0, 8))
        self.results_list.bind("<Double-Button-1>", lambda _e: self._add_selected_search_result())

        # Direct URI / Link add
        link_row = tk.Frame(wrap, bg=BG)
        link_row.pack(fill="x", pady=(0, 8))
        self.uri_var = tk.StringVar()
        tk.Entry(
            link_row,
            textvariable=self.uri_var,
            bg=SURFACE_ALT,
            fg=TEXT,
            insertbackground=TEXT,
            relief="flat",
            font=("Consolas", 9),
        ).pack(side="left", fill="x", expand=True, ipady=5, padx=(0, 8))
        make_button(link_row, "貼上連結加入", self._add_link_track, pady=4).pack(side="right")

        # Selected alarm playlist
        playlist_hdr = tk.Frame(wrap, bg=BG)
        playlist_hdr.pack(fill="x")
        tk.Label(playlist_hdr, text="鬧鐘歌單（可加入多首）", bg=BG, fg=MUTED, font=("Microsoft YaHei UI", 9)).pack(
            side="left"
        )
        make_button(playlist_hdr, "移除選中", self._remove_selected_track, padx=8, pady=2).pack(side="right")

        self.playlist_box = tk.Listbox(
            wrap,
            height=4,
            bg=SURFACE,
            fg=GREEN,
            selectbackground=SURFACE_ALT,
            selectforeground=TEXT,
            relief="flat",
            highlightthickness=1,
            highlightbackground=BORDER,
            font=("Microsoft YaHei UI", 9),
        )
        self.playlist_box.pack(fill="x", pady=(4, 10))
        self._refresh_playlist_box()

        # Volume Fade-In
        fade_box = tk.Frame(wrap, bg=SURFACE, padx=12, pady=8, highlightthickness=1, highlightbackground=BORDER)
        fade_box.pack(fill="x", pady=(0, 10))
        fade_top = tk.Frame(fade_box, bg=SURFACE)
        fade_top.pack(fill="x")
        self.fade_enabled_var = tk.BooleanVar(value=existing.fade_in_enabled if existing else False)
        tk.Checkbutton(
            fade_top,
            text="啟用漸強音量",
            variable=self.fade_enabled_var,
            bg=SURFACE,
            fg=TEXT,
            selectcolor=SURFACE_ALT,
            activebackground=SURFACE,
            activeforeground=TEXT,
            font=("Microsoft YaHei UI", 9, "bold"),
        ).pack(side="left")

        fade_params = tk.Frame(fade_box, bg=SURFACE)
        fade_params.pack(fill="x", pady=(4, 0))
        self.fade_start_var = tk.IntVar(value=existing.fade_in_start_volume if existing else 10)
        self.fade_target_var = tk.IntVar(value=existing.fade_in_target_volume if existing else 80)
        self.fade_sec_var = tk.IntVar(value=existing.fade_in_seconds if existing else 15)

        for label, var, lo, hi in (
            ("起始音量(%)", self.fade_start_var, 0, 100),
            ("目標音量(%)", self.fade_target_var, 10, 100),
            ("漸強時長(秒)", self.fade_sec_var, 3, 60),
        ):
            tk.Label(fade_params, text=label, bg=SURFACE, fg=MUTED, font=("Microsoft YaHei UI", 8)).pack(side="left")
            tk.Spinbox(
                fade_params,
                from_=lo,
                to=hi,
                textvariable=var,
                width=4,
                font=("Consolas", 10),
                bg=SURFACE_ALT,
                fg=TEXT,
                buttonbackground=SURFACE_ALT,
                relief="flat",
            ).pack(side="left", padx=(4, 12))

        # Days of week
        days_header = tk.Frame(wrap, bg=BG)
        days_header.pack(fill="x")
        tk.Label(days_header, text="重複日期", bg=BG, fg=MUTED, font=("Microsoft YaHei UI", 9)).pack(side="left")
        make_button(days_header, "週末", lambda: self._set_days(["SAT", "SUN"]), padx=8, pady=2).pack(side="right")
        make_button(
            days_header,
            "工作日",
            lambda: self._set_days(["MON", "TUE", "WED", "THU", "FRI"]),
            padx=8,
            pady=2,
        ).pack(side="right", padx=(0, 4))
        make_button(days_header, "每天", lambda: self._set_days(ALL_DAYS), padx=8, pady=2).pack(
            side="right", padx=(0, 4)
        )

        days_row = tk.Frame(wrap, bg=BG)
        days_row.pack(fill="x", pady=(4, 10))
        initial_days = set(existing.days if existing else ALL_DAYS)
        self.day_vars: dict[str, tk.BooleanVar] = {}
        for code, label in DAY_LABELS:
            var = tk.BooleanVar(value=code in initial_days)
            self.day_vars[code] = var
            tk.Checkbutton(
                days_row,
                text=f"週{label}",
                variable=var,
                bg=BG,
                fg=TEXT,
                selectcolor=SURFACE_ALT,
                activebackground=BG,
                activeforeground=TEXT,
                font=("Microsoft YaHei UI", 9),
            ).pack(side="left", padx=(0, 6))

        # Device selector
        dev_row = tk.Frame(wrap, bg=BG)
        dev_row.pack(fill="x", pady=(0, 12))
        tk.Label(dev_row, text="播放裝置", bg=BG, fg=MUTED, font=("Microsoft YaHei UI", 9)).pack(anchor="w")
        dev_inner = tk.Frame(dev_row, bg=BG)
        dev_inner.pack(fill="x", pady=(4, 0))
        self.device_var = tk.StringVar(value=existing.device_name if existing else "自動選擇裝置")
        self.device_combo = ttk.Combobox(dev_inner, textvariable=self.device_var, state="readonly")
        self.device_combo["values"] = ["自動選擇裝置"]
        self.device_combo.pack(side="left", fill="x", expand=True, padx=(0, 8))
        make_button(dev_inner, "重新整理裝置", self._load_devices, pady=4).pack(side="right")

        # Save / Cancel
        footer = tk.Frame(wrap, bg=BG)
        footer.pack(fill="x", side="bottom")
        make_button(footer, "儲存鬧鐘", self._save, bg=GREEN, fg="#000000", bold=True).pack(side="right")
        make_button(footer, "取消", self.destroy).pack(side="right", padx=(0, 8))

        self._load_devices()

    def _refresh_playlist_box(self) -> None:
        self.playlist_box.delete(0, tk.END)
        if not self._selected_tracks:
            self.playlist_box.insert(tk.END, "（尚未加入歌曲）")
            return
        for idx, t in enumerate(self._selected_tracks, 1):
            label = t.get("name") or t.get("uri", "")
            if t.get("artist"):
                label = f"{label} — {t['artist']}"
            self.playlist_box.insert(tk.END, f"{idx}. {label}")

    def _set_days(self, target_days: list[str]) -> None:
        target = set(target_days)
        for code, var in self.day_vars.items():
            var.set(code in target)

    def _do_search(self) -> None:
        query = self.search_var.get().strip()
        if not query:
            return
        if not self.app.client.is_authorized:
            messagebox.showwarning("提示", "請先連接 Spotify 帳號後再搜尋歌曲。", parent=self)
            return
        self.results_list.delete(0, tk.END)
        self.results_list.insert(tk.END, "正在搜尋...")

        def worker() -> None:
            try:
                tracks = self.app.client.search_tracks(query)
                self.after(0, lambda: self._populate_search(tracks))
            except Exception as exc:
                err_msg = str(exc)
                self.after(0, lambda m=err_msg: messagebox.showerror("搜尋失敗", m, parent=self))

        threading.Thread(target=worker, daemon=True).start()

    def _populate_search(self, tracks: list[TrackInfo]) -> None:
        self._search_results = tracks
        self.results_list.delete(0, tk.END)
        if not tracks:
            self.results_list.insert(tk.END, "找不到相關歌曲")
            return
        for t in tracks:
            self.results_list.insert(tk.END, t.display_label)

    def _add_selected_search_result(self) -> None:
        sel = self.results_list.curselection()
        if not sel or sel[0] >= len(self._search_results):
            return
        track = self._search_results[sel[0]]
        self._selected_tracks.append({"uri": track.uri, "name": track.name, "artist": track.artists})
        self._refresh_playlist_box()

    def _add_link_track(self) -> None:
        raw = self.uri_var.get().strip()
        if not raw:
            return
        try:
            uri = parse_track_uri(raw)
        except ValueError as exc:
            messagebox.showwarning("提示", str(exc), parent=self)
            return

        name, artist = uri, ""
        if self.app.client.is_authorized:
            try:
                info = self.app.client.get_track_info(uri)
                name, artist = info.name, info.artists
            except Exception:
                pass
        self._selected_tracks.append({"uri": uri, "name": name, "artist": artist})
        self.uri_var.set("")
        self._refresh_playlist_box()

    def _remove_selected_track(self) -> None:
        sel = self.playlist_box.curselection()
        if not sel or not self._selected_tracks:
            return
        idx = sel[0]
        if 0 <= idx < len(self._selected_tracks):
            self._selected_tracks.pop(idx)
            self._refresh_playlist_box()

    def _load_devices(self) -> None:
        if not self.app.client.is_authorized:
            return

        def worker() -> None:
            try:
                devices = self.app.client.get_devices()
                self.after(0, lambda: self._apply_devices(devices))
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _apply_devices(self, devices: list[dict]) -> None:
        self._devices = devices
        options = ["自動選擇裝置"] + [f"{d.get('name')} ({d.get('type')})" for d in devices]
        self.device_combo["values"] = options

    def _save(self) -> None:
        try:
            hour = int(self.hour_var.get())
            minute = int(self.min_var.get())
            if not (0 <= hour <= 23 and 0 <= minute <= 59):
                raise ValueError
            time_str = f"{hour:02d}:{minute:02d}"
        except ValueError:
            messagebox.showwarning("提示", "請輸入有效的時間（00:00 - 23:59）。", parent=self)
            return

        if not self._selected_tracks and self.uri_var.get().strip():
            self._add_link_track()

        if not self._selected_tracks:
            messagebox.showwarning("提示", "請至少加入一首歌曲到鬧鐘歌單。", parent=self)
            return

        selected_days = [code for code, var in self.day_vars.items() if var.get()]
        if not selected_days:
            messagebox.showwarning("提示", "請至少選擇一天重複日期。", parent=self)
            return

        device_label = self.device_var.get()
        device_id = ""
        for d in self._devices:
            if f"{d.get('name')} ({d.get('type')})" == device_label:
                device_id = d.get("id", "")
                break

        alarm = self.existing or Alarm()
        alarm.time = time_str
        alarm.tracks = list(self._selected_tracks)
        alarm.track_uri = alarm.tracks[0]["uri"]
        alarm.track_name = alarm.tracks[0].get("name", "")
        alarm.artist_name = alarm.tracks[0].get("artist", "")
        alarm.repeat_count = max(1, int(self.repeat_var.get()))
        alarm.shuffle = bool(self.shuffle_var.get())
        alarm.fade_in_enabled = bool(self.fade_enabled_var.get())
        alarm.fade_in_start_volume = max(0, min(100, int(self.fade_start_var.get())))
        alarm.fade_in_target_volume = max(0, min(100, int(self.fade_target_var.get())))
        alarm.fade_in_seconds = max(3, min(60, int(self.fade_sec_var.get())))
        alarm.days = selected_days
        alarm.device_id = device_id
        alarm.device_name = device_label or "自動選擇裝置"

        if self.existing is None:
            self.app.config.alarms.append(alarm)

        try:
            sync_alarm_task(alarm)
        except Exception as exc:
            messagebox.showerror("排程工作註冊失敗", str(exc), parent=self)
            return

        self.app.save_config()
        self.app.refresh_ui()
        self.destroy()


class SpotifyAlarmApp:
    """Main Tkinter application controller."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Spotify 音樂鬧鐘")
        self.root.configure(bg=BG)
        self.root.geometry("680x560")
        self.root.minsize(600, 480)

        self.store = ConfigStore()
        self.config: AppConfig = self.store.load()
        self.client = SpotifyClient(
            client_id=self.config.client_id,
            refresh_token=self.config.refresh_token,
            on_token_update=self._persist_refresh_token,
        )

        self._build_layout()
        self.refresh_ui()

    def _persist_refresh_token(self, new_token: str) -> None:
        self.config.refresh_token = new_token
        self.store.save(self.config)

    def save_config(self) -> None:
        self.store.save(self.config)

    def _build_layout(self) -> None:
        header = tk.Frame(self.root, bg=SURFACE, padx=20, pady=14)
        header.pack(fill="x")

        title_box = tk.Frame(header, bg=SURFACE)
        title_box.pack(side="left")
        tk.Label(
            title_box,
            text="Spotify 音樂鬧鐘",
            bg=SURFACE,
            fg=TEXT,
            font=("Microsoft YaHei UI", 15, "bold"),
        ).pack(anchor="w")
        self.conn_label = tk.Label(title_box, text="", bg=SURFACE, fg=MUTED, font=("Microsoft YaHei UI", 9))
        self.conn_label.pack(anchor="w", pady=(2, 0))

        actions = tk.Frame(header, bg=SURFACE)
        actions.pack(side="right")
        self.auth_btn = make_button(actions, "連接 Spotify", self._open_setup)
        self.auth_btn.pack(side="left", padx=(0, 8))
        make_button(
            actions,
            "+ 新增鬧鐘",
            self._open_new_alarm,
            bg=GREEN,
            fg="#000000",
            bold=True,
        ).pack(side="left")

        body = tk.Frame(self.root, bg=BG, padx=20, pady=16)
        body.pack(fill="both", expand=True)

        self.canvas = tk.Canvas(body, bg=BG, highlightthickness=0)
        scrollbar = ttk.Scrollbar(body, orient="vertical", command=self.canvas.yview)
        self.list_frame = tk.Frame(self.canvas, bg=BG)

        self.list_frame.bind(
            "<Configure>",
            lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self.canvas_window = self.canvas.create_window((0, 0), window=self.list_frame, anchor="nw")
        self.canvas.bind(
            "<Configure>",
            lambda e: self.canvas.itemconfigure(self.canvas_window, width=e.width),
        )
        self.canvas.configure(yscrollcommand=scrollbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self.status_bar = tk.Label(
            self.root,
            text="提示：鬧鐘由 Windows 工作排程器準時觸發，關閉本視窗後依然生效。",
            bg=SURFACE,
            fg=MUTED,
            anchor="w",
            padx=20,
            pady=8,
            font=("Microsoft YaHei UI", 8),
        )
        self.status_bar.pack(fill="x", side="bottom")

    def refresh_ui(self) -> None:
        if self.client.is_authorized:
            self.conn_label.configure(text="● 已連接 Spotify Web API", fg=GREEN)
            self.auth_btn.configure(text="重新授權")
        else:
            self.conn_label.configure(text="○ 尚未連接 Spotify 帳號", fg=MUTED)
            self.auth_btn.configure(text="連接 Spotify")

        for child in self.list_frame.winfo_children():
            child.destroy()

        if not self.config.alarms:
            empty = tk.Frame(self.list_frame, bg=SURFACE, padx=24, pady=36)
            empty.pack(fill="x", pady=12)
            tk.Label(
                empty,
                text="尚未設定任何鬧鐘",
                bg=SURFACE,
                fg=TEXT,
                font=("Microsoft YaHei UI", 12, "bold"),
            ).pack()
            tk.Label(
                empty,
                text="點擊右上角「連接 Spotify」完成一次授權後，即可新增每日 Spotify 音樂鬧鐘。",
                bg=SURFACE,
                fg=MUTED,
                font=("Microsoft YaHei UI", 9),
            ).pack(pady=(6, 0))
            return

        for alarm in sorted(self.config.alarms, key=lambda a: a.time):
            self._render_alarm_card(alarm)

    def _render_alarm_card(self, alarm: Alarm) -> None:
        card = tk.Frame(
            self.list_frame,
            bg=SURFACE,
            padx=18,
            pady=14,
            highlightthickness=1,
            highlightbackground=BORDER,
        )
        card.pack(fill="x", pady=(0, 10))

        left = tk.Frame(card, bg=SURFACE)
        left.pack(side="left", fill="x", expand=True)

        top = tk.Frame(left, bg=SURFACE)
        top.pack(fill="x")
        tk.Label(
            top,
            text=alarm.time,
            bg=SURFACE,
            fg=TEXT if alarm.enabled else MUTED,
            font=("Consolas", 22, "bold"),
        ).pack(side="left")
        extras = [f"×{alarm.repeat_count} 輪", alarm.schedule_label()]
        if alarm.shuffle and len(alarm.get_track_uris()) > 1:
            extras.append("隨機")
        if alarm.fade_in_enabled:
            extras.append(f"漸強 {alarm.fade_in_start_volume}%→{alarm.fade_in_target_volume}%")
        tk.Label(
            top,
            text="  " + "  ·  ".join(extras),
            bg=SURFACE,
            fg=GREEN if alarm.enabled else MUTED,
            font=("Microsoft YaHei UI", 9, "bold"),
        ).pack(side="left", pady=(6, 0))

        tk.Label(
            left,
            text=alarm.tracks_summary(),
            bg=SURFACE,
            fg=TEXT if alarm.enabled else MUTED,
            font=("Microsoft YaHei UI", 10),
            anchor="w",
        ).pack(fill="x", pady=(4, 0))
        tk.Label(
            left,
            text=f"裝置：{alarm.device_name}",
            bg=SURFACE,
            fg=MUTED,
            font=("Microsoft YaHei UI", 8),
            anchor="w",
        ).pack(fill="x", pady=(2, 0))

        right = tk.Frame(card, bg=SURFACE)
        right.pack(side="right", padx=(12, 0))
        make_button(
            right,
            "已啟用" if alarm.enabled else "已暫停",
            lambda a=alarm: self._toggle_alarm(a),
            bg=GREEN if alarm.enabled else SURFACE_ALT,
            fg="#000000" if alarm.enabled else MUTED,
            padx=10,
            pady=5,
        ).pack(side="left", padx=(0, 6))
        make_button(right, "試播", lambda a=alarm: self._test_play(a), padx=10, pady=5).pack(side="left", padx=(0, 6))
        make_button(right, "編輯", lambda a=alarm: self._open_edit_alarm(a), padx=10, pady=5).pack(
            side="left", padx=(0, 6)
        )
        make_button(
            right,
            "刪除",
            lambda a=alarm: self._delete_alarm(a),
            bg=SURFACE_ALT,
            fg=DANGER,
            padx=10,
            pady=5,
        ).pack(side="left")

    def _open_setup(self) -> None:
        SetupDialog(self.root, self)

    def _open_new_alarm(self) -> None:
        if not self.client.is_authorized:
            messagebox.showinfo("提示", "請先點擊「連接 Spotify」完成帳號授權。", parent=self.root)
            self._open_setup()
            return
        AlarmEditorDialog(self.root, self)

    def _open_edit_alarm(self, alarm: Alarm) -> None:
        AlarmEditorDialog(self.root, self, existing=alarm)

    def _toggle_alarm(self, alarm: Alarm) -> None:
        alarm.enabled = not alarm.enabled
        try:
            sync_alarm_task(alarm)
        except Exception as exc:
            alarm.enabled = not alarm.enabled
            messagebox.showerror("更新排程工作失敗", str(exc), parent=self.root)
            return
        self.save_config()
        self.refresh_ui()

    def _delete_alarm(self, alarm: Alarm) -> None:
        if not messagebox.askyesno("確認刪除", f"確定要刪除 {alarm.time} 的鬧鐘嗎？", parent=self.root):
            return
        delete_alarm_task(alarm.id)
        self.config.alarms = [a for a in self.config.alarms if a.id != alarm.id]
        self.save_config()
        self.refresh_ui()

    def _test_play(self, alarm: Alarm) -> None:
        self.status_bar.configure(text=f"正在嘗試播放：{alarm.tracks_summary()}...")

        def worker() -> None:
            try:
                dev = self.client.play_tracks(
                    alarm.get_track_uris(),
                    repeat_count=alarm.repeat_count,
                    shuffle=alarm.shuffle,
                    device_id=alarm.device_id,
                    fade_in_enabled=alarm.fade_in_enabled,
                    fade_in_start=alarm.fade_in_start_volume,
                    fade_in_target=alarm.fade_in_target_volume,
                    fade_in_seconds=alarm.fade_in_seconds,
                )
                self.root.after(
                    0,
                    lambda d=dev: self.status_bar.configure(
                        text=f"已在裝置 {d} 開始播放 {alarm.tracks_summary()}。"
                    ),
                )
            except Exception as exc:
                err_msg = str(exc)
                self.root.after(
                    0,
                    lambda m=err_msg: (
                        self.status_bar.configure(text=f"播放失敗：{m}"),
                        messagebox.showerror("播放失敗", m, parent=self.root),
                    ),
                )

        threading.Thread(target=worker, daemon=True).start()


def run_trigger(alarm_id: str) -> int:
    """Headless entrypoint invoked by Windows Task Scheduler."""
    store = ConfigStore()
    config = store.load()
    alarm = next((a for a in config.alarms if a.id == alarm_id), None)
    if alarm is None:
        append_log(f"Alarm '{alarm_id}' not found; skipping.")
        return 1
    if not alarm.enabled:
        append_log(f"Alarm '{alarm_id}' is disabled; skipping.")
        return 0

    def save_token(new_token: str) -> None:
        config.refresh_token = new_token
        store.save(config)

    client = SpotifyClient(
        client_id=config.client_id,
        refresh_token=config.refresh_token,
        on_token_update=save_token,
    )
    try:
        dev = client.play_tracks(
            alarm.get_track_uris(),
            repeat_count=alarm.repeat_count,
            shuffle=alarm.shuffle,
            device_id=alarm.device_id,
            fade_in_enabled=alarm.fade_in_enabled,
            fade_in_start=alarm.fade_in_start_volume,
            fade_in_target=alarm.fade_in_target_volume,
            fade_in_seconds=alarm.fade_in_seconds,
        )
        append_log(f"Triggered alarm '{alarm.id}' ({alarm.tracks_summary()}) on '{dev}'.")
        return 0
    except Exception as exc:
        append_log(f"Failed alarm '{alarm.id}': {exc}")
        return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Spotify Music Alarm App")
    parser.add_argument("--trigger", help="Alarm ID to trigger headlessly", default="")
    args = parser.parse_args()

    if args.trigger:
        return run_trigger(args.trigger)

    enable_dpi_awareness()
    root = tk.Tk()
    SpotifyAlarmApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
