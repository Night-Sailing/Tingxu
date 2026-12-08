<p align="center">
  <img src="docs/logo.png" alt="MusicSquare logo" width="640">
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

## Windows desktop build

The desktop version uses Python 3.14 and pywebview. From the repository root:

```powershell
python -m pip install -r requirements.txt
python build_final.py
python -m unittest discover -s tests -v
python -m PyInstaller "音乐播放器-final.spec" --noconfirm
```

Run `python launcher.py` to start the app from source. The packaged executable is written to `dist/`.

Desktop playback downloads the complete track before serving it from the cache. Concurrent playback and prefetch requests share one download. The player loads audio files up to 32 MiB before starting playback. Larger files use local byte ranges for playback and seeking.

Favorites, personal playlists, and preferences are stored in `%LOCALAPPDATA%\MusicPlayerDesktop\library.json`. This file is independent of the executable and is retained when rebuilding or moving the application.

The `main` branch tracks `origin/main` on the D: drive. After verifying each update, commit its source changes and run `git push origin main`.
