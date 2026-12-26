# -*- mode: python ; coding: utf-8 -*-
import tomllib
from pathlib import Path
from PyInstaller.utils.hooks import collect_all
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo,
    StringFileInfo,
    StringStruct,
    StringTable,
    VarFileInfo,
    VarStruct,
    VSVersionInfo,
)


def _read_app_version():
    try:
        data = tomllib.loads(Path('pyproject.toml').read_text(encoding='utf-8'))
        return str(data.get('project', {}).get('version') or '0.9.9-beta').strip()
    except Exception:
        return '0.9.9-beta'


def _make_version_info(exe_filename, description):
    ver = _read_app_version()
    parts = [int(p) for p in ver.split('-', 1)[0].split('.')[:4] if p.isdigit()]
    while len(parts) < 4:
        parts.append(0)
    ver_tuple = tuple(parts[:4])
    ver_str = '.'.join(str(p) for p in ver_tuple)
    return VSVersionInfo(
        ffi=FixedFileInfo(
            filevers=ver_tuple,
            prodvers=ver_tuple,
            mask=0x3F,
            flags=0x0,
            OS=0x40004,
            fileType=0x1,
            subtype=0x0,
            date=(0, 0),
        ),
        kids=[
            StringFileInfo([
                StringTable('040904B0', [
                    StringStruct('CompanyName', 'Defrostr Project'),
                    StringStruct('FileDescription', description),
                    StringStruct('FileVersion', ver_str),
                    StringStruct('InternalName', Path(exe_filename).stem),
                    StringStruct('LegalCopyright', 'MIT License'),
                    StringStruct('OriginalFilename', exe_filename),
                    StringStruct('ProductName', 'Defrostr'),
                    StringStruct('ProductVersion', ver),
                ])
            ]),
            VarFileInfo([VarStruct('Translation', [1033, 1200])]),
        ],
    )


_gui_version_info = _make_version_info('Defrostr.exe', 'Defrostr Desktop Cockpit & MCP Hub')
_server_version_info = _make_version_info('Defrostr-server.exe', 'Defrostr MCP Server (Console)')

datas = [('assets', 'assets'), ('modules', 'modules'), ('config.example.json', '.'), ('hosts.example.json', '.')]
binaries = []
hiddenimports = ['server', 'config', 'result_diet', 'pystray', 'clr', 'pyperclip', 'modules.desktop_input', 'modules.google_drive', 'modules.embedded_browser', 'modules.updater', 'modules.mammouth_code', 'modules.claude_code', 'modules.qwen_integration', 'modules.cockpit_bridge', 'modules.modern_cockpit', 'modules.comfyui', 'modules.skills_store', 'modules.task_scheduler', 'modules.browser_agent', 'modules.workspace_indexer', 'modules.smart_clipboard', 'modules.agent_hub', 'modules.tab_control', 'modules.unreal_viewport']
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
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    version=_gui_version_info,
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
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    version=_server_version_info,
    icon=['assets/icon.ico'],
)

coll = COLLECT(
    exe_gui,
    exe_server,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='Defrostr',
)
