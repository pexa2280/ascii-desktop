"""Render, compare and persist live looks using a disposable profile."""
import tempfile
from pathlib import Path

import numpy as np

from render_check import d, D3D11SceneManager, Readback, _release
from scene_catalog import DEFAULT_LOOK, INTERVALS, SCENE_LIST, STYLES, normalize_look
import desktop_wallpaper as host


def look_test():
    w, h = 960, 540
    win = d.NativeWin32Window(w, h, hidden=True)
    dev = d.D3D11Device()
    out = dev.create_output(win.hwnd, w, h)
    mgr = D3D11SceneManager(dev)
    mgr.target_rtv = out.bb_rtv
    reader = Readback(dev, out.swap, w, h)

    def render(key, slot, mix=1, **changes):
        # Compare like orientations. Odd slots intentionally mirror the giant eye.
        sc = mgr.get(key, slot * 2 if key == "crimson" else slot)
        sc.look = dict(DEFAULT_LOOK, **changes)
        mgr.mix = mix
        sc.draw(.08, 1.9, w, h, 480, 270, .95)
        data = reader.capture()
        assert data[:, :, 3].min() == 255
        return data[:, :, :3].astype(np.float32)

    try:
        for key, _ in SCENE_LIST:
            base = render(key, 0)
            low = render(key, 1, brightness=.25)
            assert abs(base * .25-low).max() <= 1, key
            assert np.mean(abs(base-render(key, 2, zoom=1.25))) > 1, key
            colors = ["00FF15", "2679FF"]
            custom = render(key, 3, colors=colors, custom=True)
            for i in range(2):
                pair = list(colors)
                pair[i] = "FF00FF"
                assert (render(key, 4+i, colors=pair, custom=True) != custom).sum() > 300, (key, i)
            styles = [render(key, 6+i, style=style) for i, (style, _) in enumerate(STYLES)]
            assert np.array_equal(base, styles[0])
            for i in range(len(styles)):
                for j in range(i):
                    assert np.mean(abs(styles[i] - styles[j])) > .1, (key, i, j)
            print(key, "both colors, four styles, zoom, brightness OK", flush=True)
        first = render("crimson", 20)
        second = render("ferro", 20)
        for i, frac in enumerate([0, .25, .5, .75, 1]):
            render("crimson", 21+i)
            blended = render("ferro", 21+i, mix=frac)
            assert abs(blended - (first*(1-frac) + second*frac)).max() < 2.1, frac
        print("D3D crossfade values and state restoration OK", flush=True)
    finally:
        _release(reader.tex)
        mgr.destroy()
        out.destroy()
        dev.destroy()
        win.destroy()


def timing():
    app = host.WallpaperApp()
    renderer = host.Renderer()
    try:
        assert not app.cfg["interval"]
        app.tick_scenes(6000)
        assert not app.transition
        assert renderer.scene_time("kronos", 300, 1) == 300
        assert renderer.scene_time("kronos", 300, .25) == 300
        assert renderer.scene_time("kronos", 304, .25) == 301
        assert renderer.scene_time("kronos", 304, 2.5) == 301
        assert renderer.scene_time("kronos", 305, 2.5) == 303.5
        assert renderer.scene_time("rift", 305, 1) == 305
        for mode, _ in host.MONITOR_MODES:
            app._post("monitor_mode", mode)
            app._post("scene", "hyperdrive")
            app._handle_commands()
            renderer.configure(app, 0, (0,0), hidden=True)
            for minutes in INTERVALS[1:]:
                app._post("interval", minutes)
                app._handle_commands()
                pair = app.scene_key, app.scene2_key
                if len(app.monitors) >= 3:
                    pair += (app.scene3_key,)
                app.tick_scenes(22)
                now = 22 + 60 * minutes
                app.tick_scenes(now - .01)
                assert app.transition is None
                app.tick_scenes(now)
                assert app.transition == (now, *pair)
                assert pair[0] != app.scene_key
                assert (pair[1] != app.scene2_key) == (app._effective_mode() == "independent")
                if len(pair) == 3:
                    assert (pair[2] != app.scene3_key) == (app._effective_mode() == "independent")
                for screen in renderer.screens:
                    renderer.draw(app, screen, .01, now + .7, (0,0))
                    assert renderer.mgr.mix == 1
                app.tick_scenes(now + 1.41)
                assert app.transition is None
            app.tick_scenes(app.next_change)
            app._post("interval", 0)
            app._handle_commands()
            assert app.transition is app.next_change is None
        print("Continuous time, timer and transitions on every layout OK")
    finally:
        renderer.destroy()


def persistence():
    bad = normalize_look(dict(zoom="bad", speed=-1, brightness=900,
                              custom=True, colors=["#FFFFF", "apple!"], style=[]))
    assert bad == dict(DEFAULT_LOOK, speed=.25, brightness=1.5)
    app = host.WallpaperApp()
    raw = dict(DEFAULT_LOOK, style="dots", zoom=.7, speed=1.25, brightness=.05,
               colors=["22FFEE", "AA87D1"], custom=True)
    app._post("scene", "abyssal")
    app._post("look", ("abyssal", raw, 1))
    app._post("look", ("skyline", raw, 2))
    app._post("interval", 30)
    app._handle_commands()
    app = host.WallpaperApp()
    assert app.cfg["looks"] == {"abyssal": raw, "skyline": raw}
    assert app.cfg["interval"] == 30
    app._post("next_color")
    app._handle_commands()
    assert app.cfg["looks"]["abyssal"] == dict(raw, custom=False)
    app._post("pupil_mode", 2)
    app._post("reset_look", "abyssal")
    app._handle_commands()
    app = host.WallpaperApp()
    assert app.cfg["looks"] == {"skyline": raw}
    assert "abyssal" not in app.cfg["presets"] and app._pupil_mode == 0
    print("Validation, persistence, color cycling and individual reset OK")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        host.SETTINGS_PATH = str(Path(temp)/"settings.json")
        timing()
        persistence()
        look_test()
