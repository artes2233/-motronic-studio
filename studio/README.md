# Studio: кандидаты P01 и B25 contract fixture

- `p01_session/`: контроллер, HTTP API, модель и тесты. Это программная модель, не живой ЭБУ.
- `b25_contract_fixture/`: отдельный тестовый адаптер с синтетическими ответами RPM/IAT/ОЖ. Не подключать к физическому или виртуальному ЭБУ; это не рабочий профиль диагностики.

Локальная сверка 20 декабря 2026: P01 — 53 HTTP-запроса, 8 совпавших снимков и 21 отрицательная проверка; fixture — 10 групп, 128 POST, 36 синтетических ответов, 10 некорректных ответов отклонены. Нативный профиль заблокирован; GUI и физический ЭБУ не проверялись. BIN, сырые журналы и файлы с реального автомобиля не включены. Исходные доказательства остаются в Library.

Команды из корня репозитория (используйте новые пути для результатов):

```bash
(cd studio/p01_session && python3 -I -B tests/test_cpu.py &&
  python3 -I -B tests/test_http.py /tmp/motronic-p01-evidence &&
  python3 -I -B tests/verify_results.py /tmp/motronic-p01-evidence)
(cd studio/b25_contract_fixture &&
  python3 -B qa_http_contract.py --out /tmp/motronic-b25-fixture)
```

