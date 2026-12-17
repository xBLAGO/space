# Help: ключи на локальном HTTP

База PR#59: `50067e49ea77ca2de9a8c4a0e94e5a5032ec19bb`.
Исправленный runtime: **`e0b79112be51247d324e5e7b2e3c646b1b03308e`**.
Работает на прежнем Mac URL: **http://192.168.0.193:8766/app**.

## Причина и исправление

На настоящем insecure origin `http://blago.test:PORT` Chrome показывает `isSecureContext=false`, `crypto.randomUUID=undefined`, `crypto.getRandomValues=function`. Исходный UI запоминал сериализованный текст/аудиторию **до** вызова randomUUID. Первый клик завершался TypeError, второй отправлял прежний body с key=null и получал400; черновик не создавался. [Исходный результат](evidence/before/report.json), [экран](evidence/before/error.png).

В opt-in staging-клиенте Help используется `getRandomValues(new Uint8Array(16))`, результат —32 hex-символа (128 бит), подходящие под прежний серверный контракт. Слабого fallback нет. Ключ сначала полностью генерируется, затем одной синхронной операцией сохраняется пара body/key. При повторе того же текста и аудитории, в том числе после потерянного ответа, используется та же пара. Другое тело требует новой успешной генерации. Хранение только в памяти текущей страницы; localStorage/URL/аналитика не добавлялись.

Возврат к правкам использует тот же генератор и сохраняет ключ для повтора исходного rid/version. При отказе генератора поля остаются заблокированными, показано сообщение с возможностью повтора. Проверка версии и инвалидирование старого подтверждения не менялись.

## Проверки

[18/18 browser PASS на чистом точном коммите](evidence/after/report.json):

- Настоящий non-secure origin; randomUUID недоступен естественно, а не заменён polyfill. DNS-alias задан только в новом Chrome, системный DNS не меняется.
- Ошибка getRandomValues → нет HTTP-записи, текст/аудитория остаются.
- Двойной клик создания → один запрос в полёте. Потеря ответа после фактического commit → повтор с тем же body/key, одна просьба и один draft event.
- Ошибка генератора возврата → нет доступа к правке. Потеря ответа begin-edit → повтор с теми же rid/version/key, ровно один переход и version2.
- Старое подтверждение после возврата получает409.
- Правка и публикация с двойным нажатием: одно действие в полёте; получатель видит в точности последнее одобренное text.

Ключи в evidence представлены SHA256, cookies/CSRF/регистрационные коды/пароли не записываются. Proxy при fault injection передаёт запрос только в тот же loopback сервер, сохраняя исходный Origin; положительные действия выполняются кнопками. Отдельный stale409 probe помечен отдельно.

[22/22 focused regression](evidence/focused-22.log): Help, edit/CAS/consent и privacy. [CI browser/Docker](https://github.com/xBLAGO/space/actions/runs/50016192974) — success, включает новый HTTP-тест. [Полный regression CI](https://github.com/xBLAGO/space/actions/runs/50016192893) — success на том же точном runtime. Прежние отрицательные tooling/registry результаты не заменяются новым PASS.

## Обновление Mac и сохранность

Новый проверяемый пакет: `/Users/roman/Documents/xBLAGObot/.local-artifacts/closed-help-pilot-e0b7911/context`.
Использована **та же** новая тестовая БД: `/Users/roman/Documents/xBLAGObot/.local-artifacts/closed-help-pilot-56f5bad/manual/state`. Имя56f5bad — lineage, не текущая версия кода.

После штатной остановки старого процесса и запуска нового, до любого дополнительного login, сравнены канонические SHA256 всех58 таблиц: **полное совпадение**, 3аккаунта до/после. [Сохранность](evidence/state-preservation.json). Значения строк не раскрывались. Существующий А затем вошёл прежним паролем, кнопка «Сохранить частный черновик» доступна, и на реальном LAN HTTP randomUUID отсутствует, getRandomValues доступен. [Mac check](evidence/mac-lan.json). Черновики/память этим read-only UI-check не изменялись. Обновлены только source metadata локального operator receipt; пароль и invitation сохранены.

Контекст и source manifest проверены. Canonical src/, зависимости, старые migrations/их checksums и server Help lifecycle не менялись. HF, main, deployment и реальные пользователи не затронуты. Физические телефоны и живой Qwen этим тестом не подтверждаются. Прежний real-pilot NO-GO сохраняется.

## Воспроизведение

```sh
cd /tmp/blago-closed-help-pilot
PLAYWRIGHT_NODEJS_PATH=/usr/local/bin/node PYTHONPATH=/tmp/blago-closed-pilot-cpython-driver:.:src /tmp/blago-closed-pilot-venv/bin/python -m tools.staging_help_key_check --chrome '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' --output /tmp/blago-http-key-NEW
```

Для продолжения на телефоне **сначала скопировать несохранённый текст и код адресата**, затем обновить страницу и при необходимости войти. Можно снова нажать «Сохранить частный черновик». Обновление HTML не переносит несохранённое содержимое старой вкладки автоматически.
