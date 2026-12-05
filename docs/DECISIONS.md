# Decisions and confirmed requirements

## Confirmed scope

Professor-approved requirements, recorded in the parent handoff: NLIP; OAuth token inside NLIP; two shopping rounds; natural-language product suggestions; structured JSON placeOrder content; task continuity across replicas; shopper authorization and $50 per-transaction enforcement. Safe retries and mock payment references were also approved. The professor subsequently approved the proposed stack. The latest user request narrows tonight's milestone to a small, understandable demo, with full implementation later.

## Implementation choices for this milestone

- Python + FastAPI, React/TypeScript/Vite, SQLAlchemy, official NLIP packages, and Keycloak/PostgreSQL Compose configuration follow the discussed architecture.
- Tonight's UI is connected immediately to a separate Python buyer-client process and one replica.
- Official PyPI packages installed: nlip-sdk 0.1.3 and nlip-server 0.1.3. The nlip-client distribution was not available on PyPI. HTTPX transports envelopes built by the official SDK instead; no guessed JSON envelope is substituted.
- The checked SDK uses `submessages`, `token/authorization`, `token/conversation`, and `structured/JSON`. The professor's illustrative `subexchanges` envelope is not used. Source: https://github.com/nlip-project/nlip_sdk/blob/main/nlip_sdk/nlip.py
- We subclass `NLIP_Session`, but use an explicit FastAPI route so validation errors cannot echo credential-bearing input and application failures have safe messages. Task state stays in the database, not SDK session memory. Source: https://github.com/nlip-project/nlip_server/blob/main/nlip_server/server.py
- Docker was installed but the engine was stopped. Attempting to start its desktop application was denied by computer-use permissions. To deliver a runnable tonight demo, explicit preview mode uses SQLite and signed local fixture credentials. Real Keycloak remains the default in configuration and the Compose stack; no silent authentication fallback occurs.
- The parser is deterministic and limited, with no LLM API key needed. No model or provider has been chosen or implied.
- No real purchases, Walmart data, accounts, or APIs are used. This is an independent prototype inspired by the requested use case. We do not claim novelty relative to Walmart's unpublished implementation.
- The suggested submission framing remains access control (Area 06); this is not a claim of a novel load-balancing algorithm.

## Further reference points

- Keycloak endpoints and token verification: https://www.keycloak.org/securing-apps/oidc-layers
- NLIP standard: https://ecma-international.org/publications-and-standards/standards/ecma-430/
- For public deployment review the HTTP binding and ECMA-434 security profile; SDK usage alone is not a conformance proof.

- Keycloak image version 26.8.2 was selected from the official download page during setup: https://www.keycloak.org/downloads . The image has not been pulled or run locally.

## November 24 full-app milestone

- The user authorized completing the app before the next professor review. Added the second replica, HAProxy, durable task events, and owned recent-task history.
- Docker was now available. Real Keycloak/PostgreSQL, browser login, cross-replica ordering after failure, concurrency, and a small baseline evaluation were verified; the earlier “not run” status is superseded by VALIDATION.md.
- Live login required removing the absent profile scope and adding an explicit access-token subject mapper. Existing realms are retained; app/setup_identity.py applies only this client's configured mappers. Keycloak documentation: https://www.keycloak.org/admin-api/protocol-mappers .
- HAProxy refreshes Docker DNS so rebuilt container IPs do not leave incorrect routing/status labels. Reference: https://docs.haproxy.org/3.2/configuration.html .
- Kept the bounded deterministic parser rather than silently introducing a model/provider, model downloads, or unverified open-domain behavior. The UI and README disclose this.
- Refactored structured schemas into app/schemas.py, order checks into named helpers, and UI into focused components. The confirmed shopping/security flow is unchanged.

## Final app-only scope clarification

The user clarified that “ready to submit” means the app only; do not author the report/video. The user also requested real market data rather than an entirely invented catalog. The default stack now uses 53 records extracted from the real November 20 USDA AMS retail report and local Qwen2.5 1.5B for natural-language extraction. Neither requires a paid API key. The model container is pinned by digest; the source dataset snapshot and its hash are bundled.

Literal dollar amounts and unsupported currency/mixed-fruit/package-only/allergy constraints are validated in code after live-model testing found model errors. Prices, authorization, approval, and order execution remain outside model control. Draft offers can be declined; committed orders cannot be undone through that operation.

Python/HTTPX workload scripts provide the reproducible concurrency/performance checks rather than adding Locust as another runtime dependency. Browser acceptance is exercised through the connected browser. Database bootstrapping remains `create_all` for this local prototype; no schema-column migrations or public production deployment is claimed.

