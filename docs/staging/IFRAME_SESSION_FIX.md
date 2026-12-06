# HF iframe session: scoped CHIPS fix

Base staging runtime: `570b38a0bd9dba6f789111f6612295b1583def8e`.
Observed HF commit before update: `d41489ba8eaacf71f1f82594d01520a0e0f6c503`.
User-observed failure: register 200 JSON → Chrome rejects SameSite=Lax in HF iframe → me without session 401 JSON. This is a user observation, not an independently captured browser trace.

## Change and scope

Only `tools/staging_web.py:Handler._cookie` changes cookie generation. Exact origin `https://romanmaloev-blago-staging.hf.space` AND staging provider `hf` are required. The launcher already checks exact SPACE_ID, model, synthetic approval and dedicated token. All other modes delegate to the unchanged canonical Web handler.

Set: `blago_session=<private>; Path=/; HttpOnly; Secure; SameSite=None; Partitioned; Max-Age=604800`.
Clear: same host/path/attributes/partition, empty value, Max-Age=0. No Domain attribute. No cookie/token values in evidence.
The canonical logout invalidates the server session before sending deletion. Existing binding cookie generation also inherits these flags in this exact mode. A prior unpartitioned cookie in another top-level partition is not migrated; tests use the same HF top-level page. Cross-top-level session portability is not promised.

Exact Origin, Sec-Fetch-Site and CSRF verification are unchanged. SameSite=None alone is not treated as CSRF protection. No CORS wildcard, credentials workaround, disabled privacy setting or production cookie change.

References: [CHIPS proposal](https://github.com/privacycg/CHIPS/blob/main/README.md), [Google cookie attributes](https://privacysandbox.google.com/cookies/basics/cookie-attributes).

## Test layers and honest boundaries

1. Unit: issuance/deletion attributes, scope fallback, exact Origin rejection, update CAS/owner/privacy and no Secrets mutation.
2. Existing Docker/HTTP/browser regression: localhost synthetic mode retains Lax.
3. `python -m tools.staging_cookie_check --chrome /path/to/google-chrome --output /new/path`: actual Chrome with a fresh test profile and third-party-cookie restriction test flag. Real WebApp/Handler and disposable SQLite. HTTPS browser origins (HF-shaped outer page + iframe) are fulfilled exclusively from a loopback server. This is routed local transport, not real TLS/HF or the owner's Chrome profile. The legacy Lax control must reproduce register200/me401; fixed mode must pass register200/me200, reload, logout401 and ordinary UI login200. Missing CSRF must return403; session cookie must be HttpOnly and absent after logout. Evidence includes only method/path/status/type/redirect, no bodies or cookie values. No live model call.
4. Actual HF, ordinary Chrome/current user privacy: NOT EXECUTED until manual update. No available browser-control connection to the user's authenticated HF session; standalone automation must not borrow its credentials.

## Manual update safety and data warning

Run the new pinned Mac command only. Update flag is tied to exact observed HF commit and the previous STAGING_BUILD manifest SHA256 `71ef4f315092d8c9f5837ea9196f1c7fd51ee0d42a17e28065b94341dd0efe8c`. Unexpected owner/name/privacy/sdk, manifest, file set, commit or paid hardware fail closed. Upload uses parent_commit CAS; rechecks identity/commit before and after upload. Secrets and variables are neither changed nor re-requested. Requires only the Space write token via getpass.

**Storage is ephemeral. A container rebuild may remove the current fictional account, history and memory.** Preserving those accounts across an image replacement is outside this package; no production DB, backup import, volume or data migration is introduced. If the previous test account disappears, record this explicitly and register a new fictional account using the existing test invitation. This is not a successful preservation test for the old account. Do not copy production data or reset recovery guards to recover a test account.

No automatic HF upload, pause, restart, purchase or merge. After a successful manual upload, check visible source SHA and instance_id. Build success is separate from authentication and live inference.

## Required manual acceptance after update

In ordinary Chrome with unchanged privacy settings, open the HF Space page (embedded app), log in to the existing test account if it survived, verify me200 JSON; reload and remain in chat; logout and verify me401 JSON. Record only path/status/content-type/redirect, not HAR/payload/headers/cookies. If account was lost, log the limitation separately before testing a fresh synthetic account.

Then use two separate browser contexts/accounts A and B. A gives a fictional fact with permission to remember it, receives a substantive Qwen/Qwen3-14B answer, then re-logs in without deleting history and asks for the fact and its source. Verify the source is the original assertion. B must not obtain A's fact. Clear-history deletes provenance and must yield UNKNOWN rather than a fabricated quote. Provider unavailable/incomplete/402/403/429 are reported separately from cookie/build results. All three live checks remain NOT EXECUTED until observed.

Rollback: do not auto-downgrade/redeploy. Stop testing, retain nonsecret evidence and prepare a separately pinned source update. A previous Lax image restores the known iframe failure; it cannot recover ephemeral data. Never replay a stale update command after the HF head has changed.

## Final evidence

Tested runtime source `fd82ea4806f6ae76532a4fcb0b8d4f09c3a60634`. [Build47651645418](https://github.com/xBLAGO/space/actions/runs/47651645418) SUCCESS (Docker, SQLite, HTTP, localhost browser and HTTPS iframe lab). [Tests47651645403](https://github.com/xBLAGO/space/actions/runs/47651645403) SUCCESS (558 tests, immutable manifest, Docker/G09/recovery). Local guard tests13/13 PASS; no local application DB was opened with unsafe Mac SQLite. [Cookie metadata evidence](cookie-evidence/cookie-result.json), [screenshot](cookie-evidence/iframe-cookie.png), [package evidence](cookie-evidence/readiness.json), [manual command](MAC_UPDATE.md). Screenshot contains only a fictional profile, not cookie values or credentials.

Earlier source3dcb554 passed558 unit tests and iframe lab, but full CI47651314904 failed at source manifest drift after harness/test additions. That manifest was refreshed without changing schema/migration checksums; no check was disabled. The earlier package is superseded and not recommended for upload.

GO for manual synthetic staging update and further isolated testing only. Actual ordinary-Chrome/HF acceptance and all three live-model checks remain NOT EXECUTED; real-user/production pilot NO-GO. A docs/evidence HEAD after the tested source is not substituted as runtime.
