"""Exercise the new shaders independently of the desktop and user settings."""
import sys
import zlib

import numpy as np
from PIL import Image

from render_check import ROOT, REMASTER, ORBIT_VIEWS, Readback, d, D3D11SceneManager, _release
from scene_catalog import PAIRS, HOTKEYS, THUMBNAILS
from new_scenes import SHADERS


def run(w, h, density, gallery=False):
    win = d.NativeWin32Window(w, h, hidden=True)
    dev = d.D3D11Device()
    out = dev.create_output(win.hwnd, w, h)
    mgr = D3D11SceneManager(dev)
    mgr.target_rtv = out.bb_rtv
    reader = Readback(dev, out.swap, w, h)
    views = REMASTER if "--remaster" in sys.argv else ORBIT_VIEWS
    if gallery:
        sheet = Image.new("RGB", (w, len(views)*h))
    try:
        for i, key in enumerate(views if gallery else PAIRS):
            def render(slot, x=0.5, y=0.5, t=1.72, palette=0, zoom=1):
                sc = mgr.get(key, slot)
                sc.preset_idx = palette
                sc.look = dict(sc.look, zoom=zoom)
                # Classic ferrofluid integrates dt from activation, independently
                # of the renderer's wall clock. Advance it to the requested pose.
                steps = round(t*30) if key == "ferro" else 12
                for k in range(steps):
                    sc.draw(1/30, t-(steps-1-k)/30, w, h, int(w*x), int(h*y),
                            density)
                data = reader.capture()
                assert out.present() in (0, d.DXGI_STATUS_OCCLUDED)
                assert data[:, :, 3].min() == 255, key
                return data[:, :, :3].copy()

            if gallery:
                sheet.paste(Image.fromarray(render(0, *THUMBNAILS[key])), (0, h*i))
                continue
            base = render(0)
            left = render(14, 0.08, 0.20)
            right = render(2, 0.91, 0.75)
            later = render(4, t=2.43)
            if key in ("ferro", "waves"):
                # Both liquid surfaces must reach the edges at every zoom,
                # including the extra-wide portions of a two-display panorama.
                for frame in (base, left, right, later, render(15, zoom=.7), render(16, zoom=1.5)):
                    for band in (frame[:, :w//10], frame[:, -w//10:], frame[:h//10], frame[-h//10:]):
                        assert band.any(axis=2).mean() > .06, (key, "empty border")
            elif key in ("crimson", "abyssal"):
                mask = base.any(axis=2)
                assert mask[h//4:3*h//4].mean() > .05
                if key == "abyssal":
                    for edge in (mask[:, :w//6], mask[:, -w//6:]):
                        assert edge.mean() > .01, (key, "missing outer eyes")
                else:
                    mirrored = render(1)
                    assert not np.array_equal(base, mirrored), "Missing mirror"
                    assert mgr.get(key,0).cb.extra[2] == -mgr.get(key,1).cb.extra[2]
                    # The old, large eye opens wide and both lids blink together.
                    for slot in (17,18):
                        eye = mgr.get(key,slot)
                        eye.draw(.09, 4.37, w,h,w//2,h//2,density)
                        assert eye.cb.state[2] < .25
                        eye.draw(.21, 4.7, w,h,w//2,h//2,density)
                        assert eye.cb.state[2] > .95
            elif key != "hyperdrive":
                for frame in (base, left, right, later):
                    # Empty space must stay pure black.
                    tiles = frame.reshape(h//2, 2, w//4, 4, 3)
                    assert (tiles.max(axis=(1, 3, 4)) == 0).mean() > 0.25, key
                # Orbiting must also change the visible silhouette.
                assert np.mean(left.any(axis=2) != right.any(axis=2)) > 0.025, key
            for test in (left, right, later):
                assert np.count_nonzero(base != test) > w*h*0.015, key
            assert np.array_equal(base, render(12)), key
            for x in (-0.9, 1.95):
                remote = render(6, x=x)
                assert np.count_nonzero(remote) > w*h*0.015, key
            for half in np.hsplit(base, 2):
                assert np.count_nonzero(half) > w*h*0.01, key
            colors = set()
            for j in range(len(PAIRS[key])):
                data = render(24+2*j, palette=j)
                if (j == 4 and key in (*ORBIT_VIEWS, "abyssal", "crimson")) or (j == 3 and key == "waves"):
                    assert np.array_equal(data[:, :, 0], data[:, :, 1]), key
                    assert np.array_equal(data[:, :, 1], data[:, :, 2]), key
                colors.add(zlib.crc32(data))
            assert len(colors) == len(PAIRS[key]), key
            print(f"{w}x{h} {key}: motion, cursor, repeatability and {len(colors)} palettes OK",
                  flush=True)
        if gallery:
            suffix = "_span" if w/h > 2.4 else ""
            prefix = "remaster" if views is REMASTER else "new_scenes"
            sheet.save(ROOT / f"{prefix}{suffix}_preview.png")
    finally:
        _release(reader.tex)
        mgr.destroy()
        out.destroy()
        dev.destroy()
        win.destroy()


if __name__ == "__main__":
    assert len(set(HOTKEYS.values())) == len(HOTKEYS)
    assert SHADERS.keys() | set(REMASTER) == PAIRS.keys()
    if "--gallery" in sys.argv:
        run(1280, 720, 1.05, True)
        if "--span" in sys.argv:
            run(1728, 512, 0.92, True)
    else:
        run(1920, 1080, 1.35)
        run(3840, 1138, 1.35)

