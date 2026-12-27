"""Compare repeatable D3D11 frames and GPU timestamps. Run from the project root."""
import ctypes as c
import random
import statistics
import sys
import tempfile
import time
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
original = "--original" in sys.argv
before = "--before-new" in sys.argv
source = ROOT / "backup_before_astra" if original else ROOT / "backup_before_new_scene" if before else ROOT
sys.path.insert(0, str(source))

import numpy as np
import d3d11_core as d
from d3d11_core import _vfn, _release
from d3d11_scenes import SCENE_LIST, D3D11SceneManager


class Readback:
    """Map a staging copy, excluding any row padding from the comparison."""

    def __init__(self, dev, swap, w, h, fmt=28):
        self.dev = dev
        self.swap = swap
        self.width, self.height = w, h
        self.tex = c.c_void_p()
        desc = d.D3D11_TEXTURE2D_DESC(w, h, 1, 1, fmt, d.DXGI_SAMPLE_DESC(1, 0), 3, 0, 0x20000, 0)
        assert not dev._create_tex2d(dev.dev, c.byref(desc), None, c.byref(self.tex))

    def capture(self, texture=None):
        dev = self.dev
        bb = c.c_void_p()
        ptr = c.c_void_p
        if texture is None:
            get_buffer = _vfn(self.swap, 9, c.c_long, c.c_uint, ptr, ptr)
            assert not get_buffer(self.swap, 0, c.byref(d.IID_ID3D11Texture2D), c.byref(bb))
            texture = bb
        _vfn(dev.ctx, 47, None, ptr, ptr)(dev.ctx, self.tex, texture)
        _release(bb)
        mapped = d.D3D11_MAPPED_SUBRESOURCE()
        assert not dev._map(dev.ctx, self.tex, 0, 1, 0, c.byref(mapped))
        raw = c.string_at(mapped.pData, mapped.RowPitch * self.height)
        dev._unmap(dev.ctx, self.tex, 0)
        flat = np.frombuffer(raw, np.uint8).reshape(self.height, mapped.RowPitch)
        return flat[:, :self.width * 4].copy().reshape(self.height, self.width, 4)


def gpu_ms(dev, draw, frames=32):
    """Time the draw calls only, excluding Present, CPU frame pacing and readback."""
    ptr = c.c_void_p
    create = _vfn(dev.dev, 24, c.c_long, ptr, ptr)
    begin = _vfn(dev.ctx, 27, None, ptr)
    end = _vfn(dev.ctx, 28, None, ptr)
    data = _vfn(dev.ctx, 29, c.c_long, ptr, ptr, c.c_uint, c.c_uint)
    queries = [ptr() for _ in range(3)]
    disjoint, start, stop = queries
    try:
        for q, kind in zip(queries, (3, 2, 2)):
            assert not create(dev.dev, (c.c_uint * 2)(kind, 0), c.byref(q))
        begin(dev.ctx, disjoint)
        end(dev.ctx, start)
        for i in range(frames):
            draw(i)
        end(dev.ctx, stop)
        end(dev.ctx, disjoint)
        vals = [(c.c_uint64 * 2)(), c.c_uint64(), c.c_uint64()]
        deadline = time.monotonic() + 10
        for q, v in zip(queries, vals):
            while True:
                hr = data(dev.ctx, q, c.byref(v), c.sizeof(v), 0)
                if hr == 0:
                    break
                if hr != 1 or time.monotonic() > deadline:
                    raise RuntimeError(f"GetData: {hr:#x}")
                time.sleep(0.001)
        if vals[0][1] or not vals[0][0]:
            raise RuntimeError("Disjoint timestamps, rerun the test")
        return (vals[2].value - vals[1].value) * 1000 / vals[0][0] / frames
    finally:
        for q in queries:
            _release(q)


def build_iris_array(size: int = 512) -> np.ndarray:
    """Shared 512x512 RGBA iris texture: R=fibers, G=white highlights, B=limbal."""
    coords = np.linspace(-1.0, 1.0, size, dtype=np.float32)
    gx, gy = np.meshgrid(coords, coords)
    r = np.hypot(gx, gy)
    ang = np.arctan2(gy, gx)
    ang_w = (
        ang
        + 0.025 * np.sin(8.0 * ang + 5.0 * r)
        + 0.016 * np.cos(15.0 * ang - 4.0 * r)
        + 0.009 * np.sin(29.0 * ang + 7.2 * r)
    )
    f1 = np.sin(ang_w * 40.0 + 1.2 * np.sin(r * 7.5)) * 0.5 + 0.5
    f2 = np.sin(ang_w * 79.0 - 2.0 * r + 0.7) * 0.5 + 0.5
    f3 = np.cos(ang_w * 144.0 + 2.6 * r - 1.1) * 0.5 + 0.5
    f4 = np.sin(ang_w * 22.0 + 0.45 * np.cos(ang * 6.0)) * 0.5 + 0.5
    fibers = 0.32 * f1 + 0.30 * (f2 ** 1.35) + 0.24 * (f3 ** 1.65) + 0.14 * f4
    striation = np.clip((np.sin(ang_w * 24.0 + 0.4) * np.sin(ang_w * 49.0 - r * 1.4) - 0.35) * 1.7, 0.0, 1.0)
    col_r = 0.46 + 0.036 * np.sin(ang * 12.0 + 0.2) + 0.020 * np.cos(ang * 21.0 - 0.8)
    collarette = np.exp(-(((r - col_r) / 0.095) ** 2))
    limbal = 1.0 - np.clip((r - 0.79) / 0.19, 0.0, 1.0) ** 1.55
    val = (0.44 + 0.54 * fibers + 0.28 * collarette) * limbal - 0.26 * striation * limbal
    spark = np.clip((f1 * f2 - 0.49) * 3.6, 0.0, 1.0) * limbal
    val = np.clip(val + 0.34 * spark, 0.0, 1.0)
    keep = 1.0 - np.clip((r - 0.92) / 0.08, 0.0, 1.0)
    rgb = np.stack(
        [
            np.clip(val * 1.55, 0.0, 1.0) * keep,
            np.clip(np.clip((val - 0.55) / 0.45, 0.0, 1.0) ** 1.45, 0.0, 1.0) * keep,
            limbal * keep,
        ],
        axis=-1,
    )
    return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)


