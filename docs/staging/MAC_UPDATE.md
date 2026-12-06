# Mac: ручное обновление опубликованного private staging

Только `RomanMaloev/blago-staging`. Проверенный runtime source `fd82ea4806f6ae76532a4fcb0b8d4f09c3a60634`; agent base `3596fc67da794b8f5e550bd2ef5de08e2c64538e`.
[Build/browser/iframe CI47651645418](https://github.com/xBLAGO/space/actions/runs/47651645418).
[Regression/Docker CI47651645403](https://github.com/xBLAGO/space/actions/runs/47651645403).

**Контейнер пересоберётся. Эфемерная тестовая БД может исчезнуть вместе с аккаунтами.** В этом случае вход в прежний аккаунт нельзя объявлять пройденным; создать новый вымышленный аккаунт с прежним тестовым приглашением. Оно осталось в старом локальном publication-receipt.json; не пересылать его целиком. Миграция или сохранение production/пользовательской БД не выполняется.

Ввести только загрузочный HF token с write-доступом к этому Space. Ввод скрытый. Модельный token, Secrets, variables и приглашение обновитель не изменяет и не запрашивает. Точный ожидаемый HF commit закреплён в команде; если он отличается — остановка, не удалять Space/файлы и не подменять SHA вслепую.

```sh
(
  set -eu
  umask 077
  BLAGO_STAGING_SOURCE='fd82ea4806f6ae76532a4fcb0b8d4f09c3a60634'
  BLAGO_STAGING_RUN='47651645418'
  BLAGO_STAGING_WORKDIR='/Users/roman/Library/Application Support/BLAGO/staging-cookie-fd82ea4-01'
  mkdir -p '/Users/roman/Library/Application Support/BLAGO'
  mkdir "$BLAGO_STAGING_WORKDIR"
  /usr/local/bin/gh run download "$BLAGO_STAGING_RUN" --repo xBLAGO/space \
    --name blago-staging-package --dir "$BLAGO_STAGING_WORKDIR/artifact"
  /Library/Frameworks/Python.framework/Versions/3.12/bin/python3 -m venv "$BLAGO_STAGING_WORKDIR/venv"
  "$BLAGO_STAGING_WORKDIR/venv/bin/python" -m pip install --quiet 'huggingface_hub==2.2.0'
  mkdir "$BLAGO_STAGING_WORKDIR/context"
  "$BLAGO_STAGING_WORKDIR/venv/bin/python" -I -c '
import hashlib,sys,tarfile
from pathlib import Path
p=Path(sys.argv[1])
expected={"staging-source.tar.gz":"68d181ea993e40a4bebcb8f9332efcfdaea86053815c1f3a9861a739fc28ed79","build-evidence.json":"33824dea97645de605004297c0ba1ba8e306e7e125ee845556569a49022bff5d","staging_publish.py":"a7f02e44ba0cd7100b52fab5480f9027856fce3206c73702458d5092cbb76be9"}
for name,digest in expected.items():
    if hashlib.sha256((p/name).read_bytes()).hexdigest()!=digest:raise SystemExit("Artifact checksum mismatch: "+name)
with tarfile.open(p/"staging-source.tar.gz") as archive:archive.extractall(sys.argv[2],filter="data")
' "$BLAGO_STAGING_WORKDIR/artifact" "$BLAGO_STAGING_WORKDIR/context"
  HF_ENDPOINT=https://huggingface.co "$BLAGO_STAGING_WORKDIR/venv/bin/python" -I "$BLAGO_STAGING_WORKDIR/artifact/staging_publish.py" \
    --bundle "$BLAGO_STAGING_WORKDIR/context" --source "$BLAGO_STAGING_SOURCE" \
    --ci-run "$BLAGO_STAGING_RUN" --build-evidence "$BLAGO_STAGING_WORKDIR/artifact/build-evidence.json" \
    --receipt "$BLAGO_STAGING_WORKDIR/publication-receipt.json" --publish-private-staging \
    --update-from-hf-commit d41489ba8eaacf71f1f82594d01520a0e0f6c503
  "$BLAGO_STAGING_WORKDIR/venv/bin/python" -I -c '
import json,sys
r=json.load(open(sys.argv[1]))
print("Private Space:",r["url"])
print("Source SHA:",r["source_sha"])
print("HF commit:",r["hf_commit"])
print("Secrets:",r["secrets"])
' "$BLAGO_STAGING_WORKDIR/publication-receipt.json"
)
```

После команды открыть https://huggingface.co/spaces/RomanMaloev/blago-staging в обычном Chrome, не менять настройки приватности. Дождаться RUNNING и нового source SHA. Вход → me200 JSON; обновление страницы → остаётся чат; выход → me401 JSON. Не присылать HAR, Cookie, Set-Cookie, Request Payload, пароль или приглашение. Достаточны путь, статус, Content-Type и наличие перенаправления.

Затем три живые проверки по [runbook](IFRAME_SESSION_FIX.md): содержательный Qwen-ответ; факт A и точная исходная реплика после нового входа без удаления истории; отсутствие факта у B в отдельном браузерном контексте. Все остаются NOT EXECUTED до наблюдения. При ошибке после code upload не повторять старую команду: её CAS намеренно больше не совпадёт. Сообщить этап и ошибку без секретов. Ничего платного не покупать.
