# -*- mode: python ; coding: utf-8 -*-
# Windows onefile build for 5Rmini-tool (v1.0).
import os

TOOL = os.path.dirname(os.path.abspath(SPEC))
ROOT = os.path.dirname(TOOL)

datas = [
    (os.path.join(TOOL, 'codeplug.py'), '.'),
    (os.path.join(ROOT, 'firmware', 'stock-nrf-v0.27-hw1.7.ufw'), 'firmware'),
    (os.path.join(ROOT, 'firmware', 'font.bin'), 'firmware'),
    (os.path.join(TOOL, 'assets', 'crac_logo.png'), 'assets'),
    (os.path.join(TOOL, 'assets', 'uv5r.ico'), 'assets'),
]
for v in ['jl_ufw_unpack.py', 'mkufw.py', 'ufwpatch.py', 'uv5r_flasher.py']:
    datas.append((os.path.join(TOOL, 'vendor', v), 'vendor'))

hidden = [
    'codeplug', 'jl_ufw_unpack', 'mkufw', 'ufwpatch', 'uv5r_flasher',
    'queue', 'argparse', 'binascii', 'hashlib', 'json', 'struct', 're',
    'threading', 'traceback', 'time', 'os', 'sys', 'serial',
    'serial.tools', 'serial.tools.list_ports', 'serial.tools.list_ports_windows',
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
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='5Rmini-tool',
    icon=os.path.join(TOOL, 'assets', 'uv5r.ico'),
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
)
