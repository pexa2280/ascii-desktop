"""
Windows 10 & Windows 11 (including 24H2 LTSC Raised Desktop!) native multi-monitor
desktop attachment, DPI awareness, per-monitor refresh rate & coverage detection,
laptop power/battery status, global cursor/hotkey polling, and HKCU autostart.
Uses explicit 64-bit safe Win32 ctypes signatures (SetWindowLongPtrW / HWND).
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass
import os
import sys
from typing import List, Tuple
import winreg

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
winmm = ctypes.windll.winmm
try:
    dwmapi = ctypes.windll.dwmapi
    dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long
except Exception:
    dwmapi = None

# -----------------------------------------------------------------------------
# Explicit 64-bit safe Win32 ctypes signatures
# -----------------------------------------------------------------------------
LONG_PTR = ctypes.c_ssize_t
ULONG_PTR = ctypes.c_size_t

GetWindowLongPtrW = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
SetWindowLongPtrW = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
GetWindowLongPtrW.restype = LONG_PTR
SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, LONG_PTR]
SetWindowLongPtrW.restype = LONG_PTR

user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowW.restype = wintypes.HWND

user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowExW.restype = wintypes.HWND

user32.GetParent.argtypes = [wintypes.HWND]
user32.GetParent.restype = wintypes.HWND
user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsWindow.restype = wintypes.BOOL
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.c_void_p]
user32.RedrawWindow.argtypes = [wintypes.HWND, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]

user32.SetParent.argtypes = [wintypes.HWND, wintypes.HWND]
user32.SetParent.restype = wintypes.HWND

user32.SetWindowPos.argtypes = [
    wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT
]
user32.SetWindowPos.restype = wintypes.BOOL

user32.SetLayeredWindowAttributes.argtypes = [
    wintypes.HWND, wintypes.DWORD, ctypes.c_ubyte, wintypes.DWORD
]
user32.SetLayeredWindowAttributes.restype = wintypes.BOOL

user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetWindow.restype = wintypes.HWND

user32.SendMessageTimeoutW.argtypes = [
    wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
    wintypes.UINT, wintypes.UINT, ctypes.POINTER(ULONG_PTR)
]
user32.SendMessageTimeoutW.restype = LONG_PTR

user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL

user32.GetForegroundWindow.argtypes = []
user32.GetForegroundWindow.restype = wintypes.HWND

user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL

user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsIconic.restype = wintypes.BOOL

user32.IsZoomed.argtypes = [wintypes.HWND]
user32.IsZoomed.restype = wintypes.BOOL

user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.restype = ctypes.c_int

user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextLengthW.restype = ctypes.c_int

user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short

# Window style constants
GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_CHILD = 0x40000000
WS_VISIBLE = 0x10000000
WS_CLIPSIBLINGS = 0x04000000
WS_POPUP = 0x80000000
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
WS_BORDER = 0x00800000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
WS_EX_LAYERED = 0x00080000
WS_EX_NOREDIRECTIONBITMAP = 0x00200000
WS_EX_NOACTIVATE = 0x08000000
DWMWA_CLOAKED = 14

LWA_ALPHA = 0x00000002
GW_HWNDPREV = 3

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
SWP_SHOWWINDOW = 0x0040
HWND_BOTTOM = wintypes.HWND(1)

SM_CXSCREEN = 0
SM_CYSCREEN = 1
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79

SMTO_NORMAL = 0x0000
RDW_INVALIDATE = 0x0001
RDW_ERASE = 0x0004
RDW_ALLCHILDREN = 0x0080
RDW_UPDATENOW = 0x0100

VK_CONTROL = 0x11
VK_MENU = 0x12

_SHELL_CLASSES = {
    "Progman",
    "WorkerW",
    "Shell_TrayWnd",
    "Shell_SecondaryTrayWnd",
    "NotifyIconOverflowWindow",
    "#32768",
    "TopLevelWindowForOverflowXamlIsland",
    "Windows.UI.Core.CoreWindow",
    "XamlExplorerHostIslandWindow",
    "ApplicationFrameWindow",  # Checked carefully below (UWP apps use this, so keep only real shell!)
}
_SHELL_CLASSES.discard("ApplicationFrameWindow")


class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class _RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


class _MONITORINFOEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", _RECT),
        ("rcWork", _RECT),
        ("dwFlags", wintypes.DWORD),
        ("szDevice", wintypes.WCHAR * 32),
    ]


class _SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_ubyte),
        ("BatteryFlag", ctypes.c_ubyte),
        ("BatteryLifePercent", ctypes.c_ubyte),
        ("SystemStatusFlag", ctypes.c_ubyte),
        ("BatteryLifeTime", wintypes.DWORD),
        ("BatteryFullLifeTime", wintypes.DWORD),
    ]


class _DEVMODEW(ctypes.Structure):
    _fields_ = [
        ("dmDeviceName", wintypes.WCHAR * 32),
        ("dmSpecVersion", wintypes.WORD),
        ("dmDriverVersion", wintypes.WORD),
        ("dmSize", wintypes.WORD),
        ("dmDriverExtra", wintypes.WORD),
        ("dmFields", wintypes.DWORD),
        ("dmPositionX", ctypes.c_long),
        ("dmPositionY", ctypes.c_long),
        ("dmDisplayOrientation", wintypes.DWORD),
        ("dmDisplayFixedOutput", wintypes.DWORD),
        ("dmColor", ctypes.c_short),
        ("dmDuplex", ctypes.c_short),
        ("dmYResolution", ctypes.c_short),
        ("dmTTOption", ctypes.c_short),
        ("dmCollate", ctypes.c_short),
        ("dmFormName", wintypes.WCHAR * 32),
        ("dmLogPixels", wintypes.WORD),
        ("dmBitsPerPel", wintypes.DWORD),
        ("dmPelsWidth", wintypes.DWORD),
        ("dmPelsHeight", wintypes.DWORD),
        ("dmDisplayFlags", wintypes.DWORD),
        ("dmDisplayFrequency", wintypes.DWORD),
        ("dmICMMethod", wintypes.DWORD),
        ("dmICMIntent", wintypes.DWORD),
        ("dmMediaType", wintypes.DWORD),
        ("dmDitherType", wintypes.DWORD),
        ("dmReserved1", wintypes.DWORD),
        ("dmReserved2", wintypes.DWORD),
        ("dmPanningWidth", wintypes.DWORD),
        ("dmPanningHeight", wintypes.DWORD),
    ]


kernel32.GetSystemPowerStatus.argtypes = [ctypes.POINTER(_SYSTEM_POWER_STATUS)]
kernel32.GetSystemPowerStatus.restype = wintypes.BOOL

user32.EnumDisplaySettingsW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(_DEVMODEW)]
user32.EnumDisplaySettingsW.restype = wintypes.BOOL

user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_MONITORINFOEXW)]
user32.GetMonitorInfoW.restype = wintypes.BOOL


@dataclass(frozen=True)
class MonitorInfo:
    device: str
    x: int
    y: int
    w: int
    h: int
    primary: bool
    hz: int


def enable_dpi_awareness() -> None:
    """Use physical pixels even when a launcher already set process awareness."""
    try:
        if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
        user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        if user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except (AttributeError, OSError):
        pass
    try:
        if ctypes.windll.shcore.SetProcessDpiAwareness(2) == 0:
            return
    except (AttributeError, OSError):
        pass
    user32.SetProcessDPIAware()


def window_metrics(hwnd):
    """Current DPI and work area of the nearest monitor, in desktop pixels."""
    user32.MonitorFromWindow.restype = wintypes.HANDLE
    monitor = user32.MonitorFromWindow(wintypes.HWND(hwnd), 2)
    info = _MONITORINFOEXW()
    info.cbSize = ctypes.sizeof(info)
    if not monitor or not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        return None
    dpi = user32.GetDpiForWindow(wintypes.HWND(hwnd)) if hasattr(user32, "GetDpiForWindow") else 96
    r = info.rcWork
    return dpi or 96, r.left, r.top, r.right, r.bottom


def enable_high_res_timer(enable: bool = True) -> None:
    """Sets 1ms Windows timer granularity for smooth zero-spin sleep pacing."""
    try:
        if enable:
            winmm.timeBeginPeriod(1)
        else:
            winmm.timeEndPeriod(1)
    except Exception:
        pass


def get_primary_monitor_size() -> Tuple[int, int]:
    w = int(user32.GetSystemMetrics(SM_CXSCREEN))
    h = int(user32.GetSystemMetrics(SM_CYSCREEN))
    return max(640, w), max(480, h)


def get_virtual_origin() -> Tuple[int, int]:
    return (
        int(user32.GetSystemMetrics(SM_XVIRTUALSCREEN)),
        int(user32.GetSystemMetrics(SM_YVIRTUALSCREEN)),
    )


def get_virtual_desktop_rect() -> Tuple[int, int, int, int]:
    vx = int(user32.GetSystemMetrics(SM_XVIRTUALSCREEN))
    vy = int(user32.GetSystemMetrics(SM_YVIRTUALSCREEN))
    vw = max(640, int(user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)))
    vh = max(480, int(user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)))
    return vx, vy, vw, vh


def get_monitor_refresh_rate(device: str | None = None) -> int:
    """Returns native refresh rate in Hz (e.g. 60, 120, 144, 200) for given or primary monitor."""
    try:
        dm = _DEVMODEW()
        dm.dmSize = ctypes.sizeof(_DEVMODEW)
        if user32.EnumDisplaySettingsW(device, 0xFFFFFFFF, ctypes.byref(dm)):
            hz = int(dm.dmDisplayFrequency)
            if 24 <= hz <= 1000:
                return hz
    except Exception:
        pass
    return 60


def get_monitors(allow_fallback: bool = True) -> List[MonitorInfo]:
    """
    Enumerates all connected physical displays sorted left-to-right (x, y),
    preserving exact negative coordinates and vertical offsets (e.g. (-1920, 58)).
    """
    mons: List[MonitorInfo] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(_RECT), ctypes.c_void_p)
    def _cb(hmon, _hdc, _lprc, _data):
        mi = _MONITORINFOEXW()
        mi.cbSize = ctypes.sizeof(_MONITORINFOEXW)
        if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            r = mi.rcMonitor
            w = int(r.right - r.left)
            h = int(r.bottom - r.top)
            if w > 0 and h > 0:
                dev = str(mi.szDevice)
                mons.append(
                    MonitorInfo(
                        device=dev,
                        x=int(r.left),
                        y=int(r.top),
                        w=w,
                        h=h,
                        primary=bool(mi.dwFlags & 1),
                        hz=get_monitor_refresh_rate(dev),
                    )
                )
        return True

    try:
        user32.EnumDisplayMonitors(0, 0, _cb, 0)
    except Exception:
        pass

    if not mons and allow_fallback:
        pw, ph = get_primary_monitor_size()
        mons.append(MonitorInfo("PRIMARY", 0, 0, pw, ph, True, get_monitor_refresh_rate()))

    mons.sort(key=lambda m: (m.x, m.y))
    return mons


def get_power_status() -> Tuple[bool, bool, bool]:
    """Returns (has_battery, on_battery, battery_saver_on)."""
    try:
        st = _SYSTEM_POWER_STATUS()
        if kernel32.GetSystemPowerStatus(ctypes.byref(st)):
            has_battery = (st.BatteryFlag != 128) and (st.BatteryFlag != 255)
            on_battery = has_battery and (st.ACLineStatus == 0)
            saver = bool(st.SystemStatusFlag == 1)
            return has_battery, on_battery, saver
    except Exception:
        pass
    return False, False, False


def _trigger_progman_split(progman: int) -> None:
    result = ULONG_PTR(0)
    user32.SendMessageTimeoutW(progman, 0x052C, 0x0D, 0x01, SMTO_NORMAL, 1000, ctypes.byref(result))
    user32.SendMessageTimeoutW(progman, 0x052C, 0x00, 0x00, SMTO_NORMAL, 1000, ctypes.byref(result))


def find_classic_worker_w() -> int:
    """Finds the top-level WorkerW behind SHELLDLL_DefView (Win10 / Win11 21H2-23H2)."""
    found = [0]

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def _enum_cb(top_hwnd, _lparam):
        defview = user32.FindWindowExW(top_hwnd, 0, "SHELLDLL_DefView", None)
        if defview:
            w = user32.FindWindowExW(0, top_hwnd, "WorkerW", None)
            if w:
                found[0] = int(w)
                return False
        return True

    user32.EnumWindows(_enum_cb, 0)
    return found[0]


def desktop_host(create: bool = False) -> Tuple[int, int, str]:
    """Resolve Explorer's current wallpaper layer without repeatedly splitting Progman."""
    progman = user32.FindWindowW("Progman", None)
    if progman:
        for attempt in range(2 if create else 1):
            if attempt:
                _trigger_progman_split(progman)
            shell = user32.FindWindowExW(progman, 0, "SHELLDLL_DefView", None)
            if shell and (GetWindowLongPtrW(progman, GWL_EXSTYLE) & WS_EX_NOREDIRECTIONBITMAP
                          or user32.FindWindowExW(progman, 0, "WorkerW", None)):
                return progman, shell, "win11_24h2"
            worker = find_classic_worker_w()
            if worker:
                return worker, 0, "classic_workerw"
    return 0, 0, "waiting_for_explorer"


