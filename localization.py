"""Russian source messages and their English equivalents for both UI processes."""

import ctypes

LANGUAGES = ("en", "ru")
_RU_REGIONS = frozenset("RU AM AZ BY KG KZ MD TJ TM UZ".split())
_RU_LANGUAGES = frozenset("ru hy az be ky kk tg tk uz".split())


def language_for_locale(ui_name, home_region=""):
    """Use Windows display language and home region, never the keyboard layout."""
    tags = ui_name.replace("_", "-").split("-")
    region = next((tag.upper() for tag in tags[1:] if len(tag) == 2), "")
    if (tags[0].lower() in _RU_LANGUAGES or region in _RU_REGIONS
            or home_region.upper() in _RU_REGIONS):
        return "ru"
    return "en"


def detect_language():
    try:
        kernel = ctypes.WinDLL("kernel32")
    except (AttributeError, OSError):
        return "en"
    name = ctypes.create_unicode_buffer(85)  # LOCALE_NAME_MAX_LENGTH
    region = ctypes.create_unicode_buffer(3)
    try:
        lang_id = kernel.GetUserDefaultUILanguage()
        if not kernel.LCIDToLocaleName(lang_id, name, len(name), 0):
            kernel.GetUserDefaultLocaleName(name, len(name))
    except (AttributeError, OSError):
        pass
    try:
        geo_id = kernel.GetUserGeoID(16)  # GEOCLASS_NATION
        if geo_id != -1:
            kernel.GetGeoInfoW(geo_id, 4, region, len(region), 0)  # GEO_ISO2
    except (AttributeError, OSError):
        pass
    return language_for_locale(name.value, region.value)


def error_message(language, exc):
    """Keep OS-dependent exception text in the log, with a portable code in the dialog."""
    message = str(exc)
    if message in EN:
        return translate(language, message)
    detail = translate(language, "Непредвиденная ошибка") + f" ({type(exc).__name__})"
    if getattr(exc, "winerror", None):
        detail += f" · WinError {exc.winerror}"
    return detail


def translate(language, message):
    # Numbers, key names, hex colors and the product name are language-neutral.
    return EN.get(message, message) if language == "en" else message


