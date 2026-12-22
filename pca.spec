# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller Specification for Personal Cognitive Agent (PCA) Native Desktop Application.

Builds a reproducible onedir distribution:
  dist/PCA/PCA.exe
Bundles:
  - config/default_config.json
  - agent/runtime/static/demo.html
  - data/ (clean initial data state)
  - assets/ (app icon)
  - pywebview + Edge WebView2 native desktop window
Excludes:
  - Large unused training packages (torch, transformers, tensorflow, pandas, scipy, matplotlib)
  keeping base executable fast, lightweight, and reliable.
Gracefully operates in deterministic or hybrid mode with zero crashes.
"""

from pathlib import Path
import sys

block_cipher = None

BASE_DIR = Path.cwd().resolve()

added_files = [
    (str(BASE_DIR / 'config'), 'config'),
    (str(BASE_DIR / 'agent' / 'runtime' / 'static'), 'agent/runtime/static'),
    (str(BASE_DIR / 'data'), 'data'),
    (str(BASE_DIR / 'assets'), 'assets'),
]

try:
    import faster_whisper
    fw_dir = Path(faster_whisper.__file__).parent
    fw_assets = fw_dir / 'assets'
    if fw_assets.exists():
        added_files.append((str(fw_assets), 'faster_whisper/assets'))
except ImportError:
    pass

hidden_imports = [
    'uvicorn',
    'uvicorn.logging',
    'uvicorn.loops',
    'uvicorn.loops.auto',
    'uvicorn.loops.asyncio',
    'uvicorn.protocols',
    'uvicorn.protocols.http',
    'uvicorn.protocols.http.auto',
    'uvicorn.protocols.http.h11_impl',
    'uvicorn.protocols.websockets',
    'uvicorn.protocols.websockets.auto',
    'uvicorn.protocols.websockets.wsproto_impl',
    'uvicorn.lifespan',
    'uvicorn.lifespan.on',
    'uvicorn.lifespan.off',
    'fastapi',
    'fastapi.middleware.cors',
    'starlette',
    'starlette.responses',
    'starlette.staticfiles',
    'pydantic',
    'pydantic.deprecated.decorator',
    'anyio',
    'anyio._backends._asyncio',
    'psutil',
    'httpx',
    'websockets',
    'webview',
    'webview.platforms',
    'webview.platforms.winforms',
    'webview.platforms.edgechromium',
    'clr',
    'pythonnet',
    'clr_loader',
    'agent',
    'agent.config',
    'agent.runtime',
    'agent.runtime.server',
    'agent.runtime.diagnostics',
    'agent.runtime.desktop_app',
    'agent.brain.personal_brain',
    'agent.brain.models',
    'agent.brain.adaptive_controller',
    'agent.brain.event_bus',
    'agent.language.hybrid_interpreter',
    'agent.language.fast_path',
    'agent.language.interpreter',
    'agent.language.llm_interpreter',
    'agent.language.llm_router',
    'agent.language.validator',
    'agent.capabilities.registry',
    'agent.capabilities.filesystem_capability',
    'agent.capabilities.filesystem_roots',
    'agent.capabilities.terminal_capability',
    'agent.capabilities.desktop_app_capability',
    'agent.capabilities.browser_capability',
    'agent.capabilities.application_resolver',
    'agent.browser',
    'agent.browser.profiles',
    'agent.browser.session',
    'agent.browser.state',
    'agent.llm_gateway',
    'agent.llm_gateway.models',
    'agent.llm_gateway.privacy',
    'agent.llm_gateway.gateway',
    'agent.llm_gateway.providers',
    'agent.llm_gateway.providers.base',
    'agent.llm_gateway.providers.remote_http',
    'agent.llm_gateway.providers.local_transformers',
    'agent.planner',
    'agent.planner.models',
    'agent.planner.planner',
    'agent.planner.validator',
    'agent.experience.store',
    'agent.permissions.store',
    'agent.user_model.store',
    'agent.voice',
    'agent.voice.models',
    'agent.voice.microphone',
    'agent.voice.stt',
    'agent.voice.tts',
    'agent.voice.voice_service',
    'agent.voice.providers',
    'agent.voice.providers.base',
    'agent.voice.providers.whisper_provider',
    'agent.voice.providers.windows_tts_provider',
    'win32com',
    'win32com.client',
    'sounddevice',
    '_sounddevice',
    'cffi',
]

excluded_modules = [
    'torch',
    'transformers',
    'peft',
    'bitsandbytes',
    'tensorflow',
    'tensorboard',
    'scipy',
    'matplotlib',
    'pandas',
    'sklearn',
    'jupyter',
    'IPython',
    'notebook',
    'pygame',
    'pyglet',
    'tkinter',
    'PIL',
]

icon_path = BASE_DIR / 'assets' / 'pca.ico'
icon_file = str(icon_path) if icon_path.exists() else None

a = Analysis(
    ['run_pca.py'],
    pathex=[str(BASE_DIR)],
    binaries=[],
    datas=added_files,
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excluded_modules,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(
    a.pure,
    a.zipped_data,
    cipher=block_cipher,
)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='PCA',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    icon=icon_file,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

# Filter out conflicting C runtime DLLs that clash with Windows .NET Framework and WebView2
binaries_filtered = [
    (dest, src, type_) for (dest, src, type_) in a.binaries
    if dest.lower() not in ('msvcp140.dll', 'vcruntime140_1.dll')
]

coll = COLLECT(
    exe,
    binaries_filtered,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='PCA',
)
