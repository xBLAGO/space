# Точный граф открытых PR и веток

Main: 3c218dc5757879c26b3aec520af3636b2d702715; существующий #53: 006c655d2f5e25c5a254b756c00feb50e5b78bb3.
Каждый edge ниже использует текущий base SHA PR, а не запомненный source runtime.

| PR | base ref / SHA | head ref / SHA | Head в ancestry #53 | Base ancestor head | Решение |
|---|---|---|---|---|---|
| #2 | main / 3c218dc5757879c26b3aec520af3636b2d702715 | feat/foundation-02-unified-app / 4bc48f2a6b23f198ca88a022e4bad0f03f709e8a | True | True | INCLUDED_SOURCE_CHAIN |
| #3 | feat/foundation-04-semantic-memory / 25dcb0fae420b27916629b1686f07f6f96e5c446 | fix/foundation-04-memory-pilot / af94ac93dde649747b1a89104000f92f75ecb7fc | True | True | INCLUDED_SOURCE_CHAIN |
| #4 | fix/foundation-04-memory-pilot / af94ac93dde649747b1a89104000f92f75ecb7fc | feat/foundation-05-identity-store / 8820d7852f0db6c4fc5101f9e281211ba7b6b074 | True | True | INCLUDED_SOURCE_CHAIN |
| #5 | feat/foundation-05-identity-store / 8820d7852f0db6c4fc5101f9e281211ba7b6b074 | feat/foundation-05-secure-identity-runtime / 8b63b8795490a11ad2b5a709b9a258033b7d6381 | True | True | INCLUDED_SOURCE_CHAIN |
| #6 | feat/foundation-05-secure-identity-runtime / 8b63b8795490a11ad2b5a709b9a258033b7d6381 | feat/foundation-05-privacy-recovery / 224ad9d2a1775a8372354af35d542f433cb8bdde | True | True | INCLUDED_SOURCE_CHAIN |
| #7 | feat/foundation-05-privacy-recovery / 224ad9d2a1775a8372354af35d542f433cb8bdde | feat/foundation-05-pilot-safety-gate / 8634e94a6dddd2b8cfff415b112f6b895eb0f4ae | True | True | INCLUDED_SOURCE_CHAIN |
| #9 | feat/foundation-05-pilot-safety-gate / 8634e94a6dddd2b8cfff415b112f6b895eb0f4ae | feat/foundation-06-human-interface-05-4 / 37be0437578125503f0a851c6ce9a86222937cdc | True | True | INCLUDED_SOURCE_CHAIN |
| #10 | feat/foundation-06-human-interface-05-4 / 37be0437578125503f0a851c6ce9a86222937cdc | feat/foundation-06-natural-intelligence / d11a2a555efe57e6818450d534655020bf47b9ca | True | True | INCLUDED_SOURCE_CHAIN |
| #11 | feat/foundation-06-natural-intelligence / d11a2a555efe57e6818450d534655020bf47b9ca | feat/foundation-07-identity-architecture / 2d6d65913d9091e7d42966532162a0d1de9d0c76 | False | True | RESEARCH_EXCLUDED |
| #12 | feat/foundation-07-identity-architecture / 2d6d65913d9091e7d42966532162a0d1de9d0c76 | feat/foundation-07-identity-core / b79cb603a58adbab1e8a5313a06393a2feb5532f | False | True | RESEARCH_EXCLUDED |
| #13 | feat/foundation-07-identity-core / b79cb603a58adbab1e8a5313a06393a2feb5532f | feat/foundation-07-identity-recovery / d96ade9375f3499ad93095b2307abd750f0a8578 | False | True | RESEARCH_EXCLUDED |
| #14 | feat/foundation-07-identity-core / b79cb603a58adbab1e8a5313a06393a2feb5532f | feat/foundation-08-genesis-protocol / 483475fd237ba3400881699c407be5b91d53dcdd | False | True | RESEARCH_EXCLUDED |
| #15 | main / 3c218dc5757879c26b3aec520af3636b2d702715 | docs/foundation-08-federation-audit / 03cdbf82ec45ee10ec45567ba60f3bfb06fbca5f | False | True | REFERENCE_DOCUMENTATION; NOT_SELECTED_RUNTIME |
| #16 | docs/foundation-08-federation-audit / 03cdbf82ec45ee10ec45567ba60f3bfb06fbca5f | docs/foundation-08-1-protocol-conformance / 0a6acd9178de8c1aaac8f3af729d896efd4eb98a | False | True | REFERENCE_DOCUMENTATION; NOT_SELECTED_RUNTIME |
| #17 | docs/foundation-08-1-protocol-conformance / 0a6acd9178de8c1aaac8f3af729d896efd4eb98a | feat/foundation-08-2-durable-lab / 44a5d52a4ac8022478a247f4e1bbd2eaea551142 | False | True | RESEARCH_EXCLUDED |
| #18 | main / 3c218dc5757879c26b3aec520af3636b2d702715 | docs/integration-audit-01 / 6f83b66db0ef8fc87a93dd0a7de70fdcecca4428 | False | True | REFERENCE_DOCUMENTATION; NOT_SELECTED_RUNTIME |
| #19 | main / 3c218dc5757879c26b3aec520af3636b2d702715 | integration/foundation-01-06-1 / 837b2bfd5d3db4842530d30ccf0f417bfe718737 | False | True | RUNTIME_INCLUDED_AT_D7F619A; LATER_DOCS_HEAD_NOT_ANCESTOR |
| #20 | integration/foundation-01-06-1 / 837b2bfd5d3db4842530d30ccf0f417bfe718737 | feat/foundation-help-01 / 417e12be82e0b381d5251e12191a25d1c10921f4 | True | False | INCLUDED_SOURCE_CHAIN |
| #21 | integration/foundation-01-06-1 / 837b2bfd5d3db4842530d30ccf0f417bfe718737 | docs/interface-audit-01 / e65a696cacc76df3a4b7f0d1b6edf3bf25e66691 | False | True | REFERENCE_DOCUMENTATION; NOT_SELECTED_RUNTIME |
| #22 | feat/foundation-help-01 / 417e12be82e0b381d5251e12191a25d1c10921f4 | feat/foundation-help-01-1 / 77c7f7f0495a7bb383b1c75c63bf5c97cb984129 | True | True | INCLUDED_SOURCE_CHAIN |
| #23 | feat/foundation-help-01-1 / 77c7f7f0495a7bb383b1c75c63bf5c97cb984129 | fix/privacy-01-2-context-fencing / 7807f5aa1c2d1818427057c6ce072ffb6166e3d3 | True | True | INCLUDED_SOURCE_CHAIN |
| #24 | fix/privacy-01-2-context-fencing / 7807f5aa1c2d1818427057c6ce072ffb6166e3d3 | feat/privacy-01-3-data-lifecycle / 80e60b4792067b9e4832a3db88e8ea3a0f031f37 | True | True | INCLUDED_SOURCE_CHAIN |
| #25 | feat/privacy-01-3-data-lifecycle / 80e60b4792067b9e4832a3db88e8ea3a0f031f37 | feat/privacy-01-4-operational-retention / 0772e5bc5919aefac2c209f4e40fe5ea790d6792 | True | True | INCLUDED_SOURCE_CHAIN |
| #26 | feat/privacy-01-4-operational-retention / 0772e5bc5919aefac2c209f4e40fe5ea790d6792 | integration/foundation-02-unified-mvp / 34ed8a6c47eb7c90f7eaa5a6807bb1eee78f97a8 | True | True | INCLUDED_SOURCE_CHAIN |
| #27 | integration/foundation-02-unified-mvp / 34ed8a6c47eb7c90f7eaa5a6807bb1eee78f97a8 | feat/collective-calculator-01 / 00c665b369acb6465f9afa795a6046c43f4107ce | False | True | RESEARCH_EXCLUDED |
| #28 | feat/collective-calculator-01 / 00c665b369acb6465f9afa795a6046c43f4107ce | docs/blago-roadmap-2026 / e049b62860a8170d17e879ce94766fc371f1decb | False | True | REFERENCE_DOCUMENTATION; NOT_SELECTED_RUNTIME |
| #29 | feat/collective-calculator-01 / 00c665b369acb6465f9afa795a6046c43f4107ce | feat/foundation-09-1-durable-registry / c3b4c5b4fd37a5e16e09b19cdbcf494183963bf5 | False | True | RESEARCH_EXCLUDED |
| #30 | feat/foundation-09-1-durable-registry / c3b4c5b4fd37a5e16e09b19cdbcf494183963bf5 | docs/universal-event-ledger-01 / 40167137904f0eeb2e04288c2256865740dbffa3 | False | True | REFERENCE_DOCUMENTATION; NOT_SELECTED_RUNTIME |
| #31 | docs/universal-event-ledger-01 / 40167137904f0eeb2e04288c2256865740dbffa3 | feat/uel-02-local-durable-ledger / aa92d96bca0ae8a07e27f8efa724131afb32ad57 | False | True | RESEARCH_EXCLUDED |
| #32 | feat/uel-02-local-durable-ledger / aa92d96bca0ae8a07e27f8efa724131afb32ad57 | feat/uel-03-checkpoint-recovery / 06b3889afa906f1ac3af8eca6130f0e6fce6cec9 | False | True | RESEARCH_EXCLUDED |
| #34 | feat/uel-03-checkpoint-recovery / 06b3889afa906f1ac3af8eca6130f0e6fce6cec9 | docs/research-publication-2026-11 / fffa5b2cd3c9c411c0e7f1c9c022de751f0dbc17 | False | True | REFERENCE_DOCUMENTATION; NOT_SELECTED_RUNTIME |
| #35 | feat/uel-03-checkpoint-recovery / 06b3889afa906f1ac3af8eca6130f0e6fce6cec9 | feat/foundation-09-collective-balance / e707a19b0b98324ffd914a28b08601237cd6aea2 | False | True | RESEARCH_EXCLUDED |
| #36 | feat/foundation-09-collective-balance / e707a19b0b98324ffd914a28b08601237cd6aea2 | feat/foundation-09-1-durable-capital / c3c6896076c9e24932ebdb0ee14e7c04065b91dd | False | True | RESEARCH_EXCLUDED |
| #37 | feat/foundation-09-1-durable-capital / c3c6896076c9e24932ebdb0ee14e7c04065b91dd | feat/foundation-09-2-capital-governance / 4706a60e7ec675ed1ae16b9c9cd551cde291cfd3 | False | True | RESEARCH_EXCLUDED |
| #38 | main / 3c218dc5757879c26b3aec520af3636b2d702715 | docs/master-integration-plan / d62b6bb24dc5604ccfa6b3da453879c264040d6a | False | True | REFERENCE_DOCUMENTATION; NOT_SELECTED_RUNTIME |
| #39 | feat/foundation-09-2-capital-governance / 4706a60e7ec675ed1ae16b9c9cd551cde291cfd3 | feat/foundation-09-3-collective-custody / f9d7353033f21b75887e0f3d1f61a9fbb740d95f | False | True | RESEARCH_EXCLUDED |
| #40 | main / 3c218dc5757879c26b3aec520af3636b2d702715 | feat/foundation-10-release-guard / 5ff156dd1c68195162d32e52c0df6f6778c7f96d | False | True | REQUIRED_SEPARATE_RELEASE_GUARD; NOT_IN_53 |
| #41 | integration/foundation-02-unified-mvp / 34ed8a6c47eb7c90f7eaa5a6807bb1eee78f97a8 | fix/agent-context-reliability / 3596fc67da794b8f5e550bd2ef5de08e2c64538e | True | True | INCLUDED_SOURCE_CHAIN |
| #42 | feat/foundation-09-collective-balance / e707a19b0b98324ffd914a28b08601237cd6aea2 | feat/living-deeds-01 / 117e90095baaf3fbae3fc7533ca10a3540c5c7ff | False | True | RESEARCH_EXCLUDED |
| #43 | feat/living-deeds-01 / 117e90095baaf3fbae3fc7533ca10a3540c5c7ff | feat/living-deeds-02 / 6cce244f5b7cada33b00c08f7e6419acafc439a8 | False | True | RESEARCH_EXCLUDED |
| #44 | feat/living-deeds-02 / 6cce244f5b7cada33b00c08f7e6419acafc439a8 | feat/living-deeds-02-1 / 2e6e5aab1a2995f6d6c157bf35029f21e834df7b | False | True | RESEARCH_EXCLUDED |
| #45 | feat/living-deeds-02-1 / 2e6e5aab1a2995f6d6c157bf35029f21e834df7b | feat/living-evidence-02-2 / 14a34b56eb35050926f55232170a064658e87963 | False | True | RESEARCH_EXCLUDED |
| #46 | feat/foundation-09-3-collective-custody / f9d7353033f21b75887e0f3d1f61a9fbb740d95f | feat/blockchain-01-local-checkpoint / d66a5f5295bc1d5b5d3e12f605a17eea9bb07976 | False | True | RESEARCH_EXCLUDED |
| #47 | feat/living-evidence-02-2 / 14a34b56eb35050926f55232170a064658e87963 | fix/living-recipient-scenario / e9b1a669155971b1bc4bd4822ecbda3a8c14befc | False | True | RESEARCH_EXCLUDED |
| #48 | fix/living-recipient-scenario / e9b1a669155971b1bc4bd4822ecbda3a8c14befc | feat/living-volunteer-help / e1ad25183e1a7acbd78fbb7d7f509b69deb1f815 | False | True | RESEARCH_EXCLUDED |
| #49 | fix/agent-context-reliability / 3596fc67da794b8f5e550bd2ef5de08e2c64538e | feat/private-agent-staging / 7721d93a56eae445573e2a40792f61b2a5c1fac5 | True | True | INCLUDED_SOURCE_CHAIN |
| #50 | feat/private-agent-staging / 7721d93a56eae445573e2a40792f61b2a5c1fac5 | feat/staging-first-biography / a6cd070f26ec5ec613b9b42277e39c41aa30d737 | True | True | INCLUDED_SOURCE_CHAIN |
| #51 | feat/staging-first-biography / a6cd070f26ec5ec613b9b42277e39c41aa30d737 | feat/staging-chat-help / 4c353b93f09901000438b39e06d97959c9e47a84 | True | True | INCLUDED_SOURCE_CHAIN |
| #52 | feat/staging-chat-help / 4c353b93f09901000438b39e06d97959c9e47a84 | audit/staging-help-consent / 65aedbf1e7abc79d73ae3c05263419bbd9503f25 | True | True | INCLUDED_SOURCE_CHAIN |
| #53 | audit/staging-help-consent / 65aedbf1e7abc79d73ae3c05263419bbd9503f25 | fix/staging-help-edit-consent / 006c655d2f5e25c5a254b756c00feb50e5b78bb3 | True | True | INCLUDED_SOURCE_CHAIN |
| #54 | fix/staging-help-edit-consent / 006c655d2f5e25c5a254b756c00feb50e5b78bb3 | prep/help53-private-space / c0b3f7db3548d29de069c91cf47136973c088c89 | False | True | DESTINATION_SPECIFIC_SYNTHETIC_LAB; NOT_CORE_CANDIDATE |
| #56 | fix/staging-help-edit-consent / 006c655d2f5e25c5a254b756c00feb50e5b78bb3 | docs/help-interaction-contract01 / 974177ba71408447796382c6243d1c2e5258b0ac | False | True | DOCUMENTATION_PROPOSAL; NO_RUNTIME |
| #57 | fix/staging-help-edit-consent / 006c655d2f5e25c5a254b756c00feb50e5b78bb3 | fix/staging-help-poll-recovery / 293fec22b75d804a31b035b59559afee931bb797 | False | True | PROPOSED_NEXT_RUNTIME_PATCH; VERIFIED_ISOLATED_ONLY |

