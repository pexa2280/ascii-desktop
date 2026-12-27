"""Inspect a built EXE and run its entire benchmark without using a personal profile."""
from io import BytesIO
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
from zipfile import ZipFile

from PyInstaller.archive.readers import CArchiveReader


ROOT = Path(__file__).resolve().parents[1]
EXE = ROOT / "dist" / "ASCII-Desktop.exe"


def contents():
    archive = CArchiveReader(str(EXE))
    names = {name.replace("\\", "/"): name for name in archive.toc}
    python = archive.open_embedded_archive("PYZ.pyz").toc
    for module in ("glass_canvas", "glass_controls", "glass_window", "settings_view", "settings_paint",
                   "glass_composer", "glass_shader", "live_preview", "glass_backdrop",
                   "hotkeys", "saved_colors"):
        assert module in python, module
    assert "wallpaper_share" not in python and "palette_hlsl" not in python
    assert not any(name.startswith(("tkinter", "_tkinter")) for name in python)
    assert not any("tkinter" in n or n.startswith(("_tk_data/", "_tcl_data/"))
                   for n in names)
    for path in names:
        basename = path.rsplit("/", 1)[-1].lower()
        assert basename not in ("settings.json", "running.pid"), path
        assert not basename.endswith(".log") and not basename.startswith("d3dcompiler"), path
    for path in ("assets/iris.png", "assets/scene_previews.png", "app_icon.ico"):
        assert archive.extract(names[path]) == (ROOT / path).read_bytes(), path
    with ZipFile(BytesIO(archive.extract(names["shaders.zip"]))) as shaders:
        assert shaders.namelist()
        for key in shaders.namelist():
            assert shaders.read(key).startswith(b"DXBC"), key
        print(f"{len(shaders.namelist())} baked shaders, current assets, no settings or compiler")


def benchmark():
    with tempfile.TemporaryDirectory(prefix="Проверка обоев ") as name:
        work = Path(name)
        exe = work / EXE.name
        shutil.copyfile(EXE, exe)
        readonly = work / "settings.json"
        readonly.write_bytes(b"{}")
        local = work / "Профиль"
        fallback = local / "ASCII-Desktop"
        fallback.mkdir(parents=True)
        (fallback / "settings.json").write_bytes(b'{"density":1.35}')
        readonly.chmod(stat.S_IREAD)
        try:
            proc = subprocess.run([exe, "--test"], cwd=work, timeout=120,
                                  env=dict(os.environ, LOCALAPPDATA=str(local)))
            error = fallback / "error.log"
            assert not error.exists(), error.read_text(encoding="utf-8")
            assert proc.returncode == 0 and readonly.read_bytes() == b"{}"
            assert not (work / "benchmark.log").exists()
            log = fallback / "benchmark.log"
            rows = log.read_text(encoding="utf-8").splitlines()
            assert "density=1.35" in rows[0], rows[0]
            cases = {tuple(row.split()[:2]) for row in rows if "FPS=" in row}
            assert len(cases) == 40, cases
            shutil.copyfile(log, ROOT / "tests" / "benchmark_repeat.log")
            print(rows[0], "\n40 cases with read-only portable settings OK")
        finally:
            readonly.chmod(stat.S_IWRITE)


if __name__ == "__main__":
    contents()
    benchmark()
