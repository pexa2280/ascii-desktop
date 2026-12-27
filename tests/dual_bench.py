"""Windows GPU Engine / 3D load for a repeatable, moving two-screen workload.

Run once with --original and once without. No cursor movement or settings writes.
"""
import ctypes as c
import math
import os
from pathlib import Path
import statistics
import sys
import tempfile
import threading
import time

root = Path(__file__).resolve().parents[1]
original = "--original" in sys.argv
sys.path.insert(0, str(root / "backup_before_astra" if original else root))
import desktop_wallpaper as host
from d3d11_scenes import D3D11SceneManager


class Reading(c.Structure):
    _fields_ = [("name", c.c_wchar_p), ("status", c.c_ulong), ("value", c.c_double)]


def gpu_samples():
    pdh = c.windll.pdh
    query = c.c_void_p()
    counter = c.c_void_p()
    assert pdh.PdhOpenQueryW(None, 0, c.byref(query)) == 0
    try:
        path = r"\GPU Engine(*)\Utilization Percentage"
        assert pdh.PdhAddEnglishCounterW(query, path, 0, c.byref(counter)) == 0
        prefix = f"pid_{os.getpid()}_"
        assert pdh.PdhCollectQueryData(query) == 0
        for _ in range(10):
            time.sleep(1)
            assert pdh.PdhCollectQueryData(query) == 0
            size, count = c.c_ulong(), c.c_ulong()
            get = pdh.PdhGetFormattedCounterArrayW
            get(counter, 0x200, c.byref(size), c.byref(count), None)
            buf = c.create_string_buffer(size.value)
            assert get(counter, 0x200, c.byref(size), c.byref(count), buf) == 0
            entries = c.cast(buf, c.POINTER(Reading))[:count.value]
            yield max(v.value for v in entries if v.status in (0, 1)
                      and v.name.startswith(prefix) and "engtype_3D" in v.name)
    finally:
        pdh.PdhCloseQuery(query)


def main():
    with tempfile.TemporaryDirectory() as work:
        host.HERE = work
        host.PID_PATH = os.path.join(work, "test.pid")
        host.SETTINGS_PATH = os.path.join(work, "test.json")
        host.stop_previous_instance = lambda: None
        host.restore_desktop_wallpaper = lambda *args: None
        if original:
            host.poll_ctrl_alt_key = lambda k: False
        scene = sys.argv[sys.argv.index("--scene") + 1] if "--scene" in sys.argv else "blackhole"
        assert scene in dict(host.SCENE_LIST)
        app = host.WallpaperApp(initial_scene=scene)
        app.cfg["hotkeys_enabled"] = False
        app._start_tray = lambda *args: None
        app.cfg["presets"] = {"blackhole": 3}
        app.monitor_mode = "dual_sync"
        app.density = 1.35
        app.auto_pause_enabled = False
        start = time.perf_counter()
        counts = {}
        started = threading.Event()
        draw = D3D11SceneManager.render_two_pass

        def count(self, *args, **kwargs):
            started.set()
            key = args[5].value
            counts[key] = counts.get(key, 0) + 1
            return draw(self, *args, **kwargs)

        D3D11SceneManager.render_two_pass = count
        idle = "--idle" in sys.argv

        def cursor():
            t = 0 if idle else time.perf_counter() - start
            xy = int(1800 * math.sin(t * 1.5)), int(540 + 400 * math.cos(t))
            return (*xy, False, False) if original else xy

        if original:
            host.get_cursor_and_buttons = cursor
        else:
            host.get_cursor_position = cursor
        result = []

        def measure():
            try:
                assert started.wait(15), "No frames rendered"
                time.sleep(3)
                counts.clear()
                before = time.perf_counter()
                samples = list(gpu_samples())
                dt = time.perf_counter() - before
                result.append((samples, [round(v / dt, 1) for v in counts.values()]))
            finally:
                app._post("quit")

        thread = threading.Thread(target=measure, daemon=True)
        thread.start()
        app.run()
        thread.join()
        samples, rates = result[0]
        print(scene, "original" if original else "new", "idle" if idle else "active",
              f"FPS {rates}, mean 3D GPU {statistics.mean(samples):.2f}%",
              [round(v, 2) for v in samples])


if __name__ == "__main__":
    main()
