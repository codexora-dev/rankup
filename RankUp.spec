from PyInstaller.utils.hooks import collect_submodules

analysis = Analysis(
    ["run.py"],
    pathex=[],
    datas=[("rankup/templates", "rankup/templates"), ("rankup/static", "rankup/static")],
    hiddenimports=collect_submodules("uvicorn") + ["websockets.asyncio.server", "PIL.WebPImagePlugin"],
    excludes=["pytest", "playwright", "httpx"],
)
archive = PYZ(analysis.pure)
exe = EXE(
    archive,
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    name="RankUp",
    debug=False,
    strip=False,
    upx=False,
    console=True,
)

