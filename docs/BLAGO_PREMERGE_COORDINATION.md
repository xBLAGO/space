# P0 — решение по #40 и граф кандидата

**Решение: merge в main — NO-GO. Deployment — NO-GO.**
GO только для изолированного review/development. Эта ветка содержит документацию
на exact main3c218dc5757879c26b3aec520af3636b2d702715. Никаких merge, dispatch,
HF/Telegram/config/secrets/DB операций или новых подсистем.

Полный snapshot refs и ancestry: [BRANCH_GRAPH.md](release-coordination/BRANCH_GRAPH.md),
[branch-graph.json](release-coordination/branch-graph.json). Наблюдения GitHub
отдельно от подтверждений владельца: [github-observations.json](release-coordination/github-observations.json).
Машинное решение: [gates.json](release-coordination/gates.json).
Точное время read-only snapshot записано в JSON; перед реальным merge повторить.

## Текущие main / #40 / обязательный check

- Main: 3c218dc5757879c26b3aec520af3636b2d702715.
- #40 base: тот же main; HEAD5ff156dd1c68195162d32e52c0df6f6778c7f96d, Draft.
- Required main context: **Release guard / baseline**, app_id15368/GitHub Actions,
  strict=true. На exact HEAD #40 два completed/success:
  [44390742657](https://github.com/xBLAGO/space/actions/runs/44390742657),
  [44390729688](https://github.com/xBLAGO/space/actions/runs/44390729688).
  Это актуально прочитанный результат прежних запусков на неизменном HEAD,
  не новый прогон/dispatch и не разрешение публикации.
- PR #40 reviews=[] и comments=[]; отдельное одобрение current HEAD отсутствует.

## Отдельное ревью удаления HF upload

[HF_UPLOAD_REMOVAL_REVIEW.md](release-coordination/HF_UPLOAD_REMOVAL_REVIEW.md)
фиксирует static diff-review exact main→#40. Старый push/main publisher, установка
HF client, HF_TOKEN/HF_SPACE_REPO и upload_folder удаляются. Новая definition
имеет только workflow_dispatch и подготавливает исходники/metadata intent.
src, Dockerfile, pyproject/dependencies и deployment application files совпадают.

Это **техническое заключение Codex**, не независимый review владельца.
Нужен отдельный reviewer на exact HEAD; общая фраза доверия или зелёный CI не
заменяет подтверждение настроек и удалённого publisher. Current code check PASS,
human approval NOT EXECUTED.

## BOOTSTRAP: наблюдение / подтверждение / действие

Чеклист из docs/release100/BOOTSTRAP.md на exact #40 не переписывается.
Он сопоставлен со свежими API ниже; настройки не менялись.

| Пункт | Наблюдаемый статус и источник | Подтверждение владельца | Оставшееся действие / точный экран |
|---|---|---|---|
| 1. Baseline, runs, ответственный stop | SHA и refs зафиксированы; running HF revision здесь не переаттестована | UNKNOWN: ответственный не назван | Перед окном merge повторить refs/runs; назвать stop-оператора; не трогать DB |
| 2. Старый workflow отключён | PASS: ID383106331/state disabled_manually | UNKNOWN отдельно от API | Actions → Deploy Hugging Face Space → меню; оставить disabled на весь первый merge |
| 2. Старых upload runs нет | PASS: получены все39/39, active=[] | UNKNOWN отдельно от API | [Actions workflow](https://github.com/xBLAGO/space/actions/workflows/huggingface-space.yml); снова проверить queued/in-progress/waiting прямо перед merge |
| 3. Credentials недоступны недоверенным refs | UNKNOWN; значения секретов не читались/не запрашивались | UNKNOWN | Settings → Secrets and variables → Actions; org Settings → Secrets and variables → Actions. Владелец подтверждает scope/доступ без значений |
| 4. Environment production-release | FAIL: GET404; доступный environments list содержит только environment main | UNKNOWN | [Settings → Environments](https://github.com/xBLAGO/space/settings/environments): создать/проверить точное production-release |
| 4. Review/no self-review/no admin bypass/main-only | FAIL/NOT PROVEN для требуемого environment. У другого environment main can_admins_bypass=true, reviewer rule отсутствует | UNKNOWN | production-release → required independent reviewers, prevent self-review, no admin bypass; selected **branch** main, без wildcard/tag rules; подтвердить поддержку планом |
| 5. Main protection | PARTIAL: strict required check, review count1, enforce_admins=true, force/delete=false; stale dismissal=false, last-push=false, code-owner=false | UNKNOWN: достаточность политики не утверждена | [Settings → Branches](https://github.com/xBLAGO/space/settings/branches) / Rules: решить stale/last-push protections и review workflow/tools/release policy через существующего доверенного reviewer/CODEOWNERS |
| 6. Immutable preparation tags | PARTIAL: active ruleset27584393, update/deletion/non_fast_forward, bypass=[] | UNKNOWN: coverage/доверенные создатели/внешние hooks | [Ruleset27584393](https://github.com/xBLAGO/space/rules/27584393): include refs/tags/release-preparations/**/*; подтвердить, что покрывает именно release-preparations/<SHA>, и определить разрешённых создателей; никакого тестового tag здесь |
| 7. Preparation выключена | Repo variable отсутствует (variables=[]); org variable403. Эффективное inherited value UNKNOWN; code default OFF | UNKNOWN | [Actions variables](https://github.com/xBLAGO/space/settings/variables/actions), org variables и production-release variables: явно подтвердить отсутствует/false; не включать |
| 8. Exact HEAD approval и human diff-review | FAIL: reviews=[]; static check — отдельный файл | UNKNOWN | #40 Files changed/Review changes; независимое одобрение точного SHA и отдельное разрешение merge |
| Нет downstream deploy на metadata tags | UNKNOWN; external integrations не owner-attested | UNKNOWN | Settings → Webhooks / Integrations и HF integrations проверяет владелец, без раскрытия токенов |

Owner confirmations в evidence — пустой список. Запрошены отдельно. Ответа нет;
ни один UNKNOWN не повышен на PASS и ни один API observation не подписан за владельца.

## Что входит в предлагаемый нефинансовый source candidate

**Объединённый release candidate пока не создавался и не тестировался.**
Это решение о составе, а не утверждение, что совместный #40+#57 уже готов.

1. Отдельная обязательная защита выпуска: **#40**. Сейчас его HEAD **не ancestor #53**.
   Сначала owner bootstrap и независимый review; после разрешённого merge —
   свежий main SHA фиксируется заново. Никакого автоматического merge в этом аудите.
2. Функциональный путь, уже входящий в ancestry #53: **#2, #3, #4, #5, #6, #7,
   #9, #10, #20, #22, #23, #24, #25, #26, #41, #49, #50, #51, #52, #53**.
   Это source provenance, не список PR, которые нужно слить повторно друг за другом.
   Часть промежуточных HEAD — docs, exact runtime pins сохраняются отдельно.
3. **#19** включён на runtime d7f619a1e6a7f15564facb5e8e84b184a3f24658.
   Его поздний HEAD837b2bfd5d3db4842530d30ccf0f417bfe718737 меняет только4 docs;
   он не ancestor #53, и current base #20 не ancestor его head. Согласовать
   documentation/gate overlays, не подменять runtime поздним docs HEAD.
4. Следующий выбранный исправляющий patch — **#57**, проверенный runtime
   3bc4a8c2a2e40a43f98344cc34d300107d20c527 на базе exact #53 HEAD.
   Это исправляет polling; оно не перенесено в main/HF. При новой интеграции
   сверить final PR HEAD, исключая подмену runtime documentation-коммитом.
5. **#56** — только документационный проект контракта для **issue55**. Нет parser,
   preference persistence, A2UI или новых API. Не активировать как реализованный
   transport. P2 после согласования; P3 после Web-приёмки.

При переносе source chain на post-#40 main отдельно обновить и квалифицировать
release baseline/config/schema/migration manifest для нового приложения.
Нельзя считать guard baseline старого main применимым к новым схемам автоматически.
Нужна новая изолированная integration branch, manifests и полный regression/
recovery/Docker/Chrome evidence. Прямой merger нескольких зелёных PR не заменяет это.

## Что остаётся исследовательским / отдельным

- **#11–17**: Sovereign Identity, recovery/federation/Genesis; не добавлять в MVP.
- **#27, #29–32, #35–37, #39, #46**: Calculator/Asset/UEL/Capital/custody/local
  blockchain, отдельные research branches; синтетический капитал не общий фонд.
- **#42–45, #47–48**: Living Deeds/referrals/inbox/доставка, отдельный стек поверх
  экономической ветки; не переносить в текущий Help как второй lifecycle.
- **#54**: разрешённый private destination experiment, не core runtime.
  Launcher/builder жёстко привязан к runtime65eb1eb. После #57 его нельзя просто
  объявить новым deploy candidate: нужны новый reviewed source pin и CI.
- **#15–16, #18, #21, #28, #30, #34, #38** и остальные roadmap/audit материалы —
  источники требований/evidence, их документы не доказывают включение runtime.
- Ветки без открытого PR тоже перечислены в branch-graph.json, с exact commit и
  ancestry. Main остаётся прежней legacy базой; никакие перечисленные PR не merged
  этой работой.

## Последовательность и rollback

P0: закрыть owner/environment/review blockers → отдельно разрешить только #40 →
сохранить workflow disabled → проверить exact resulting main и отсутствие deploy.
Preparation variable остаётся false; source artifact не разрешает выпуск.

P1: отдельный кандидат на новой проверенной базе → точные source pins выбранного
пути и #57 → manifest/schema/recovery квалификация. Контракт #56 обсуждается
параллельно и не требует включать renderer/платежи/федерацию.

P2/P3: после соответствующего согласования, одна воспроизводимая версия,
раздельные localhost Chrome/HF iframe/Telegram/device результаты. До отдельной
эксплуатационной проверки release gates, G04/external controls и real pilot —
NO-GO; синтетический CI это не закрывает.

Откат audit/docs — обычный revert документации без изменения приложения.
Emergency stop для будущего merge: owner оставляет workflow disabled, останавливает
старые queued/running jobs, не выдаёт production creds. Не откатывать guard так,
чтобы старый push-to-HF publisher снова стал доступен; не включать старую definition.
Возврат Git не восстанавливает DB/память/полномочия. DB миграций/rollback здесь нет.

## Воспроизведение read-only проверки

~~~sh
git rev-parse origin/main
git merge-base --is-ancestor 5ff156dd1c68195162d32e52c0df6f6778c7f96d 006c655d2f5e25c5a254b756c00feb50e5b78bb3
git diff 3c218dc5757879c26b3aec520af3636b2d702715 5ff156dd1c68195162d32e52c0df6f6778c7f96d -- src Dockerfile pyproject.toml deploy
gh api repos/xBLAGO/space/branches/main/protection
gh api repos/xBLAGO/space/actions/workflows/383106331
gh api 'repos/xBLAGO/space/actions/workflows/383106331/runs?per_page=100'
gh api repos/xBLAGO/space/environments
gh api repos/xBLAGO/space/rulesets/27584393
gh api repos/xBLAGO/space/commits/5ff156dd1c68195162d32e52c0df6f6778c7f96d/check-runs
gh api repos/xBLAGO/space/pulls/40/reviews
~~~

Exit1 merge-base ожидаем: #40 ещё не ancestor #53. GitHub403/404 не скрываются и
не становятся PASS. При недоступном setting владелец использует указанный экран.
Не выполнять enable/dispatch/upload/tag/merge или читать значения secrets.