ORBIT_VIEWS = ("skyline", "genesis")
REMASTER = ("abyssal", "crimson", "ferro", "waves")


def previews():
    """Render the static GUI contact sheet with the actual shaders and palettes."""
    from PIL import Image
    from scene_catalog import THUMBNAILS
    if "--all" in sys.argv:
        Image.fromarray(build_iris_array()).save(ROOT / "assets" / "iris.png", optimize=True)
    w, h = 624, 352
    win = d.NativeWin32Window(w, h, hidden=True)
    dev = d.D3D11Device()
    out = dev.create_output(win.hwnd, w, h)
    mgr = D3D11SceneManager(dev)
    mgr.target_rtv = out.bb_rtv
    reader = Readback(dev, out.swap, w, h)
    path = ROOT / "assets" / "scene_previews.png"
    sheet = Image.new("RGB", (312 * 5, 176 * len(SCENE_LIST)))
    try:
        for i, (key, _) in enumerate(SCENE_LIST):
            x, y, t = THUMBNAILS[key]
            for j in range(len(mgr.get(key).presets)):
                random.seed(3)
                sc = mgr.get(key, slot=(2*j + 2 if key == "crimson" else j + 1))
                sc.preset_idx = j
                if key == "ferro":
                    # Match the single warm-up step used by LivePreview.card.
                    sc.draw(.25, t, w, h, round(x*w), round(y*h), .65)
                else:
                    for k in range(10):
                        sc.draw(0.04, t + (k-9)*0.04, w, h, round(x*w), round(y*h), 0.65)
                rgb = Image.fromarray(reader.capture()).convert("RGB")
                tile = rgb.resize((312, 176), Image.Resampling.LANCZOS)
                sheet.paste(tile, (312 * j, 176 * i))
        sheet.save(path, optimize=True)
    finally:
        _release(reader.tex)
        mgr.destroy()
        out.destroy()
        dev.destroy()
        win.destroy()


def main():
    if "--previews" in sys.argv:
        previews()
        return
    w, h = 1920, 1080
    win = d.NativeWin32Window(w, h, hidden=True)
    dev = d.D3D11Device(win.hwnd, w, h) if original else d.D3D11Device()
    out = dev if original else dev.create_output(win.hwnd, w, h)
    mgr = D3D11SceneManager(dev)
    mgr.target_rtv = out.bb_rtv
    reader = Readback(dev, out.swap, w, h)
    try:
        for key, _ in SCENE_LIST:
            if "--compare" in sys.argv and key != "blackhole":
                continue
            if not original and not before:
                from scene_catalog import PAIRS
                if "--new" in sys.argv and key not in PAIRS:
                    continue
            random.seed(100)
            sc = mgr.get(key)

            def draw(i):
                args = (0.005, 1 + i * 0.005, w, h, 530 + i * 5, 385)
                if original or before:
                    sc.draw(*args, False, False, False, 1.35)
                else:
                    sc.draw(*args, 1.35)

            hashes = []
            differences = []
            for i in range(3):
                draw(i)
                frame = reader.capture()
                assert frame[:, :, :3].any() and frame[:, :, 3].min() == 255, key
                hashes.append(f"{zlib.crc32(frame):08x}")
                if "--compare" in sys.argv:
                    ref = Path(tempfile.gettempdir()) / f"ascii-frame-{key}-{i}.npy"
                    if original or before:
                        np.save(ref, frame)
                    else:
                        diff = np.abs(frame.astype(np.int16) - np.load(ref))
                        differences.append((int(diff.any(axis=2).sum()), int(diff.max())))
                        if not differences[-1][0]:
                            ref.unlink()
                assert out.present() in (0, d.DXGI_STATUS_OCCLUDED)
            assert len(set(hashes)) > 1, key
            if "--compare" in sys.argv:
                print(key, hashes, differences, flush=True)
                assert not any(n for n, _ in differences), key
                continue
            # Use a second, clean instance for the steady-state timing.
            sc = mgr.get(key, slot=1)
            for i in range(12):
                draw(i)
            samples = [gpu_ms(dev, draw) for _ in range(5)]
            print(f"{key:10s} {' '.join(hashes)} {statistics.median(samples):.4f} ms", flush=True)
    finally:
        _release(reader.tex)
        if not original:
            mgr.destroy()
            out.destroy()
        dev.destroy()
        win.destroy()


if __name__ == "__main__":
    main()
