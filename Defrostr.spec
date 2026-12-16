# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all

datas = [('assets', 'assets'), ('modules', 'modules'), ('config.example.json', '.'), ('hosts.example.json', '.')]
binaries = []
hiddenimports = ['server', 'config', 'result_diet', 'pystray', 'clr', 'pyperclip', 'modules.desktop_input', 'modules.google_drive', 'modules.embedded_browser', 'modules.updater', 'modules.mammouth_code', 'modules.claude_code', 'modules.qwen_integration', 'modules.cockpit_bridge', 'modules.modern_cockpit', 'modules.task_scheduler', 'modules.browser_agent', 'modules.workspace_indexer', 'modules.smart_clipboard', 'modules.agent_hub', 'modules.tab_control', 'modules.unreal_viewport']
tmp_ret = collect_all('customtkinter')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('PIL')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('fastmcp')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('uvicorn')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('starlette')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('mss')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('webview')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('pythonnet')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('playwright')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


excludes = [
    # Deep Learning & ML frameworks
    'torch', 'torchvision', 'torchaudio',
    'transformers', 'huggingface_hub', 'safetensors', 'tokenizers', 'accelerate', 'optimum',
    'onnxruntime', 'onnx',
    'faiss', 'faiss_cpu',
    'sklearn', 'scipy',
    
    # Computer Vision (pyscreeze optional hook)
    'cv2',
    
    # Data science, heavy tabular, codecs & plotting
    'pandas', 'pyarrow', 'numpy.f2py',
    'av', 'matplotlib',
    'nltk', 'sympy',
    
    # Cloud SDKs & external AI APIs
    'botocore', 'boto3', 's3transfer',
    'google', 'google.genai', 'anthropic',
    'IPython', 'jupyter', 'pytest',
]

a = Analysis(
    ['gui.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe_gui = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Defrostr',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['assets/icon.ico'],
)

exe_server = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Defrostr-server',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['assets/icon.ico'],
)

coll = COLLECT(
    exe_gui,
    exe_server,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='Defrostr',
)
