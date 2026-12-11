# BLAGO interaction contract v0.1 — проект для согласования

**Документационный контракт. Новый transport/renderer/parser/preferences storage
НЕ реализованы и не включены.** База — exact HEAD #53
006c655d2f5e25c5a254b756c00feb50e5b78bb3; проверенный runtime внутри него
65eb1eb9a2dfd9f7f8ff1679d91ab430ea37df79.
HelpService, IdentityRuntime, Privacy, memory/context fencing остаются
источниками полномочий и состояния. Протокол не добавляет Help lifecycle или UEL.

В момент аудита PR #55 ещё не существовал. Эта отдельная ветка предоставляет
следующий документационный результат; номер назначает GitHub. Никакой будущий
номер не принимается за исходную runtime-базу.

## Статус границ

| Возможность | Фактическое #53 | Контракт v0.1 |
|---|---|---|
| DRAFT/prepare/commit/revise/двусторонний Help | Реализовано | Переиспользовать без нового lifecycle |
| Возврат к editing | Серверный begin-edit, CAS/journal/consent guards | Тот же переход, не новое полномочие |
| Ошибка GET и та же версия | Известный дефект восстановления editing | Исправляется отдельно; GET не выдаёт consent |
| Текстовый Help | Chat suggestion ограничен пайкой; остальные просьбы можно ввести в имеющуюся Help-форму | Общий parser/adapter текстовых команд — NOT IMPLEMENTED |
| Widget/text одна операция | Канонический API общий, нового envelope нет | Fixture equivalence; runtime NOT EXECUTED |
| Typed409 | Локализованное error без однозначного кода Help-причины | Новый классифицированный ответ — PROPOSED |
| Сохранить/сбросить presentation.mode | Такого API/хранилища ещё нет | PROPOSED, не память о фактах и не разрешение публикации |
| A2UI | Адаптера/renderer нет | Один структурный пример; interoperability NOT EXECUTED |

## Формат и схема

docs/interaction01/interaction.schema.json — JSON Schema2020-12 с отдельными
block.schema.json, event.schema.json, response.schema.json. Идентификатор схемы
использует домен .invalid только как offline-ID. Validator не загружает schemas
из сети. Корневые и вложенные объекты закрыты additionalProperties:false.
Версия "0.1" обязательна; неизвестная major/minor не принимается молча.

- **Block**: owner-only preview; block_id/revision (версия представления) отдельно
  от request.id/version/state (CAS Help). Полный точный текст, явные recipient codes,
  обязательное подтверждение аудитории, срок и preview_ref, plain-text fallback.
- **Event**: event_id, idempotency_key, ожидаемые block/request versions, тип действия,
  канал ввода и строго типизированный payload. Полей actor/user/session ID нет.
- **Response**: applied/preview/rejected или результат личного presentation preference;
  квитанция или доступный участнику результат; типизированная ошибка.

Component пока рекомендует help.request.preview/help.request.text.
**Неизвестный component не исполняется и не загружается**: клиент показывает fallback
с полным разрешённым текстом и выбранными кодами; никаких URL, JS/HTML или установки
компонентов. Если fallback отсутствует/не прошёл проверку — только безопасное
сообщение, изменение Help блокируется. JSON валидность не доказывает авторизацию.

Owner-preview нельзя посылать получателю: там есть выбранная аудитория. Для Б/В
сохраняются существующие фильтры _row/_view, пустая audience у не-автора и404 за
пределами доступа. Будущий recipient block требует отдельной согласованной схемы.
Любой fallback сохраняет те же privacy controls, что визуальный блок.

## Полномочия и точность подтверждения

1. Автор определяется только проверенной сессией; канал/LLM/A2UI context не являются
   источником identity или consent. Сохраняются Origin/CSRF, freshness и G09.
2. Сначала канонический prepare: автор видит **весь текст** и точные коды адресатов.
   Код должен быть объяснимо связан с выбранным участником; нельзя подменять код
   выдуманным именем. Упоминание города в памяти не разрешает включать город.
3. Preview_ref — opaque ссылка на server-issued challenge. В fixture используется
   заведомо синтетическая строка; это не действительное полномочие и не подпись.
   Сервер связывает ref с автором, действием, request version, точным текстом,
   аудиторией и TTL. Hash — дополнительная привязка, не замена server CAS.
4. text_sha256 = SHA256 UTF-8 **канонического текста Help** после существующего
   HelpService._text (strip по текущему контракту), без NFC/перефразирования и
   автоматического добавления памяти. Audience codes уникальны и отсортированы.
5. Event help.confirm_publication содержит explicit=true и точную аудиторию,
   digest/ref/version. Это **заявление клиента**, которое сервер обязан сверить с
   сохранённым challenge, сессией и текущими правами; одного boolean недостаточно.
6. Любое изменение текста/адресата сначала отзывает прежний preview через begin-edit.
   Поля не открываются до ACK; после изменения нужны новое prepare и явное commit.
   Чтение состояния, восстановление сети и preference не подтверждают публикацию.
7. Повтор той же операции/ключа даёт прежнюю квитанцию, а не новый запрос.
   Другой payload с тем же ключом — конфликт. Новое намерение требует нового ключа.
   При потере ACK не менять ключ до выяснения результата. Автоматического publish,
   бесконечного retry, повтора старого LLM-контекста или обхода holds нет.

## Текстовый путь и кнопки