EN = {
    # Glass settings
    "Сцены": "Scenes",
    "Экраны": "Displays",
    "Мои · {n}": "Mine · {n}",
    "Мои расцветки": "My palettes",
    "Новая расцветка": "New palette",
    "Здесь появятся сохранённые пары цветов": "Saved color pairs will appear here",
    "Удалить": "Delete",
    "Удалить?": "Delete?",
    "К виду сцены": "Back to appearance",
    "Сохранить как новую": "Save as new",
    "Сохранить": "Save",
    "Мониторы ({count})": "Displays ({count})",
    "Глобальные хоткеи": "Global shortcuts",
    "По умолчанию": "Reset to defaults",
    "Не задано": "Unassigned",
    "Нажмите…": "Press keys…",
    "Нажмите сочетание · Del — очистить · Esc — отменить": "Press a shortcut · Del to clear · Esc to cancel",
    "Нажмите на команду, чтобы изменить сочетание": "Click a command to change its shortcut",
    "Выберите другое сочетание с Ctrl, Alt или Shift": "Try a different shortcut with Ctrl, Alt or Shift",
    "Уже назначено другой команде": "Already assigned to another command",
    "Сочетание занято в Windows": "This shortcut is already in use by Windows or another app",
    "Выделенные сочетания заняты. Нажмите на команду, чтобы выбрать другое.":
        "Highlighted shortcuts are in use. Click a command to choose another shortcut.",
    "Хоткеи": "Shortcuts",
    "Управление": "Controls",
    "Следующий элемент": "Next control",
    "Применить": "Apply",
    "В окне настроек": "In settings",
    "Сейчас на экране": "Now showing",
    "Экран {n}": "Display {n}",
    "Включится режим «Разные»": "Switches to Independent",
    "Кармин": "Carmine",
    "Изменить цвета": "Edit colors",
    "Плотность общая для всех сцен": "Density applies to all scenes",
    "Введите HEX или вставьте цвет через Ctrl + V": "Enter a hex value or paste a color with Ctrl + V",
    "Одна сцена на всех экранах с общим движением курсора":
        "The same scene follows the pointer across all displays",
    "Единая панорама на весь рабочий стол": "One panorama across the entire desktop",
    "Выберите обои для каждого экрана в разделе «Сцены»":
        "Choose a wallpaper for each display in Scenes",
    "Обои работают только на главном экране": "Animate only the primary display",
    "Тема оформления": "Theme",
    "Стеклянный эффект": "Glass effect",
    "Прозрачность недоступна в Windows": "Transparency is unavailable in Windows",
    "Прозрачность окна": "Window transparency",
    "Плавные анимации": "Smooth animations",
    "Язык интерфейса": "Language",
    "Дымка": "Silica",
    "Полихром": "Polychrome",
    "Звёздная пыль": "Estrellist",
    "Эндотерм": "Endothermic",
    "Солярис": "Solaris",
    # Scene names in the gallery and the extended tray labels.
    "Рой Бездны": "Abyssal Swarm",
    "Рой Бездны (17 3D-глаз)": "Abyssal Swarm (17 eyes)",
    "Багровый глаз": "Crimson Eye",
    "Багровый 3D-глаз": "Crimson Eye (3D)",
    "Феррожидкость": "Ferrofluid",
    "Феррожидкость (с шипами)": "Ferrofluid (spikes)",
    "Жидкие волны": "Liquid Waves",
    "Жидкие волны (без шипов)": "Liquid Waves (smooth)",
    "Небоград": "Skyline",
    "Генезис": "Genesis",
    "Чёрная дыра": "Black Hole",
    "Чёрная дыра «Гаргантюа»": "Black Hole “Gargantua”",
    "Кронос": "Kronos",
    "Разлом": "Rift",
    "Гипертоннель": "Hyperdrive",
    # Palettes
    "Багрянец": "Crimson",
    "Янтарь": "Amber",
    "Арктика": "Arctic",
    "Ультрафиолет": "Ultraviolet",
    "Монохром": "Monochrome",
    "Расплав": "Molten Metal",
    "Сталь": "Steel",
    "Перламутр": "Pearl",
    "Лёд": "Ice",
    "Золото": "Gold",
    "Лагуна": "Lagoon",
    "Закат": "Sunset",
    "Аметист": "Amethyst",
    "Синий час": "Blue Hour",
    "Неон": "Neon",
    "Медь": "Copper",
    "Полярная ночь": "Polar Night",
    "Синтез": "Synthesis",
    "Импульс": "Pulse",
    "Лёд и пламя": "Fire and Ice",
    "Лёд и янтарь": "Ice and Amber",
    "Солнечный ветер": "Solar Wind",
    "Полярное сияние": "Aurora",
    "Иней": "Frost",
    "Холодный синтез": "Cold Fusion",
    "Сверхновая": "Supernova",
    "Спектр": "Spectrum",
    "Белое золото": "White Gold",
    "Аккреция": "Accretion",
    "Рубин": "Ruby",
    "Сверхгигант": "Supergiant",
    "Платина": "Platinum",
    "Форсаж": "Afterburner",
    "Вспышка": "Flare",
    "Ионный след": "Ion Trail",
    "Синтвейв": "Synthwave",
    # Window, header and navigation
    "Настройки": "Settings",
    "Гц": "Hz",
    "На паузе": "Paused",
    "Работает": "Running",
    "Продолжить": "Resume",
    "Пауза": "Pause",
    "Главный": "Primary",
    "Второй": "Second",
    "Третий": "Third",
    "Главный экран": "Primary display",
    "Второй экран": "Second display",
    "К настройкам": "Back to settings",
    "Горячие клавиши": "Keyboard shortcuts",
    "Изменения применяются сразу": "Changes apply immediately",
    "Выбор сцены включит режим «Разные»": "Choosing a scene switches to Independent mode",
    "Скрыть в трей": "Hide to tray",
    "Выход": "Quit",
    "Вид сцены": "Appearance",
    "Свои цвета": "Custom colors",
    "Экраны и система": "Displays & system",
    "Палитра": "Palette",
    "Своя палитра": "Custom",
    "Основной": "Primary",
    "Акцент": "Accent",
    "Выберите оттенок и яркость": "Choose a hue and brightness",
    "Отменить": "Cancel",
    "Готово": "Done",
    "Скорость": "Speed",
    "Масштаб": "Zoom",
    "Яркость": "Brightness",
    "Стиль символов": "Character style",
    "Брайль": "Braille",
    "Блоки": "Blocks",
    "Код": "Code",
    "Зрачки": "Pupils",
    "Авто": "Auto",
    "Круг": "Round",
    "Щель": "Slit",
    "Для сцены «{scene}»": "Applies to {scene}",
    "Сбросить вид": "Reset scene",
    # System settings
    "Мониторы": "Displays",
    "Подключён один экран": "One display connected",
    "Синхронно": "Dual Sync",
    "Панорама": "Span",
    "Разные": "Independent",
    "Автосмена сцен": "Scene rotation",
    "Плавный переход": "Crossfade",
    "мин": "min",
    "Выкл.": "Off",
    "Частота кадров": "Frame rate",
    "До {active} FPS  /  {idle} в покое": "Up to {active} FPS  /  {idle} idle",
    "Фиксированная частота": "Fixed frame rate",
    "{hz} FPS (частота экрана)": "{hz} FPS (display refresh rate)",
    "По частоте экрана · {rates} FPS даже в покое": "Display refresh rate · {rates} FPS even when idle",
    "Экономия энергии от батареи ограничивает частоту до 30 FPS": "Battery saver limits the frame rate to 30 FPS",
    "Авто-Эко": "Auto Eco",
    "Авто-Эко ({active} FPS / {idle} в покое)": "Auto Eco ({active} FPS / {idle} idle)",
    "Плотность ASCII": "ASCII density",
    "Поведение": "Behavior",
    "Автопауза под окнами и играми": "Pause behind full-screen windows and games",
    "Экономия энергии от батареи": "Save power on battery",
    "Запуск с Windows": "Start with Windows",
    # Shortcuts
    "Сцена на главном экране": "Choose a scene on the primary display",
    "Следующая палитра": "Next palette",
    "Режим мониторов": "Cycle display modes",
    "Пауза или продолжение": "Pause or resume",
    "Открыть настройки": "Open settings",
    "Выйти из приложения": "Quit ASCII Desktop",
    "Tab — выбор     Enter — применить     Esc — скрыть": "Tab — select     Enter — apply     Esc — hide",
    # Notification area
    "Синхронно (взгляд через рамку / Два глаза)": "Dual Sync (shared pointer)",
    "Единая панорама 32:9": "Span all displays",
    "Разные обои на каждом мониторе": "Independent scene on each display",
    "Только главный монитор": "Primary display only",
    "Обои — Главный экран": "Wallpaper — primary display",
    "Обои — {index}-й экран (режим «Разные»)": "Wallpaper — display {index} (Independent)",
    "Мониторы ({count} шт., Ctrl+Alt+M)": "Displays ({count}, Ctrl+Alt+M)",
    "Зрачки (Рой Бездны)": "Pupils (Abyssal Swarm)",
    "Частота / Нагрузка": "Frame rate / power",
    "Эко-режим от батареи (30 FPS / Пауза)": "Battery saver (30 FPS / pause)",
    "120 FPS (Плавно)": "120 FPS (smooth)",
    "60 FPS (Тихий / Ноутбук)": "60 FPS (quiet / laptop)",
    "30 FPS (Макс. экономия батареи)": "30 FPS (maximum power savings)",
    "Крупнее (0.75x — мин. нагрузка GPU)": "Large (0.75×, lowest GPU load)",
    "Ноутбук (0.85x — баланс Iris Xe)": "Laptop (0.85×, balanced for Iris Xe)",
    "Высокая (1.0x — ПК)": "High (1.0×, desktop)",
    "Ультра-мелкая (1.25x)": "Fine (1.25×)",
    "Максимальная (1.35x)": "Maximum (1.35×)",
    "Динамический (Круг -> Щель)": "Dynamic (round to slit)",
    "Всегда круглые": "Always round",
    "Всегда хищная щель": "Always slit",
    # Startup errors
    "Не удалось запустить обои.": "ASCII Desktop could not start.",
    "Не удалось изменить автозагрузку текущего пользователя.":
        "Could not change the startup setting for this account.",
    "Windows не удалось загрузить Direct3D 11. Проверьте системные файлы и драйвер видеокарты.":
        "Windows could not load Direct3D 11. Check your system files and graphics driver.",
    "Повреждён архив шейдеров. Скачайте ASCII-Desktop.exe заново.":
        "The shader archive is damaged. Download ASCII-Desktop.exe again.",
    "Нужна видеокарта с Direct3D 11 (Feature Level 11_0, Shader Model 5.0). "
    "Обновите драйвер видеокарты или выберите другой графический адаптер.":
        "This app requires Direct3D 11 (Feature Level 11_0, Shader Model 5.0). "
        "Update your graphics driver or select a different graphics adapter.",
    "Требуется Direct3D 11 (Feature Level 11_0, Shader Model 5.0). Проверьте драйвер видеокарты.":
        "Direct3D 11 (Feature Level 11_0, Shader Model 5.0) is required. Check your graphics driver.",
    "Журнал ошибки": "Error log",
    "Непредвиденная ошибка": "Unexpected error",
}
