# MVP-02 — передача координатора (16.12.2026)
Паспорт 0AF, 21:47 UTC+05, канон KB44 без изменений. Не новый запуск VM.

## Проверенный общий вход
- Motronic_MVP_Linux_ADC_ABA.zip, Library `libfile_fde3_f-cb8fb31d065481919c03b0d9c50bd10c_95bc02ee52f081919164aa33f980b9a6`; SHA256 `500f7b7acfc50fabc7f4dc3598d88916b7b283607549f53f3689fd10f55dff30`.
- Повторно проверены CRC и 30/30 SHA записей внутри ZIP. 2250 строк trace на каждый прогон. Base summary полностью совпадает с текстом владельца Windows; Windows baseline trace/receipt не получены. Base повтор, ABA новый treatment.
- Base trace SHA `80ea649c1f6585bed205bb0a4bc08b57b7d3a2d99ba68a3fc21ce8cb15a08372`; ABA trace SHA `2b16518a3ec491969dd29a8e3df9335c55b5a12c4600697a1f11af0e3b88d905`.
- Реальный локальный Node test: WinScenario64 core.js config/tape для base и ABA дают точные байты native tape, SHA `86f955220e8755488cc237c6e5392763c8af954d198df59e19954870ff4fa93a` (17503 events) и `86cce467f4b9054a3b1dce2d974d4c39b3dca37b380417f0b9b83743b2f415af` (17505 events). Негативный тест: подстановка нового runner SHA `324a105ae7320b512f907c0554addbe0fce00b3b98e45fb259d467cf6aff3445` в старый архивный envelope отклонена старым viewer по pin. Не изменять старые пины; отдельный профиль нужен P01. Это не тест нового графического интерфейса и не receipt Windows.
- 457C/R8C=409, 44D0/44CE=4445 и 4472=8000 в обоих финальных снимках. 44D8 base 5289, ABA 5619. Разница 330 RAW; причина не установлена. Физических единиц не приписывать.

## Передачи
| Task | Потребитель | Критерий |
|---|---|---|
| MVP-CPU-02 | P01/P04 | Provenance-экспорт actual trace: tick, observer, field, run, read/write UNKNOWN без прямого наблюдения; cross-run negative |
| MVP-ADC-02 | P01/P04 | Gate02 на ABA; 12007432/24007438 sample at DA4E, target 12M/24M; selector отдельно, apply/publication/consumer UNKNOWN без доказательств |
| MVP-ALG-02 | P01 | maps.csv и причины остаточной разницы 44D8; наблюдения отдельно от гипотез |
| MVP-UI-02 | Координатор | WinScenario64 + существующий runner + отдельный verified profile + импорт base/ABA, RAW и scope, negative tests; Windows receipt отдельный gate |
| MVP-KB-02 | Координатор | Уникальные SHA и дельта паспорта 0AG, без KB45 |

Обновление 5 существующих расписанных задач подтвердилось success=true; cadence не изменена, прямые сообщения в обычные чаты не отправлялись. Публикации CPU52, ADC Gate02, P04 Active Map Context Adapter, Intake67, P06 RAM Candidate Resolution видны по Library metadata, raw-byte materialization отклонена, статус не ACCEPTED. Не обходить отказ. Dots не требуется для Linux экспериментов; владелец нужен только для Windows приемки. Следующее: проверка интеграционного прототипа P01 на этом же общем входе, затем Windows receipt.