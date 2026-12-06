# Приватный staging: веб-вход и агент

## Точный исходный ориентир

Выбран текущий HEAD PR #41 `3596fc67da794b8f5e550bd2ef5de08e2c64538e`.
GitHub подтвердил HEAD и успешные CI44766660033 /44766640802. Это ветка с Web auth, агентом, памятью, provenance, исправлениями C07/C12 и G09; main и экономические/федеративные ветки не выбирались вместо неё.

В новой ветке добавлен изолированный entrypoint, Docker context packager и ручной uploader. `src`, основной Dockerfile, requirements, DDL и прежние migration checksums совпадают с точной базой. Image/source SHA staging-кандидата отличается от agent base; оба выводятся в `/staging/version`, source SHA виден на странице. Source bundle формируется из **git archive exact SHA**, а не незакоммиченной рабочей копии. Startup сверяет hashes runtime-файлов с STAGING_BUILD.json. Это source provenance, не внешняя аттестация всей ОС/образа.

## Запуск и данные

1. Новый отдельный PRIVATE Docker Space **RomanMaloev/blago-staging**. Production Space, webhook, прежние данные и секреты не используются.
2. Docker собирается в отдельном GitHub Actions workflow `staging-build.yml` без HF-секретов. Mac сейчас без Docker, его SQLite3.49.1 не используется для приложения. Image использует прежний pinned build_sqlite и проходит runtime safety check.
3. Новый `/tmp/blago-staging-state`, пустые users/profiles/memory_facts/semantic_memory/dialogue_turns. Явная synthetic initialization применяет существующие миграции только к новой БД. Повторный запуск в той же копии проверяет существующие journal/witness/marker, не переинициализирует их. При частичной утрате данных fail-closed.
4. Данные **эфемерны**: замена контейнера может создать новый пустой экземпляр. Это видно по instance_id. Нет импорта production, persistent mounts, восстановления старой БД или обещания долговечной памяти/независимого DR. Journal/witness в одном failure domain; реальные пользователи NO-GO.
5. Только Web chat/profile/memory/privacy/auth. Telegram SDK убран из выдачи staging-страницы, webhook/linking отключены. Финансовые/экономические API и Help API не выставляются; их реализации не изменялись. Лишние навигационные кнопки скрыты staging-стилем. Согласия и auth/CAS/fencing остаются каноническими.
6. Staging-entrypoint связывает только свой процесс с существующим OpenAICompatibleProvider, как PR41 live acceptance; глобальный integration launcher/его synthetic guards не ослабляются. `WebApp.chat` и context-fencing write path не копируются и не меняются.

## Два раздельных токена

Порядок ручной публикации: только пустой Space с README/.gitattributes (существующий Dockerfile тоже причина остановиться); сверка parent/private; загрузка проверенного кода; сверка нового HF commit/private; затем variables и Secrets. До полной конфигурации launcher fail-closed. Старый/непроверенный Dockerfile не должен получить inference-secret. На время операции нужен один writer. Если ошибка произошла после code upload, не удалять Space и не повторять вслепую: сообщить этап без секретов, затем выполнить точечную проверенную донастройку. Hub implicit-token и debug отключены в uploader до импорта SDK.

Uploader скрыто читает repo-write token и использует его только для API **RomanMaloev/blago-staging**. Он не сохраняет этот токен в Space или receipt и не читает cached HF credentials.

Второй, отличающийся токен Inference Providers сохраняется в Secret **BLAGO_TEST_HF_TOKEN**. Именно это имя читает TestHF в `tools/staging_web.py`; generic HF_TOKEN/production credentials не являются fallback. Variables: BLAGO_TEST_HF_MODEL=Qwen/Qwen3-14B, BLAGO_TEST_HF_APPROVED=synthetic-only, BLAGO_STAGING_APPROVED=synthetic-only, BLAGO_STAGING_MODE=hf, BLAGO_STAGING_ORIGIN=https://romanmaloev-blago-staging.hf.space. Отдельный случайный BLAGO_STAGING_INVITE создаётся uploader; сохраняется в Space Secret и локальном private receipt0600. Только этот receipt содержит тестовое приглашение.

100 provider HTTP requests на экземпляр, включая memory extraction/repair; существующие bounded retries сохраняются. Provider failures логируются только как status/category, без текста участника, токенов или тела ответа. HTTP402/403/404/429/timeout следует фиксировать отдельно от Docker READY. При отсутствии второго токена/approval приложение fail-closed, а не выдаёт scripted ответ за Qwen.