Обычная фраза «Мне нужна помощь с велосипедом» → help.text_input с
may_mutate_domain=false: предложение/уточнение, **не публикация**.
После полного owner-preview пользователь может нажать кнопку либо отправить
показанную в fallback команду подтверждения с точной версией/адресатами/preview ref.
Будущий детерминированный parser преобразует её в тот же help.confirm_publication
event; разница только в input_channel. При неоднозначности — уточнить, не исполнять.
examples/event-button.json и event-text-confirm.json имеют одинаковую семантику;
validator сверяет это. **Это равенство fixtures, не доказательство работы parser.**

Планируемое сопоставление с #53:

| Event | Единственная каноническая операция |
|---|---|
| help.text_input | Частное предложение/черновик, не Help commit |
| help.prepare_publication | HelpService.prepare(action=publish) |
| help.return_to_edit | staging_help_edit.begin_edit |
| help.confirm_publication | HelpService.commit того же challenge |
| preference.set/reset | Личный presentation setting, без изменения Help/аудитории |

## Версионный конфликт отдельно от остальных409

- VERSION_CONFLICT: expected/actual версии известны по авторизованной серверной
  проверке; UI сохраняет локальные правки, читает свежую проекцию и просит новое
  подтверждение. Нельзя выдавать старую отправку за успешную.
- ACTION_NOT_ALLOWED: состояние больше не разрешает действие, **stop**.
- RECOVERY_HOLD: нет достаточной recovery/privacy целостности, **stop**, не обходить.
- CONFIRMATION_EXPIRED: требуется новое preview, не автоматический повтор commit.
- UNCLASSIFIED_CONFLICT: raw409 не классифицирован; **inspect_and_stop**. Текст
  локализованного error нельзя надёжно парсить и называть VERSION_CONFLICT.

Для401 — аутентификация; для403/404 — отказ без раскрытия чужого состояния;
для503 — сообщение о недоступности и допустимое read-only обновление. Сетевая
ошибка без ответа — outcome UNKNOWN, не выдуманный409/успешная запись.
Новые коды требуют будущего versioned adapter: этот PR не меняет текущий HTTP API.

## Явное предпочтение

Единственное предложение v0.1: presentation.mode = text/compact, только после
действия участника «Сохранить этот способ отображения» с user_confirmed=true.
Смена модели не меняет настройку. Она личная, не переносится к другому участнику.
«Сбросить предпочтение» удаляет сохранённый override: default text, persisted=false.
Set/reset имеют разные event_id/idempotency_key; повтор того же set — replay, reset — отдельное явное действие.
Нельзя хранить в preference audience.auto_publish, согласие на включение памяти,
публикацию, распоряжение ресурсом или приглашение. Один раз выбранный адресат не
становится разрешением для следующих просьб. Аккаунт deletion/retention/backup
revocation должны распространяться и на будущий setting. Нового независимого
хранилища или миграции в этом документационном PR нет.

## Сопоставление с A2UI

interaction01/a2ui-mapping.json: выбран **A2UI v0.8** на точном upstream commit
0cad6bca02b2adf1a9a9b87c664caff4fd0bb357,
[client-to-server schema](https://github.com/a2ui-project/a2ui/blob/0cad6bca02b2adf1a9a9b87c664caff4fd0bb357/specification/v0_8/json/client_to_server.json).
Это выбранный формат примера, не заявление о самой новой версии A2UI.

userAction.name → тип действия; surfaceId → block_id;
sourceComponentId → кнопка; timestamp — только время клиента;
context → BLAGO event. Сессия, CAS, аудитория, challenge и проверка полномочий
остаются у BLAGO. Mapping сохраняет event без расширения прав. Validator проверяет
нашу форму mapping и BLAGO часть, **не полную official A2UI conformance**. Реальная
отправка между renderer/agent/BLAGO — NOT EXECUTED; remote component code запрещён.

## Проверки и следующий этап

~~~sh
python -m venv /tmp/blago-contract01-venv
/tmp/blago-contract01-venv/bin/python -m pip install -r docs/interaction01/requirements-validator.txt
/tmp/blago-contract01-venv/bin/python docs/interaction01/validate.py --output /tmp/contract01-result.json
~~~

Проверены15 positive JSON,9 ожидаемых rejection, block/event binding, неизвестный
component с fallback, эквивалентность text/button fixtures и A2UI mapping shape.
Fixtures не содержат действительных tokens/подписей/реальных персональных данных.
JSON Schema + semantic checks не доказывают распределённый consensus, privacy в
реальном браузере или выпуск. Приложение/зависимости/миграции не изменены.

**P2 только после согласования этого контракта**: один точный runtime SHA,
велосипед через существующий Web; текст/кнопки → тот же Help результат; A/Б/В
проверяют draft/publication; обе гонки вкладок, сеть, пустая память, preference;
DOM/visible/network evidence. Local Chrome и настоящий private HF iframe —
раздельные результаты, никогда не суммировать PASS.

**P3 только после Web-приёмки**: тестовый личный Telegram чат, widget/text тот же
Help; измерить размеры сообщений/виджетов и display latency; replay/обрыв/порядок;
не считать HTTP или synthetic Mini App подтверждением Telegram/устройства.
Пока Telegram/widget/физические устройства — NOT EXECUTED. Изменения работающих
HF/бота, публикация третьим лицам и real pilot не входят в этот PR.