class DesktopUnavailable(OSError):
    """Explorer has no stable wallpaper host yet."""


def attach_window_to_desktop(hwnd, host, x, y, width, height):
    """Parent while hidden. Never show a full-screen popup above the user's work."""
    parent, shell, _ = host
    if not parent:
        raise DesktopUnavailable("Explorer desktop unavailable")
    style = int(GetWindowLongPtrW(hwnd, GWL_STYLE)) & 0xFFFFFFFF
    style &= ~(WS_POPUP | WS_CAPTION | WS_THICKFRAME | WS_BORDER | WS_VISIBLE)
    SetWindowLongPtrW(hwnd, GWL_STYLE, style | WS_CHILD | WS_CLIPSIBLINGS)
    if shell:
        ex = GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
        SetWindowLongPtrW(hwnd, GWL_EXSTYLE, ex | WS_EX_LAYERED)
        if not user32.SetLayeredWindowAttributes(hwnd, 0, 255, LWA_ALPHA):
            raise ctypes.WinError()
    user32.SetParent(hwnd, parent)
    if user32.GetParent(hwnd) != parent:
        raise DesktopUnavailable("Explorer desktop changed during SetParent")
    if not user32.SetWindowPos(hwnd, shell, x, y, width, height, SWP_NOACTIVATE | SWP_FRAMECHANGED):
        raise ctypes.WinError()