Final acceptance: 51 behavior tests pass on both databases, 30/30 real-model language cases match, and the frozen-build failover/concurrency evaluation passes with the real catalog. The CPU model is the measured throughput bottleneck; the two-replica configuration did not demonstrate a speedup. This does not affect the tested replica-continuity objective.

## Expanded fruit requests — November 24

User testing found grapes missing because the original import excluded per-lb rows. Include USDA per-lb grapes and bananas as app-defined 1 lb portions, preserving the source row and marking the portion assumption. Catalog now has 58 records (10 organic), 10 fruit kinds. No invented individual fruit weights.

Support multiple fruits with explicit per-fruit servings/weight. Preserve each product, quantity, and quoted unit price in additive `offer_lines`; shared task row locking and the one-order-per-task constraint remain the commit boundary. Recheck every line's availability/price and the combined budget/limit at purchase. Existing single-product offers remain readable. Bare fruit counts ask for units; unclear shared quantities ask how much of each. Local preview remains the original limited parser.

## Multi-category shopping — November 24

Fruit is an example catalog, not a professor restriction. Expand to 96 USDA fruit/vegetable observations plus 16 product-only UCI household/personal-care records. UCI prices are historical GBP; store both the original and explicit illustrative USD scenario conversion (1.25), never imply a live quote. Keep CC BY attribution. Import only product fields, no customer/invoice identifiers.

Use category-independent item kind, amount, and unit constraints; match capacities from catalog metadata and round to whole packs. Never treat tissues/towels as fruit servings. Unknown capacities or unavailable goods produce clarification/no options. Keep the original fruit interpreter for compatibility; general lists use `general.py`. The existing offer/line snapshots, shared row lock, combined total policy, and unique task order apply across categories. Preview remains a limited synthetic fruit fixture.

General-language validation found that the 1.5B model sometimes imposed fruit quantities on household goods. Use direct catalog parsing for covered literal requests and label it “Catalog parser (explicit quantities)”. Fallback model parsing remains schema-bounded. Budget-bearing phrases without a literal USD amount must still pass through interpretation; do not discard spelled-out budgets in the direct path.

## NLIP standard audit and UI cleanup — November 24

Compared the pinned SDK/server 0.1.3 implementation with the authoritative ECMA-430 first edition (December 2025) §§5–6 and ECMA-431 HTTP binding. The SDK's legacy `authorization` authentication-token prefix and conversation-only echo helper are insufficient to justify a standard-conformance claim. The app now emits `token/authentication`, keeps legacy `authorization` readable for SDK interoperability, and rejects multiple authentication tokens across either prefix. Successful responses echo peer tokens with original subformats/content/labels.

Envelope field names are normalized case-insensitively before SDK validation; structured application content and opaque tokens remain untouched. Accept both `/nlip` and `/nlip/` without a redirect. Authenticated control requests return an unsupported-control response with `messagetype=control`, without running a shopping search/order. Invalid/unauthenticated errors deliberately do not reflect credentials. Browser traces redact authentication and unknown opaque tokens in requests and responses. This is a bounded local shopping profile, not a certification of all NLIP modalities/security profiles. See `PROTOCOL_CHECK.md`.

User requested less wording/features: remove manual task-ID entry, post-confirmation retry-test button, category example buttons, repetitive descriptions, and repeated system explanations. Keep recent requests, decline, explicit approval, pre-confirmation safe retry, live replica status, and collapsed activity/NLIP/source details. A single available payment reference is displayed without an unnecessary selector.

## Separate pages and meaningful price options — November 24

User requested request → review/approval → confirmation instead of one long combined page. Implement lightweight hash routes in the existing React app (no router dependency). Opening/reloading a saved task URL uses authenticated `getTask`; committed/declined tasks route to confirmation, never automatically resubmit an order. Back/forward updates the visible page. Editing creates a fresh request; recent tasks remain durable.

Same-price basket cards were legitimate cosmetic variants: the first three sponge SKUs all cost $1.56, combined with $3.12 towels. Select up to three distinct actual line-price options before combinations, then up to three distinct basket totals. No source prices are altered. If only one or two totals exist, show that many. The default request now offers $4.68 and $5.25 (different towel packaging), rather than three $4.68 design variants. Existing committed offers are preserved; new suggestions use the revised selection.

## Durable conversations and larger sourced catalog — November 24

The user authorized expanding shopping beyond the earlier fixed-list demo. This is an extension of the approved continuity scope, not a claim that the professor selected each dataset or model. Default catalog: 13,229 filtered product-only PromptCloud Walmart 2019 records (Kaggle publisher-declared CC0), 96 USDA observations, and 16 attributed UCI records: 13,341 listings in 14 normalized categories. These are historical data, not live Walmart prices, inventory, or an integration. Import rules and source hashes are bundled.

