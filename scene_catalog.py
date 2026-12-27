"""Display order is also the row order of the static preview atlas."""

# Key, short label, tray label, Ctrl+Alt key (physical Latin layout).
CATALOG = (
    ("abyssal", "Рой Бездны", "Рой Бездны (17 3D-глаз)", "1"),
    ("crimson", "Багровый глаз", "Багровый 3D-глаз", "2"),
    ("ferro", "Феррожидкость", "Феррожидкость (с шипами)", "3"),
    ("waves", "Жидкие волны", "Жидкие волны (без шипов)", "4"),
    ("skyline", "Небоград", "Небоград", "5"),
    ("genesis", "Генезис", "Генезис", "6"),
    ("blackhole", "Чёрная дыра", "Чёрная дыра «Гаргантюа»", "7"),
    ("kronos", "Кронос", "Кронос", "8"),
    ("rift", "Разлом", "Разлом", "9"),
    ("hyperdrive", "Гипертоннель", "Гипертоннель", "H"),
)

SCENE_LIST = [(key, label) for key, _, label, _ in CATALOG]
HOTKEYS = {key: hotkey for key, _, _, hotkey in CATALOG}

# Normalized cursor and scene time for the preset atlas and custom thumbnails.
THUMBNAILS = {
    "skyline": (.50, .48, 2.15), "genesis": (.53, .51, 1.80),
    "abyssal": (.54, .46, 2.24), "crimson": (.58, .53, 2.03),
    "ferro": (.55, .47, 2.27), "waves": (.49, .48, 2.92),
    "kronos": (.59, .621, 2.32), "rift": (.48, .61, 1.12),
    "blackhole": (354/624, 150/352, .96), "hyperdrive": (354/624, 150/352, .96),
}

# Each palette has a key light and a contrasting fill light. Both are used by
# the shader and swatch, without loading the shader sources into the GUI.
PAIRS = {
    "abyssal": (
        ("FF1429", "FF7A71"), ("FFB829", "FFEB91"), ("24E0FF", "81BDFF"),
        ("B833FF", "FF8ADC"), ("F4F4F4", "BBBBBB"),
    ),
    "crimson": (
        ("FF1429", "FF8366"), ("FFB829", "FFEF9A"), ("24E0FF", "96C2FF"),
        ("B833FF", "F890FF"), ("F4F4F4", "C4C4C4"),
    ),
    "ferro": (
        ("FF1A2E", "FFFFFF"), ("E0EBFA", "FFFFFF"), ("66B3FF", "FF65BC"),
        ("1FE0FF", "FFFFFF"), ("FFBD38", "FFFFFF"),
    ),
    "waves": (
        ("24D6FF", "4166DE"), ("66B3FF", "DA74FA"), ("FF1F38", "FF9C44"),
        ("EBEBEB", "ACACAC"), ("B33DFF", "FF63CA"),
    ),
    "skyline": (
        ("50C8FF", "FF9941"), ("FF456B", "8B74FF"), ("FFCD68", "FF5735"),
        ("4FFFC5", "98ACFF"), ("FFFFFF", "AAAAAA"),
    ),
    "genesis": (
        ("35F0C1", "9C60FF"), ("46BAFF", "FF4676"), ("FFA228", "FFF0AB"),
        ("FF5A2E", "39E5FF"), ("FFFFFF", "ACACAC"),
    ),
    "kronos": (
        ("51CFFF", "FFB254"), ("FF7535", "FFE3AF"), ("8A73FF", "FF65BC"),
        ("5AFFCE", "79BFFF"), ("E1F3FF", "8199DD"),
    ),
    "rift": (
        ("FF6426", "77CFFF"), ("47E5FF", "667EFF"), ("EA397E", "FFC86B"),
        ("69FFC3", "BF87FF"), ("FFDF9A", "FAFAFF"),
    ),
    "hyperdrive": (
        ("55D8FF", "FF5D2F"), ("B369FF", "2CFFEE"), ("FF3256", "FFF2CA"),
        ("AAFF3B", "15B4FF"), ("FF58E3", "FFC745"),
    ),
}


def rgb(code):
    return tuple(component / 255.0 for component in bytes.fromhex(code))


LIGHTS = {key: tuple((rgb(a), rgb(b)) for a, b in pairs) for key, pairs in PAIRS.items()}

# These values are shared between the lightweight settings process and renderer.
STYLES = (("ascii", "ASCII"), ("dots", "Брайль"), ("blocks", "Блоки"), ("code", "Код"))
INTERVALS = (0, 15, 30, 60)
LIMITS = {"speed": (0.25, 2.5), "zoom": (0.7, 1.5), "brightness": (0.05, 1.5)}
DEFAULT_LOOK = dict(speed=1.0, zoom=1.0, brightness=1.0, style="ascii",
                    custom=False, colors=None)
SWATCHES = dict(PAIRS, blackhole=(("FF8A24","FFFAF0"), ("FF1F2E","FFFAF0"),
                                  ("29C7FF","FFFAF0"), ("EBF0FA","FFFAF0")))


def normalize_look(raw):
    """Read only known, finite settings. Keep an inactive custom pair for later."""
    look = DEFAULT_LOOK.copy()
    if not isinstance(raw, dict):
        return look
    for name, (lo, hi) in LIMITS.items():
        v = raw.get(name)
        if type(v) in (float, int) and v == v:
            look[name] = round(min(hi, max(lo, v)), 3)
    if raw.get("style") in [item[0] for item in STYLES]:
        look["style"] = raw["style"]
    pair = raw.get("colors")
    if (isinstance(pair, (list, tuple)) and len(pair) == 2 and
            all(isinstance(c, str) and len(c) == 6 and
                all(ch in "0123456789abcdefABCDEF" for ch in c) for c in pair)):
        look["colors"] = [color.upper() for color in pair]
        look["custom"] = raw.get("custom") is True
    return look