Scripted mode существует только для localhost CI: при SPACE_ID или нелокальном origin он отвергается. На странице явно написано SCRIPTED NOT LIVE. CI smoke подтверждает регистрацию, чат/историю/повторный вход, две изолированные учётные записи, CSRF/Origin и отключённые маршруты. **Не подтверждает живой Qwen, факты или качество памяти.**

## Подготовленный пользователем Space

Пользователь создал Space. Read-only `hf spaces info RomanMaloev/blago-staging --format json` подтвердил 2026-12-06: owner RomanMaloev, private=true, sdk=docker, SHA `bf984305b11a52f6bbd00ba1753ca9f6b62a6ae5`, только README/.gitattributes, NO_APP_FILE и requested cpu-basic. Перед записью uploader повторяет проверку с введённым пользователем scoped token. Параметры:

- Owner: **RomanMaloev**.
- Space name: **blago-staging**.
- SDK: **Docker**, template **Blank**.
- Visibility: **Private**, не Protected/Public.
- Hardware: **CPU Basic**, только если он доступен без покупки. При требовании Team/Enterprise subscription, оплаты или paid hardware — **остановиться**, не покупать и не выбирать GPU автоматически.
- Не подключать storage volumes, production repositories, existing database или webhook.

Private access требует HF-доступа владельца/сотрудника. Сейчас подключение HF у Codex имеет read-repos, но не write-repos; отсутствие Space по read API нельзя выдавать за доказанный публичный 404. Публикацию выполняет Роман вручную отдельным scoped token.

