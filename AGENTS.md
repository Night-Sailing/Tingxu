# MusicSquare desktop

- After verifying each project update, commit the relevant changes and push to the local `origin` on the D: drive.
- Edit `build_final.py` or `index-netease.html` to change the desktop page, then run `python build_final.py` and commit the regenerated `index-final.html`.
- Run `python -m unittest discover -s tests -v` for playback changes.
- For desktop app changes on this PC, rebuild `dist/音乐播放器.exe` with the PyInstaller spec and deploy it in place to `C:\Users\Administrator\Desktop\音乐播放器.exe`. The desktop organizer uses that existing file as its launch entry. Close the running player before overwriting its contents, verify the desktop copy matches the build, and reopen the player if it was running.