def maintain_desktop_layer(handles, host) -> bool:
    """Check all sibling outputs as a group, including on classic WorkerW."""
    parent, shell, _ = host
    if not parent or not user32.IsWindow(parent):
        return False
    for hwnd in handles:
        if not hwnd or user32.GetParent(hwnd) != parent:
            return False
        # An Explorer wallpaper transition can put another child above us.
        # Our other monitors are legitimate siblings and must not chase each
        # other to the top of the Z order every time we poll.
        prev = user32.GetWindow(hwnd, GW_HWNDPREV) or 0
        if prev != shell and prev not in handles:
            if not user32.SetWindowPos(hwnd, shell, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE):
                return False
        if not GetWindowLongPtrW(hwnd, GWL_STYLE) & WS_VISIBLE:
            user32.ShowWindow(hwnd, 4)
    if shell and user32.GetWindow(shell, 2) not in handles:  # GW_HWNDNEXT
        return bool(user32.SetWindowPos(handles[0], shell, 0, 0, 0, 0,
                                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE))
    return True


def repaint_desktop(parent):
    """Refresh the shell without resetting the system wallpaper or its slideshow."""
    if parent and user32.IsWindow(parent):
        user32.RedrawWindow(parent, None, None, RDW_INVALIDATE | RDW_ERASE | RDW_ALLCHILDREN)