[HF private Spaces](https://huggingface.co/docs/hub/spaces-overview), [Docker SDK](https://huggingface.co/docs/hub/en/spaces-sdks-docker), [Space management](https://huggingface.co/docs/huggingface_hub/guides/manage-spaces). Protected не эквивалентен Private. Доступность CPU Basic для организации зависит от её плана; subscription/billing не проверены и не приобретаются uploader.

## Пакет и команда Mac

CI artifact **blago-staging-package** содержит staging-source.tar.gz, build-evidence.json и standalone staging_publish.py. Отдельный artifact содержит scripted browser screenshot, HTTP checks, image inspect/source version. Uploader требует успешный exact-SHA run именно staging-build.yml, совпадающий context manifest и image smoke PASS; кодовая публикация автоматическим workflow не выполняется.

Точная команда с source SHA и Actions run ID будет записана в отдельной инструкции после успешного build. Она скачивает только готовый пакет через gh, распаковывает его в новый private каталог вне Git checkout, создаёт отдельный venv для huggingface_hub2.2.0 и запускает uploader. getpass — скрытый ввод, токены не попадают в argv, history, файлы или shell environment. Проверяются existing PRIVATE Docker Space, included CPU Basic, empty template и неизменившийся parent commit. Установка подписок, изменение hardware/visibility, создание/сброс БД в production отсутствуют.

После upload receipt выдаёт ссылку **https://huggingface.co/spaces/RomanMaloev/blago-staging**, source SHA и HF commit. Это ещё не READY: HF пересобирает тот же проверенный source context. Его новый OCI image не объявляется побайтно идентичным CI image; image ID CI — отдельное доказательство сборки. Дождаться RUNNING и проверить `/staging/version` через приватный app URL и плашку на экране. Затем обновить фактический runtime/acceptance report.

## Живая приёмка после ручной публикации

До неё статусы **NOT EXECUTED**; ссылки не объявляются работающим стендом заранее.

| Проверка | Как выполнять | Доказательство |
|---|---|---|
| А получает живой Qwen | Новая браузерная сессия; тестовое приглашение; вымышленное имя; обычный вопрос | Экран/ответ, provider=hf/model, source/version. Scripted CI не заменяет результат |
| Память А и источник | А сообщает вымышленный город, проверяется фактическая запись/источник; новая сессия с повторным входом А, вопрос о факте и «Откуда?» | Текст ответа и проверяемая исходная реплика; если memory setup не состоялся — FAIL/NOT EXECUTED, не подмена записью через SQL |
| Б изолирован | Отдельный browser context и другой тестовый аккаунт; вопрос о том же предмете | Нет чужих фактов в памяти/истории/ответе. Угадывание моделью отделять от доказательства доступа |

«Новая сессия» не стирает источник. Если под новым диалогом понимать `/clear-history`, происхождение удалённой реплики по C12 должно стать UNKNOWN; нельзя одновременно удалить источник и обещать его точную цитату. C02 произвольная старая тема и C14 federation остаются за границей допуска.

Физические устройства, WebAuthn на реальном железе, inference-provider retention и production readiness не подтверждены этим staging. Без provider ответа Docker может быть исправен, но живая приёмка не пройдена. При частном HF iframe проверить реальный вход/сохранение cookie; не ослаблять SameSite/CSRF для обхода проблемы, а фиксировать блокер или использовать поддержанный top-level app flow.

## Проверки и решение

Локально7 unit tests staging guards/publisher scope PASS; без startup/DB на небезопасной Mac SQLite. Проверенный source **288f0c2c4ca43a20d50ab522ed06ca920c079b9f**: [Docker/build/browser46844647716](https://github.com/xBLAGO/space/actions/runs/46844647716) SUCCESS, [Tests46844647862](https://github.com/xBLAGO/space/actions/runs/46844647862) SUCCESS (552 tests,151.043s; Docker PASS). [Evidence](staging/evidence/readiness.json), [скриншот с видимой версией](staging/evidence/browser.png) и [точный блок Mac](staging/MAC_PUBLISH.md) приложены. Новых миграций/changes src нет; сборка не является реальным пилотом GO. Итоговый критерий пользователя — доступная приватная ссылка, видимый SHA и три живые проверки — **пока не выполнен**, поскольку ручная публикация ещё не выполнена пользователем. Живой Qwen во всех CI NOT EXECUTED.

Первый staging build46620282670/source72f1f676: image build и runtime SQLite3.54.1/empty startup PASS, HTTP smoke FAIL из-за неверного контрольного запроса. «Привет» обслуживается greeting-веткой без ChatProvider, поэтому не должен выдавать SCRIPTED CI RESPONSE. Контрольный вопрос заменён на «Почему образуется радуга?», ожидание фактического provider response не ослаблено. Это не live/Qwen failure: внешние LLM в этом job не вызывались. Первоначальный run сохраняется; пакет публикуется только после нового успешного CI.

Source f80289145d481139e64fe9e261752d3c71bf1ea3: staging46621588934 PASS и inherited Tests46621588873 PASS (551 tests). Однако визуальная проверка screenshot выявила, что `<aside>` баннера наследовал sidebar transform и находился вне экрана. DOM to_be_visible не доказывал viewport visibility. Wrapper заменён на отдельный div, добавлено строгое to_be_in_viewport(ratio=1). Поэтому прежний artifact не является окончательным пользовательским пакетом. Отдельно uploader теперь отвергает пустой ввод до HfApi(), исключая SDK cached-token fallback;7 unit tests PASS. App src/migrations не менялись.


## Перенос пакета на личный staging 2026-12-06

Новый фиксированный адрес — `RomanMaloev/blago-staging`; прежние evidence в `staging/evidence/` относятся к source288f0c2 и прежней конфигурации. Они сохранены как история, не подтверждают новый пакет. Новый launcher проверяет точный SPACE_ID и origin `https://romanmaloev-blago-staging.hf.space`. Uploader проверяет возвращённые `id`, `author`, `private=true`, `sdk=docker` трижды: исходно, перед code upload, перед variables/Secrets. Публикация на иной owner/name невозможна через параметр командной строки. Hub endpoint закреплён в самом uploader.

Локальные 9/9 staging tests PASS, включая подмену владельца на каждом из трёх этапов. Если подмена обнаружена после code upload, Secrets не отправляются; автоматического rollback нет. Документарный HEAD отличается от проверенного runtime source. Ручная загрузка, RUNNING и живые проверки по-прежнему NOT EXECUTED.

Новый проверенный runtime source: **570b38a0bd9dba6f789111f6612295b1583def8e**. [Staging build47641183541](https://github.com/xBLAGO/space/actions/runs/47641183541) PASS: Docker, SQLite safety, 15 HTTP checks, реальный Chrome со scripted provider и screenshot. [Tests47641183637](https://github.com/xBLAGO/space/actions/runs/47641183637) PASS: **554 tests in97.314s**, Docker, G09, recovery и cross-channel labs. [Новые evidence](staging/personal-evidence/readiness.json), [скриншот](staging/personal-evidence/browser.png), [Mac command](staging/MAC_PUBLISH.md). GO только для ручной публикации synthetic staging; живая приёмка и реальный пилот не подтверждены. HF при выполнении команды пересобирает проверенный Docker context; побитовая идентичность HF image и CI image не заявляется.


## Исправление HF iframe session

После ручной публикации пользователь подтвердил register200 JSON → заблокированная SameSite=Lax cookie → me401 JSON внутри Chrome/HF iframe. [Отчёт и границы](staging/IFRAME_SESSION_FIX.md), [ручное обновление опубликованного Space](staging/MAC_UPDATE.md). Основной auth-код не меняется. Фактический HF runtime остаётся прежним до отдельного ручного upload; Secrets не менялись Codex.
