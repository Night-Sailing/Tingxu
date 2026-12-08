# -*- mode: python ; coding: utf-8 -*-
# 双引擎版：meting（快）+ musicdl（多源兜底）
# musicdl 的源是运行时按名字构建的，必须显式收集全部子模块，
# 同时排除它依赖但本程序用不到的大件（av / nodejs / PyQt5 / tkinter）。

from PyInstaller.utils.hooks import collect_submodules

a = Analysis(
    ['C:/Users/Administrator/WorkBuddy/2026-12-08-08-43-31/musicsquare-app/launcher.py'],
    pathex=[],
    binaries=[],
    datas=[('C:/Users/Administrator/WorkBuddy/2026-12-08-08-43-31/musicsquare-app/index-final.html', '.')],
    hiddenimports=['webview.platforms.edgechromium', 'webview.platforms.winforms']
                  + collect_submodules('musicdl'),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['av', 'nodejs_wheel', 'nodejs_wheel_binaries', 'PyQt5', 'PyQt6', 'tkinter',
              'matplotlib', 'numpy', 'pandas', 'scipy', 'IPython', 'notebook', 'pytest'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='音乐播放器',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['C:/Users/Administrator/WorkBuddy/2026-12-08-08-43-31/musicsquare-app/icon-custom.ico'],
)
