# Приватный staging: чат → канонический Help01

Base: exact PR #50 `a6cd070f26ec5ec613b9b42277e39c41aa30d737`. Ветка `feat/staging-chat-help`, Draft PR #51. Только синтетическая разработка; HF, production, webhook, реальные пользователи/данные и Secrets не изменяются.

## Аудит и переиспользование

`src/xblago/domain/help_service.py` уже реализует private DRAFT, аудиторию по кодам участников, prepare/commit с явным подтверждением, receipt replay, offer/accept и mutual confirmation, privacy journal/witness, integrity/frontier/recovery holds. `_row()` правильно скрывает DRAFT от выбранного участника до публикации и отдаёт 404 вне аудитории. Его контракт не менялся. Существующая чат-панель Help в `static/index.html` уже умеет эти действия, но staging закрывал `/help/*` и создавал fixture без Help.

Адаптер `tools/staging_help.py` открывает существующие Help endpoints только в opt-in режиме, дополняет прежнюю панель и предлагает черновик из чата. `HelpService`, Help lifecycle, Identity, memory, UEL, SQLite DDL, зависимости и старые migration checksums не переписываются. Это не новый реестр и не новый помощник-исполнитель.

## Намерение и согласие

| Реплика | Результат |
|---|---|
| Хочу научиться паять, ищу человека, который покажет основы | Предложение оформить редактируемый текст «Ищу человека, который покажет основы пайки» |
| Ищу человека, который научит паять | Предложение оформить ту же просьбу |
| Как научиться паять? | Обычный ответ chat provider, без Help suggestion и без Help-записи |
| Хочу научиться паять | Само по себе не считается поиском помощника |

Это ограниченное детерминированное распознавание ясного намерения. Универсальное понимание просьб или качество живого Qwen тестовым provider не доказывается. Неоднозначные/отрицательные/чужие фразы не становятся авторизацией. Ничего не публикуется по одному сообщению.

Предложение в чате сохраняется только как личная пара реплик через прежний Generation/G09. До обычной кнопки «Сохранить частный черновик» нет ни одной Help-записи. В панели автор редактирует текст и указывает коды выбранных участников. После сохранения создаётся канонический DRAFT: аудитория уже выбрана, но Б/В не видят его ни в UI, ни через GET.

Публикация: «Проверить публикацию» → точный текст/версия/аудитория → «Подтверждаю это действие» → существующий HelpService.commit. «Просьба отправлена» добавляется в чат только после успешной receipt со state=PUBLISHED. Она означает доступность выбранным участникам **в BLAGO**, без Telegram/push/внешней доставки. При HTTP/записи ошибке успех не показывается. После lost ACK следует обновить Help view; receipt replay не создаёт повторный event. UI-уведомление само не заменяет durable Help history.

Ключ draft стабилен для одного неизменённого текста/аудитории в текущем браузерном сеансе. Повторные клики и retry с тем же ключом возвращают один canonical request. Это не глобальное устранение семантически похожих просьб: новый осознанный draft с другим ключом считается новым действием. После сохранения текст/аудитория меняются штатным «Изменить текст и аудиторию» с новым prepare/commit, а не незаметным редактированием опубликованного.

## Город и приватность

Флажок «Добавить город из личной памяти» изначально выключен. Предложение текста из чата не читает память и не включает город. Только выбор автора читает его собственную память и добавляет видимую строку «Город: …» в редактируемый текст. Перед публикацией эта строка и аудитория снова показаны в exact preview.

Снятие флажка отменяет pending read, удаляет только добавленный адаптером suffix. Epoch также меняется при logout/new draft; поздний ответ старого аккаунта не переносится в новый. После асинхронного добавления города прежнее preview инвалидируется. Это проверяется управляемой задержкой GET /memory; private values не выгружаются в network evidence.

Город в частной памяти и добровольно включённый в Help текст — отдельные назначения. Удаление memory не является автоматическим отзывом опубликованного обращения; есть штатные revise/withdraw/account deletion. Их прежние контракты не меняются. В главном E2E автор проверяет opt-in/opt-out и публикует без города: Б его не получает.

## Изолированная база и включение

BLAGO_STAGING_HELP=synthetic-only, default OFF. При явном включении launcher использует **отдельный новый пустой synthetic state** `/tmp/blago-staging-help-state`, создавая существующую Help01 schema только через прежний fixture. Старый `/tmp/blago-staging-state` не мигрируется и не импортируется. Новые вымышленные аккаунты/память создаются заново. Это не перенос идентичности между базами.

Resume проверяет соответствие Help activation сохранённой конфигурации. После создания Help state отключение флага не возвращает автоматически старую identity/memory lineage: launcher fail-closed. Нельзя удалять state/journal guards ради старта или называть возврат старого образа восстановлением данных. В обоих режимах `/tmp` остаётся эфемерным; новый контейнер может потерять синтетические записи. Независимый backup/DR для HF не добавляется.

Manual updater требует отдельный `--enable-help-synthetic`, сверяет pinned previous HF commit/manifest, owner/name/private/sdk/files/CPU Basic и parent_commit CAS. Он меняет только opt-in Variable после загрузки проверенного кода; Secret модели и приглашение не меняются и не запрашиваются. Включение биографии остаётся отдельным параметром. Реальный upload выполняет Роман, не CI/Codex.

