# ASCII Desktop

> **Ultra-lightweight native Direct3D 11 / HLSL live ASCII wallpapers for Windows 10 & 11** — zero Electron, zero Chromium, zero Pygame, zero Wallpaper Engine.

![Windows 10/11](https://img.shields.io/badge/OS-Windows%2010%20%2F%2011%20x64-0078D6?style=flat-square)
![Direct3D 11](https://img.shields.io/badge/Renderer-Direct3D%2011%20%2F%20HLSL-10B981?style=flat-square)
![License: MIT](https://img.shields.io/badge/License-MIT-blue?style=flat-square)

🇬🇧 **English** | 🇷🇺 **[Русская версия ниже](#русская-версия)**

---

## Highlights

- **10 Interactive 3D & Procedural GPU Scenes** — from gravitational-lensing black holes and ringed gas giants to floating cyberpunk megacities and abyssal eyes that follow your cursor.
- **Ultra-Low Footprint** — runs natively via Win32 + Direct3D 11 (`DXGI_SWAP_EFFECT_FLIP_DISCARD`) with precompiled shader bytecode: **~10–27 MB RAM**, **~0.4–2.5% CPU**, **~5–8% GPU** even at **200 Hz**, and **0% when auto-paused** behind fullscreen/maximized apps.
- **4 Render Styles on the Fly** — switch any scene instantly between **ASCII**, **Braille**, **Blocks**, and **Code**.
- **Full Per-Scene Customization** — live sliders for **Speed** (`0.25×–2.5×`), **Zoom** (`0.7×–1.5×`), **Brightness** (`5–150%`), **ASCII Density**, 5 curated palettes + **Custom Dual-Color Picker**, and optional timed scene rotation (`15 / 30 / 60 min`).
- **True Multi-Monitor (1–3 Displays)** — `Dual Sync`, `32:9 Panorama Span`, `Independent` (different scene per display), or `Primary Only`, with **per-monitor auto-pause** and **laptop battery eco-mode**.
- **Windows 10 & 11 24H2 Ready** — supports both classic `WorkerW` and Windows 11 24H2 Raised Desktop, Per-Monitor DPI (`100%–200%`), hybrid laptop GPUs, and sleep/Explorer recovery.
- **Single Portable `.exe`** — no Python or shader compiler required to run the release binary.

![Settings UI](settings_preview.png)

---

## 10 Included Scenes

| # | Hotkey | Scene | Description |
|---:|---|---|---|
| 1 | `Ctrl+Alt+1` | **Abyssal Swarm** *(Рой Бездны)* | 17 anatomical 3D eyes emerging from darkness with eyelids, lashes, blinking, parallax depth, and pupil dilation |
| 2 | `Ctrl+Alt+2` | **Crimson Eye** *(Багровый глаз)* | Close-up detailed 3D eye with corneal reflection, iris fibers, sclera vessels, and mirrored dual-screen mode |
| 3 | `Ctrl+Alt+3` | **Ferrofluid** *(Феррожидкость)* | Full-screen dark metallic magnetic liquid with reactive 3D spikes following the cursor |
| 4 | `Ctrl+Alt+4` | **Liquid Waves** *(Жидкие волны)* | Multi-layered glossy metallic waves with gentle cursor ripples and optional iridescent oil sheen |
| 5 | `Ctrl+Alt+5` | **Skyline** *(Небоград)* | Floating nocturnal cyberpunk megacity with overhead rail loops, street traffic, and 3D orbit camera |
| 6 | `Ctrl+Alt+6` | **Genesis** *(Генезис)* | Rotating 3D double-helix assembling from floating particles with glowing energy pulses |
| 7 | `Ctrl+Alt+7` | **Black Hole "Gargantua"** *(Чёрная дыра)* | Gravitational-lensing black hole with relativistic accretion disk and photon ring |
| 8 | `Ctrl+Alt+8` | **Kronos** *(Кронос)* | Ringed gas giant with Cassini divisions, real planetary shadows across the rings, and orbiting moons |
| 9 | `Ctrl+Alt+9` | **Rift** *(Разлом)* | Fractured floating 3D monolith with orbiting obelisks, plasma core, and electric arcs |
| 10 | `Ctrl+Alt+H` | **Hyperdrive** *(Гипертоннель)* | High-speed volumetric 3D light tunnel reacting to cursor steering |

![Skyline & Genesis](new_scenes_preview.png)

![Remastered Classics](remaster_preview.png)

More previews: [Custom Color Picker](settings_colors.png) · [Display & System Tab](settings_system.png) · [Dual-Monitor Panoramas](new_scenes_span_preview.png)

---

## Quick Start

1. Download **`ASCII-Desktop.exe`** from the **[Releases](../../releases)** page.
2. Double-click to launch (lives cleanly in the system tray).
3. Press **`Ctrl + Alt + S`** (or double-click the tray icon) to open Settings.

> **Requirements:** Windows 10 or Windows 11 (64-bit) with a Direct3D 11 (`Feature Level 11_0` / Shader Model 5.0) GPU (AMD, NVIDIA, or Intel).  
> Settings (`settings.json`) are saved beside the `.exe` in portable mode, or automatically fall back to `%LOCALAPPDATA%\ASCII-Desktop` if the folder is read-only.

### Global Hotkeys

| Shortcut | Action |
|---|---|
| `Ctrl + Alt + S` | Open Settings GUI |
| `Ctrl + Alt + 1…9`, `H` | Switch Scene (1–10) |
| `Ctrl + Alt + C` | Next Color Palette |
| `Ctrl + Alt + M` | Cycle Multi-Monitor Mode |
| `Ctrl + Alt + P` | Pause / Resume |
| `Ctrl + Alt + Q` | Quit |

---

## Build from Source

Requires 64-bit **Python 3.10+** (with Tkinter) and Windows `d3dcompiler_47.dll` (built into Windows 10/11):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller
.\build_portable.bat
```

This precompiles all HLSL shaders into `shaders.zip` and bundles a standalone `dist\ASCII-Desktop.exe`.  
To run directly from source without building:

```powershell
.\run_desktop_wallpaper.bat
```

---

<a id="русская-версия"></a>
## 🇷🇺 Русская версия

**ASCII Desktop** — ультралёгкие живые 3D ASCII-обои для Windows 10 и 11 на нативном **Win32 + Direct3D 11 / HLSL** (без Electron, Chromium, Pygame и Wallpaper Engine).

### Возможности
- **10 интерактивных GPU-сцен:** Рой Бездны, Багровый глаз, Феррожидкость, Жидкие волны, Небоград, Генезис, Чёрная дыра «Гаргантюа», Кронос, Разлом и Гипертоннель.
- **Минимальная нагрузка:** **~10–27 МБ RAM**, **~0.4–2.5% CPU**, **~5–8% GPU** даже на **200 Гц**, и **0%** при поэкранной автопаузе за развёрнутыми окнами/играми.
- **Гибкая настройка каждой сцены:** 4 стиля символов (**ASCII / Брайль / Блоки / Код**), **Скорость** (`0.25–2.5×`), **Масштаб** (`0.7–1.5×`), **Яркость** (`5–150%`), **Плотность**, 5 палитр + **своя двухцветная палитра**, и плавная автосмена сцен (`15 / 30 / 60 мин`).
- **1–3 монитора:** режимы *Синхронно*, *Панорама 32:9*, *Разные экраны* и *Только главный*, поддержка Windows 10 и Windows 11 24H2+, любых DPI (`100–200%`), гибридных GPU и эко-режима от батареи ноутбука.
- **Один портативный `ASCII-Desktop.exe`:** не требует установленного Python или компилятора шейдеров.

### Как запустить
1. Скачайте **`ASCII-Desktop.exe`** из раздела **[Releases](../../releases)** и запустите двойным кликом.
2. Нажмите **`Ctrl + Alt + S`** (или кликните по значку в трее), чтобы открыть настройки.
3. Автозапуск с Windows включается одной галочкой во вкладке **«Экраны и система»**.

### Горячие клавиши
- `Ctrl + Alt + S` — открыть настройки
- `Ctrl + Alt + 1…9`, `H` — переключить сцену
- `Ctrl + Alt + C` — следующая палитра
- `Ctrl + Alt + M` — режим мониторов
- `Ctrl + Alt + P` — пауза / продолжить
- `Ctrl + Alt + Q` — выход

### Сборка из исходников
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller
.\build_portable.bat
```

## License

Released under the [MIT License](LICENSE).
