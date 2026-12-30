# -*- mode: python ; coding: utf-8 -*-
import os

TOOL = os.path.dirname(os.path.abspath(SPEC))
ROOT = os.path.dirname(TOOL)

datas = [
    (os.path.join(TOOL, 'codeplug.py'), '.'),
    (os.path.join(ROOT, 'firmware', 'stock-nrf-v0.27-hw1.7.ufw'), 'firmware'),
    (os.path.join(ROOT, 'firmware', 'font.bin'), 'firmware'),
    (os.path.join(TOOL, 'assets', 'crac_logo.png'), 'assets'),
]
for v in ['jl_ufw_unpack.py', 'mkufw.py', 'ufwpatch.py', 'uv5r_flasher.py']:
    datas.append((os.path.join(TOOL, 'vendor', v), 'vendor'))

hidden = [
    'codeplug', 'jl_ufw_unpack', 'mkufw', 'ufwpatch', 'uv5r_flasher',
    # stdlib pulled in by the vendored .py modules (copied as datas, not
    # scanned by Analysis, so PyInstaller misses their imports).
    'queue', 'argparse', 'binascii', 'hashlib', 'json', 'struct', 're',
    'threading', 'traceback', 'time', 'os', 'sys', 'serial',
    'serial.tools', 'serial.tools.list_ports',
    'PIL', 'PIL.Image', 'PIL.ImageTk',
]

a = Analysis(
    [os.path.join(TOOL, 'uv5r_tool.py')],
    pathex=[TOOL],
    binaries=[],
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='5Rmini-tool',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    argv_emulation=False,
    target_arch='arm64',
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='5Rmini-tool',
)

app = BUNDLE(
    coll,
    name='5Rmini-tool.app',
    icon=os.path.join(TOOL, 'assets', 'uv5r.icns'),
    bundle_identifier='com.uv5r.mini.tool',
    version='1.0',
    info_plist={'LSMinimumSystemVersion': '12.0', 'NSHighResolutionCapable': 'true',
                'CFBundleName': '5Rmini-tool',
                'CFBundleShortVersionString': '1.0'},
)
