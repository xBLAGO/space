# Ручная первоначальная публикация на Mac — исторический пакет

Space уже опубликован. Для исправления iframe-сессии использовать [MAC_UPDATE.md](MAC_UPDATE.md); этот первоначальный блок не запускайте повторно в непустой Space.

Runtime source: `570b38a0bd9dba6f789111f6612295b1583def8e`.
Agent base: `3596fc67da794b8f5e550bd2ef5de08e2c64538e`.
[Docker/build/browser CI47641183541](https://github.com/xBLAGO/space/actions/runs/47641183541) SUCCESS;
[regression/Docker47641183637](https://github.com/xBLAGO/space/actions/runs/47641183637) SUCCESS,554 tests.
CI image `sha256:3a7e148f3d8ad0eb661c2ac09b5f6aaef6a61d93f83025c41cba02fe0021b3ab`.
Цель: **RomanMaloev/blago-staging**, https://huggingface.co/spaces/RomanMaloev/blago-staging.
Space уже создан пользователем; read-only проверка 2026-12-06 подтвердила owner/id, Private, Docker и пустой шаблон. Повторно создавать его не нужно. Перед каждой фазой записи uploader проверит owner/name/private/sdk с введённым вами токеном; чужой адрес или публичный Space будут отвергнуты. Hardware только CPU Basic без покупки. Volumes/старую БД/webhook не добавлять.

Выполнить один блок в приложении «Терминал». На этом Mac gh и Python3.12 уже обнаружены. Docker локально не требуется. Новый venv нужен только uploader; локальная SQLite для приложения не используется.

```sh
(
  set -eu
  umask 077
  BLAGO_STAGING_SOURCE='570b38a0bd9dba6f789111f6612295b1583def8e'
  BLAGO_STAGING_RUN='47641183541'
  BLAGO_STAGING_WORKDIR='/Users/roman/Library/Application Support/BLAGO/staging-personal-570b38a-01'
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
expected={"staging-source.tar.gz":"36ae05a88b52f9cd07cf1371686252d045ab6fb32bb3ab6bc0579e849af0db31","build-evidence.json":"48e628af3b89901ce106641ff001d606bbe11fce2300474dc87715bd6d1c6746","staging_publish.py":"cff3b2fa5b0a6a542ef84b990cc776fbb29d5f9d6f25a1cc8b0033286c35fe1a"}
for name,digest in expected.items():
    if hashlib.sha256((p/name).read_bytes()).hexdigest()!=digest:raise SystemExit("Artifact checksum mismatch: "+name)
with tarfile.open(p/"staging-source.tar.gz") as archive:archive.extractall(sys.argv[2],filter="data")
' "$BLAGO_STAGING_WORKDIR/artifact" "$BLAGO_STAGING_WORKDIR/context"
  HF_ENDPOINT=https://huggingface.co "$BLAGO_STAGING_WORKDIR/venv/bin/python" -I "$BLAGO_STAGING_WORKDIR/artifact/staging_publish.py" \
    --bundle "$BLAGO_STAGING_WORKDIR/context" --source "$BLAGO_STAGING_SOURCE" \
    --ci-run "$BLAGO_STAGING_RUN" --build-evidence "$BLAGO_STAGING_WORKDIR/artifact/build-evidence.json" \
    --receipt "$BLAGO_STAGING_WORKDIR/publication-receipt.json" --publish-private-staging
  "$BLAGO_STAGING_WORKDIR/venv/bin/python" -I -c '
import json,sys
r=json.load(open(sys.argv[1]))
print("Private Space:",r["url"])
print("Source SHA:",r["source_sha"])
print("HF commit:",r["hf_commit"])
print("Тестовое приглашение (не пересылай receipt целиком):",r["test_invitation"])
' "$BLAGO_STAGING_WORKDIR/publication-receipt.json"
)
```

Два скрытых запроса: первый — write token только этого Space, второй — отдельный Inference Providers token. Второй сохраняется в Secret **BLAGO_TEST_HF_TOKEN** и передаётся HF в runtime environment приложения; первый в контейнер не передаётся. Приглашение создаётся случайно, хранится в Secret **BLAGO_STAGING_INVITE** и private receipt0600. Локально оба HF-токена не записываются в файлы/argv/environment shell; существуют в памяти uploader до выхода. Не присылать их или receipt целиком в чат.

При уже существующем рабочем каталоге ничего не удалять: для новой попытки изменить только окончание `-01` на `-02`. Если ошибка произошла **после upload кода**, не повторять uploader/не удалять Space вслепую: сообщить последний этап без секретов, чтобы выполнить точечную проверенную донастройку. Повторный запуск в непустой Space специально отвергается.

После успешной команды сообщить «загрузил», можно указать HF commit. До проверки RUNNING, видимого SHA и живых сценариев ссылка не считается принятой. Страница Space требует HF-доступа владельца/сотрудника. Если встроенный iframe мешает cookie, проверять поддержанный HF top-level app flow, не ослабляя SameSite/CSRF. При требовании подписки/платного hardware остановиться, ничего не покупать.

После ручной публикации проверяются через Web: содержательный ответ Qwen для А (не greeting-шаблон); сохранённый вымышленный факт/его исходная реплика в новой авторизованной сессии А; отсутствие факта у Б в независимом browser context. Ошибка провайдера отделяется от сборки/серверного health. Все три пока NOT EXECUTED; scripted screenshot не считается live evidence.
