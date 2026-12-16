# Проверяемые доказательства

Runtime: `09f4ff11a1db65ad409c3991bb87808d74d53d54`. База #57: `293fec22b75d804a31b035b59559afee931bb797`. Итоговый PR HEAD после этого source содержит документацию и evidence; они не подменяют запущенный runtime SHA.

| Проверка | Доказательство | Результат |
|---|---|---|
| Исходный UI до правок | [before/browser.json](evidence/before/browser.json) | Нет UI приглашения и bicycle suggestion |
| Исходный полный прогон | [full586](evidence/before/full-586.log), [focused recheck](evidence/before/focused-recheck.log) | Сохраняется исходный FAIL403 и последующий точечный PASS |
| Предыдущий локальный полный набор | [596](evidence/local-full-596.log) | PASS, runtime4c47; до последнего redaction regression |
| Локальная новая privacy-граница | [11](evidence/targeted-privacy-11.log) | PASS |
| Последний полный CI | [597 tests](https://github.com/xBLAGO/space/actions/runs/49888803762) | PASS597/597,103.256s |
| Последний трёхролевой UI | [browser](evidence/ci-09f4ff1-browser/report.json) | PASS30/30, clean checkout, Chrome158.0.8127.88 |
| Обрыв GET / новая DRAFT / PUBLISHED | [polling](evidence/ci-09f4ff1-polling/manifest.json) | PASS3/3 |
| Потеря ответа / конкурентная публикация | [tabs](evidence/ci-09f4ff1-tabs/report.json) | PASS обе ветки |
| Actual Docker startup, HTTP, source/SQLite, OFF | [CI](https://github.com/xBLAGO/space/actions/runs/49888803672), [filtered proof](evidence/ci-09f4ff1-proof.json) | PASS |
| Одна локальная ссылка + сохранённый А | [manual](evidence/manual-09f4ff1/report.json) | PASS; не физические телефоны |
| Live Qwen / physical phones / new HF iframe | [gates](gates.json) | BLOCKED / NOT EXECUTED, не PASS |

Повторная сверка без BLAGO: открыть JSON, проверить source_sha и статусы всех checks; сравнить final preview text с recipient_text; убедиться, что stale=409, В GET404, ровно два confirm и stateCOMPLETED. Отдельно прочитать пользовательские reply в checks. Scripted reply не подтверждает качество Qwen. Список HTTP содержит только path/method/status/content-type, без cookies/токенов.

Для собственной проверки запустить `tools.closed_pilot_check` в новой папке с проверенной SQLite. Команды — [runbook](RUNBOOK.md). Контрольные суммы файлов evidence — [SHA256](evidence/SHA256SUMS.json).

![Полное финальное превью А](evidence/ci-09f4ff1-browser/final-preview-A.png)
![Тот же текст у Б](evidence/ci-09f4ff1-browser/received-B.png)
![Завершение у А](evidence/ci-09f4ff1-browser/completed-A.png)
![Завершение у Б](evidence/ci-09f4ff1-browser/completed-B.png)
