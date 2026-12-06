# Короткий срез для независимой сверки

Base 65aedbf1e7abc79d73ae3c05263419bbd9503f25; runtime 65eb1eb9a2dfd9f7f8ff1679d91ab430ea37df79.
Только synthetic localhost; серверные пробы отдельно от UI-кликов.

| Шаг | Роль | Что показано / действие | Состояние / фактический ответ | Результат |
|---|---|---|---|---|
| text_only_probe: возврат | А | Кнопка возврата; поля открыты только после ACK | DRAFT v2, прежнее разрешение отозвано | PASS |
| text_only_probe: старая команда | А, отдельная HTTP-проба | Прежний challenge | HTTP 409; DRAFT; Б/В GET404 | PASS |
| text_only_probe: новое превью → подтверждение | А/В | Новый текст и код В | ID 9b655ffc-e0b8-5168-b827-8bae92ef8c4c; PUBLISHED v4; Б GET404 | PASS |
| text_only_probe: равенство | А/В | Preview, карточка textContent/innerText, API text | Все 4 значения: Ищу человека, который покажет основы пайки. Время занятия согласуем отдельно. | PASS |
| audience_only_probe: возврат | А | Кнопка возврата; поля открыты только после ACK | DRAFT v2, прежнее разрешение отозвано | PASS |
| audience_only_probe: старая команда | А, отдельная HTTP-проба | Прежний challenge | HTTP 409; DRAFT; Б/В GET404 | PASS |
| audience_only_probe: новое превью → подтверждение | А/В | Новый текст и код В | ID 9886f4d5-7bf2-5e99-8fbb-52ddc57add24; PUBLISHED v4; Б GET404 | PASS |
| audience_only_probe: равенство | А/В | Preview, карточка textContent/innerText, API text | Все 4 значения: Ищу человека, который покажет основы пайки. Время занятия согласуем отдельно. | PASS |
| Отказ сервера | А | Возврат ещё не завершён; поля заблокированы | 503; DRAFT v1 | PASS |
| Потеря ACK + задержанный retry | А | Поля остаются заблокированы до повтора | DRAFT v2; один begin_edit | PASS |
| Две вкладки: edit-first | А1/А2 | А1 вернулся; А2 нажал старое подтверждение | 409; обе DRAFT v2; просьба частная | PASS |
| Две вкладки: publish-first | А1/А2 | А2 успел опубликовать до перехода А1 | begin-edit 409; обе PUBLISHED v2, поля заблокированы | PASS |

Полные JSON и снимки — evidence/. Secrets/cookies/CSRF/challenges не включены.
586/586 regression; 69/69 browser assertions; Docker PASS. HF/live Qwen/physical devices NOT EXECUTED.
Независимый вердикт DeepSeek: NOT EXECUTED. Материал подготовлен для его собственной сверки.
