# Полная публичная копия KB44, три части

Скачайте `part01`, `part02`, `part03`, затем объедините их в указанном порядке. Это части одного ZIP. База SQLite сохраняет 89 таблиц и прошла SQLite integrity_check. Удалены только префиксы локальных рабочих каталогов и имена пользователей Windows в путях. Все остальные члены исходного ZIP сохранены. Старые хеши относятся к исходной копии; точный исходный архив хранится отдельно в проекте.

Linux/macOS:
```sh
cat Motronic_405_KB44_Public.zip.part01 Motronic_405_KB44_Public.zip.part02 Motronic_405_KB44_Public.zip.part03 > Motronic_405_KB44_Public.zip
```

Windows Command Prompt:
```bat
copy /b Motronic_405_KB44_Public.zip.part01+Motronic_405_KB44_Public.zip.part02+Motronic_405_KB44_Public.zip.part03 Motronic_405_KB44_Public.zip
```

ZIP: 277 224 695 байт; SHA-256 `45d2eba71346b6e7976b5c6f8bd69b9094a0240fa5cd2d2bc0317d7d56e38ca2`.

SQLite SHA-256: `3ffead8b7379795fbdb033ae961f40e3ed913e91de25918fa9d9327f04a0547e`. [Хеши частей](SHA256SUMS). [Текстовый экспорт KB44](../../knowledge/kb44/README.md).
