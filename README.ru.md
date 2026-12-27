<p align="center"><a href="README.md">English</a> · <strong>Русский</strong> &emsp; <a href="#сцены">Сцены</a> · <a href="#настройки">Настройки</a> · <a href="#производительность">Замеры</a> · <a href="#сборка">Сборка</a></p>

<p align="center">
  <picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/still/cover.webp"><img src="docs/media/cover.webp" width="100%" alt="ASCII Desktop v1.1.0 — Кронос, Небоград и Чёрная дыра"></picture>
</p>

<p align="center"><strong>Десять живых обоев из символов. Каждая сцена реагирует на движение мыши.</strong></p>

<p align="center">
  <a href="https://github.com/pexa2280/ascii-desktop/releases/download/v1.1.0/ASCII-Desktop.exe"><img src="docs/brand/download-ru.svg" width="278" alt="Скачать для Windows"></a><br>
  <a href="https://github.com/pexa2280/ascii-desktop/releases/tag/v1.1.0">v1.1.0</a> &nbsp;·&nbsp; <a href="https://github.com/pexa2280/ascii-desktop/releases/download/v1.1.0/ASCII-Desktop.exe">ASCII-Desktop.exe</a> &nbsp;·&nbsp; 21,47 МиБ &nbsp;·&nbsp; <a href="https://github.com/pexa2280/ascii-desktop/releases/download/v1.1.0/ASCII-Desktop.exe.sha256">SHA-256</a>
</p>

**Windows 10 / 11 · x64 · Direct3D 11.** Сохраните EXE в папку, куда у вас есть доступ на запись, и запустите его. Установка не нужна. Чтобы открыть настройки, нажмите **Ctrl + Alt + S**, запустите файл ещё раз или воспользуйтесь значком в трее.

<p align="center">
  <a href="docs/ru/scenes.png"><img src="docs/ru/scenes.png" width="48%" alt="Сцены · Звёздная пыль"></a>
  <a href="docs/ru/settings.png"><img src="docs/ru/settings.png" width="48%" alt="Настройки · Перламутр"></a>
</p>

