# Motronic Studio 2.0 (C# WPF, .NET 11.0) — Bosch M3.1 · 405 / 7951

Полный чистый десктоп-каркас без WebView2 и без внешних NuGet-зависимостей:
- **Настройка:** загрузка/сохранение реального `7951.bin` (32 КБ, автосверка SHA-256) и `.xdf` (TunerPro), таблица с выделением прямоугольника мышью, двойным кликом для ввода и горячими клавишами (`+`/`-`, `H`/`V`, `S`, `Ctrl+Z`/`Y`), **3D-поверхность** (орбита/зум + сетка стока + live trace), **2D-кривая** (перетаскивание точек мышью).
- **Модель двигателя M50B25 (`M50B25PlantSource`):** Зажигание, Стартер, Холодный старт 10°C, Педаль %, Нагрузка Н·м, замкнутый ХХ по РХХ, прогрев ОЖ и вентилятор.
- **Логгер и AutoTune:** запись текущего сеанса в `.csv` / `.msl` (MegaLogViewer), загрузка лога B для A/B сравнения пунктиром, накопление попаданий AFR.
- **Диагностика (KW71 read-only):** перечисление COM-портов Windows (K-line + AEM 30-0300), клиент `Kw71ReadOnlySource` с **keepalive 900 мс** (ниже подтверждённого порога `1,32 с` на стоковой `7951.bin` @ 12 МГц) и честными статусами `READ` / `VERIFIED_EMPTY` / `UNAVAILABLE`.
- **GitHub Actions:** `.github/workflows/motronic-wpf.yml` для автосборки `MotronicStudio.exe` на `windows-latest`.

## Быстрая проверка и пуш
1. Распакуй содержимое в `D:\-motronic-studio\studio\wpf\`.
2. Перенеси `.github\workflows\motronic-wpf.yml` в `D:\-motronic-studio\.github\workflows\motronic-wpf.yml`.
3. Проверь локально:
   ```bash
   cd /d/-motronic-studio/studio/wpf
   dotnet build
   dotnet run
   ```
4. Отправь в GitHub:
   ```bash
   cd /d/-motronic-studio
   git checkout -b feat/wpf-shell
   git add studio/wpf .github/workflows/motronic-wpf.yml
   git commit -m "Add complete Motronic Studio WPF shell (BIN/XDF, M50B25 plant, CSV/MSL logger, KW71 client, CI)"
   git push -u origin feat/wpf-shell
   ```
