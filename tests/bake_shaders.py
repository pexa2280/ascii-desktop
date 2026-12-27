"""Compile the portable shader set on the build machine, before packaging."""
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from glass_shader import MATERIAL
from live_preview import HALF_SIZE
from d3d11_core import compile_hlsl, shader_id, FULLSCREEN_VS_HLSL
from d3d11_scenes import COMPOSITE_PS_HLSL, NOISE_GRID_PS_HLSL, BLACKHOLE_PS_HLSL
from new_scenes import COMMON, SHADERS, LINK_POSITIONS
from remastered_scenes import (EYES_SWARM_PS_HLSL, FERRO_PS_HLSL,
                               WAVES_FIELD, WAVES_PS_HLSL)


def bake():
    shaders = [MATERIAL, HALF_SIZE, COMPOSITE_PS_HLSL, NOISE_GRID_PS_HLSL, BLACKHOLE_PS_HLSL,
               COMMON + LINK_POSITIONS, EYES_SWARM_PS_HLSL, FERRO_PS_HLSL,
               WAVES_FIELD, WAVES_PS_HLSL]
    shaders.extend(COMMON + src for _, src in SHADERS.values())
    path = ROOT / "build" / "shaders.zip"
    path.parent.mkdir(exist_ok=True)
    with ZipFile(path, "w") as archive:
        for src in [FULLSCREEN_VS_HLSL, *shaders]:
            target = "vs_5_0" if src == FULLSCREEN_VS_HLSL else "ps_5_0"
            data = compile_hlsl(src, "main", target)
            archive.writestr(shader_id(src, "main", target), data)
        print(f"Compiled {len(archive.namelist())} shaders")


if __name__ == "__main__":
    bake()
