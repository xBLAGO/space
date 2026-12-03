# Ручная публикация на Mac — проверенный пакет

Runtime source: `288f0c2c4ca43a20d50ab522ed06ca920c079b9f`.
Agent base: `3596fc67da794b8f5e550bd2ef5de08e2c64538e`.
[Docker/build/browser CI46844647716](https://github.com/xBLAGO/space/actions/runs/46844647716) SUCCESS;
[regression/Docker46844647862](https://github.com/xBLAGO/space/actions/runs/46844647862) SUCCESS,552 tests.
CI image `sha256:0c7e6b28c356ee7e7bb0db27aae139789a2855d2a294d18c560e43e4463c721f`.
Пакет15585642504, archive digest `sha256:32f3d9aab0e775a6fa194940a713059bdaf1228088921282e9b3a8b056b861df`, срок хранения до2027-03-02.

Сначала [создать Space](https://huggingface.co/new-space), если его ещё нет:
Owner **xBLAGO**, name **blago-staging**, SDK **Docker / Blank**, visibility **Private**.
Hardware **CPU Basic** только без покупки; при требовании подписки/оплаты — остановиться и сообщить.
Volumes/старую БД/webhook не добавлять. Репозиторий должен содержать только README/.gitattributes, без прежнего Dockerfile.

Выполнить один блок в приложении «Терминал». На этом Mac gh и Python3.12 уже обнаружены. Docker локально не требуется. Новый venv нужен только uploader; локальная SQLite для приложения не используется.

```sh
(
  set -eu
  umask 077
  BLAGO_STAGING_SOURCE='288f0c2c4ca43a20d50ab522ed06ca920c079b9f'
  BLAGO_STAGING_RUN='46844647716'
  BLAGO_STAGING_WORKDIR='/Users/roman/Library/Application Support/BLAGO/staging-288f0c2-01'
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
expected={"staging-source.tar.gz":"28d193bd09a17cb106c96c5e92fdaffb444851396279950a9918f78949b64522","build-evidence.json":"56628bf682d09e9b9a93e42b0586e7a301a6e762ec3349a830d2aed105ad63d8","staging_publish.py":"7a68cbbc0058bbebbde29f793daa1c5ec5ace973a653856099a5a6bce87f033d"}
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
