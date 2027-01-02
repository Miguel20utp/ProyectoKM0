# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path
import PySide6

project = Path(SPECPATH)

a = Analysis(
    [str(project / "ProyectoKM0.py")],
    pathex=[str(project)],
    binaries=[],
    datas=[
        (str(project / "taller_bicicletas" / "views" / "checkbox_checked.svg"), "taller_bicicletas/views"),
        (str(project / "taller_bicicletas" / "resources" / "km0.ico"), "taller_bicicletas/resources"),
        (str(Path(PySide6.__file__).parent / "translations" / "qtbase_es.qm"), "translations"),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "tests", "tkinter"],
    noarchive=False,
    optimize=1,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="KM0",
    icon=str(project / "taller_bicicletas" / "resources" / "km0.ico"),
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="KM0",
)
