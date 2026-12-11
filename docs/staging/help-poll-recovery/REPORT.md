# P1: восстановление editing после обрыва фоновой сверки

Base #53: 006c655d2f5e25c5a254b756c00feb50e5b78bb3.
Baseline reproducer: c0ae045168a5c010e32f13b44e41fcd763eefbe8; git diff src и
staging runtime с базой пустой, добавлены только harness/workflow/manifest.
Fix runtime: 3bc4a8c2a2e40a43f98344cc34d300107d20c527.
Draft PR #57. Последующий documentation HEAD не подменяет runtime.

## До / после

| Последовательность | До | После |
|---|---|---|
| Editing DRAFT v2 → GET503 → два GET200 той же v2 | FAIL: текст не потерян, но readOnly остаётся true и статус «не подтверждено сервером» | PASS: editable=true, «Связь восстановлена», точный локальный текст/аудитория сохранены, сервер остаётся v2 |
| Editing v2 → GET503 → другая вкладка DRAFT v3 → GET200 | PASS: поля заблокированы; фактическая DRAFT v3, нужен новый begin-edit | PASS: поведение сохранено, локальные правки не затёрты |
| Editing v2 → GET503 → другая вкладка PUBLISHED v3 → GET200 | PASS: поля заблокированы, показан PUBLISHED v3 | PASS: поведение сохранено, локальные правки не отправлены |
| Отдельная проба прежнего challenge | 409 во всех копиях | 409 во всех копиях; private DRAFT не раскрывается Б/В, опубликованная видна только подтверждённому Б |

Текст на экране после восстановления той же версии:
«Связь восстановлена. Фактическое состояние: DRAFT · версия 2.
Редактирование продолжено; введённые правки сохранены на экране.»
Это **не** утверждение, что локальная правка записана в серверный draft:
server.text всё ещё исходный. Для сохранения и публикации требуется действующий
канонический revise/prepare/commit и новое явное подтверждение.

## Причина и механизм

В tools/staging_help_edit.py catch фонового GET блокировал поля, но успешный GET
с неизменными version/state не выполнял никакого действия. Режим editing оставался
в памяти клиента, однако блокировка и диагностический текст не снимались.

Добавлен отдельный признак helpReadInterrupted. Успешный GET проверяет, что ответ
относится к всё ещё выбранному ID/версии и не перекрывает текущий edit/commit.
При той же авторизованной DRAFT и режиме editing восстанавливает только
доступность полей и статус. Текст, аудитория, версия, consent и ключ операции
не меняются. В остальных режимах успешное чтение не выдаёт полномочий.
Новая версия/состояние идут через прежний helpShowConflict и остаются readOnly.
Устаревший ответ/ошибка от предыдущей операции игнорируется.

HelpService, HTTP API, SQLite, схемы/старые migration checksums, G09, journal,
witness/holds, idempotency и память не изменялись. Polling500ms сохранён.
Действующие begin-edit/late replay protections не ослаблены; автоматически
повторяется только существующее чтение, не публикация или LLM.

## Доказательства

- [Baseline Chrome48404495555](https://github.com/xBLAGO/space/actions/runs/48404495555):
  ожидаемый общий FAIL,21/23 assertions PASS и2 настоящих FAIL той же версии.
- [Fixed Chrome48783943352](https://github.com/xBLAGO/space/actions/runs/48783943352):
  23/23 PASS, Python3.12.16, Chrome158.0.8127.88, patched SQLite3.54.1.
- [Regression/Docker48783943414](https://github.com/xBLAGO/space/actions/runs/48783943414):
  586/586 tests in90.757s; Docker, G09, recovery, immutable manifests PASS.
- [Staging build48783943295](https://github.com/xBLAGO/space/actions/runs/48783943295):
  Docker/HTTP/cookie/biography/full Help/две старые пробы #52 и обе гонки вкладок PASS.

JSON до/после, network metadata и снимки в evidence; hashes в EVIDENCE_INDEX.json.
Скриншот same_version/recovered-A.png просмотрен: локальная поправка и новый код
получателя остались в полях, карточка сервера честно остаётся с исходным текстом.
Тесты со старым challenge — отдельные авторизованные HTTP negative probes, а не
скрытые действия человека. Изменения состояния проходят обычными UI-кнопками.

## Запуск

В окружении с проверенной SQLite из tools/build_sqlite.py:

~~~sh
PYTHONPATH=.:src python -m tools.staging_help_polling_check --chrome /usr/bin/google-chrome --output /tmp/help-poll-fresh
~~~

Baseline source checkout c0ae045... использует тот же вызов с --baseline и
ожидаемо завершается кодом1; исправленная версия — кодом0. Пустой output path,
три отдельные временные синтетические копии. Внешние запросы browser блокируются,
нет HF/Telegram/реального LLM или реальных участников. Secrets/cookies/CSRF/
challenge values не входят в evidence.

## Границы и rollout

Выполнен CI Chrome на localhost. **Mac local Chrome / настоящий HF iframe /
физические устройства / Telegram — NOT EXECUTED.** Существующие Space и бот не
обновлялись. Ветка #54 всё ещё закрепляет прежний runtime65eb1eb и не должна
автоматически принимать этот fix: нужен новый reviewed source pin и CI.

GO — isolated synthetic review. Merge/deployment и real pilot не разрешены.
Отмена этого patch возвращает известный UI defect; серверные данные/версии не
менялись, миграции/DB rollback не нужны. Для ручной публикации нужен отдельный
пакет с согласованным runtime и release guards. P2 bicycle не объявляется
пройденным этими тремя узкими polling-тестами.
