# Ручное обновление биографии на Mac

Space: https://huggingface.co/spaces/RomanMaloev/blago-staging (Private/Docker/CPU Basic). Runtime source **a29186fb919376a851f8b507ba84ece8e17caa12**. [Build47683894268](https://github.com/xBLAGO/space/actions/runs/47683894268), [Tests47683894289](https://github.com/xBLAGO/space/actions/runs/47683894289) SUCCESS.

Ввести только scoped write token этого Space, скрыто. Secret модели и приглашение не меняются. Отдельный параметр явно включает Variable BLAGO_STAGING_BIOGRAPHY=synthetic-only, по умолчанию новая функция OFF. Проверяются точный предыдущий HF HEAD/manifest, owner/name/private/sdk, files и CPU Basic; parent_commit CAS.

**Пересборка может удалить эфемерные синтетические аккаунты и историю.** При необходимости создать новый вымышленный аккаунт с прежним приглашением из прежнего private receipt. Реальные данные не подключать. Никаких платежей/покупки hardware. Этот блок предназначен для ручного запуска Романом; Codex его не выполняет.

```sh
(
  set -eu
  umask 077
  BLAGO_STAGING_SOURCE='a29186fb919376a851f8b507ba84ece8e17caa12'
  BLAGO_STAGING_RUN='47683894268'
  BLAGO_STAGING_WORKDIR='/Users/roman/Library/Application Support/BLAGO/staging-biography-partial-a29186f-01'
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
expected={"staging-source.tar.gz":"5da08d5869fad063168bd4a2e392684833ba917be02b9c5e99ba081eefe8f4dc","build-evidence.json":"986de68c01a73b51706ae55422e17536b6162362de871b0fb6566baa44fbbfc7","staging_publish.py":"4937016121f289efad92fd40d54a582a80ae2a6a71648b903a8bceebd4a7d92c"}
for name,digest in expected.items():
    if hashlib.sha256((p/name).read_bytes()).hexdigest()!=digest:raise SystemExit("Artifact checksum mismatch: "+name)
with tarfile.open(p/"staging-source.tar.gz") as archive:archive.extractall(sys.argv[2],filter="data")
' "$BLAGO_STAGING_WORKDIR/artifact" "$BLAGO_STAGING_WORKDIR/context"
  HF_ENDPOINT=https://huggingface.co "$BLAGO_STAGING_WORKDIR/venv/bin/python" -I "$BLAGO_STAGING_WORKDIR/artifact/staging_publish.py" \
    --bundle "$BLAGO_STAGING_WORKDIR/context" --source "$BLAGO_STAGING_SOURCE" \
    --ci-run "$BLAGO_STAGING_RUN" --build-evidence "$BLAGO_STAGING_WORKDIR/artifact/build-evidence.json" \
    --receipt "$BLAGO_STAGING_WORKDIR/publication-receipt.json" --publish-private-staging \
    --update-from-hf-commit 66435b7baf09a0f338902dd5dceee96c42a56412 --enable-biography-synthetic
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

После команды дождаться RUNNING и видимого нового source SHA. Если HF HEAD изменился, uploader остановится: не подменять SHA и не удалять Space; выполнить новую read-only проверку. После частичного upload не повторять старую CAS-команду вслепую. Ошибку сообщать без токена/пароля/приглашения/cookies.

В обычном Chrome открыть HF страницу и войти. В чате отправить синтетическую реплику из [REPORT.md](REPORT.md). Проверить черновик, выбрать город и умение, оставить возраст неотмеченным, нажать подтверждение. «Память» → logout/login → те же выбранные факты. Спросить «Откуда ты знаешь, где я живу?» — точная фраза «я живу в Туле». В отдельном контексте B — нет этих фактов в профиле/Памяти и ответе. Отдельно проверить «Не запоминай». До этого ручного прогона actual HF/live Qwen остаются NOT EXECUTED.

Обновлённый пакет сохраняет известные факты при незнакомом фрагменте. Для проверки заменить в реплике «Могу научить паять» на «Могу поделиться этими знаниями с кем угодно»: выбрать город, пропустить возраст и неизвестную часть. Подробности и второй независимый вариант — [PARTIAL_EXTRACTION.md](PARTIAL_EXTRACTION.md).