## Основные линии

~~~mermaid
graph TD
 main["main 3c218dc"] --> guard["#40 release guard 5ff156d"]
 main --> old["#2–10 foundations"]
 old --> i19["#19 runtime d7f619a"]
 i19 --> docs19["#19 final docs 837b2bf"]
 i19 --> h20["#20 Help 417e12b"]
 h20 --> privacy["#22→#23→#24→#25→#26"]
 privacy --> agent["#41 → #49 → #50 → #51 → #52 → #53"]
 agent --> fix["#57 polling fix"]
 agent --> contract["#56 contract proposal / issue55"]
 agent --> dest["#54 destination-only lab"]
 privacy --> economy["#27 → #29 → #30 → #31 → #32 → #35 → #36 → #37 → #39"]
 economy --> living["#42 → #43 → #44 → #45 → #47 → #48"]
 economy --> chain["#46 local blockchain experiment"]
~~~

#19 current HEAD содержит docs-only commit837b2bf поверх runtime d7f619a.
Он НЕ ancestor существующей #53. Текущий PR #20 имеет base837b2bf, который
НЕ ancestor его head417e12b: это docs divergence, не доказанный runtime-конфликт.
Перед интеграцией согласовать documentation/gates; не подменять source pin HEADом.
Все остальные проверенные PR base/head ancestry=true. #40 не входит в #53.

Полный список branch name/commit и ancestry — branch-graph.json. New audit branch
сама не включена в source candidate; JSON — snapshot, не заявление о последующих ref moves.

Audit PR #58 и его собственный ref не включены в source graph, чтобы избежать самоссылочного HEAD. Текущий #57 HEAD293fec22b75d804a31b035b59559afee931bb797 — documentation-only после проверенного runtime3bc4a8c2a2e40a43f98344cc34d300107d20c527. Поле head_ancestor_of_proposed_57 для docs HEAD намеренно false: runtime не подменяется поздним HEAD.
