# Spotify 音乐闹钟（Windows 桌面应用）

一个免费开源的 Windows 桌面应用，让每位用户都能连接自己的 Spotify 账号，自由设定多个音乐闹钟（指定歌曲、播放遍数、重复日期与播放设备），并在后台通过 Windows 任务计划程序准时触发。

## 功能特点

- **PKCE 免密钥授权**：每位用户只需填写自己的 Spotify `Client ID`，无需 `Client Secret`，不受 Spotify 开发模式 25 人测试名单限制。
- **内置歌曲搜索**：支持直接在界面搜索 Spotify 歌曲，或直接粘贴歌曲链接 / `spotify:track:...` URI。
- **多闹钟与灵活重复**：支持设置任意多个闹钟、1–10 遍连续播放、每天 / 工作日 / 周末 / 自定义星期。
- **关窗也能准时响**：闹钟直接同步到 Windows 任务计划程序（`SpotifyAlarmApp_<id>`），关闭 App 窗口依然准时唤醒 Spotify 播放。
- **一键试播**：每个闹钟都支持点击「试播」立即验证效果。

## 启动方式

### 方式 A：直接下载 `.exe`（推荐给普通用户，无需安装 Python）
1. 打开本仓库右侧的 **[Releases](../../releases)** 页面。
2. 下载最新的 **`SpotifyAlarm.exe`**，双击即可运行。

### 方式 B：从源码运行
双击 [launch.bat](./launch.bat)，或在终端运行：

```powershell
python app.py
```

## 分发给其他人使用

1. 将整个 `spotify-alarm-app` 文件夹打包分享，或使用 PyInstaller 打包成单文件 `.exe`：
   ```powershell
   pip install pyinstaller
   pyinstaller --noconsole --onefile --name "SpotifyAlarm" app.py
   ```
2. 使用者打开 App 后，点击右上角 **「连接 Spotify」**，按内置引导填入自己的 Spotify `Client ID`（回调地址填 `http://127.0.0.1:8888/callback`）并完成浏览器授权即可。

> [!NOTE]
> 通过 Spotify Web API 控制播放需要 Spotify Premium 账号。数据与日志保存在 `%LOCALAPPDATA%\SpotifyAlarmApp\`。
