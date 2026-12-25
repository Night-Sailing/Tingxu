<p align="center">
  <img src="brand.png" alt="听序" width="112">
</p>

# 听序

## Windows 桌面版构建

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

听序的手机网关独立于桌面窗口运行。桌面自建歌单和收藏歌单可在手机上读取，播放进度由各端自行保存。可在自己的 Windows 电脑或云服务器上部署。[听序手机网关自建指南](docs/mobile-gateway.md)

### 迁移已有网关

手机连上 Tailscale 后，在 Ever Play 中打开原来的 Navidrome / Subsonic 服务器并刷新歌单。搜索和播放使用听序的音源。

在 Windows 上可以用以下命令启动。将 Tailscale IP 和旧网关配置路径替换为本机的值。

```powershell
python mobile_gateway.py --host TAILSCALE_IPV4 --port 4533 --config "PATH_TO_OLD_GATEWAY\config.json"
```

配置文件提供现有的登录账号。网关也会读取与配置文件同目录的旧 `library.json`，保留原有歌单和当前的「每日推荐」内容。旧推荐任务由旧网关负责。新网关通过听序按歌名和歌手匹配旧歌单里的曲目。

The `main` branch tracks `origin/main` on the D: drive. After verifying each update, commit its source changes and run `git push origin main`.

## 项目来源与免责声明

听序基于 CharlesPikachu 的 MusicSquare 改编，由本仓库独立维护。听序调整了网页播放器界面，并扩展了 Windows 桌面版、歌单管理和手机播放网关。感谢原作者及贡献者。[MusicSquare 原项目](https://github.com/CharlesPikachu/musicsquare)

原项目采用 Apache License 2.0，仓库附有原项目的[许可证副本](LICENSES/MusicSquare-Apache-2.0.txt)。

听序按现状提供。第三方音源的内容及可用性以各平台实际服务为准，音乐、歌词、封面等内容的相关权利归各自权利人所有。请遵守适用法律和平台服务条款，并在获得授权的范围内使用相关内容。
