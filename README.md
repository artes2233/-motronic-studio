# Motronic Studio

Исследовательский проект виртуального двигателя BMW M50B25 и модели Bosch Motronic 3.1 (405).

Цель проекта — воспроизводимое моделирование, анализ диагностических наблюдений и проверка математической модели по стендовым данным.

## Навигация для Graphify

| Раздел | Где начать |
| --- | --- |
| Сеанс Studio, HTTP, адаптеры CPU и P02 | [controller.py](studio/p01_session/controller.py) и [тесты сеанса](studio/p01_session/tests/) |
| Синтетические ответы B25 и метрики M50B25 | [b25_contract_fixture](studio/b25_contract_fixture/) и [m50b25_reference](studio/m50b25_reference/) |
| Windows 1.3.4, WinForms, датчики, история DOT51 | [src](studio/windows/v1.3.4/src/) и [модель C++](studio/windows/v1.3.4/native-source/) |
| R3, DME31 и модель двигателя | [engine_dme31_bridge.py](studio/r3/tools/engine_dme31_bridge.py), [dme31.py](studio/r3/tools/dme31.py), [интерфейс R3](studio/r3_ui/) |
| VM59 и M19 | [VM59](studio/vm/VM59/), [M19](studio/m19/) |
| Модели M50, виртуальные опыты, адаптеры, проверки, BOOTWIN | [research](research/) |
| KB44, карты, скаляры, RAM | [catalog.py](knowledge/kb44/catalog.py), [lookup.py](knowledge/kb44/lookup.py), [описание базы](knowledge/kb44/README.md) |
| Источники наблюдений и статус проверки | [реестр артефактов](knowledge/kb44/provenance.csv), [наблюдения](knowledge/kb44/evidence.csv) |
| Старые импорты | [imports](imports/) |

В [SOURCE_INDEX.csv](SOURCE_INDEX.csv) для каждого отобранного исходника указаны архив, путь внутри него, SHA-256 и путь в репозитории. Одинаковые файлы из разных архивов могут вести к одному пути. Отдельные версии сохраняют собственные исходники. Для исследования связи между модулями сначала выбирайте конкретную версию и каталог. Совпадение названий между опытами не гарантирует совместимость.

Ветка содержит срез исходников для анализа. Для воспроизведения исторических опытов могут потребоваться исходные пакеты, прошивки, профили, журналы или данные из Библиотеки. Некоторые модули относятся к разным сборкам. Единой сборки всего дерева нет. При импорте не выполнялись сеансы с автомобилем.

## Поиск по KB44

В каталоге KB44 есть 99 структурных карт, 51 скалярная запись и 19 описаний RAM. Статус структуры хранится отдельно от подтверждения физического смысла и единиц. Функция find_calibration ищет точный адрес заголовка или тела. Функция search_kb44 ищет по тексту, адресам и архивным наблюдениям. Функция trace_at_pc читает локальную полную базу SQLite после проверки SHA-256.

```bash
python3 -B knowledge/kb44/lookup.py F0FC --limit 3
python3 -B knowledge/kb44/lookup.py 00D2 --limit 3
python3 -B knowledge/kb44/test_catalog.py
```

## Срез стенда и результаты

[Индекс виртуального ЭБУ, M50B25, Windows и прошивок](docs/verification/PROJECT_SNAPSHOT.md) · [матрица прогона B25](docs/verification/B25-662s/applied-mode-map-coverage.csv).
