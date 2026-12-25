<p align="center">
  <img src="brand.png" alt="听序" width="112">
</p>

<p align="center">
  <strong>学习收获更多有趣的内容, 欢迎关注微信公众号：Charles的皮卡丘</strong>
</p>

# 🌟 Overview

MusicSquare is a simple music search, download, and play website. 
It provides a lightweight, browser-friendly interface to search, play, and download music directly from your GitHub Pages site.

This GitHub Pages deployment is available at:

👉 **Live URL:** <https://charlespikachu.github.io/musicsquare/>


## ✨ Key Features

- 🎵 **Online music search & playback**  
  Supports searching songs by keyword and playing them directly in the browser.

- 📻 **Multiple music sources**  
  Integrates online platforms such as Netease, Kuwo, JOOX and QQ.

- 💛 **Cute & simple UI**  
  A clean, playful interface themed around Pikachu and casual music listening.


## 🚀 How to Use

1. Open the live site:  
   👉 <https://charlespikachu.github.io/musicsquare/>

2. Use the search box to input an artist name or song title (e.g., “周杰伦”).

3. Click on a result to start playback and enjoy the music.


## 💻 Development & Customization

- This site is hosted via **GitHub Pages**.
- You can customize:
  - Theme (colors, background, icons)
  - API endpoints (e.g., your own proxy/bridge server for Netease, Kuwo, JOOX and QQ.)
  - Player behavior (autoplay, playlist, lyrics panel, etc.)

For more details, check the source files in this repository and adjust the HTML / CSS / JavaScript as needed.

## 听序 · Windows desktop build

The desktop version uses Python 3.14 and pywebview. From the repository root:

```powershell
python -m pip install -r requirements.txt
python build_final.py
python -m unittest discover -s tests -v
python -m PyInstaller "音乐播放器-final.spec" --noconfirm
```

Run `python launcher.py` to start the app from source. The packaged executable is written to `dist/`.

To build the Windows x64 installer, use Inno Setup 6.7 and place the WebView2 bootstrapper and Simplified Chinese installer messages in `dist/` before compiling:

```powershell
Invoke-WebRequest 'https://go.microsoft.com/fwlink/p/?LinkId=2124703' -OutFile 'dist/MicrosoftEdgeWebview2Setup.exe'
Invoke-WebRequest 'https://raw.githubusercontent.com/jrsoftware/issrc/is-6_7_4/Files/Languages/Unofficial/ChineseSimplified.isl' -OutFile 'dist/ChineseSimplified.isl'
$bootstrapperSignature = Get-AuthenticodeSignature 'dist/MicrosoftEdgeWebview2Setup.exe'
if ($bootstrapperSignature.Status -ne 'Valid' -or $bootstrapperSignature.SignerCertificate.Subject -notmatch 'CN=Microsoft Corporation') {
    throw 'The WebView2 bootstrapper must have a valid Microsoft signature.'
}
ISCC tingxu-setup.iss
```

Share the `听序-<version>-安装包-x64.exe` file from `dist/`. Setup installs for the current user, adds a Start menu shortcut, and installs WebView2 online if it is missing.

Desktop playback downloads the complete track before serving it from the cache. Concurrent playback and prefetch requests share one download. The player loads audio files up to 32 MiB before starting playback. Larger files use local byte ranges for playback and seeking.

Favorites, personal playlists, and preferences are stored in `%LOCALAPPDATA%\MusicPlayerDesktop\library.json`. This file is independent of the executable and is retained when rebuilding or moving the application.

## 手机播放

MusicSquare 的手机网关独立于桌面窗口运行。手机连上 Tailscale 后，在 Ever Play 中打开原来的 Navidrome / Subsonic 服务器并刷新歌单。搜索和播放使用 MusicSquare 的音源。桌面自建歌单和收藏歌单可在手机上读取，播放进度由各端自行保存。

在 Windows 上可以用以下命令启动。将 Tailscale IP 和旧网关配置路径替换为本机的值。

```powershell
python mobile_gateway.py --host TAILSCALE_IPV4 --port 4533 --config "PATH_TO_OLD_GATEWAY\config.json"
```

配置文件提供现有的登录账号。网关也会读取与配置文件同目录的旧 `library.json`，保留原有歌单和当前的「每日推荐」内容。旧推荐任务由旧网关负责。新网关通过 MusicSquare 按歌名和歌手匹配旧歌单里的曲目。

The `main` branch tracks `origin/main` on the D: drive. After verifying each update, commit its source changes and run `git push origin main`.
