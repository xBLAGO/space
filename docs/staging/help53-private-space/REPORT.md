# Help53: новый отдельный PRIVATE Space

Публикация разрешена пользователем **только в новом Space**. Main и прежний Space
не объединялись/не пересобирались. Старые аккаунты не импортировались.

- Новый адрес: https://huggingface.co/spaces/RomanMaloev/blago-staging-help53
- Точно проверены owner RomanMaloev, name blago-staging-help53, private=true,
  sdk=docker и cpu-basic до записи. Проверка повторена перед upload и после него.
- Canonical Help runtime #53: `65eb1eb9a2dfd9f7f8ff1679d91ab430ea37df79`.
- Source destination overlay: `0066c929bbb2c76ac271a4fe56684b3c7a5ccaa4`.
- HF commit: `04e70ef78f6d66e6e63bad00ab2445c2ef17dda1`, RUNNING/private/CPU Basic.
- [CI47704357562](https://github.com/xBLAGO/space/actions/runs/47704357562):
  Docker, actual image SQLite safety, explicit flags/cookie/destination tests,
  full589/589 tests in141.623s, immutable manifest — PASS.
- Context manifest SHA256: `8452625ba5fda1df0aa4e642e021c6883aa3ba104cd5c03e5964a329a9d9ea2f`.

## Отличие от проверенного пакета #53

Все src/, зависимости, старые миграции, Help, Identity, Memory и reviewed staging
adapters остаются побайтно прежними. Изменены только generated Dockerfile/README
и добавлен `tools/staging_help53.py`: точный новый host/Space, отдельный entrypoint,
тот же partitioned HTTPS cookie contract, явный scripted provider и отдельная
пустая при инициализации synthetic lineage. CI archive сравнен со своей Git
реконструкцией до загрузки. Установленный runtime сам проверяет file manifest.

Состояние: `/tmp/blago-help53-new-synthetic-state`, со своими SQLite/journal/witness.
После испытаний там уже три синтетических участника и одно завершённое дело.
Это **эфемерное** хранилище, не обещание сохранения после замены контейнера.
Новые state/credentials не загружаются в прежний Space или GitHub.

Провайдер — SCRIPTED NOT LIVE, это видно на баннере и /staging/version.
Qwen и старый inference Secret не переносились. Приложение не делает LLM-вызовов.
Новый dedicated synthetic invitation сохранён как Secret только нового Space.
Платные ресурсы, buckets, volumes или подписки не подключались.

## Фактическая проверка нового HF приложения

`actual-http.json`:12/12 assertions,60 HTTP-запросов на точный новый HTTPS host.
Три независимых cookie jars, три новых аккаунта А/Б/В. Это **HTTP acceptance**,
не визуальный прогон Chrome внутри HF iframe. Предыдущий localhost browser proof
#53 сохранён, но не подменяет проверку браузера на новом HF host.

| Сценарий | Фактическое наблюдение | Статус |
|---|---|---|
| Версия /healthz | Совпали overlay SHA, runtime SHA и scripted provider | PASS |
| Три регистрации | Отдельные аккаунты, /me200 JSON, память изначально пустая | PASS |
| HTTPS cookies | Secure, SameSite=None, Partitioned, Path=/; значения не сохранены | PASS |
| Private draft | Б/В GET404 | PASS |
| Возврат к правкам | begin-edit200; DRAFT v2 | PASS |
| Старый challenge | commit409; Б/В по-прежнему GET404 | PASS |
| Новое revise/preview/publish | Один ID, DRAFT v3 → PUBLISHED v4 для В | PASS |
| Текст | JSON preview.request.text точно равен API text В | PASS |
| Повтор commit | Та же квитанция, повторной просьбы нет | PASS |
| Прежний получатель Б | Пустой feed и GET404 | PASS |
| Предложение/принятие/подтверждения | В предлагает; А принимает; А → AWAITING_CONFIRMATION; В → COMPLETED | PASS |
| Выход и повторный вход всех трёх | /me401 после logout; login и /me200 | PASS |
| Chrome/HF iframe, визуальное равенство карточки | На новом Space не исполнялось | NOT EXECUTED |
| Live Qwen, Android/iPhone | Не исполнялось | NOT EXECUTED |

Точное содержимое финальной просьбы:
«Ищу человека, который покажет основы пайки. Время занятия согласуем отдельно.»
Request ID: `0623014b-f860-5c75-8cd7-dab583f57b69`.

Первый HTTPS-клиентский вызов остановился до создания аккаунтов из-за transport
URLError. Повтор выполнен с существующим Mozilla CA bundle из pip; TLS-проверка
не отключалась. Это не ошибка модели/приложения. В отчёт не включены токены,
пароли, приглашение, cookies, csrf или challenges.

## Прежний Space

`RomanMaloev/blago-staging`: до и после
`47184eeebcac0dd7b7203303c3e089a64a741303`, RUNNING/private/cpu-basic.
Декларируемый старый source: `a29186fb919376a851f8b507ba84ece8e17caa12`.
Выполнялись только read-only metadata calls. Не было upload/restart/pause,
изменений variables/secrets/volumes или обращений к его пользовательской БД.
Это не независимая аттестация сохранности его эфемерной базы на все будущие сбои.

## Локальные материалы для владельца

Пакет и hashes:
`/Users/roman/Documents/xBLAGObot/.local-artifacts/help53-new-private-space-0066c92/`.
Закрытый operator receipt (mode0600 в каталоге0700), приглашение и пароли А/Б/В:
`/Users/roman/Library/Application Support/BLAGO/help53-new-private-space/operator-private.json`.
Значения не пересылать в чат/GitHub. Для входа в private Space сначала нужен
доступ к нему в HF, затем app username/password соответствующего synthetic role.

`deploy-one-shot.py` и `acceptance-one-shot.py` фиксируют выполненную процедуру.
Они **не предназначены для повторного запуска на текущем состоянии**: guards
отклоняют непустое назначение и повторное создание участников. Не пересобирать
стенд для «перезапуска проверки», не удалять state. Для повторного UI-теста
войти уже созданными аккаунтами. Создание дополнительной чистой копии — отдельная
явная операция. GitHub CI не имеет HF credentials и ничего не публикует.

GO — для изолированного нефинансового синтетического теста Help53.
Real participants/production/finance — NO-GO. Сохранность постоянного состояния,
живой LLM и фактический browser/physical-device flow не аттестованы.
