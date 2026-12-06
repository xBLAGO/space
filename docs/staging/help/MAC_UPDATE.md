# Mac: ручное включение Help в приватном synthetic staging

Space RomanMaloev/blago-staging. Source **ce3b997fe6cf62dc4d346379f8583088a2491336**.
[Build47695862251](https://github.com/xBLAGO/space/actions/runs/47695862251) и [Tests47695862123](https://github.com/xBLAGO/space/actions/runs/47695862123) SUCCESS,580 tests.

**Создаётся отдельная новая пустая тестовая БД Help. Прежние тестовые аккаунты/память не импортируются.** После включения заново зарегистрировать только вымышленные A/Б/В с прежним приглашением из прежнего private receipt. Модельный Secret и приглашение updater не меняет. Существующая БД не мигрируется/не удаляется. Не использовать реальные данные. `/tmp` остаётся эфемерным; контейнерное обновление может потерять synthetic state. Не отключать флаг, чтобы «вернуть старую память»: защита блокирует скрытую смену lineage.

Только scoped upload token этого Space, скрытый ввод. Отдельные параметры явно включают биографию и Help, оба OFF по умолчанию. Guard закреплён за HF commit47184eeebcac0dd7b7203303c3e089a64a741303/source a29186f. При несовпадении не подменять SHA и не удалять Space; сначала новая read-only проверка. Ничего платного не покупать. Codex этот блок не выполняет.

```sh
(
  set -eu
  umask 077
  BLAGO_STAGING_SOURCE='ce3b997fe6cf62dc4d346379f8583088a2491336'
  BLAGO_STAGING_RUN='47695862251'
  BLAGO_STAGING_WORKDIR='/Users/roman/Library/Application Support/BLAGO/staging-help-ce3b997-01'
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
expected={"staging-source.tar.gz":"6ab5ac90d80439aa20eab0bbdfd2673c6c4ebbd6ce5c0dd0e5dbc2438c2709f2","build-evidence.json":"30abb3536b191bce45847a71e448a2748dc9b769bd0f1de265b0e683e7ff8429","staging_publish.py":"7c072ac74623de37200bcb7859c5c1bfecdd06d8f44a8cd32b31ffb384400976"}
for name,digest in expected.items():
    if hashlib.sha256((p/name).read_bytes()).hexdigest()!=digest:raise SystemExit("Artifact checksum mismatch: "+name)
with tarfile.open(p/"staging-source.tar.gz") as archive:archive.extractall(sys.argv[2],filter="data")
' "$BLAGO_STAGING_WORKDIR/artifact" "$BLAGO_STAGING_WORKDIR/context"
  HF_ENDPOINT=https://huggingface.co "$BLAGO_STAGING_WORKDIR/venv/bin/python" -I "$BLAGO_STAGING_WORKDIR/artifact/staging_publish.py" \
    --bundle "$BLAGO_STAGING_WORKDIR/context" --source "$BLAGO_STAGING_SOURCE" \
    --ci-run "$BLAGO_STAGING_RUN" --build-evidence "$BLAGO_STAGING_WORKDIR/artifact/build-evidence.json" \
    --receipt "$BLAGO_STAGING_WORKDIR/publication-receipt.json" --publish-private-staging \
    --update-from-hf-commit 47184eeebcac0dd7b7203303c3e089a64a741303 --enable-biography-synthetic --enable-help-synthetic
  "$BLAGO_STAGING_WORKDIR/venv/bin/python" -I -c '
import json,sys
r=json.load(open(sys.argv[1]))
print("Private Space:",r["url"])
print("Source SHA:",r["source_sha"])
print("HF commit:",r["hf_commit"])
print("Secrets:",r["secrets"])
print("Help mode:",r["help"])
' "$BLAGO_STAGING_WORKDIR/publication-receipt.json"
)
```

Дождаться RUNNING и видимого нового source SHA. Создать три вымышленных аккаунта в отдельных браузерных контекстах; каждому нужен обычный HF доступ к приватному Space. Секреты/пароли/приглашение/cookies в чат не передавать.

A заново сообщает город в своём чате и проверяет «Память» (можно использовать явный выбор города в биографическом черновике). Открыть «Взаимопомощь» у Б, получить его собственный код аудитории. У A отправить целевую реплику из [REPORT.md](REPORT.md), открыть черновик, изменить текст при необходимости, указать только код Б. Город включается только собственным флажком; для проверки приватного города оставить его выключенным. Сохранить private DRAFT, проверить его отсутствие у Б/В, подготовить публикацию, проверить точный preview и подтвердить. Далее Б предлагает помощь → А принимает → оба отдельно подтверждают. Повторный клик не создаёт вторую просьбу.

После upload или изменения Variable новая старая CAS-команда намеренно не повторяется. При частичном сбое сообщить этап без секретов, не удалять state/Space и не запускать старые пакеты вслепую. Actual HF/current Chrome и Qwen остаются NOT EXECUTED до этого ручного прогона; live provider error отделяется от Help commit/visibility.
