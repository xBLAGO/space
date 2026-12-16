# Изолированный запуск и остановка

Рабочая копия: `/tmp/blago-closed-help-pilot`, base #57 `293fec22b75d804a31b035b59559afee931bb797`. Не запускать команды на старом HF Space или его state. Не переносить старые аккаунты.

## Локальная среда Mac (использованная)

Python3.12.10, Chrome150.0.7871.125, Node `/usr/local/bin/node` и playwright1.66.0. Требуется именно SQLite3.54.1/source ID из `xblago.core.sqlite_safety`. Системная SQLite3.49.1 не допускается.

Для свежей установки: создать отдельный venv; установить `requirements-integration.lock` и `playwright==1.66.0`; собрать `tools/build_sqlite.py --prefix NEW_SQLITE_DIR`. На macOS стандартный `_sqlite3` может быть статически связан со старой библиотекой: `python -m tools.closed_pilot_mac_driver --prefix NEW_DRIVER_DIR --sqlite-prefix NEW_SQLITE_DIR` собирает отдельный стандартный драйвер из CPython3.12.10 commit `0cc81280367df838c4b199f8f0378837165071c2`, проверяя Git blob SHA1 каждого файла. Система не заменяется. Добавить NEW_DRIVER_DIR в PYTHONPATH и выполнить runtime attestation. Linux использует LD_LIBRARY_PATH/LD_PRELOAD для той же библиотеки.

Фактически подготовленная среда:

```sh
cd /tmp/blago-closed-help-pilot
PYTHONPATH=/tmp/blago-closed-pilot-cpython-driver:.:src /tmp/blago-closed-pilot-venv/bin/python -m xblago.core.sqlite_safety --require-safe
PLAYWRIGHT_NODEJS_PATH=/usr/local/bin/node PYTHONPATH=/tmp/blago-closed-pilot-cpython-driver:.:src /tmp/blago-closed-pilot-venv/bin/python -m tools.closed_pilot_check --chrome '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' --output /tmp/blago-closed-pilot-NEW-evidence
```

Output должен отсутствовать. Команда сама создаёт пустой state, три браузерных контекста и перезапускает свой процесс с той же базой. Положительные изменения — UI кнопками. Отдельные HTTP-наблюдения/stale/replay помечены в JSON. В артефактах нет паролей/cookies/CSRF/invitation/challenge; вымышленные тексты разрешены.

## Ручная проверка

```sh
cd /tmp/blago-closed-help-pilot
BLAGO_CLOSED_HELP_PILOT=synthetic-only PYTHONPATH=/tmp/blago-closed-pilot-cpython-driver:.:src /tmp/blago-closed-pilot-venv/bin/python -m tools.closed_pilot --root /tmp/blago-manual-closed-pilot-NEW/state --port 8766
```

Первый код регистрации хранится в `/tmp/blago-manual-closed-pilot-NEW/state-operator.json` (0600), не выводится в чат/CI. После создания А он передаёт существующий код Б через UI. Данные и права остальных аккаунтов остаются отдельными. Общий код не одноразовый.

Для телефона: в явно выбранной private LAN задать `--bind 0.0.0.0 --allow-lan --origin http://IP_МАКА:8766`. Одна ссылка: `http://IP_МАКА:8766/pilot/acceptance`. Это HTTP и только вымышленные сведения. Физическую доступность с телефонов фиксирует Роман; local HTTP200 с Mac её не доказывает.

Для Qwen — тот же launcher с `--provider hf`, только dedicated test token. Токен вводится владельцем скрыто на Mac, не в чат:

```zsh
(
  trap 'unset BLAGO_TEST_HF_TOKEN' EXIT HUP INT TERM
  read -r -s 'BLAGO_TEST_HF_TOKEN?Отдельный тестовый HF token: '
  print
  export BLAGO_TEST_HF_TOKEN
  export BLAGO_TEST_HF_MODEL='Qwen/Qwen3-14B'
  export BLAGO_TEST_HF_APPROVED='synthetic-only'
  export BLAGO_CLOSED_HELP_PILOT='synthetic-only'
  export PYTHONPATH='/tmp/blago-closed-pilot-cpython-driver:.:src'
  cd /tmp/blago-closed-help-pilot
  /tmp/blago-closed-pilot-venv/bin/python -m tools.closed_pilot --root /tmp/blago-live-closed-pilot-NEW/state --port 8766 --provider hf
)
```

Новая папка — пустой synthetic lineage. Автоматический test request budget100 из существующего staging.TestHF сохранён. Сбой/неполный ответ модели фиксировать отдельно от успешного запуска приложения. Это не deployment и не разрешение реального пилота.

## Docker и exact source

```sh
python -m tools.closed_pilot_bundle --source EXACT_40_SHA --output /tmp/blago-closed-pilot-NEW-context
docker build -t blago-closed-help:synthetic /tmp/blago-closed-pilot-NEW-context
```

Docker по умолчанию отказывает без flag; SPACE_ID всегда отказ. PILOT_BUILD.json проверяет исходники и указывает точный SHA. Контекст не включает state/секреты/тестовые аккаунты. На этом Mac Docker отсутствует: локальный build NOT EXECUTED, фактический результат CI отмечается отдельно.

## Restart, rollback, recovery

Ctrl+C останавливает только новый сервер. Повторять тот же запуск на той же папке для process restart; старый Space не трогать. Старт сверяет lineage, origin и schema controls. Не удалять SQLite/WAL/journal/witness, не вызывать повторную инициализацию поверх существующего состояния.

Для возврата к прежнему кандидату остановить эксперимент и сохранить весь его каталог отдельно. Не направлять старую версию на новую БД. Для чистого повторения использовать новую папку. Ни один rollback к старому backup не означает возврат удалённых фактов/отозванных grants. Backup/restore — существующие privacy runbooks; без независимых journal/witness доказательств — fail-closed. Полная потеря диска/всех копий не покрыта process restart.

## Уже подготовленный стенд для Романа

Сейчас запущен source `09f4ff11a1db65ad409c3991bb87808d74d53d54`. Одна ссылка: http://192.168.0.193:8766/pilot/acceptance. А уже существует; имя и пароль находятся только в локальном `operator-private.json` в указанной ниже manual-папке. Б создаёт отдельный вымышленный аккаунт по приглашению А.

Команда восстановления **после остановки** этого сервера (не запускать второй экземпляр на занятом порту):

```sh
cd '/Users/roman/Documents/xBLAGObot/.local-artifacts/closed-help-pilot-09f4ff1/context'
BLAGO_CLOSED_HELP_PILOT=synthetic-only PYTHONPATH=/tmp/blago-closed-pilot-cpython-driver:.:src /tmp/blago-closed-pilot-venv/bin/python -u -m tools.closed_pilot --root '/Users/roman/Documents/xBLAGObot/.local-artifacts/closed-help-pilot-56f5bad/manual/state' --port 8766 --bind 0.0.0.0 --allow-lan --origin http://192.168.0.193:8766
```

Папка56f5bad хранит созданную ранее новую тестовую lineage и А; это не прежний HF Space и не имя текущего runtime. Контекст09f4ff1 содержит проверенный код и PILOT_BUILD.json. При смене Wi-Fi проверить IP (`ipconfig getifaddr en0`) и использовать одинаковый новый origin для всех телефонов.
