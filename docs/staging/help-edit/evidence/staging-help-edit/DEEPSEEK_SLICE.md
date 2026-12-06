# Срез для DeepSeek

Baseline 4c353b93f09901000438b39e06d97959c9e47a84; audit HEAD 65eb1eb9a2dfd9f7f8ff1679d91ab430ea37df79. Исправление: True. Только synthetic/localhost.

Обычный UI-путь — case main. Пробы старого challenge выполнены отдельно на двух новых копиях базы; это не действия человека через UI.

| Копия / шаг | Роль | Отображение / состояние | Фактический фрагмент |
|---|---|---|---|
| main/01_initial_publish_preview | A | {"действие": "publish", "текст": "Ищу человека, который покажет основы пайки. Встреча нужна вечером.\nГород: Туле."}; DRAFT | {"id": "c900a100-48b4-574f-a0ff-f204f2b03339", "state": "DRAFT", "version": 1, "text": "Ищу человека, который покажет основы пайки. Встреча нужна вечером.\nГород: Туле."} |
| main/03_local_edits | A | {"text": "Ищу человека, который покажет основы пайки. Время занятия согласуем отдельно.", "preview_visible": false}; DRAFT | {"id": "c900a100-48b4-574f-a0ff-f204f2b03339", "state": "DRAFT", "version": 2, "text": "Ищу человека, который покажет основы пайки. Встреча нужна вечером.\nГород: Туле.", "note": "server DRAFT has not been revised yet"} |
| main/05_revision_saved | A | "Ищу человека, который покажет основы пайки. Встреча нужна вечером. Город: Туле.\n\nСтатус: DRAFT · Версия 2\n\nПроверить публикациюИзменить текст и аудиториюОтозвать обращение\nИстория обращения"; DRAFT | {"id": "c900a100-48b4-574f-a0ff-f204f2b03339", "version": 3, "state": "DRAFT"} |
| main/07_old_confirmation_after_revision | A | "Отдельная отрицательная API-проверка"; DRAFT | {"status": 409, "body": {"error": "Подтверждение недоступно"}} |
| main/08_FINAL_publish_preview | A | {"действие": "publish", "текст": "Ищу человека, который покажет основы пайки. Время занятия согласуем отдельно."}; DRAFT | {"action": "publish", "text": "Ищу человека, который покажет основы пайки. Время занятия согласуем отдельно.", "audience": ["2200bac5c957d8e7a3a61057ee2a655db59d6aed3a220e8a0311bffeec9d0395"], "version": 3} |
| main/10_published_C | C | "Ищу человека, который покажет основы пайки. Время занятия согласуем отдельно."; PUBLISHED | {"status": 200, "id": "c900a100-48b4-574f-a0ff-f204f2b03339", "text": "Ищу человека, который покажет основы пайки. Время занятия согласуем отдельно.", "state": "PUBLISHED", "version": 4} |
| main/11_B_denied | B | "Список обращений пуст"; PUBLISHED | {"feed": {"items": [], "completed_owned": 0}, "get_status": 404, "get_body": {"error": "Обращение недоступно"}} |

PASS: initial_preview_B_city
PASS: 02_before_publish_B_private
PASS: 02_before_publish_C_private
PASS: unconfirmed_transition_fields_locked
PASS: server_cancel_before_fields_editable
PASS: two_tabs_edit_wins_stale_click_409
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
| text_only_probe/04_SEPARATE_HTTP_OLD_CHALLENGE_PROBE | A | "Отдельный API-пробник, не обычное действие UI"; DRAFT | {"status": 409, "receipt": {"error": "Подтверждение недоступно"}, "text": "Ищу человека, который покажет основы пайки. Встреча нужна вечером.\nГород: Туле."} |

PASS: initial_preview_B_city
PASS: 02_before_publish_B_private
PASS: 02_before_publish_C_private
PASS: server_cancel_before_fields_editable
PASS: old_UI_confirmation_hidden
PASS: old_server_confirmation_rejected_after_local_text_only_probe
PASS: 05_old_permission_denied_B_private
PASS: 05_old_permission_denied_C_private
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
| audience_only_probe/04_SEPARATE_HTTP_OLD_CHALLENGE_PROBE | A | "Отдельный API-пробник, не обычное действие UI"; DRAFT | {"status": 409, "receipt": {"error": "Подтверждение недоступно"}, "text": "Ищу человека, который покажет основы пайки. Встреча нужна вечером.\nГород: Туле."} |

PASS: initial_preview_B_city
PASS: 02_before_publish_B_private
PASS: 02_before_publish_C_private
PASS: server_cancel_before_fields_editable
PASS: old_UI_confirmation_hidden
PASS: old_server_confirmation_rejected_after_local_audience_only_probe
PASS: 05_old_permission_denied_B_private
PASS: 05_old_permission_denied_C_private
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

Полные ответы, роль-коды и точное сравнение text: main/report.json. Служебные поля отдельно: snapshots.service_fields_separate. Имена получателей UI не показывает, только их коды; в main проверяется точное совпадение с кодом C (В).
Независимый вердикт DeepSeek: NOT EXECUTED; срез подготовлен для передачи, прямого канала DeepSeek нет.
