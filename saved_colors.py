"""Per-scene palette lists. The ordered pair is also its stable identity."""
from scene_catalog import DEFAULT_LOOK, SWATCHES, normalize_look


def load(data, looks):
    raw = data.get("saved_colors")
    if not isinstance(raw, dict):
        # Older profiles keep the last pair even when a preset is active.
        raw = {key: [look["colors"]] for key, look in looks.items() if look["colors"]}
    palettes = {}
    for key, pairs in raw.items():
        if key in SWATCHES and isinstance(pairs, list):
            unique = {}
            for value in pairs:
                pair = normalize_look({"colors": value})["colors"]
                if pair:
                    unique[tuple(pair)] = pair
            if unique:
                palettes[key] = list(unique.values())
    return palettes


def change(state, key, pair, original=None):
    """Insert/select, replace or delete. Never mutate a snapshot in flight."""
    saved = dict(state["saved_colors"])
    rows = list(saved.get(key, ()))
    look = state["looks"].get(key, DEFAULT_LOOK)
    if original is not None:
        if original not in rows:
            return
        index = rows.index(original)
        if pair is None:
            rows.pop(index)
            if look["colors"] == original:
                replacement = rows[min(index, len(rows)-1)] if rows else None
                look = dict(look, colors=replacement, custom=bool(replacement and look["custom"]))
        elif pair not in rows:
            rows[index] = pair
    elif pair and pair not in rows:
        rows.append(pair)
    if pair:
        look = dict(look, custom=True, colors=pair)
    if rows:
        saved[key] = rows
    else:
        saved.pop(key, None)
    state["saved_colors"] = saved
    state["looks"] = dict(state["looks"], **{key: look})


def next_pair(state, key):
    """Cycle through built-ins followed by the user's saved pairs."""
    look = state["looks"].get(key, DEFAULT_LOOK)
    rows = state["saved_colors"].get(key, [])
    index = state["presets"].get(key, 0) + 1
    if look["custom"] and look["colors"] in rows:
        index = len(SWATCHES[key]) + rows.index(look["colors"]) + 1
    if len(SWATCHES[key]) <= index < len(SWATCHES[key]) + len(rows):
        change(state, key, rows[index-len(SWATCHES[key])])
    else:
        state["presets"][key] = index if index < len(SWATCHES[key]) else 0
        if look["custom"]:
            state["looks"][key] = dict(look, custom=False)