Use indexed catalog retrieval and a bounded local Qwen2.5:3B planner. Initial 3B acceptance was 11/14; deterministic grounding fixes prevent metadata becoming products, duplicate items, and invented quantities. Final finite acceptance is 14/14, not a promise of arbitrary language understanding. The model cannot authorize, price, or execute orders.

Persist draft items, messages, and revisions in PostgreSQL. Clarification preserves other items; changes invalidate old approval. Alternatives require explicit selection. Reply idempotency and expected revision checks share the task lock with ordering. Immutable offer snapshots detect package changes as well as price changes. Default conversational mode retains the earlier parser only as a compatibility/baseline path.

Final validation: 106 tests on SQLite and 106 on PostgreSQL; actual model 14/14; real replica SIGKILL followed by continuation; 16 purchase retries produced one order. Browser verified login, catalog search, quantity clarification, budget revision, explicit substitution, fresh approval, and confirmation. See VALIDATION.md for evidence and limits.

## Request latency follow-up — November 24

User reported a slow grape/bath-towel request. Before changes, the exact literal list already bypassed the model (planner 2.35 ms; live HTTP samples 227.00/473.89/73.39 ms), so the original long wait was not reproduced. Polite question wrappers could leave punctuation in product queries or invoke model inference. Normalize those wrappers and terminal question marks before deterministic extraction. Keep bounded model fallback for other language; do not weaken quantity/policy checks.

Refresh recent history in the background after search, reply, and order so it does not keep the next page disabled. A history refresh failure leaves the successfully completed operation visible; history can refresh again later.

Validation: 110 SQLite tests passed in 35.50 s, including four tests forbidding model calls for explicit/polite list variants. Docker TypeScript/Vite build passed. Rebuilt buyer and both replicas. Twelve actual OAuth/NLIP requests took 24.36–70.61 ms locally, all returned complete offers. Evidence: request-latency.json; reproduce with `.venv/bin/python scripts/check_request_latency.py`. These are sequential local samples, not a guarantee for cold startup, CPU contention, model-dependent language, or browser/network latency. No purchases were made.

## Professor feedback: shopping authorization — November 28

Confirmed feedback: broad prompt-injection work is unnecessary for this submission; focus on shopping-related security, including one shopper being unable to access or modify another shopper's personal/shopping information. No new identity provider or production integration was requested.

Existing service checks already derive ownership from the verified OAuth subject, filter history by owner, authorize the task before reading its messages/order/payment references, restrict offers to their task, and scope payment references and retry keys to the shopper. The audit found no cross-shopper task access in these paths. Keep these explicit code checks and extend regression coverage rather than adding unrelated security features.

Added no-store response headers on buyer API/auth and replica NLIP success/error responses so private shopping details are not stored by compliant HTTP caches. Added coverage of foreign read/revision/decline/purchase across clarifying, review, declined, and ordered states on both replicas; foreign offers on one's own task; per-shopper retry-key namespaces; owner-state preservation; and sign-out/session rejection. `scripts/check_shopper_isolation.py` reproduces a real Keycloak/NLIP check using synthetic shoppers and one mock order. This is local application authorization validation, not a comprehensive security audit.

Actual results: 116 SQLite tests passed (38.43 s); 116 PostgreSQL tests passed (58.82 s, isolated schemas). Docker build passed; live real-OAuth isolation check rejected all 15 foreign operations, preserved owner state/history isolation, and confirmed private response cache headers. Both replicas healthy. No report/video/email was created or sent.

## Review prompt follow-through — November 28

A failing regression demonstrated that a configured shopper limit above $50 could increase transaction size. Introduce TRANSACTION_LIMIT_CENTS=5000 as independent policy, include it in authoritative offer/commit bounds and effective response limits. Retain lower per-shopper budgets. Rewrite the boundary test to validate offer creation under an elevated account limit, and add an older-offer commit recheck. This is a focused correction to the confirmed professor requirement.

Browser review found definitive rejection left purchase UI pending and confirmation route text depended on URL alone. Return a small confirmed/rejected/unknown result from order submission: clear consent/pending only on definitive 4xx, keep same operation on uncertain failure. Track expiry in the UI and explain how to revise for fresh offers. Require loaded order data for confirmed heading. Real browser verified expiry rejection/reload/revision, explicit alternative, temporary outage and successful retry.

All 119 tests pass on both engines; language14/14; realistic requests8/8; isolation15/15; live B→A failover and restored B reads; PostgreSQL confirmed one order for16 concurrent requests. Added simulated committed response loss to regression coverage. See latest VALIDATION.md for commands, actual timings, cold-probe failure and scope limitations. No external deployment or real purchase.