В [**версии 1.1.0**](https://github.com/pexa2280/ascii-desktop/releases/tag/v1.1.0) появилось нативное стеклянное окно настроек с шестью темами. Теперь можно сохранять наборы расцветок для каждой сцены, переназначать глобальные хоткеи и запускать обои на родной частоте каждого монитора.

При закрытии окна процесс настроек завершается. В [тесте на двух мониторах с частотой 200 и 60 Гц](#производительность) процесс обоев в среднем по десяти сценам занимал **0,48% CPU и 47,5 МиБ памяти**.

## Сцены

Зажмите **Ctrl + Alt** и нажмите клавишу под превью, чтобы сменить сцену на главном экране. Ролики записаны через Direct3D-рендерер приложения с имитацией движения мыши. В галерее есть и встроенные, и свои расцветки.

<table>
  <tr>
    <td width="50%" valign="top">
      <picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/still/kronos.webp"><img src="docs/media/kronos.webp" width="480" alt="Кронос — Спутники скользят вдоль колец планеты."></picture><br>
      <kbd>8</kbd> &nbsp; <strong>Кронос</strong><br>
      Спутники скользят вдоль колец планеты.
    </td>
    <td width="50%" valign="top">
      <picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/still/blackhole.webp"><img src="docs/media/blackhole.webp" width="480" alt="Чёрная дыра — Наклоняйте светящийся диск движением мыши."></picture><br>
      <kbd>7</kbd> &nbsp; <strong>Чёрная дыра</strong><br>
      Наклоняйте светящийся диск движением мыши.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/still/ferro.webp"><img src="docs/media/ferro.webp" width="480" alt="Феррожидкость — За курсором тянутся радужные шипы."></picture><br>
      <kbd>3</kbd> &nbsp; <strong>Феррожидкость</strong><br>
      За курсором тянутся радужные шипы.
    </td>
    <td width="50%" valign="top">
      <picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/still/waves.webp"><img src="docs/media/waves.webp" width="480" alt="Жидкие волны — Курсор оставляет на воде светящийся след."></picture><br>
      <kbd>4</kbd> &nbsp; <strong>Жидкие волны</strong><br>
      Курсор оставляет на воде светящийся след.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/still/skyline.webp"><img src="docs/media/skyline.webp" width="480" alt="Небоград — Вокруг парящего города бегут огни поездов."></picture><br>
      <kbd>5</kbd> &nbsp; <strong>Небоград</strong><br>
      Вокруг парящего города бегут огни поездов.
    </td>
    <td width="50%" valign="top">
      <picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/still/rift.webp"><img src="docs/media/rift.webp" width="480" alt="Разлом — Загляните в раскол над светящимся ядром."></picture><br>
      <kbd>9</kbd> &nbsp; <strong>Разлом</strong><br>
      Загляните в раскол над светящимся ядром.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/still/genesis.webp"><img src="docs/media/genesis.webp" width="480" alt="Генезис — Частицы собираются в двойную спираль."></picture><br>
      <kbd>6</kbd> &nbsp; <strong>Генезис</strong><br>
      Частицы собираются в двойную спираль.
    </td>
    <td width="50%" valign="top">
      <picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/still/hyperdrive.webp"><img src="docs/media/hyperdrive.webp" width="480" alt="Гипертоннель — Меняйте курс в тоннеле из световых колец."></picture><br>
      <kbd>H</kbd> &nbsp; <strong>Гипертоннель</strong><br>
      Меняйте курс в тоннеле из световых колец.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/still/abyssal.webp"><img src="docs/media/abyssal.webp" width="480" alt="Рой Бездны — Семнадцать глаз следят за курсором."></picture><br>
      <kbd>1</kbd> &nbsp; <strong>Рой Бездны</strong><br>
      Семнадцать глаз следят за курсором.
    </td>
    <td width="50%" valign="top">
      <picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/still/crimson.webp"><img src="docs/media/crimson.webp" width="480" alt="Багровый глаз — Подведите курсор ближе, и зрачок сузится."></picture><br>
      <kbd>2</kbd> &nbsp; <strong>Багровый глаз</strong><br>
      Подведите курсор ближе, и зрачок сузится.
    </td>
  </tr>
</table>

## Настройки

На вкладке **Настройки** можно сразу переключить язык окна и меню трея между **RU** и **EN**. В пяти тёмных темах и светлом **Перламутре** можно настроить прозрачность, отключить стекло или плавные анимации. На первом скриншоте показана тема **Звёздная пыль**. Нажмите на любой снимок, чтобы рассмотреть его крупнее.

### Свои расцветки

<p align="center">
  <a href="docs/ru/palettes.png"><img src="docs/ru/palettes.png" width="48%" alt="Мои расцветки · Полихром"></a>
  <a href="docs/ru/picker.png"><img src="docs/ru/picker.png" width="48%" alt="Редактор цветов · Солярис"></a>
</p>

На вкладке **Вид сцены** нажмите **Изменить цвета**. Выберите основной и акцентный цвета или вставьте HEX через **Ctrl + V**. Результат сразу виден в мини-превью. Нажмите **Сохранить**, затем откройте **Мои**, чтобы выбрать, изменить, скопировать или удалить пару. Хоткей **Следующая палитра** перебирает встроенные и сохранённые расцветки.

Каждая сцена запоминает скорость, масштаб, яркость и стиль символов — ASCII, Брайль, Блоки или Код. Плотность символов общая для всех сцен. При сбросе вида сохранённые расцветки остаются.

### Экраны и хоткеи

<p align="center">
  <a href="docs/ru/displays.png"><img src="docs/ru/displays.png" width="48%" alt="Экраны · Эндотерм"></a>
  <a href="docs/ru/shortcuts.png"><img src="docs/ru/shortcuts.png" width="48%" alt="Хоткеи · Дымка"></a>
</p>

| Режим мониторов | Как работают обои |
|:---|:---|
| **Синхронно** | Одна сцена на всех экранах реагирует на перемещение курсора между ними. |
| **Панорама** | Одна сцена растягивается на весь рабочий стол с частотой самого быстрого монитора. |
| **Разные** | Можно выбрать до трёх разных сцен. Дополнительные экраны повторяют третью. |
| **Главный** | Обои работают только на основном мониторе. |

**Авто-Эко** снижает частоту кадров, когда мышь неподвижна. Чтобы сохранить родную частоту даже в покое, выберите наибольшее значение FPS. В режимах **Синхронно** и **Разные** на мониторах 200 и 60 Гц целевые частоты составят 200 и 60 FPS. При смене герцовки или подключении дисплея кнопки обновятся. Здесь же можно ограничить FPS, включить автопаузу под окнами и играми, экономию заряда и автосмену сцен.

На вкладке **Хоткеи** нажмите на команду и введите новое сочетание. **Del** снимает назначение, **Esc** отменяет ввод. Приложение предупредит о повторах и занятых сочетаниях. Перед игрой можно выключить **Глобальные хоткеи** с сохранением назначений. Кнопка **По умолчанию** возвращает стандартные сочетания.

| По умолчанию | Действие |
|:---|:---|
| Ctrl + Alt + S | Открыть настройки |
| Ctrl + Alt + 1–9 или H | Выбрать сцену. H включает «Гипертоннель» |
| Ctrl + Alt + C | Следующая палитра |
| Ctrl + Alt + M | Сменить режим мониторов |
| Ctrl + Alt + P | Пауза или продолжение |
| Ctrl + Alt + Q | Выйти из приложения |

## Производительность

**Radeon RX 480 · Xeon E5-2640 v4 · Windows 11 · два монитора 1920 × 1080.** Режим «Синхронно», активный «Авто-Эко», плотность 1,35×, имитация движения курсора. Окно настроек закрыто.

| Сцена | CPU | GPU 3D | Память, МиБ | FPS при 200 / 60 Гц |
|:---|---:|---:|---:|---:|
| Кронос | 0,36% | 4,63% | 46,8 | 200,0 / 60,0 |
| Чёрная дыра | 0,43% | 9,24% | 47,1 | 200,1 / 60,0 |
| Феррожидкость | 0,49% | 12,67% | 47,2 | 199,9 / 60,0 |
| Жидкие волны | 0,68% | 8,19% | 47,2 | 200,0 / 59,9 |
| Небоград | 0,49% | 6,71% | 48,2 | 200,0 / 60,1 |
| Разлом | 0,40% | 6,84% | 47,1 | 200,0 / 60,0 |
| Генезис | 0,45% | 7,88% | 47,7 | 199,9 / 60,0 |
| Гипертоннель | 0,56% | 7,81% | 46,8 | 200,0 / 60,0 |
| Рой Бездны | 0,49% | 7,29% | 48,2 | 200,0 / 60,0 |
| Багровый глаз | 0,43% | 6,62% | 48,2 | 200,0 / 60,0 |

<details>
<summary><strong>Методика замера и исходные данные</strong></summary>

Каждую сцену запускали в отдельном процессе Python через [dual_bench.py](tests/dual_bench.py) с двумя скрытыми окнами вывода. Трей и автопауза отключены. После трёх секунд прогрева снимали десять показаний с интервалом в секунду. CPU — доля процессорного времени от общей мощности всех логических ядер. Память — средний размер рабочего набора процесса. Для GPU брали самый загруженный 3D-движок процесса в каждом замере и усредняли десять показаний. FPS учитывает кадры, отправленные на каждый экран.

[Посмотреть замеры в CSV](docs/v1.1.0-benchmark.csv). Результаты относятся к этому компьютеру. На нагрузку влияют видеокарта, процессор, драйверы, разрешение, отрисовка видимого рабочего стола и режим питания.

</details>

## Запуск и обновление

В портативный EXE входят Python и 16 предкомпилированных шейдеров. Нужна видеокарта с поддержкой Direct3D уровня 11_0 и Shader Model 5.0.

**Обновляете приложение?** Выйдите через трей, замените только `ASCII-Desktop.exe` и оставьте `settings.json` на месте. Сохранённые ранее пары цветов появятся в разделе **Мои**. По умолчанию настройки лежат рядом с EXE. Если папка доступна только для чтения, приложение использует `%LOCALAPPDATA%\ASCII-Desktop`. После переноса EXE заново включите **Запуск с Windows** из новой папки.

<details>
<summary><strong>Как проверить файл v1.1.0 в PowerShell</strong></summary>

Выполните команду в папке с EXE и сравните результат с SHA-256 ниже.

```powershell
Get-FileHash .\ASCII-Desktop.exe -Algorithm SHA256
```

`9f2e013faccc09ca58aef592295e6df4b7156af347e7c7b724d568b174d288f1`

</details>

## Сборка

Для сборки под Windows понадобятся 64-битный Python 3.10 или новее и `d3dcompiler_47.dll` для компиляции шейдеров.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller
.\build_portable.bat
```

Результат сборки — `dist\ASCII-Desktop.exe`. Для запуска в отдельном окне выполните `.\run_desktop_wallpaper.bat --windowed --settings`. После сборки команда `.\.venv\Scripts\python.exe tests\package_check.py` проверит все 40 сочетаний сцен и режимов мониторов.

[Рендерер](wallpaper_renderer.py) · [Интерфейс](glass_window.py) · [Тесты](tests) · [Лицензия MIT](LICENSE) · [English](README.md)
