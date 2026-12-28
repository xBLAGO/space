# Отдельный static diff-review пути HF upload — #40

Reviewer: Codex. **Не независимое одобрение владельца.**
Base3c218dc5757879c26b3aec520af3636b2d702715 →
head5ff156dd1c68195162d32e52c0df6f6778c7f96d.
Machine evidence: upload-removal-review.json.

| Проверка | Diff/content evidence | Вывод |
|---|---|---|
| Push/main больше не вызывает workflow | В старом YAML были push.branches main и workflow_dispatch; новый JSON/YAML содержит только workflow_dispatch | PASS |
| HF client/install удалён | Нет pip install huggingface_hub в новой definition | PASS |
| Production credential path удалён | secrets.HF_TOKEN и vars.HF_SPACE_REPO исключены | PASS |
| Сам upload исключён | HfApi(...).upload_folder и весь соответствующий step удалены | PASS |
| Новый workflow — подготовка исходников | tools/release_guard.py prepare; source/artifact/config/actor/main checks, metadata intent/tag reservation | PASS |
| Нет runtime изменения | git diff по src/Dockerfile/pyproject/deploy пустой; список changed paths содержит workflow/tool/tests/release/docs | PASS |
| Нет автоматической миграции новым workflow | Publisher отсутствует, приложение не запускается для подготовки source | PASS в scope workflow; старый app startup DDL не аттестован |
| Никаких privileged PR triggers | Нет pull_request_target/workflow_run в новой definition; CI read-only | PASS по просмотренному diff |
| Права write остались? | Job prepare имеет contents:write, actions:read, environment production-release | Требуется review metadata intent/actor и реальные environment restrictions; это не HF upload |
| Первая смена определения безопасна сама по себе? | Уже запущенные старые SHA/доступные repo creds переживают изменение файла | НЕТ; bootstrap обязателен |
| Одобрил ли отдельный current-head reviewer? | GitHub #40 reviews=[] | NOT EXECUTED — merge NO-GO |

Не делать вывод «untrusted workflow не может обойти guard» только из YAML:
автор ветки может переписать его. Нужны недоступность production credentials,
real protected environment, branch protection и независимый review exact HEAD.

Результат: код удаления publisher соответствует задаче. **Слияние пока NO-GO**
из-за runtime-external controls и отсутствия отдельного human approval.
Этот отчёт не оставляет APPROVED review и не изменяет настройки.
