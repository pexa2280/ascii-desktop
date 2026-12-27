"""Physical Windows keys shared by the settings window, tray and wallpaper."""
import ctypes

from scene_catalog import HOTKEYS

CONTROLS = (
    ("open_gui", "Открыть настройки", "S"),
    ("next_color", "Следующая палитра", "C"),
    ("cycle_monitor_mode", "Режим мониторов", "M"),
    ("toggle_pause", "Пауза", "P"),
    ("quit", "Выход", "Q"),
)
DEFAULTS = {action: "Ctrl+Alt+" + key for action, key in HOTKEYS.items()}
DEFAULTS.update({action: "Ctrl+Alt+" + key for action, _, key in CONTROLS})
MODS = (("Ctrl", 0x11, 2), ("Alt", 0x12, 1), ("Shift", 0x10, 4))
KEYS = {ord(c): c for c in "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"}
KEYS.update({0x70+i: f"F{i+1}" for i in range(24)})
KEYS.update({0x60+i: f"Num{i}" for i in range(10)})
KEYS.update({32: "Space", 33: "PgUp", 34: "PgDn", 35: "End", 36: "Home",
             37: "Left", 38: "Up", 39: "Right", 40: "Down", 45: "Ins",
             106: "Num*", 107: "Num+", 109: "Num-", 110: "Num.", 111: "Num/",
             186: ";", 187: "=", 188: ",", 189: "-", 190: ".", 191: "/",
             192: "`", 219: "[", 220: "\\", 221: "]", 222: "'"})
VIRTUAL = {name: vk for vk, name in KEYS.items()}
RESERVED = ("Alt+F4", "Alt+Space", "Ctrl+V", "Ctrl+Esc", "Ctrl+Shift+Esc")


def combination(vk, mask):
    if vk not in KEYS or mask & ~7 or (not mask and not 0x71 <= vk <= 0x87):
        return None
    value = "".join(name+"+" for name, _, bit in MODS if mask & bit) + KEYS[vk]
    return None if value in RESERVED else value


def parse(value):
    if not isinstance(value, str):
        return None
    suffix, mask = value, 0
    for name, _, bit in MODS:
        if suffix.startswith(name+"+"):
            mask |= bit
            suffix = suffix[len(name)+1:]
    vk = VIRTUAL.get(suffix)
    if vk and combination(vk, mask) == value:
        return mask, vk
    return None


def normalize(raw):
    """Explicit bindings take precedence over defaults for missing actions."""
    raw = raw if isinstance(raw, dict) else {}
    result, used = {}, set()
    for action in sorted(DEFAULTS, key=lambda a: a not in raw):
        value = raw.get(action, DEFAULTS[action])
        if value is not None and not parse(value):
            value = DEFAULTS[action]
        result[action] = None if value in used else value
        used.add(value)
    return result


def modifiers(read):
    held = lambda vk: read(vk) & 0x8000
    # Do not interpret AltGr text input as a Ctrl+Alt shortcut.
    if held(0x5B) or held(0x5C) or (held(0xA5) and not held(0xA4) and held(0x11)):
        return -1
    return sum(bit for _, vk, bit in MODS if held(vk))


def available(value):
    """Probe OS ownership while our own registrations are suspended for capture."""
    mask, vk = parse(value)
    user = ctypes.windll.user32
    if not user.RegisterHotKey(None, 0x4153, mask, vk):
        return False
    user.UnregisterHotKey(None, 0x4153)
    return True


def _text_chord(mask, vk, layouts):
    """Leave AltGr text entry to the foreground app on all loaded layouts."""
    if mask & 3 != 3:
        return False
    state = (ctypes.c_ubyte * 256)()
    for _, key, bit in MODS:
        if mask & bit:
            state[key] = 128
    text = ctypes.create_unicode_buffer(8)
    for layout in layouts:
        # Flag 4 leaves the system dead-key state alone.
        n = ctypes.windll.user32.ToUnicodeEx(vk, 0, state, text, len(text), 4, ctypes.c_void_p(layout))
        if n < 0 or (n and text[0].isprintable()):
            return True
    return False


class Shortcuts:
    """Owned by the wallpaper thread. WM_HOTKEY queues even very brief taps."""
    def __init__(self):
        self.bindings = None
        self.registered = {}
        self.conflicts = set()
        self.pending = []
        self.fallback = {}
        self.held = set()
        self.wait_release = False

    def close(self):
        for ident in self.registered:
            ctypes.windll.user32.UnregisterHotKey(None, ident)
        self.registered.clear()
        self.pending.clear()
        self.fallback.clear()
        self.held.clear()
        self.bindings = None

    def _register(self, bindings):
        user = ctypes.windll.user32
        self.bindings = bindings
        self.conflicts = set()
        layouts = (ctypes.c_void_p * user.GetKeyboardLayoutList(0, None))()
        user.GetKeyboardLayoutList(len(layouts), layouts)
        for ident, (action, value) in enumerate(bindings.items(), 1):
            if not value:
                continue
            mask, vk = parse(value)
            if _text_chord(mask, vk, layouts):
                # RegisterHotKey would swallow AltGr characters in other apps.
                if available(value):
                    self.fallback.setdefault(mask, {})[vk] = action
                    continue
            elif user.RegisterHotKey(None, ident, mask | 0x4000, vk):  # MOD_NOREPEAT
                self.registered[ident] = (action, mask, vk)
                continue
            self.conflicts.add(action)

    def message(self, ident, chord):
        item = self.registered.get(ident)
        if item and item[1:] == (chord & 0xFFFF, chord >> 16):
            self.pending.append(item[0])

    def poll(self, cfg, capturing):
        if capturing or not cfg["hotkeys_enabled"]:
            if self.bindings is not None:
                self.close()
            if not cfg["hotkeys_enabled"]:
                self.conflicts = set()
            return ()
        if self.bindings is not cfg["hotkeys"]:
            self.close()
            if self.wait_release:
                read = ctypes.windll.user32.GetAsyncKeyState
                if modifiers(read) or any(read(parse(v)[1]) & 0x8000 for v in cfg["hotkeys"].values() if v):
                    return ()
                self.wait_release = False
            self._register(cfg["hotkeys"])
        actions, self.pending = self.pending, []
        if self.fallback:
            read = ctypes.windll.user32.GetAsyncKeyState
            keys = self.fallback.get(modifiers(read), {})
            down = {vk for vk in keys if read(vk) & 0x8000}
            down.update(vk for vk in self.held if vk not in keys and read(vk) & 0x8000)
            actions.extend(keys[vk] for vk in down - self.held)
            self.held = down
        return [("scene", action) if action in HOTKEYS else (action, None) for action in actions]
