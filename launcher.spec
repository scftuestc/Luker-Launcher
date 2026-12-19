# -*- mode: python ; coding: utf-8 -*-

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('icon.ico', '.'),  # 包含图标文件
        ('luker_launcher/process/shutdown.cjs', 'luker_launcher/process'),
        ('luker_launcher/assets/deepseek/card.png', 'luker_launcher/assets/deepseek'),
        ('luker_launcher/assets/deepseek/character.png', 'luker_launcher/assets/deepseek'),
        ('luker_launcher/assets/deepseek/icon.png', 'luker_launcher/assets/deepseek'),
        ('luker_launcher/assets/claude/card.png', 'luker_launcher/assets/claude'),
        ('luker_launcher/assets/claude/character.png', 'luker_launcher/assets/claude'),
        ('luker_launcher/assets/claude/icon.png', 'luker_launcher/assets/claude'),
        ('luker_launcher/assets/gemini/card.png', 'luker_launcher/assets/gemini'),
        ('luker_launcher/assets/gemini/icon.png', 'luker_launcher/assets/gemini'),
        ('luker_launcher/assets/gpt/card.png', 'luker_launcher/assets/gpt'),
        ('luker_launcher/assets/gpt/icon.png', 'luker_launcher/assets/gpt'),
    ],
    hiddenimports=[
        'PIL._tkinter_finder',
        'customtkinter',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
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
    name='Luker-Launcher',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # 避免未安装 UPX 的告警和杀软误报
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='icon.ico',
    version='version_info.txt',
)
