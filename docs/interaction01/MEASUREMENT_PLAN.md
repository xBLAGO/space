# P2/P3 — протокол evidence после согласования v0.1

Статус: PLAN / NOT EXECUTED. Основание — issue55, не утверждение о поддержке
виджетов текущим клиентом/ботом. Закрытый пилот — отдельное release-решение.

Для каждого условия зафиксировать один runtime/source SHA, adapter SHA, версию
контракта, клиент/ОС, браузер, физическое устройство либо эмулятор, тип сети,
cold/warm opening, число повторов и каждый исход. Mac Chrome, CI Chrome,
настоящий private HF iframe, synthetic Mini App и физические Android/iPhone —
отдельные строки. Не агрегировать виртуальный PASS в результат физического.

## Сценарий и безопасность

Один синтетический велосипедный запрос, три роли. Пустая память изначально,
город не берётся автоматически. Текст и кнопки вызывают один разрешённый Help
event и один результат. Предложение «соседям» сначала уточняет реальные выбранные
коды аудитории. Отдельно — current view, explicit save preference, reset override:
Help/audience/consent не меняются. Три роли проверяют private DRAFT и publication;
внешний участник получает404, разрешённый — точный финальный текст.

Edit-first: старый publish409, private DRAFT. Publish-first: begin-edit409, обе
вкладки PUBLISHED. До передачи, после server commit и до ACK отдельно прерывается
сеть; local text сохраняется, outcome обозначен UNKNOWN, повтор использует тот
же ключ, максимум одна публикация. Не перезапускать БД, чтобы скрыть сбой.

## Размеры

Считать len(encoded_utf8) отдельно для:
1. JSON BLAGO (зафиксировать serialization, minified/pretty не смешивать).
2. Итогового HTML Widget, реально передаваемого клиенту.
3. Того же HTML после zlib уровня9.

Issue55 задаёт проверки пределов32768 и4096 байт соответственно для HTML и zlib.
Перед P3 сверить действующую версию Telegram sendWidget/Widgets, закрепить source
и точный метод. Пока пределы — входные требования задачи, фактическое принятие
API NOT EXECUTED. Если HTML не создан, размер — N/A, не0 и не размер JSON вместо
HTML. При неподдерживаемом widget доступен безопасный текстовый путь с тем же
полным preview, без обрезания текста/аудитории и без автоматического согласия.

## Время

На клиенте: t(first readable preview frame) - t(block received), milliseconds.
Сохранять оба исходных timestamp, clock/API и способ наблюдения. Если получения
блока не видно, писать «недоступно», не заменять server latency.
Отдельно можно измерить action-to-visible-result по записи экрана.
Привести все исходные значения и медиану **по каждому условию**, а не смешанную.
Число повторов определяется до прогона и фиксируется в manifest.

## Bundle

Manifest: runtime/adapter/contract SHA, seed, роли без секретов, версии клиента,
условия сети и список файлов с SHA256. По каждому шагу: visible, full DOM,
network_response, consent state, server state/version, action/event ID,
idempotency outcome, timestamps; скриншоты. Не включать passwords, cookie/CSRF,
preview challenges, HF/Bot tokens или полные частные заметки. Запреты проверять
на raw наблюдении до masking; masked evidence не доказывает raw отсутствие.

Независимый DeepSeek verdict записывается только после его собственной сверки.
Неисполненные browser/HF/Telegram/device строки остаются NOT EXECUTED.
