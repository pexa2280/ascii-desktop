<p align="center"><strong>English</strong> · <a href="README.ru.md">Русский</a> &emsp; <a href="#gallery">Gallery</a> · <a href="#controls">Controls</a> · <a href="#performance">Benchmarks</a></p>

<p align="center">
  <picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/still/cover.webp"><img src="docs/media/cover.webp" width="100%" alt="ASCII Desktop — Black Hole, Kronos, Rift and Skyline"></picture>
</p>

<p align="center"><strong>ASCII Desktop</strong> turns your Windows desktop into ten interactive scenes drawn with text.</p>

<p align="center">
  <a href="https://github.com/pexa2280/ascii-desktop/releases/download/v1.0.0/ASCII-Desktop.exe"><img src="docs/brand/download-en.svg" width="260" alt="Download for Windows"></a><br>
  <a href="https://github.com/pexa2280/ascii-desktop/releases/download/v1.0.0/ASCII-Desktop.exe">ASCII-Desktop.exe</a> &nbsp;·&nbsp; <a href="https://github.com/pexa2280/ascii-desktop/releases/tag/v1.0.0">v1.0.0</a> &nbsp;·&nbsp; x64 &nbsp;·&nbsp; 24.7 MiB
</p>

<p align="center">
  <img src="docs/brand/windows.svg" alt="Windows 10 / 11" height="30">
  <img src="docs/brand/d3d11.svg" alt="Direct3D 11" height="30">
  <img src="docs/brand/portable.svg" alt="Portable" height="30">
  <a href="LICENSE"><img src="docs/brand/mit.svg" alt="MIT License" height="30"></a>
</p>

**First run.** Double-click `ASCII-Desktop.exe`. Press **Ctrl + Alt + S** for settings or launch the file again. Closing settings leaves the wallpaper running. Press **Ctrl + Alt + Q** to quit.

You need 64-bit Windows 10 or 11 and a GPU with Direct3D feature level 11_0 and Shader Model 5.0. The portable build includes Python and all 15 compiled shaders.

## Gallery

Hold **Ctrl + Alt** and press the key below a scene to put it on your main display. These loops come from the Direct3D renderer with a simulated mouse path.

<table>
  <tr>
    <td width="50%" valign="top">
      <picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/still/blackhole.webp"><img src="docs/media/blackhole.webp" width="448" alt="Black Hole — Tilt the glowing accretion disk."></picture><br>
      <kbd>7</kbd> &nbsp; <strong>Black Hole</strong><br>
      Tilt the glowing accretion disk.
    </td>
    <td width="50%" valign="top">
      <picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/still/kronos.webp"><img src="docs/media/kronos.webp" width="448" alt="Kronos — Follow the moons as they cross the rings."></picture><br>
      <kbd>8</kbd> &nbsp; <strong>Kronos</strong><br>
      Follow the moons as they cross the rings.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/still/rift.webp"><img src="docs/media/rift.webp" width="448" alt="Rift — Orbit the split core of a levitating monolith."></picture><br>
      <kbd>9</kbd> &nbsp; <strong>Rift</strong><br>
      Orbit the split core of a levitating monolith.
    </td>
    <td width="50%" valign="top">
      <picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/still/skyline.webp"><img src="docs/media/skyline.webp" width="448" alt="Skyline — Follow the trains around a floating city."></picture><br>
      <kbd>5</kbd> &nbsp; <strong>Skyline</strong><br>
      Follow the trains around a floating city.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/still/genesis.webp"><img src="docs/media/genesis.webp" width="448" alt="Genesis — Watch particles join a turning double helix."></picture><br>
      <kbd>6</kbd> &nbsp; <strong>Genesis</strong><br>
      Watch particles join a turning double helix.
    </td>
    <td width="50%" valign="top">
      <picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/still/hyperdrive.webp"><img src="docs/media/hyperdrive.webp" width="448" alt="Hyperdrive — Steer through a tunnel of light."></picture><br>
      <kbd>H</kbd> &nbsp; <strong>Hyperdrive</strong><br>
      Steer through a tunnel of light.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/still/ferro.webp"><img src="docs/media/ferro.webp" width="448" alt="Ferrofluid — Pull metallic spikes toward your pointer."></picture><br>
      <kbd>3</kbd> &nbsp; <strong>Ferrofluid</strong><br>
      Pull metallic spikes toward your pointer.
    </td>
    <td width="50%" valign="top">
      <picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/still/waves.webp"><img src="docs/media/waves.webp" width="448" alt="Liquid Waves — Trace a wake across a glossy surface."></picture><br>
      <kbd>4</kbd> &nbsp; <strong>Liquid Waves</strong><br>
      Trace a wake across a glossy surface.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/still/abyssal.webp"><img src="docs/media/abyssal.webp" width="448" alt="Abyssal Swarm — Seventeen eyes track your pointer."></picture><br>
      <kbd>1</kbd> &nbsp; <strong>Abyssal Swarm</strong><br>
      Seventeen eyes track your pointer.
    </td>
    <td width="50%" valign="top">
      <picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/still/crimson.webp"><img src="docs/media/crimson.webp" width="448" alt="Crimson Eye — Look closely as the pupil narrows."></picture><br>
      <kbd>2</kbd> &nbsp; <strong>Crimson Eye</strong><br>
      Look closely as the pupil narrows.
    </td>
  </tr>
</table>

## Controls

