# Срез для DeepSeek

Baseline 4c353b93f09901000438b39e06d97959c9e47a84; audit HEAD 082fd13493c6cd3002dae2027869260321b3e1b5. Продукт не изменён. Только synthetic/localhost.

Обычный UI-путь — case main. Пробы старого challenge выполнены отдельно на двух новых копиях базы; это не действия человека через UI.

| Копия / шаг | Роль | Отображение / состояние | Фактический фрагмент |
|---|---|---|---|
| main/01_initial_publish_preview | A | {"действие": "publish", "текст": "Ищу человека, который покажет основы пайки. Встреча нужна вечером.\nГород: Туле."}; DRAFT | {"id": "9eb3ce1a-6c3f-5e1c-8b15-84751e958b51", "state": "DRAFT", "version": 1, "text": "Ищу человека, который покажет основы пайки. Встреча нужна вечером.\nГород: Туле."} |
| main/03_local_edits | A | {"text": "Ищу человека, который покажет основы пайки. Время занятия согласуем отдельно.", "preview_visible": false}; DRAFT | {"id": "9eb3ce1a-6c3f-5e1c-8b15-84751e958b51", "state": "DRAFT", "version": 1, "text": "Ищу человека, который покажет основы пайки. Встреча нужна вечером.\nГород: Туле.", "note": "server DRAFT has not been revised yet"} |
| main/05_revision_saved | A | "Ищу человека, который покажет основы пайки. Время занятия согласуем отдельно.\n\nСтатус: DRAFT · Версия 2\n\nПроверить публикациюИзменить текст и аудиториюОтозвать обращение\nИстория обращения"; DRAFT | {"id": "9eb3ce1a-6c3f-5e1c-8b15-84751e958b51", "version": 2, "state": "DRAFT"} |
| main/07_old_confirmation_after_revision | A | "Отдельная отрицательная API-проверка"; DRAFT | {"status": 409, "body": {"error": "Подтверждение недоступно"}} |
| main/08_FINAL_publish_preview | A | {"действие": "publish", "текст": "Ищу человека, который покажет основы пайки. Время занятия согласуем отдельно."}; DRAFT | {"action": "publish", "text": "Ищу человека, который покажет основы пайки. Время занятия согласуем отдельно.", "audience": ["fb640f4072af13314645d554b634c0a7fc84c247bfe097731fddbd9cd5a00140"], "version": 2} |
| main/10_published_C | C | "Ищу человека, который покажет основы пайки. Время занятия согласуем отдельно."; PUBLISHED | {"status": 200, "id": "9eb3ce1a-6c3f-5e1c-8b15-84751e958b51", "text": "Ищу человека, который покажет основы пайки. Время занятия согласуем отдельно.", "state": "PUBLISHED", "version": 3} |
| main/11_B_denied | B | "Список обращений пуст"; PUBLISHED | {"feed": {"items": [], "completed_owned": 0}, "get_status": 404, "get_body": {"error": "Обращение недоступно"}} |

PASS: initial_preview_B_city
PASS: 02_before_publish_B_private
PASS: 02_before_publish_C_private
PASS: old_UI_confirmation_hidden
PASS: revise_path_available
PASS: revise_preview_exact
PASS: revision_is_private_not_publish
PASS: 06_after_revision_B_private
PASS: 06_after_revision_C_private
PASS: old_confirmation_rejected_AFTER_saved_revision
PASS: final_preview_full_text_and_C
PASS: 09_before_final_confirmation_B_private
PASS: 09_before_final_confirmation_C_private
PASS: exact_same_text_for_same_request
PASS: removed_city_and_old_phrase_absent
PASS: B_list_and_ID_denied
PASS: service_fields_no_old_payload
| text_only_probe/04_SEPARATE_HTTP_OLD_CHALLENGE_PROBE | A | "Отдельный API-пробник, не обычное действие UI"; PUBLISHED | {"status": 200, "receipt": {"id": "7c254f59-26a9-59af-a1ed-05985a8bda13", "version": 2, "state": "PUBLISHED"}, "text": "Ищу человека, который покажет основы пайки. Встреча нужна вечером.\nГород: Туле."} |

PASS: initial_preview_B_city
PASS: 02_before_publish_B_private
PASS: 02_before_publish_C_private
PASS: old_UI_confirmation_hidden
FAIL: old_server_confirmation_rejected_after_local_text_only_probe
| audience_only_probe/04_SEPARATE_HTTP_OLD_CHALLENGE_PROBE | A | "Отдельный API-пробник, не обычное действие UI"; PUBLISHED | {"status": 200, "receipt": {"id": "a6746f3b-99d8-5748-a2a0-8e67338e96c6", "version": 2, "state": "PUBLISHED"}, "text": "Ищу человека, который покажет основы пайки. Встреча нужна вечером.\nГород: Туле."} |

PASS: initial_preview_B_city
PASS: 02_before_publish_B_private
PASS: 02_before_publish_C_private
PASS: old_UI_confirmation_hidden
FAIL: old_server_confirmation_rejected_after_local_audience_only_probe

Полные ответы, роль-коды и точное сравнение text: main/report.json. Служебные поля отдельно: snapshots.service_fields_separate. Имена получателей UI не показывает, только их коды; в main проверяется точное совпадение с кодом C (В).
Независимый вердикт DeepSeek: NOT EXECUTED; срез подготовлен для передачи, прямого канала DeepSeek нет.
