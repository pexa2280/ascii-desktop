"""Frame-rate preferences shared by the wallpaper, tray and settings process."""

LIMITS = ("120", "60", "30")
MODES = ("auto", "native", *LIMITS)


def display_rates(monitors, layout):
    """Return one rate per active output, primary first. A span has one swap chain."""
    rates = tuple(hz for _, hz in sorted(monitors, key=lambda m: not m[0])) or (60,)
    if layout == "primary_only":
        return rates[:1]
    if layout == "span":
        return (max(rates),)
    return rates


def options(hz):
    return ("auto", "native", *(mode for mode in LIMITS if int(mode) < hz))


def selected(mode, hz):
    # Keep a saved numeric cap across hot-plug. If it currently coincides with
    # the display ceiling, highlight the single button for that rate.
    return "native" if mode in LIMITS and int(mode) >= hz else mode