**Language.** Press **Ctrl + Alt + S** and choose **EN** or **RU** at the top of the window. Settings, the tray menu, shortcut descriptions and error messages switch immediately. The keys stay the same.

On first launch, the app checks your Windows display language and home region. Russian and CIS locales default to Russian. All others default to English. Your choice is saved in `settings.json`.

| Shortcut | Action |
|:---|:---|
| Ctrl + Alt + S | Open settings |
| Ctrl + Alt + 1–9 or Ctrl + Alt + H | Select a scene. H opens Hyperdrive |
| Ctrl + Alt + C | Cycle the palette |
| Ctrl + Alt + M | Cycle display modes |
| Ctrl + Alt + P | Pause or resume |
| Ctrl + Alt + Q | Quit ASCII Desktop |

### Set the look

In **Scene**, pick ASCII, Braille, Blocks or Code. Choose a palette or click **Primary** and **Accent** to set your own two colors. Each scene has five presets except Black Hole, which has four.

Speed (0.25–2.5×), zoom (0.7–1.5×), brightness (5–150%), colors and glyphs are saved per scene. **Reset scene** resets the selected scene. Two displays showing the same scene share its settings.

<p align="center">
  <a href="docs/en/settings_preview.png"><img src="docs/en/settings_preview.png" width="48%" alt="Scene settings with live preview"></a>
  <a href="docs/en/settings_colors.png"><img src="docs/en/settings_colors.png" width="48%" alt="Two-color palette editor"></a>
</p>

### Use one to three displays

Open [**Displays & system**](docs/en/settings_system.png) to pick a layout.

| Mode | What you see |
|:---|:---|
| Dual Sync | One scene on every display, reacting to the pointer across the bezels |
| Span | [One continuous scene](new_scenes_span_preview.png) across the virtual desktop |
| Independent | Pick a display above the preview, then select its scene |
| Primary | Animate just the main display |

This tab also controls global character density (0.65–1.35×), automatic or fixed frame rates (30, 60 or 120 FPS), battery saving and startup with Windows. Turn on **Scene rotation** to crossfade every 15, 30 or 60 minutes. It starts off.

<details>
<summary><strong>Portable settings and file verification</strong></summary>

Settings live in `settings.json` next to the executable. When that folder is read-only, ASCII Desktop uses `%LOCALAPPDATA%\ASCII-Desktop`. Quit before copying the file to another PC. If you move the EXE, turn **Start with Windows** back on from the new location.

Run this in the download folder and compare the SHA-256 with the value below for v1.0.0.

```powershell
Get-FileHash .\ASCII-Desktop.exe -Algorithm SHA256
```

`c02f5da49c0ba253c833764c4f4dbc944fb90a8ed1a336eb13f6711bd462f39e`

</details>

## Performance

**Radeon RX 480 · Windows 11 · two 1920 × 1080 displays at 200 Hz and 60 Hz.** Dual Sync, 1.35× density, active Auto Eco and a moving simulated cursor.

| Scene | GPU 3D | CPU | RAM (MiB) | FPS per display |
|:---|---:|---:|---:|---:|
| Black Hole | 10.39% | 1.57% | 44.9 | 200.0 / 59.9 |
| Kronos | 6.33% | 1.24% | 45.1 | 199.3 / 60.1 |
| Rift | 7.57% | 1.13% | 45.2 | 199.8 / 60.0 |
| Skyline | 6.83% | 1.08% | 45.2 | 199.9 / 60.1 |
| Genesis | 7.59% | 1.34% | 45.6 | 200.1 / 60.0 |
| Hyperdrive | 6.36% | 1.43% | 44.9 | 199.9 / 60.0 |
| Ferrofluid | 6.70% | 1.17% | 45.1 | 200.1 / 60.0 |
| Liquid Waves | 7.82% | 1.82% | 45.2 | 199.0 / 60.0 |
| Abyssal Swarm | 6.91% | 2.04% | 46.3 | 198.5 / 59.9 |
| Crimson Eye | 6.68% | 1.82% | 46.4 | 199.9 / 60.0 |

<details>
<summary><strong>How to read these numbers</strong></summary>

We used [dual_bench.py](tests/dual_bench.py) with both windows hidden. Each scene ran in a fresh Python process with the settings window closed, tray disabled and auto-pause off. After three seconds of warm-up, the test collected ten one-second samples. For each sample we took the highest Windows GPU Engine 3D reading for that process, then averaged the ten values. CPU is the share of total logical CPU capacity. RAM is the mean working set. FPS counts submitted frames per display.

See the [individual samples](docs/v1.0.0-benchmark.csv) for this PC. Hardware, drivers, resolution, frame limits and visible desktop composition affect the results. With auto-pause on, the renderer can skip covered displays. Span keeps rendering while any part is visible.

</details>

## Build from source

Use 64-bit Python 3.10 or newer with Tk on Windows. Source runs and builds need `d3dcompiler_47.dll`. The portable EXE loads the compiled shaders directly.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller
.\build_portable.bat
```

The build writes `dist\ASCII-Desktop.exe`. To run from source, use `.\run_desktop_wallpaper.bat --windowed --settings`. Run `.\.venv\Scripts\python.exe tests\localization_check.py` to test both languages. To check all 40 scene and display-mode combinations, run `.\.venv\Scripts\python.exe tests\package_check.py` after building.

[Renderer](wallpaper_renderer.py) · [Shaders](d3d11_scenes.py) · [Tests](tests) · [MIT license](LICENSE) · [Русский](README.ru.md)
