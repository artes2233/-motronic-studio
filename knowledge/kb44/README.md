# Motronic 405 KB44 Reconciled

Срез из Motronic_405_KB44_Reconciled.zip. SQLite занимает 1 022 660 608 байт. Оригинал хранится в Библиотеке проекта в папке motronic_studio/00_Паспорт_и_KB44. Для текстового поиска достаточно этого репозитория.

| Файл | SHA-256 |
| --- | --- |
| Motronic_405_KB44_Reconciled.zip | `9410df21ce2de9c35907d7c37d6e58dbd66f0ca015321aa7831ceaedd260f42a` |
| Motronic_405_KB44_Reconciled.sqlite | `d95cf9e9c768a7a85798f5c9a89ca834870e6270599c196945c62e8862577909` |

## Что доступно

- [catalog.py](catalog.py) объединяет maps и kb31_catalog_reconciliation по идентификатору карты. Адреса заголовков и данных указаны в пространстве CPU. Поля structural_status и semantic_status нужно проверять независимо. Обозначения и формулы RAM сохранены со статусами из базы.
- [schema.sql](schema.sql) описывает 89 таблиц. [sources.csv](sources.csv) связывает идентификаторы исходных материалов с именами и SHA-256.
- [evidence.csv](evidence.csv) содержит 804 строки kb15_evidence. [findings.csv](findings.csv) хранит 285 записей findings. [provenance.csv](provenance.csv) содержит 198 записей о происхождении материалов.
- [traces.csv](traces.csv) описывает 21 архивный файл с 280 436 строками трассировок. Все строки остаются в SQLite. Каждая такая запись относится к конкретному архивному наблюдению.
- [sources](sources/) содержит исходники из kb15_members. Всего учтено 564 уникальных файла кода с проверенными SHA-256. Пути к общим файлам указаны в [SOURCE_INDEX.csv](../../SOURCE_INDEX.csv) в строках с префиксом KB44/. Для полного воспроизведения исторической миграции нужны файлы из оригинального пакета и точная версия KB43.

## Чтение трассировки

Распакуйте оригинальный файл SQLite и укажите его путь. Запрос ищет PC или executed_pc, открывает базу только для чтения и сохраняет в выдаче происхождение записи, сценарий и ROM.

```bash
python3 -B knowledge/kb44/lookup.py B86F --database /path/to/Motronic_405_KB44_Reconciled.sqlite --limit 3
```