def get_window_class(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(128)
    n = user32.GetClassNameW(hwnd, buf, 128)
    return buf.value[:n] if n > 0 else ""


def _is_window_cloaked(hwnd: int) -> bool:
    if dwmapi is None:
        return False
    try:
        cloaked = wintypes.DWORD(0)
        hr = dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
        return hr == 0 and cloaked.value != 0
    except Exception:
        return False


def get_monitors_covered(monitors: List[MonitorInfo], my_hwnd: int) -> List[bool]:
    """
    Checks EACH monitor independently: returns [is_covered_mon0, is_covered_mon1, ...].
    Strictly ignores DWM-cloaked UWP apps, transparent/layered overlays (AMD/OBS/ShareX/Discord),
    and untitled helper windows so we NEVER false-pause on an empty desktop!
    """
    covered = [False] * len(monitors)
    if not monitors:
        return covered

    fg = int(user32.GetForegroundWindow() or 0)
    skip_ex_mask = WS_EX_TOOLWINDOW | WS_EX_TRANSPARENT | WS_EX_LAYERED | WS_EX_NOACTIVATE

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def _enum_cb(hwnd, _lp):
        ih = int(hwnd)
        if ih == int(my_hwnd):
            return True
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        ex = int(GetWindowLongPtrW(hwnd, GWL_EXSTYLE)) & 0xFFFFFFFF
        if ex & skip_ex_mask:
            return True
        if user32.GetWindowTextLengthW(hwnd) == 0:
            return True
        cls = get_window_class(hwnd)
        if cls in _SHELL_CLASSES:
            return True
        if _is_window_cloaked(ih):
            return True

        zoomed = bool(user32.IsZoomed(hwnd))
        # Only a maximized window OR the active foreground fullscreen app can cover a monitor
        if not zoomed and ih != fg:
            return True

        rect = _RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return True
        rw = int(rect.right - rect.left)
        rh = int(rect.bottom - rect.top)
        if rw < 500 or rh < 360:
            return True

        all_done = True
        for idx, m in enumerate(monitors):
            if covered[idx]:
                continue
            ix0 = max(m.x, int(rect.left))
            iy0 = max(m.y, int(rect.top))
            ix1 = min(m.x + m.w, int(rect.right))
            iy1 = min(m.y + m.h, int(rect.bottom))
            if ix1 > ix0 and iy1 > iy0:
                ratio = ((ix1 - ix0) * (iy1 - iy0)) / float(max(1, m.w * m.h))
                if ratio >= 0.88 or (zoomed and ratio >= 0.72):
                    covered[idx] = True
            if not covered[idx]:
                all_done = False
        return not all_done

    try:
        user32.EnumWindows(_enum_cb, 0)
    except Exception:
        pass
    return covered


def get_cursor_position() -> Tuple[int, int]:
    """Cursor in virtual-desktop coordinates, including negative monitor offsets."""
    pt = _POINT()
    if not user32.GetCursorPos(ctypes.byref(pt)):
        return 0, 0
    return int(pt.x), int(pt.y)


def poll_ctrl_alt_key(vk_code: int) -> bool:
    """Returns True if Ctrl + Alt + vk_code is currently held."""
    if not (user32.GetAsyncKeyState(VK_CONTROL) & 0x8000):
        return False
    if not (user32.GetAsyncKeyState(VK_MENU) & 0x8000):
        return False
    # AltGr is reported as Ctrl+Right Alt, e.g. AltGr+Q types @ on German keyboards.
    if user32.GetAsyncKeyState(0xA5) & 0x8000 and not user32.GetAsyncKeyState(0xA4) & 0x8000:
        return False
    return bool(user32.GetAsyncKeyState(vk_code) & 0x8000)


# -----------------------------------------------------------------------------
# Built-in Windows Startup (HKCU\...\Run — zero UAC, works for standalone .exe!)
# -----------------------------------------------------------------------------
_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_APP_REG_NAME = "ASCII_GPU_Wallpaper"


def _startup_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(pyw):
        pyw = sys.executable
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "desktop_wallpaper.py")
    return f'"{pyw}" "{script}"'


def is_autostart_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_READ) as k:
            val, _ = winreg.QueryValueEx(k, _APP_REG_NAME)
            return isinstance(val, str) and val.strip().casefold() == _startup_command().casefold()
    except OSError:
        return False


def set_autostart(enable: bool) -> bool:
    try:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if enable:
                winreg.SetValueEx(k, _APP_REG_NAME, 0, winreg.REG_SZ, _startup_command())
            else:
                try:
                    winreg.DeleteValue(k, _APP_REG_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False