## Испытание через браузер

Три независимых Chrome contexts, временная SQLite с безопасной сборкой SQLite, loopback-only transport, controlled synthetic provider, без HF/LLM credentials. A/B/В регистрируются обычным UI. A сообщает город обычной репликой, получает совет на вопрос, затем Help suggestion на обе явные просьбы.

1. Автор видит редактируемый точный черновик, проверяет opt-in города, затем снимает его и выбирает код Б.
2. Сохранение DRAFT с повторными кликами: только одна запись; Б/В пустые feeds и 404 по известному тестовому ID.
3. Prepare publication: до confirm сообщения об отправке нет.
4. Управляемый 503 до backend commit: сообщения нет, request остаётся DRAFT. Это HTTP fault injection, не утверждение о реальном full disk.
5. Retry/double click штатной кнопки: один publish event, сообщение только после receipt; Б видит одну просьбу, В — ни одной.
6. Б предлагает помощь, А принимает, затем А и Б раздельно подтверждают. Итог COMPLETED, completed_owned=1.
7. Перезапуск WebApp/preflight над той же SQLite, reload: COMPLETED остаётся. Это local restart, не гарантия сохранения эфемерной HF DB при rebuild.

Все существенные действия — обычные кнопки, readonly API используются для сверки видимости/числа событий. Metadata содержит только роль, method/path/status/content-type/redirect; без пароля, приглашения, cookies, csrf/challenge. Screenshots содержат только вымышленные профили и synthetic audience codes, не реальные личности.

```sh
python -m xblago.core.sqlite_safety --require-safe
PYTHONPATH=.:src python -m unittest tests.test_staging_help tests.test_staging -v
PYTHONPATH=.:src python -m tools.staging_help_check --chrome /path/to/google-chrome --output /new/help-chat-proof
```

На Mac с небезопасной SQLite DB не запускать; использовать проверенную CI toolchain/контейнер.

## Остаточные границы

Фактический HF/current Chrome и живая Qwen/Qwen3-14B — NOT EXECUTED до ручной публикации. Реальные участники, независимость операторов, реальные платежи и production — NO-GO. Личный вклад/помощь не превращаются в рейтинг/платёж. Прежние release gates не повышаются этим UI-сценарием.

## Проверенная исходная точка ручного обновления

Read-only Hub подтвердил PRIVATE Docker/RUNNING `RomanMaloev/blago-staging`, HF commit `47184eeebcac0dd7b7203303c3e089a64a741303`. Скачать удалось только несекретный STAGING_BUILD.json: source `a29186fb919376a851f8b507ba84ece8e17caa12`, SHA256 `0ded29e2090f3a2f19e9c156d72738a027ddd7a641eeab324e61cf4c2cf9fb92`. Новый updater проверяет эти точные значения; это metadata/source provenance, а не независимая runtime-аттестация или живой browser proof.

Включение Help означает новую тестовую lineage и новую пустую БД. Оно не переносит существующий профиль/память A из предыдущего staging. После ручного включения создаются новые вымышленные аккаунты, и город заново сообщается A в своём чате. Это явная граница теста, а не успешная миграция пользовательских данных.

Первый E2E47687617492 завершился FAIL на дополнительной проверке перезапуска: общий селектор summary нашёл одновременно заголовок Help и вложенную историю. Доменный цикл уже дошёл до COMPLETED, но полный E2E PASS не объявлялся. Селектор уточнён до прямого дочернего элемента без изменения ожидаемых состояний. Отдельно проверена отмена позднего чтения города; после успешного retry устаревшее предупреждение снимается, а HTTP503 сохраняется в evidence.

## Итоговая проверенная версия

Source **ce3b997fe6cf62dc4d346379f8583088a2491336**. [Tests47695862123](https://github.com/xBLAGO/space/actions/runs/47695862123) SUCCESS: **580 tests in99.783s**, manifests, G09/recovery и Docker. [Build47695862251](https://github.com/xBLAGO/space/actions/runs/47695862251) SUCCESS: Docker/SQLite, отдельный actual-image Help-on startup/HTTP smoke, предыдущие Web/CHIPS/биография и полный three-context Help E2E. Локально18 stateless tests PASS.

[Machine-readable readiness](evidence/readiness.json), [сценарии и HTTP metadata](evidence/result.json), [редактируемый черновик](evidence/draft-preview.png), [COMPLETED у А](evidence/completed-A.png), [COMPLETED у Б](evidence/completed-B.png), [пустая выдача В](evidence/outside-C.png), [полная ручная команда Mac](MAC_UPDATE.md).

Проверены 12 сценариев браузерного отчёта. Итоговая последовательность ровно из 6 canonical events: draft → publish → offer → accept → confirm → confirm; один request, COMPLETED, completed_owned=1. Вне аудитории GET/feed не раскрывают текст. При controlled503 до commit сообщение об отправке отсутствует; после успешного retry снимается устаревшее предупреждение. Изменения src/dependencies/старых миграций отсутствуют.

GO только для изолированных синтетических проверок и подготовки ручного staging update. Actual HF/new code, current Chrome, live Qwen и физические устройства NOT EXECUTED. Реальный пилот и production NO-GO. Документарный HEAD после source не подменяет tested runtime.
