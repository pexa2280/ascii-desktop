"""Win32 windows and independent DXGI outputs on one D3D11 device."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from functools import lru_cache
import os
import sys
from uuid import UUID
from typing import Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

# =============================================================================
# Direct3D 11 / DXGI Structures & Constants
# =============================================================================

DXGI_FORMAT_R32G32B32A32_FLOAT = 2
DXGI_FORMAT_R16G16B16A16_FLOAT = 10
DXGI_FORMAT_R8G8B8A8_UNORM = 28
DXGI_FORMAT_R8_UNORM = 61
DXGI_FORMAT_R32_FLOAT = 41
DXGI_USAGE_RENDER_TARGET_OUTPUT = 0x20
DXGI_SWAP_EFFECT_DISCARD = 0
DXGI_SWAP_EFFECT_FLIP_SEQUENTIAL = 3
DXGI_SWAP_EFFECT_FLIP_DISCARD = 4
DXGI_STATUS_OCCLUDED = 0x087A0001
DXGI_ERROR_DEVICE_REMOVED = 0x887A0005
DXGI_ERROR_DEVICE_RESET = 0x887A0007

D3D_FEATURE_LEVEL_11_0 = 0xB000
D3D_DRIVER_TYPE_HARDWARE = 1
D3D11_SDK_VERSION = 7
D3D11_USAGE_DEFAULT = 0
D3D11_USAGE_IMMUTABLE = 1
D3D11_USAGE_DYNAMIC = 2
D3D11_BIND_CONSTANT_BUFFER = 0x4
D3D11_BIND_SHADER_RESOURCE = 0x8
D3D11_BIND_RENDER_TARGET = 0x20
D3D11_CPU_ACCESS_WRITE = 0x10000
D3D11_MAP_WRITE_DISCARD = 4
D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST = 4
D3D11_FILTER_MIN_MAG_MIP_POINT = 0x0
D3D11_FILTER_MIN_MAG_MIP_LINEAR = 0x15
D3D11_TEXTURE_ADDRESS_CLAMP = 3

IID_ID3D11Texture2D = (ctypes.c_ubyte * 16)(
    0xF2, 0xAA, 0x15, 0x6F, 0x08, 0xD2, 0x89, 0x4E,
    0x9A, 0xB4, 0x48, 0x95, 0x35, 0xD3, 0x4F, 0x9C,
)


class DXGI_RATIONAL(ctypes.Structure):
    _fields_ = [("Numerator", wintypes.UINT), ("Denominator", wintypes.UINT)]


class DXGI_MODE_DESC(ctypes.Structure):
    _fields_ = [
        ("Width", wintypes.UINT),
        ("Height", wintypes.UINT),
        ("RefreshRate", DXGI_RATIONAL),
        ("Format", wintypes.UINT),
        ("ScanlineOrdering", wintypes.UINT),
        ("Scaling", wintypes.UINT),
    ]


class DXGI_SAMPLE_DESC(ctypes.Structure):
    _fields_ = [("Count", wintypes.UINT), ("Quality", wintypes.UINT)]


class DXGI_SWAP_CHAIN_DESC(ctypes.Structure):
    _fields_ = [
        ("BufferDesc", DXGI_MODE_DESC),
        ("SampleDesc", DXGI_SAMPLE_DESC),
        ("BufferUsage", wintypes.UINT),
        ("BufferCount", wintypes.UINT),
        ("OutputWindow", wintypes.HWND),
        ("Windowed", wintypes.BOOL),
        ("SwapEffect", wintypes.UINT),
        ("Flags", wintypes.UINT),
    ]


class D3D11_BUFFER_DESC(ctypes.Structure):
    _fields_ = [
        ("ByteWidth", wintypes.UINT),
        ("Usage", wintypes.UINT),
        ("BindFlags", wintypes.UINT),
        ("CPUAccessFlags", wintypes.UINT),
        ("MiscFlags", wintypes.UINT),
        ("StructureByteStride", wintypes.UINT),
    ]


class D3D11_TEXTURE2D_DESC(ctypes.Structure):
    _fields_ = [
        ("Width", wintypes.UINT),
        ("Height", wintypes.UINT),
        ("MipLevels", wintypes.UINT),
        ("ArraySize", wintypes.UINT),
        ("Format", wintypes.UINT),
        ("SampleDesc", DXGI_SAMPLE_DESC),
        ("Usage", wintypes.UINT),
        ("BindFlags", wintypes.UINT),
        ("CPUAccessFlags", wintypes.UINT),
        ("MiscFlags", wintypes.UINT),
    ]


class D3D11_SUBRESOURCE_DATA(ctypes.Structure):
    _fields_ = [
        ("pSysMem", ctypes.c_void_p),
        ("SysMemPitch", wintypes.UINT),
        ("SysMemSlicePitch", wintypes.UINT),
    ]


class D3D11_SAMPLER_DESC(ctypes.Structure):
    _fields_ = [
        ("Filter", wintypes.UINT),
        ("AddressU", wintypes.UINT),
        ("AddressV", wintypes.UINT),
        ("AddressW", wintypes.UINT),
        ("MipLODBias", ctypes.c_float),
        ("MaxAnisotropy", wintypes.UINT),
        ("ComparisonFunc", wintypes.UINT),
        ("BorderColor", ctypes.c_float * 4),
        ("MinLOD", ctypes.c_float),
        ("MaxLOD", ctypes.c_float),
    ]


class D3D11_VIEWPORT(ctypes.Structure):
    _fields_ = [
        ("TopLeftX", ctypes.c_float),
        ("TopLeftY", ctypes.c_float),
        ("Width", ctypes.c_float),
        ("Height", ctypes.c_float),
        ("MinDepth", ctypes.c_float),
        ("MaxDepth", ctypes.c_float),
    ]


class D3D11_MAPPED_SUBRESOURCE(ctypes.Structure):
    _fields_ = [
        ("pData", ctypes.c_void_p),
        ("RowPitch", wintypes.UINT),
        ("DepthPitch", wintypes.UINT),
    ]


@lru_cache(maxsize=1)
def _compiler():
    # Source runs and the build machine only. Packaged runs load DXBC.
    dll = ctypes.WinDLL("d3dcompiler_47.dll", winmode=0x800)
    compile_shader = dll.D3DCompile
    compile_shader.argtypes = [
        ctypes.c_char_p, ctypes.c_size_t, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_char_p, ctypes.c_char_p, wintypes.UINT, wintypes.UINT,
        ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p),
    ]
    compile_shader.restype = ctypes.c_long
    return compile_shader


@lru_cache(maxsize=1)
def _device_factory():
    try:
        create = ctypes.WinDLL("d3d11.dll", winmode=0x800).D3D11CreateDevice
    except (OSError, AttributeError) as exc:
        raise UnsupportedGraphics(
            "Windows не удалось загрузить Direct3D 11. Проверьте системные файлы и драйвер видеокарты."
        ) from exc
    create.argtypes = [
        ctypes.c_void_p, wintypes.UINT, ctypes.c_void_p, wintypes.UINT,
        ctypes.c_void_p, wintypes.UINT, wintypes.UINT,
        ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.UINT), ctypes.POINTER(ctypes.c_void_p),
    ]
    create.restype = ctypes.c_long
    return create


IID_IDXGIDevice = UUID("54ec77fa-1377-44e6-8c32-88fd5f44c84c").bytes_le
IID_IDXGIFactory = UUID("7b7166ec-21c7-44ae-b21a-c9ae321ae369").bytes_le


class UnsupportedGraphics(RuntimeError):
    """Hardware or driver cannot supply the shader model used by the app."""


class GraphicsError(RuntimeError):
    def __init__(self, operation: str, hr: int):
        self.hr = hr & 0xFFFFFFFF
        super().__init__(f"{operation} failed: {self.hr:#010x}")


def _check(hr: int, operation: str) -> None:
    if hr < 0:
        raise GraphicsError(operation, hr)


def _vfn(obj: ctypes.c_void_p, idx: int, restype, *argtypes):
    vtbl = ctypes.cast(
        ctypes.cast(obj, ctypes.POINTER(ctypes.c_void_p))[0],
        ctypes.POINTER(ctypes.c_void_p),
    )
    return ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(vtbl[idx])


def _release(obj: Optional[ctypes.c_void_p]) -> None:
    if obj and obj.value:
        _vfn(obj, 2, wintypes.ULONG)(obj)
        obj.value = None


def shader_id(src, entry, target):
    from hashlib import sha256
    return sha256((target + "/" + entry + "/" + src).encode("utf-8")).hexdigest()


@lru_cache(maxsize=24)
def compile_hlsl(src: str, entry: str, target: str) -> bytes:
    """Read a precompiled shader from the package, or build from source."""
    if hasattr(sys, "_MEIPASS"):
        from zipfile import BadZipFile, ZipFile
        try:
            with ZipFile(os.path.join(sys._MEIPASS, "shaders.zip")) as shaders:
                data = shaders.read(shader_id(src, entry, target))
            if not data.startswith(b"DXBC"):
                raise ValueError("Invalid shader bytecode")
            return data
        except (BadZipFile, OSError, KeyError, ValueError) as exc:
            raise RuntimeError("Повреждён архив шейдеров. Скачайте ASCII-Desktop.exe заново.") from exc
    raw = src.encode("utf-8")
    blob = ctypes.c_void_p()
    err = ctypes.c_void_p()
    hr = _compiler()(
        raw, len(raw), b"shader.hlsl", None, None,
        entry.encode("ascii"), target.encode("ascii"),
        (1 << 15), 0, ctypes.byref(blob), ctypes.byref(err),  # D3DCOMPILE_OPTIMIZATION_LEVEL3
    )
    if hr != 0:
        msg = ""
        if err.value:
            ptr = _vfn(err, 3, ctypes.c_void_p)(err)
            sz = _vfn(err, 4, ctypes.c_size_t)(err)
            msg = ctypes.string_at(ptr, sz).decode("utf-8", errors="replace")
            _release(err)
        _release(blob)
        raise RuntimeError(f"HLSL {target} compile error (hr={hex(hr & 0xFFFFFFFF)}):\n{msg}")
    if err.value:
        _release(err)
    ptr = _vfn(blob, 3, ctypes.c_void_p)(blob)
    sz = _vfn(blob, 4, ctypes.c_size_t)(blob)
    bc = ctypes.string_at(ptr, sz)
    _release(blob)
    return bc


# =============================================================================
# Native Win32 Window (Zero Pygame Dependency!)
# =============================================================================

WNDPROC = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HICON),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HICON),
    ]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", wintypes.POINT),
        ("lPrivate", wintypes.DWORD),
    ]


user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
user32.RegisterClassExW.restype = wintypes.ATOM
user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
]
user32.CreateWindowExW.restype = wintypes.HWND
user32.PeekMessageW.argtypes = [ctypes.POINTER(MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
user32.PeekMessageW.restype = wintypes.BOOL
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.DestroyWindow.restype = wintypes.BOOL
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE


class NativeWin32Window:
    """Ultra-lightweight pure Win32 window for Direct3D 11 wallpaper hosting."""

    _class_proc = None
    _windows = {}
    _class_name = "ASCIID3D11WallpaperClass"

    def __init__(self, width: int, height: int, windowed: bool = False, hidden: bool = False) -> None:
        self.width = width
        self.height = height
        self.closed = False
        self.resumed = False
        self.hinst = kernel32.GetModuleHandleW(None)

        # Win32 stores a single callback for the class. Keep it alive for the
        # whole process and dispatch by HWND, including during layout changes.
        if NativeWin32Window._class_proc is None:
            proc = WNDPROC(NativeWin32Window._dispatch)
            wc = WNDCLASSEXW()
            wc.cbSize = ctypes.sizeof(wc)
            # CS_OWNDC is incompatible with layered windows on raised desktops.
            wc.lpfnWndProc = proc
            wc.hInstance = self.hinst
            wc.lpszClassName = self._class_name
            if not user32.RegisterClassExW(ctypes.byref(wc)):
                raise ctypes.WinError()
            NativeWin32Window._class_proc = proc

        if windowed:
            style = 0x00CF0000  # WS_OVERLAPPEDWINDOW
            ex_style = 0
            x, y = 100, 80
        else:
            style = 0x80000000  # WS_POPUP (will be parented to WorkerW)
            ex_style = 0x08000080  # WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
            x, y = 0, 0

        self.hwnd = int(
            user32.CreateWindowExW(
                ex_style, self._class_name, "ASCII GPU Wallpaper",
                style, x, y, width, height, 0, 0, self.hinst, None
            ) or 0
        )
        if not self.hwnd:
            raise ctypes.WinError()
        self._windows[self.hwnd] = self
        if not hidden:
            user32.ShowWindow(self.hwnd, 5 if windowed else 4)  # SW_SHOW / SW_SHOWNOACTIVATE

    @staticmethod
    def _dispatch(hwnd, msg, wparam, lparam):
        win = NativeWin32Window._windows.get(hwnd)
        if win is not None:
            if msg == 0x0218 and wparam in (7, 18):  # WM_POWERBROADCAST resume
                win.resumed = True
                return 1
            if msg == 0x0010:  # WM_CLOSE
                win.closed = True
                return 0
            if msg == 0x0082:  # WM_NCDESTROY (also when Explorer removes the parent)
                NativeWin32Window._windows.pop(hwnd, None)
                win.hwnd = 0
                win.closed = True
            if msg == 0x0014:  # WM_ERASEBKGND: keep the last DWM frame
                return 1
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    @staticmethod
    def pump_messages(on_hotkey=None) -> None:
        msg = MSG()
        while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
            if msg.message == 0x0312 and on_hotkey is not None:  # WM_HOTKEY
                on_hotkey(msg.wParam, msg.lParam)
                continue
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def destroy(self) -> None:
        if self.hwnd:
            user32.DestroyWindow(self.hwnd)
            self.hwnd = 0


# =============================================================================
# Direct3D 11 Context & Resource Manager
# =============================================================================

FULLSCREEN_VS_HLSL = """
struct VSOut {
    float4 pos : SV_Position;
    float2 uv  : TEXCOORD0;
};
VSOut main(uint vid : SV_VertexID) {
    VSOut o;
    // Clockwise in D3D11 NDC/screen space: (-1,-1) -> (-1,3) -> (3,-1)
    float2 p = float2((vid == 2) ? 3.0 : -1.0, (vid == 1) ? 3.0 : -1.0);
    o.pos = float4(p, 0.0, 1.0);
    // uv: (0,0) top-left -> (1,1) bottom-right (exact 1:1 D3D11 texture convention!)
    o.uv = float2(p.x * 0.5 + 0.5, 0.5 - p.y * 0.5);
    return o;
}
"""


class DXGIOutput:
    """Fixed-size swap chain. A new monitor layout gets new HWNDs and buffers."""

    def __init__(self, device, hwnd, width, height):
        self.swap = ctypes.c_void_p()
        self.bb_rtv = ctypes.c_void_p()
        desc = DXGI_SWAP_CHAIN_DESC()
        desc.BufferDesc.Width = width
        desc.BufferDesc.Height = height
        desc.BufferDesc.Format = DXGI_FORMAT_R8G8B8A8_UNORM
        desc.SampleDesc.Count = 1
        desc.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT
        desc.OutputWindow = hwnd
        desc.Windowed = 1
        bb = ctypes.c_void_p()
        try:
            for effect in (DXGI_SWAP_EFFECT_FLIP_DISCARD, DXGI_SWAP_EFFECT_FLIP_SEQUENTIAL,
                           DXGI_SWAP_EFFECT_DISCARD):
                desc.BufferCount = 3 if effect else 2
                desc.SwapEffect = effect
                hr = device._create_swap(device.factory, device.dev, ctypes.byref(desc),
                                         ctypes.byref(self.swap))
                if hr == 0:
                    self.swap_effect = effect
                    break
            _check(hr, f"CreateSwapChain({width}x{height})")
            self._present = _vfn(self.swap, 8, ctypes.c_long, wintypes.UINT, wintypes.UINT)
            get_buffer = _vfn(self.swap, 9, ctypes.c_long, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p)
            _check(get_buffer(self.swap, 0, ctypes.byref(IID_ID3D11Texture2D), ctypes.byref(bb)), "GetBuffer")
            _check(device._create_rtv(device.dev, bb, None, ctypes.byref(self.bb_rtv)), "Backbuffer RTV")
        except Exception:
            self.destroy()
            raise
        finally:
            _release(bb)

    def present(self, sync_interval: int = 0) -> int:
        hr = self._present(self.swap, sync_interval, 0)
        _check(hr, "Present")
        return hr

    def destroy(self):
        _release(self.bb_rtv)
        _release(self.swap)


class D3D11Device:
    """Shared immediate context, shaders and textures. All calls on the render thread."""

    def __init__(self, *, bgra=False) -> None:
        self.bgra = bgra
        self.dev = ctypes.c_void_p()
        self.ctx = ctypes.c_void_p()
        self.factory = ctypes.c_void_p()
        self._fade_state = ctypes.c_void_p()
        self.fullscreen_vs = self.samp_point = self.samp_linear = None
        try:
            self._initialize()
        except Exception:
            self.destroy()
            raise

    def _initialize(self):
        requested = wintypes.UINT(D3D_FEATURE_LEVEL_11_0)
        actual = wintypes.UINT()
        hr = _device_factory()(
            None, D3D_DRIVER_TYPE_HARDWARE, None, 0x20 if self.bgra else 0, ctypes.byref(requested), 1, D3D11_SDK_VERSION,
            ctypes.byref(self.dev), ctypes.byref(actual), ctypes.byref(self.ctx))
        if (hr & 0xffffffff) == 0x887A0004 or (hr == 0 and actual.value < requested.value):
            raise UnsupportedGraphics(
                "Нужна видеокарта с Direct3D 11 (Feature Level 11_0, Shader Model 5.0). "
                "Обновите драйвер видеокарты или выберите другой графический адаптер.")
        _check(hr, "D3D11CreateDevice")
        self.feature_level = actual.value
        # Use the factory of the actual adapter, including on hybrid GPUs.
        dxgi, adapter = ctypes.c_void_p(), ctypes.c_void_p()
        ptr = ctypes.c_void_p
        try:
            query = _vfn(self.dev, 0, ctypes.c_long, ptr, ptr)
            _check(query(self.dev, IID_IDXGIDevice, ctypes.byref(dxgi)), "Query IDXGIDevice")
            _check(_vfn(dxgi, 7, ctypes.c_long, ptr)(dxgi, ctypes.byref(adapter)), "GetAdapter")
            parent = _vfn(adapter, 6, ctypes.c_long, ptr, ptr)
            _check(parent(adapter, IID_IDXGIFactory, ctypes.byref(self.factory)), "GetParent")
        finally:
            _release(adapter)
            _release(dxgi)
        self._create_swap = _vfn(self.factory, 10, ctypes.c_long, ptr, ptr, ptr)

        self._create_buf = _vfn(self.dev, 3, ctypes.c_long, ctypes.POINTER(D3D11_BUFFER_DESC), ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))
        self._create_tex2d = _vfn(self.dev, 5, ctypes.c_long, ctypes.POINTER(D3D11_TEXTURE2D_DESC), ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))
        self._create_srv = _vfn(self.dev, 7, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))
        self._create_rtv = _vfn(self.dev, 9, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))
        self._create_vs = _vfn(self.dev, 12, ctypes.c_long, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))
        self._create_ps = _vfn(self.dev, 15, ctypes.c_long, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))
        self._create_samp = _vfn(self.dev, 23, ctypes.c_long, ctypes.POINTER(D3D11_SAMPLER_DESC), ctypes.POINTER(ctypes.c_void_p))

        self._vs_set = _vfn(self.ctx, 11, None, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT)
        self._ps_set_srvs = _vfn(self.ctx, 8, None, wintypes.UINT, wintypes.UINT, ctypes.c_void_p)
        self._ps_set = _vfn(self.ctx, 9, None, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT)
        self._ps_set_samps = _vfn(self.ctx, 10, None, wintypes.UINT, wintypes.UINT, ctypes.c_void_p)
        self._draw = _vfn(self.ctx, 13, None, wintypes.UINT, wintypes.UINT)
        self._map = _vfn(self.ctx, 14, ctypes.c_long, ctypes.c_void_p, wintypes.UINT, wintypes.UINT, wintypes.UINT, ctypes.POINTER(D3D11_MAPPED_SUBRESOURCE))
        self._unmap = _vfn(self.ctx, 15, None, ctypes.c_void_p, wintypes.UINT)
        self._ps_set_cbs = _vfn(self.ctx, 16, None, wintypes.UINT, wintypes.UINT, ctypes.c_void_p)
        self._ia_set_topo = _vfn(self.ctx, 24, None, wintypes.UINT)
        self._om_set_rts = _vfn(self.ctx, 33, None, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p)
        self._rs_set_vps = _vfn(self.ctx, 44, None, wintypes.UINT, ctypes.POINTER(D3D11_VIEWPORT))
        self._clear_rtv = _vfn(self.ctx, 50, None, ctypes.c_void_p, ctypes.POINTER(ctypes.c_float))

        # Fullscreen Triangle Vertex Shader + Samplers
        vs_bc = compile_hlsl(FULLSCREEN_VS_HLSL, "main", "vs_5_0")
        self.fullscreen_vs = ctypes.c_void_p()
        hr = self._create_vs(self.dev, vs_bc, len(vs_bc), None, ctypes.byref(self.fullscreen_vs))
        _check(hr, "CreateVertexShader")

        self.samp_point = self._make_sampler(D3D11_FILTER_MIN_MAG_MIP_POINT)
        self.samp_linear = self._make_sampler(D3D11_FILTER_MIN_MAG_MIP_LINEAR)

        # Static pipeline state (bound once!)
        self._ia_set_topo(self.ctx, D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST)
        self._vs_set(self.ctx, self.fullscreen_vs, None, 0)
        samps = (ctypes.c_void_p * 2)(self.samp_point, self.samp_linear)
        self._ps_set_samps(self.ctx, 0, 2, samps)

        # Reusable scratch arrays for zero-allocation draw calls
        self._null_srvs = (ctypes.c_void_p * 2)(None, None)
        self._rtv_arr = (ctypes.c_void_p * 1)()
        self._srv_arr = (ctypes.c_void_p * 2)()
        self._cb_arr = (ctypes.c_void_p * 1)()
        self._vp = D3D11_VIEWPORT(0.0, 0.0, 0.0, 0.0, 0.0, 1.0)
        self._clear_black = (ctypes.c_float * 4)(0.0, 0.0, 0.0, 1.0)

        self._blend = _vfn(self.ctx, 35, None, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT)
        self._factor = (ctypes.c_float * 4)()

    def crossfade(self, fraction):
        """Blend two opaque composites in the current backbuffer. No extra full-size texture."""
        if fraction == 1.0:
            self._blend(self.ctx, None, None, 0xffffffff)
            return
        if not self._fade_state.value:
            # D3D11_BLEND_DESC: two BOOLs, eight 32-byte render-target records.
            # BLEND_FACTOR, INV_BLEND_FACTOR, ADD. Preserve destination alpha.
            desc = (ctypes.c_uint * 66)(0, 0, 1, 14, 15, 1, 1, 2, 1, 15)
            create = _vfn(self.dev, 20, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p)
            _check(create(self.dev, ctypes.byref(desc), ctypes.byref(self._fade_state)), "CreateBlendState")
        self._factor[:] = (fraction, fraction, fraction, 1)
        self._blend(self.ctx, self._fade_state, self._factor, 0xffffffff)

    def _make_sampler(self, flt: int) -> ctypes.c_void_p:
        sd = D3D11_SAMPLER_DESC()
        sd.Filter = flt
        sd.AddressU = D3D11_TEXTURE_ADDRESS_CLAMP
        sd.AddressV = D3D11_TEXTURE_ADDRESS_CLAMP
        sd.AddressW = D3D11_TEXTURE_ADDRESS_CLAMP
        sd.MaxAnisotropy = 1
        sd.MaxLOD = 3.4e38
        out = ctypes.c_void_p()
        hr = self._create_samp(self.dev, ctypes.byref(sd), ctypes.byref(out))
        _check(hr, "CreateSamplerState")
        return out

    def create_pixel_shader(self, hlsl_src: str) -> ctypes.c_void_p:
        bc = compile_hlsl(hlsl_src, "main", "ps_5_0")
        ps = ctypes.c_void_p()
        hr = self._create_ps(self.dev, bc, len(bc), None, ctypes.byref(ps))
        _check(hr, "CreatePixelShader")
        return ps

    def create_constant_buffer(self, byte_size: int) -> ctypes.c_void_p:
        aligned = (byte_size + 15) & ~15
        bd = D3D11_BUFFER_DESC(
            aligned, D3D11_USAGE_DYNAMIC, D3D11_BIND_CONSTANT_BUFFER, D3D11_CPU_ACCESS_WRITE, 0, 0
        )
        buf = ctypes.c_void_p()
        hr = self._create_buf(self.dev, ctypes.byref(bd), None, ctypes.byref(buf))
        _check(hr, "CreateBuffer")
        return buf

    def update_cbuffer(self, buf: ctypes.c_void_p, data_ptr: ctypes.c_void_p, byte_size: int) -> None:
        mapped = D3D11_MAPPED_SUBRESOURCE()
        _check(self._map(self.ctx, buf, 0, D3D11_MAP_WRITE_DISCARD, 0, ctypes.byref(mapped)), "Map")
        ctypes.memmove(mapped.pData, data_ptr, byte_size)
        self._unmap(self.ctx, buf, 0)

    def create_texture(self, image: Image.Image) -> Tuple[ctypes.c_void_p, ctypes.c_void_p]:
        w, h = image.size
        if image.mode == "L":
            fmt, pitch = DXGI_FORMAT_R8_UNORM, w
        elif image.mode == "RGBA":
            fmt, pitch = DXGI_FORMAT_R8G8B8A8_UNORM, w * 4
        else:
            raise ValueError(f"Unexpected texture format {image.mode}")
        pixels = image.tobytes()

        td = D3D11_TEXTURE2D_DESC()
        td.Width = w
        td.Height = h
        td.MipLevels = 1
        td.ArraySize = 1
        td.Format = fmt
        td.SampleDesc.Count = 1
        td.Usage = D3D11_USAGE_IMMUTABLE
        td.BindFlags = D3D11_BIND_SHADER_RESOURCE

        init = D3D11_SUBRESOURCE_DATA(ctypes.cast(pixels, ctypes.c_void_p), pitch, 0)
        tex = ctypes.c_void_p()
        hr = self._create_tex2d(self.dev, ctypes.byref(td), ctypes.byref(init), ctypes.byref(tex))
        _check(hr, "CreateTexture2D")
        srv = ctypes.c_void_p()
        hr = self._create_srv(self.dev, tex, None, ctypes.byref(srv))
        if hr < 0:
            _release(tex)
            raise GraphicsError("CreateShaderResourceView", hr)
        return tex, srv

    def create_render_target(self, w: int, h: int, fmt=DXGI_FORMAT_R8G8B8A8_UNORM) -> Tuple[ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]:
        td = D3D11_TEXTURE2D_DESC()
        td.Width = w
        td.Height = h
        td.MipLevels = 1
        td.ArraySize = 1
        td.Format = fmt
        td.SampleDesc.Count = 1
        td.Usage = D3D11_USAGE_DEFAULT
        td.BindFlags = D3D11_BIND_RENDER_TARGET | D3D11_BIND_SHADER_RESOURCE
        tex = ctypes.c_void_p()
        hr = self._create_tex2d(self.dev, ctypes.byref(td), None, ctypes.byref(tex))
        _check(hr, "CreateTexture2D (grid)")
        rtv = ctypes.c_void_p()
        srv = ctypes.c_void_p()
        try:
            _check(self._create_rtv(self.dev, tex, None, ctypes.byref(rtv)), "CreateRenderTargetView")
            _check(self._create_srv(self.dev, tex, None, ctypes.byref(srv)), "CreateShaderResourceView")
        except Exception:
            _release(srv)
            _release(rtv)
            _release(tex)
            raise
        return tex, rtv, srv

    def draw_pass(
        self,
        rtv: ctypes.c_void_p,
        vp_x: float,
        vp_y: float,
        vp_w: float,
        vp_h: float,
        ps: ctypes.c_void_p,
        cb: ctypes.c_void_p,
        srv0: Optional[ctypes.c_void_p] = None,
        srv1: Optional[ctypes.c_void_p] = None,
        clear_black: bool = False,
    ) -> None:
        # Unbind SRVs before binding RTV (prevents D3D11 hazard warning when swapping pass 1 -> pass 2)
        self._ps_set_srvs(self.ctx, 0, 2, self._null_srvs)
        self._rtv_arr[0] = rtv
        self._om_set_rts(self.ctx, 1, self._rtv_arr, None)
        if clear_black:
            self._clear_rtv(self.ctx, rtv, self._clear_black)
        self._vp.TopLeftX = vp_x
        self._vp.TopLeftY = vp_y
        self._vp.Width = vp_w
        self._vp.Height = vp_h
        self._rs_set_vps(self.ctx, 1, ctypes.byref(self._vp))
        self._ps_set(self.ctx, ps, None, 0)
        self._cb_arr[0] = cb
        self._ps_set_cbs(self.ctx, 0, 1, self._cb_arr)
        self._srv_arr[0] = srv0
        self._srv_arr[1] = srv1
        self._ps_set_srvs(self.ctx, 0, 2, self._srv_arr)
        self._draw(self.ctx, 3, 0)

    def create_output(self, hwnd, width, height):
        return DXGIOutput(self, hwnd, width, height)

    def unbind_targets(self):
        self._ps_set_srvs(self.ctx, 0, 2, self._null_srvs)
        self._om_set_rts(self.ctx, 0, None, None)

    def destroy(self) -> None:
        if self.ctx.value:
            _vfn(self.ctx, 110, None)(self.ctx)  # ClearState
            _vfn(self.ctx, 111, None)(self.ctx)  # Flush deferred releases
        _release(self._fade_state)
        _release(self.fullscreen_vs)
        _release(self.samp_point)
        _release(self.samp_linear)
        _release(self.ctx)
        _release(self.dev)
        _release(self.factory)


# =============================================================================
# Shared Procedural Textures (ASCII Glyph Strip + Gothic Iris)
# =============================================================================

ASCII_RAMP = " .,:;-~=+*o%#&@"


def build_glyph_atlas(chars: str = ASCII_RAMP, gw: int = 18, gh: int = 28) -> Image.Image:
    directory = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    for name in ("consolab.ttf", "CascadiaMono.ttf", "consola.ttf", "lucon.ttf", "courbd.ttf", "cour.ttf"):
        path = os.path.join(directory, name)
        if os.path.isfile(path):
            try:
                font = ImageFont.truetype(path, int(round(gh * 0.92)))
                break
            except (OSError, ValueError):
                continue
    else:
        # Pillow ships a scalable font from 10.1. Keep support for the
        # earlier bitmap fallback by scaling the complete strip once.
        try:
            font = ImageFont.load_default(size=int(gh*0.82))
        except (TypeError, OSError):
            font = ImageFont.load_default_imagefont() if hasattr(ImageFont, "load_default_imagefont") else ImageFont.load_default()
            fallback = Image.new("L", (len(chars)*8, 13))
            pen = ImageDraw.Draw(fallback)
            for i, symbol in enumerate(chars):
                pen.text((8*i+1, 1), symbol, 255, font=font)
            return fallback.resize((gw*len(chars),gh), Image.Resampling.BILINEAR)

    strip = Image.new("L", (len(chars) * gw, gh), 0)
    draw = ImageDraw.Draw(strip)
    for idx, ch in enumerate(chars):
        if ch == " ":
            continue
        bb = draw.textbbox((0, 0), ch, font=font)
        draw.text(
            (idx * gw + (gw - (bb[2] - bb[0])) // 2 - bb[0], (gh - (bb[3] - bb[1])) // 2 - bb[1]),
            ch, fill=255, font=font,
        )
    gain = ctypes.c_float(1.36).value
    lut = [min(255, max(0, int(ctypes.c_float((i - 22) * gain).value))) for i in range(256)]
    return strip.point(lut)


def style_atlas(style):
    """Rasterize dense symbols explicitly, including on machines without Braille fonts."""
    if style == "ascii":
        return build_glyph_atlas()
    if style == "code":
        return build_glyph_atlas(" .1:/7L4X20A8M#")
    gw, gh, ss = 18, 28, 3
    strip = Image.new("L", (len(ASCII_RAMP)*gw*ss, gh*ss))
    draw = ImageDraw.Draw(strip)
    order = (0, 5, 2, 7, 4, 1, 6, 3)
    for i in range(1, len(ASCII_RAMP)):
        left = i*gw
        if style == "dots":
            count = min(8, (i+1)//2+int(i>=12))
            r = 1.65 + 0.19*(i%2==0) + 0.105*i
            for j in order[:count]:
                x, y = left+5+8*(j//4), 4+6.65*(j%4)
                draw.ellipse(tuple(round(v*ss) for v in (x-r,y-r,x+r,y+r)),fill=255)
        else:
            # Broken scan lines become solid blocks at high luminance.
            for j in range(4):
                h = min(6.0,max(0.0,(i-j*2)*0.76))
                if h:
                    y = 27-j*6.6
                    draw.rectangle(((left+1)*ss, (y-h)*ss, (left+16)*ss, y*ss),fill=255)
    return strip.resize((gw*len(ASCII_RAMP),gh), Image.Resampling.LANCZOS)


def load_iris() -> Image.Image:
    # Baked losslessly from the original float32 generator. No NumPy at runtime.
    with Image.open(os.path.join(os.path.dirname(__file__), "assets", "iris.png")) as iris:
        return iris.convert("RGBA")
