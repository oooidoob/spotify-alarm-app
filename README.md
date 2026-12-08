# Spotify 音樂鬧鐘（Windows 桌面應用）

一個免費開源的 Windows 桌面應用，讓每位使用者都能連接自己的 Spotify 帳號，自由設定多個音樂鬧鐘（指定單首或多首歌曲、隨機播放、漸強音量、循環輪數、重複日期與播放裝置），並在背景透過 Windows 工作排程器準時觸發。

## 功能特點

- **PKCE 免金鑰授權**：每位使用者只需填寫自己的 Spotify `Client ID`，無需 `Client Secret`，不受 Spotify 開發模式 25 人測試名單限制。
- **內建歌曲搜尋與多首歌單**：支援直接在介面搜尋 Spotify 歌曲，或貼上歌曲連結 / `spotify:track:...` URI，並可加入多首歌曲及啟用**隨機播放**。
- **漸強音量**：可自訂起始音量、目標音量與漸強秒數，開始播放後平滑提升音量。
- **多鬧鐘與彈性重複**：支援設定任意多個鬧鐘、1–10 輪循環播放、每天 / 工作日 / 週末 / 自訂星期。
- **關窗也能準時響**：鬧鐘直接同步至 Windows 工作排程器（`SpotifyAlarmApp_<id>`），關閉視窗依然準時喚醒 Spotify 播放。
- **一鍵試播**：每個鬧鐘皆支援點擊「試播」立即驗證效果。

## 啟動方式

### 方式 A：直接下載 `.exe`（推薦給一般使用者，無需安裝 Python）
1. 開啟本儲存庫右側的 **[Releases](../../releases)** 頁面。
2. 下載最新的 **`SpotifyAlarm.exe`**，雙擊即可執行。

### 方式 B：從原始碼執行
雙擊 [launch.bat](./launch.bat)，或在終端機執行：

```powershell
python app.py
```

## 分享給其他人使用

1. 直接分享 Releases 連結給朋友下載 `SpotifyAlarm.exe`，或將整個 `spotify-alarm-app` 資料夾打包分享。
2. 使用者開啟 App 後，點擊右上角 **「連接 Spotify」**，依內建引導填入自己的 Spotify `Client ID`（重新導向 URI 填 `http://127.0.0.1:8888/callback`）並完成瀏覽器授權即可。

> [!NOTE]
> 透過 Spotify Web API 控制播放需要 Spotify Premium 帳號。設定與紀錄儲存在 `%LOCALAPPDATA%\SpotifyAlarmApp\`。
