# Submission packaging — December 4, 2026 (America/Chicago)

Published the reviewed standalone repository at https://github.com/seoeunjungg/safeose-shopping under the signed-in account; anonymous GitHub API access returned HTTP200. Included the MIT license, attributed source datasets, setup/evaluation artifacts, and a four-page ACM sigconf/nonacm two-column report authored by Seoeun Jung (University of Illinois Urbana-Champaign, seoeunj2@illinois.edu). All four final PDF pages rendered and visually inspected; three main-content pages plus references on page4, no clipping or missing text. Report source/build instructions included. The Tectonic package cache supplied official acmart v1.83; no invented ACM publication/DOI metadata.

Prepared a timed author-narrated recording script (~3m40s), exact replica stop/reset and database proof commands, abstract/metadata, and an honest pending-items checklist in submission/. **No demo video has yet been recorded and no HotCRP submission has been made.** The portal requires author sign-in and the rules require the authors to record/present the3–5minute video. The user independently reported the local test worked. Previous137-per-database results remain the baseline; no new application behavior change or rebenchmark. Only one pre-existing trailing whitespace in a test was removed; packaging ignore files exclude runtime dependencies, sessions, local secrets, compiler logs, and raw video from Git.

A publication scan of118 shareable text files found no JWTs, private keys, AWS access-key patterns, or GitHub token patterns; excluded .local/.venv/node_modules/runtime DB/.env were checked in the staged file list. Demo passwords and mock payment references are intentionally public fixtures. This finite scan is not a security audit. Git CLI used the functioning ARM64 system binary; an official ARM64 gh release used existing keychain authentication without printing credentials.

---

# Submission-readiness pass — December 2, 2026 (America/Chicago)

This entry supersedes the earlier unchanged-129-test pass below. Two demonstrated catalog fixes; architecture, mock execution and security policy unchanged. All new live checks ran against an isolated clean checkout/fresh PostgreSQL/model volumes before restoring the original app.

## Professor requirements and shopping security

| Requirement | Actual evidence |
|---|---|
| Buyer → one load-balanced endpoint → two interchangeable replicas → shared PostgreSQL | Fresh Compose system diagnostic; browser task `task_1498c3eaef7991bdebd8e631596719d3` started on A, A stopped, same URL refreshed and continued on B. PostgreSQL turns show revision 1 A, revisions 2–4 B. |
| Actual NLIP, OAuth within message, durable correlation | Installed `nlip-sdk==0.1.3`/`nlip-server==0.1.3`; real browser redacted trace: `text/english`, `token/authentication`, `token/conversation` with unchanged task ID, `structured/JSON`. SDK legacy auth helper is deliberately adapted; see PROTOCOL_CHECK.md. This is not full ECMA-434 certification. |
| Natural-language suggestions, explicit current-offer JSON placeOrder | Browser clarified quantities/type, reviewed actual names/packages/line prices, then explicitly selected/approved $8.87. Buyer `app/client.py` constructs `placeOrder`; English approval text cannot authorize. Expired offer rejected; refreshed revision cleared selection/consent. |
| Ownership/payment/independent $50/one order | `app/auth.py` verifies JWT subject/scope; `app/shopping.py` owned_task, check_payment, check_offer and place_order enforce owner, quote version/revision/expiry, authoritative price and min(shopper cap, independent 5000-cent ceiling). `app/database.py` task lock/unique order.task_id/owner-scoped retry keys. Fresh live suite rejected plain yes, forged total, foreign owner/payment, missing/low/stale approval; 16 concurrent purchases produced one PostgreSQL order. 15 foreign operations across four states rejected without leaking task data. |

## Whole shopper journey and failure recovery

Real browser Alice sign-in through fresh Keycloak authorization-code/PKCE → request “I need shampoo and conditioner under $20” → quantity clarification on A. Stopped A, refreshed same task, replied “one bottle each” on B, explicitly chose hair conditioner, reviewed full source product names/packages/line prices and budget. The LOreal pair was **$3.42 + $5.45 = $8.87**.

Expired only this disposable task's three offers via PostgreSQL (`UPDATE offers SET expires_at=1 WHERE task_id='task_1498c3eaef7991bdebd8e631596719d3'`). Approval returned “This offer expired”; reload disabled expired options and explained revision. Revised budget to $20 on the same task; fresh quotes had no preselected basket or consent. Explicitly approved the new $8.87 offer.

A test-only `scripts/drop_purchase_response.py` proxy between buyer and HAProxy discarded the first successful placeOrder response. Browser showed the uncertain-purchase warning and “Retry same approved purchase”; refresh recovered original confirmation without reapproval. Reopened from Recent requests & orders: same **ORD-2F3430474EF4**, created by B, while A remained unavailable. Proxy's captured committed order ID matched the visible ID; independent PostgreSQL query returned exactly **one task and one order**, total 887. Screenshot: `readiness-browser-confirmation.jpg`; safe evidence: `readiness-browser.json`. No production fault switch was added. Proxy/test stack subsequently removed.

Fresh live checks also covered:
- Mixed-category and missing/ambiguous product requests: **8/8** with expected quantities/statuses, no implicit purchase (`readiness-shopping-requests.json`).
- Over-budget basket retained list/budget and required explicit different-product choice; revised/stale offers, wrong owner and canonical retry validated (`readiness-shopper-journey.json`). Earlier actual-browser over-budget/revision behavior remains documented below; this pass rechecked it through the normal OAuth/NLIP endpoint rather than claiming another browser run.
- B SIGKILL → A continued; 12 message replays preserved turns; **16 concurrent purchases → one order** (`readiness-continuity.json`).
- Real Qwen model interpretation saved original request/$13.37 task on B before B was SIGKILLed. Initial HTTP502. A returned retry-original after the existing real 120-second processing window (119.76s measured from subsequent stopwatch; task age reached120). Original request retried through the same endpoint/task → three offers, approval required. PostgreSQL: one task, one original user turn, original budget intact, zero orders. No timestamp edits, artificial inference delay or direct-replica bypass (`readiness-interpretation-failover.json`). This is bounded retry, not instant migration of in-flight model computation. Earlier browser processing/history recovery remains baseline evidence below.
- `readiness-shopper-isolation.json`: 15 foreign operations across clarifying/ready/declined/ordered states denied; owner state/history isolation and no-store verified.

## Catalog credibility and fixes

Fresh PostgreSQL had **13,341 active listings across 14 categories**: 13,229 historical retail +96 USDA +16 UCI. Fresh initial task/order counts were zero. Counts and all category totals are in `readiness-clean-setup.json`/`readiness-continuity.json`. Actual searches: bath towels2, shampoo106, toothpaste67, rice113, detergent40; mixed produce/household/personal-care baskets passed. Twenty catalog queries p50 30.91ms/p95 56.47ms, not an inference or capacity benchmark.

1. **Catalog “Use as request” clipped a long title mid-word.** Reproduced with G9/E26 adapter: $10.99 visible listing generated no matching offer and unrelated alternatives. New `frontend/src/catalogRequest.ts` truncates only at a whole-word boundary. Actual fresh-browser selection now returned the exact full-title $10.99, six-item listing, still unapproved. Regression tests cover both the frontend input and backend catalog resolution.
2. **Count plus size did not always establish a whole-package capacity.** Conservative importer retains stated count/source size but omits inferred grams/ml when per-item versus total is unclear, including conflicting count markers. Explicit each/total/multipack forms remain supported. Original Kaggle archive redownloaded (14,308,028 bytes), SHA-256 matched recorded provenance; regenerated 13,229 records with IDs/names/prices/categories unchanged. 228 metadata records changed; 225 now disclose uncertain capacity. Browser showed Tornados “24 items per listing · source size 3 oz; total unspecified,” $61.87/above $50. Unknown capacities cannot fulfill weight/volume requests; package purchases remain possible under policy. Historical names/prices/source links are retained. No live Walmart inventory or verified current prices claimed.

## Clean setup and reproducible checks

Source ZIP extracted, locally committed as a verification snapshot, cloned with `git clone --no-hardlinks`, Git status clean; no host .venv/node_modules/runtime DB/model weights. This project folder has no published Git remote verified, so this is **not** a claim that a public remote clone was exercised. Fresh isolated Compose project `safeose-clean-50bd6e2c` used newly created PostgreSQL/model volumes. No-cache app build fetched Python/npm dependencies and passed TypeScript/Vite; startup imported Keycloak, synchronized OAuth mappings, seeded data, downloaded Qwen2.5:3B (1.9GB, digest357c53fb659c), and made both replicas healthy. Browser OAuth login and full mock purchase above passed without paid API credentials. Docker Desktop/macOS ARM64, approximately8GiB Docker memory; cold downloads take several minutes.

Exact build/test commands (from project directory):

```bash
docker compose -p safeose-clean-50bd6e2c build --no-cache buyer
docker compose -p safeose-clean-50bd6e2c up -d --build
# Full suites on frozen final application/data/tests:
.venv/bin/python -m pytest -q -p no:cacheprovider
docker compose -p safeose-clean-50bd6e2c run --rm --no-deps -e TEST_DATABASE_URL=postgresql+psycopg://demo:local-demo-password@postgres/shopping buyer python -m pytest -q -p no:cacheprovider
docker run --rm -v "$PWD/frontend:/work:ro" -w /work node:24-alpine node --test test/catalogRequest.test.ts
# Live scripts from the clean checkout (host interpreter with requirements installed):
COMPOSE_PROJECT_NAME=safeose-clean-50bd6e2c /Users/jungseoeun/Documents/ChatGPT/Research/safeose-shopping/.venv/bin/python scripts/review_shopping_requests.py
COMPOSE_PROJECT_NAME=safeose-clean-50bd6e2c /Users/jungseoeun/Documents/ChatGPT/Research/safeose-shopping/.venv/bin/python scripts/check_shopper_journey.py
COMPOSE_PROJECT_NAME=safeose-clean-50bd6e2c /Users/jungseoeun/Documents/ChatGPT/Research/safeose-shopping/.venv/bin/python scripts/check_shopper_isolation.py
COMPOSE_PROJECT_NAME=safeose-clean-50bd6e2c /Users/jungseoeun/Documents/ChatGPT/Research/safeose-shopping/.venv/bin/python scripts/evaluate_conversation.py
COMPOSE_PROJECT_NAME=safeose-clean-50bd6e2c /Users/jungseoeun/Documents/ChatGPT/Research/safeose-shopping/.venv/bin/python scripts/check_interpretation_failover.py
```

**137 SQLite passed45.16s; 137 PostgreSQL passed65.00s; two frontend tests passed.** No app/data/test changes after these runs, only docs and disposable runtime fault fixtures. Verification JSONs copied under distinct `readiness-*` names so earlier baselines are not overwritten. Fresh test stack/volumes/proxy/network removed. Original app restored normally with both replicas healthy and **490 tasks/218 orders unchanged**. Its products table also retains16 inactive historical legacy rows (13,341 active); fresh install has exactly13,341 total. No original volumes deleted.

Exact normal startup/demo/reset:

```bash
cd /Users/jungseoeun/Documents/ChatGPT/Research/safeose-shopping
docker compose up -d --build
# Sign in at http://localhost:8000 (alice / alice-demo-password).
# After saved clarification, stop actual initial replica from NLIP trace:
docker compose stop replica-a  # use replica-b instead if initial response was B
# Optional shared-state proof; replace TASK_ID with the demo URL's task ID:
docker compose exec -T postgres psql -U demo -d shopping -c "SELECT revision,role,replica FROM task_turns WHERE task_id='TASK_ID' ORDER BY id;"
docker compose start replica-a replica-b
curl -fsS http://localhost:8000/api/system
```

60-second segment after login: 0–10s request shampoo/conditioner/$20; 10–20s show saved clarification/initial replica and stop it; 20–35s refresh, one bottle each, choose hair; 35–50s review $8.87 LOreal pair, explicit approval, place mock order; 50–60s show surviving replica/initial unavailable and reopen same order from history. This is a timed script target, not a claim that browser automation duration was60s. Model-crash recovery's120s deadline belongs in separate evidence, not this segment.

Portable source archive: `scripts/package_app.py` packaged **133 files**; ZIP integrity and every `SOURCE_SHA256.json` entry verified, MIT LICENSE present, no runtime DB/host dependencies/.env included.

## Official rubric and remaining limits

Official SafeOSE site checked this pass: https://safe-ose.github.io/hackathons.html — judging weights problem10%, ecosystem20%, implementation30%, evaluation25%, reproducibility/clarity15%; listed deadline December4 AoE. Closest **proposed** framing Area06 single-agent access control, not professor-confirmed category. Professor-confirmed scope remains NLIP shopping continuity/security. Included MIT software license verified. Area06 tamper-evident audit logging and privilege-delegation chains are not implemented; ordinary DB activity logs are not tamper evident. Independent-agent interoperability and complete ECMA-434/security conformance are not certified. Published repository/submission artifacts, public hosting, alternate architecture/offline setup and production performance unverified. HTTPS/origins/OAuth/secrets/production IdP/persistence/migrations and buyer-session replication require hosting work; local demo credentials/development Keycloak are not deployment settings. See README deployment limits. Purchases remained local mocks throughout.

---

# Final pre-submission verification — December 2, 2026 (America/Chicago)

**No application implementation changes were needed.** Kept the existing 129-test-per-engine baseline. Added only a reproducible live verification script/evidence and this log entry. Seven existing recovery/idempotency regressions reran successfully on SQLite (6.06s) and isolated PostgreSQL (8.97s); the full 129 suites were not rerun because app code was unchanged. Docker Desktop was initially stopped; started it with `open -a Docker`, then started the unchanged Compose stack.

## Real interruption during model interpretation

Ran `scripts/check_interpretation_failover.py` through real Keycloak authorization-code/PKCE, the shared NLIP endpoint/HAProxy, Qwen2.5:3B and PostgreSQL. Request: “I am packing lunches for three people; please find fruit for each of them under $13.37.” Cold-unloaded the model to make interruption-before-completion observable. Task task_3ceaff8043e78c55a27ab4d16748fb0a was persisted as processing on A with original text/budget 1337, one task, one original user turn and zero orders. SIGKILLed A before completion; original HTTP outcome 502. Ollama log independently showed POST /api/chat 499 after 1.54 s with context canceled, confirming the model request was interrupted.

B reopened the same saved task through the same endpoint with text and budget intact. **After the real existing recovery window (120.73s observed)** it returned an interrupted-interpretation clarification with retryOriginal=true. Retried the original text using continueShopping on that same task. B returned three offers below the $13.37 budget; task awaited approval. An attempted order with approved=false returned 403. PostgreSQL independently confirmed exactly one task, one initial user turn, original request/budget intact, and zero orders. No timestamp edits, fake model delay, direct-replica bypass or automatic purchase. A restored; both replicas healthy. Evidence: `final-interpretation-failover.json`. This is bounded retry recovery, not immediate automatic migration of in-flight inference.

## Separate fast browser rehearsal

Normal browser login as seeded Alice, then “Could you find some shampoo and conditioner for under twenty dollars?” Initial clarification saved on A (verified in the existing redacted NLIP trace). Task task_c316c860583b1ea980e32aee447785e2. Stopped A, refreshed the same browser task URL, continued on B with “one bottle each,” explicitly chose hair conditioner, reviewed products/package sizes/line prices and $20 budget, selected the **$8.87** LOreal shampoo+conditioner basket ($3.42+$5.45), explicitly checked approval and placed one mock order. **ORD-DD2EC81AFEB3**, created by B. Returned through Recent requests & orders; same order ID/price/confirmation, no new approval or purchase.

Shared task-turn log: revision1 user/assistant A; revision2 user/assistant B; revision3 user/assistant B. PostgreSQL counted exactly one task and one order for this rehearsal. Elapsed saved-request→confirmation/history segment 86 s excluding login/setup (including automation/inspection pauses), leaving room for narration in a3-minute demo. Restored A afterward. Evidence: `final-fast-demo-browser.json`, `final-fast-demo.jpg`. Application code, catalog, policy and frontend were left unchanged. Only mock execution and local services.

## Exact setup, stop, diagnostic and reset commands

```bash
cd /Users/jungseoeun/Documents/ChatGPT/Research/safeose-shopping
open -a Docker
docker compose up -d
# Separate real-model verification (waits for the real 120 s recovery deadline; restores replica):
.venv/bin/python scripts/check_interpretation_failover.py
# Fast browser rehearsal: after A has saved the initial clarification:
docker compose stop replica-a
# Shared task diagnostic for the actual rehearsal (use a fresh task ID for a new run):
docker compose exec -T postgres psql -U demo -d shopping -c "SELECT revision, role, replica FROM task_turns WHERE task_id='task_c316c860583b1ea980e32aee447785e2' ORDER BY id;"
# Reset after confirming the order from history:
docker compose start replica-a
curl -fsS http://localhost:8000/api/system
```

The model verification used `docker compose kill -s SIGKILL replica-a` internally and restored with `docker compose start replica-a`. The fast rehearsal used the ordinary stop command above. For a new rehearsal, identify the actual initial replica in the existing NLIP trace before stopping it; do not assume round-robin will always choose A.

Focused regression commands:

```bash
.venv/bin/python -m pytest -q tests/test_request_recovery.py tests/test_shopping.py::test_same_key_and_new_key_retry_return_one_order -p no:cacheprovider
docker compose run --rm --no-deps -e TEST_DATABASE_URL=postgresql+psycopg://demo:local-demo-password@postgres/shopping buyer python -m pytest -q tests/test_request_recovery.py tests/test_shopping.py::test_same_key_and_new_key_retry_return_one_order -p no:cacheprovider
```

Earlier full-suite, language, misuse, concurrency and latency results below remain baseline evidence; this pass did not claim a new full-suite or production-scale evaluation.

# First-time shopper pass — November 29, 2026 (America/Chicago)

Fixed two reproduced gaps, keeping the previous 123-test baseline and security rules. No separate report/video/email/deployment.

1. **Refresh during initial model interpretation lost the visible request.** Browser showed only Working; refreshing reset the form to the fruit example, while the old request could still complete. The browser now keeps its submitted text/request key in same-tab session storage scoped to the buyer session. Versioned `startShopping` application JSON inside NLIP reserves an owned PostgreSQL task before model work. Repeated owner/key requests resume it; different text conflicts. Refresh resumes the same task, shows saved processing state, and polls authenticated getTask without buying anything. Model failures retain original text and known literal USD budget with a retry-original control. Abandoned processing expires after 120 s into a recoverable clarification; a late worker cannot overwrite a newer revision. No OAuth token or purchase approval is stored in session storage.
2. **Unqualified conditioner produced unrelated fabric/skin offers alongside shampoo.** After quantities resolve, the app now explicitly asks hair/fabric/skin before creating offers. A choice preserves quantities, the other products and budget; revising it requires fresh offers/approval. Clarification shows the understood budget; review labels the original request separately from current constraints.

## Final validation

- Focused recovery suite: **6 passed** (initial refresh/replica handoff, model error with budget retention, interrupted/late-worker recovery, explicit conditioner choice/stale approval, buyer forwarding/repeated search, 16 simultaneous initial submissions creating one task).
- Full SQLite: **129 passed in 48.71 s**. Full PostgreSQL, isolated schemas: **129 passed in 101.46 s**. Docker TypeScript/Vite build passed.
- Actual browser, final code: shampoo/conditioner quantity clarification → reopen unfinished task from history → one bottle each → explicit hair choice → review → checked consent then revised budget to $9 → fresh offers with selection/consent cleared → reopen ready task through history → select $8.87 basket → new consent → server-confirmed **ORD-D7F70B6C38FB** on B → reopen completed history entry with the same order. Both current products/package quantities/line prices/payment reference/total were displayed before approval. PostgreSQL independently counted one order.
- Actual model-dependent input: “I am packing lunches for three people; please find fruit for each of them under $12.” Refreshed while interpreting, resumed processing task_954f961cd068fff23406e67bc0739075, left and returned via history, then saw 450g fruit/$12 offers. PostgreSQL showed exactly one matching initial task, one original user turn, original budget1200 and zero orders. An earlier browser model run failed interpretation and retained its original request/retry action; final tests explicitly verify known-budget retention on that failure path.
- Actual over-budget input: one serving grapes + one package bath towel under $10. $16.53 minimum explained, no partial basket offered, list/budget survived refresh. Explicit tea-towel alternative produced $4.09/$4.25/$4.26 offers while retaining grape quantity and $10 budget; no order was created.
- `scripts/check_shopper_journey.py` passed through real Keycloak/OAuth, load-balanced NLIP and PostgreSQL: explicit type choice, fresh revision, rejected stale approval/wrong owner, canonical purchase retry, repeated initial key returning the original completed task/order, and an explicit over-budget substitution preserving the other item. This script created one mock order (ORD-132B56F3A121) separately from the browser order.
- Fast-path check using saved-before-interpretation requests: six sequential OAuth/NLIP requests measured **26.47–64.70ms**, no guessed quantities or orders. This adds durable reservation writes versus the earlier 18–46 ms sample; no model inference tuning was attempted. Model-dependent requests remain slower. Timing excludes login/UI rendering; no other tests/builds ran during the final six samples. The journey script's 95 ms first request was not an isolated latency benchmark.

Evidence: `first-shopper-browser.json`, `shopper-journey.json`, `fast-clarification-saved.json`, `saved-model-progress.png`, `conditioner-clarification.png`, `first-shopper-confirmation.png`. The old model-language/replica-crash/performance JSON files remain prior baseline evidence; this pass reran the complete behavior suites and final shopper journeys, not a new arbitrary-language or production-throughput evaluation. Normal local stack remains Keycloak/HAProxy/two replicas/PostgreSQL, sourced historical catalog and mock execution. Independent $50 cap, ownership/payment-reference checks, explicit approval, expiry/version checks and order deduplication remain in place.

## Exact commands

```bash
cd /Users/jungseoeun/Documents/ChatGPT/Research/safeose-shopping
docker compose up -d --build buyer replica-a replica-b
.venv/bin/python -m pytest -q tests/test_request_recovery.py -p no:cacheprovider
.venv/bin/python -m pytest -q -p no:cacheprovider
docker compose run --rm --no-deps -e TEST_DATABASE_URL=postgresql+psycopg://demo:local-demo-password@postgres/shopping buyer python -m pytest -q -p no:cacheprovider
.venv/bin/python scripts/check_shopper_journey.py
.venv/bin/python scripts/check_fast_clarification.py --saved
```

The live journey uses seeded Alice/Bob, creates test tasks and one mock order. Browser scenarios were exercised separately via the normal UI and OAuth/NLIP endpoint; their task state was verified by read-only PostgreSQL queries. Earlier validation follows.

# Judge-facing improvement — November 28, 2026, America/Chicago

Followed the requested opportunity order. Browser uncertain-purchase refresh recovery already worked, so no purchase-persistence redesign was added. A test-only proxy forwarded normal buyer NLIP traffic to HAProxy, then closed one connection after a successful placeOrder response. UI showed an uncertain result. A committed **ORD-30E52CEE053C**; after stopping A and refreshing before retry, B loaded that original confirmation without another approval or rebuilding the basket. PostgreSQL independently contained exactly one order. Evidence: `browser-lost-response.json`, `lost-response-refresh.png`. Normal buyer routing was restored, the proxy removed, and A restarted.

Implemented one user-visible improvement: immediate catalog-backed clarification for simple known-product lists with missing quantities. Preserve all listed products and literal/supported single-word USD budgets, leave quantities unknown, persist the ordinary task, and use the existing clarification/revision/approval flow. Unknown/complex requests retain model fallback. No prices, quantities or purchase approvals are guessed.

Profiled three identical inputs twice, without concurrent tests/builds, with the model unloaded before sample 1 in each phase. Before/after drafts matched exactly in all six samples. Before: six model calls; cold first sample **37,550 ms** (31,006 ms model loading), warm samples **1,683–7,326 ms**, dominated by generation. After: zero model calls; planner **0.71–21.64 ms**. These are planner-only measurements, excluding HTTP/auth/task persistence/UI. Separate six real OAuth/NLIP task-creation requests measured **17.74–45.61 ms**; no quantities guessed and no orders created. Evidence: `clarification-before.json`, `clarification-after.json`, `fast-clarification-live.json`. This avoids inference for the covered simple lists; it does not make arbitrary model requests fast.

Real browser: “Could you find some shampoo and conditioner for under twenty dollars?” immediately asked quantity and saved both products. A saved task_93427a1ba8c7472391c73db04b6f99c1; A was stopped; refresh and “one bottle each” continued on B with both products and the $20 budget intact. PostgreSQL showed revision2, awaiting_approval, package quantities1 each, zero orders. A restored healthy. Screenshot of the fast question: `fast-clarification-browser.png`.

Targeted regression checks: three known-product/quantity-missing cases forbid model calls, then continue on B without losing the list/budget or placing an order; a fourth checks that unknown/complex alternatives remain on the existing interpretation path. Conversation suite **38 passed**. Full SQLite **123 passed in 40.85 s**; isolated PostgreSQL **123 passed in 63.76 s**. Docker build passed. Both replicas healthy; normal SHOPPING_URL points directly to HAProxy. Previous 14-case model language result remains the prior baseline; it was not rerun because the default model-only planner path is unchanged.

Reproduce the focused checks after `docker compose up -d --build`:

```bash
.venv/bin/python -m pytest -q tests/test_conversation.py -p no:cacheprovider
.venv/bin/python scripts/check_fast_clarification.py
docker compose run --rm --no-deps -v "$PWD/scripts:/demo/scripts:ro" -v "$PWD/docs:/demo/docs" buyer python scripts/benchmark_clarification.py before
docker compose run --rm --no-deps -v "$PWD/scripts:/demo/scripts:ro" -v "$PWD/docs:/demo/docs" buyer python scripts/benchmark_clarification.py after
```

The benchmark's before mode omits the new catalog resolver to reproduce the prior model-only planning path. Run phases sequentially without builds/tests. Live browser response-loss setup used `scripts/drop_purchase_response.py` in a temporary container on the existing Compose network, localhost port8012, with a temporary buyer SHOPPING_URL override; this fault tool is not enabled in the app. All purchases stayed mocked. No report, video, email or external deployment. Earlier validation follows.

# Implementation review — November 28, 2026 (America/Chicago)

Reviewed code and ran the local Docker/Keycloak/HAProxy/PostgreSQL stack against the supplied review prompt. This updates the existing engineering log; no separate report/video was created.

## Fixes and results

- Reproduced the transaction ceiling depending solely on a mutable shopper limit. Added an independent $50 ceiling at offer creation and final commit; lower shopper/task/approved limits still apply. $49.99 and $50 pass; $50.01 cannot be offered even if a shopper is configured above $50. Older offers are rechecked at commit.
- Definitive 4xx purchase rejections now clear pending approval and allow revision. Unknown network/server outcomes preserve the exact approved retry operation. Expired offers have a visible recovery message and cannot be newly approved. Confirmation headings require a server-loaded order.
- SQLite: **119 passed in 60.27 s**. PostgreSQL isolated schemas: **119 passed in 74.83 s**. Docker TypeScript/Vite build passed.
- Real Qwen planner: **14/14** bounded language scenarios matched. Eight real OAuth/NLIP request cases matched explicit products, quantities, units/package capacity, budgets, or expected clarification/rejection; no orders created.
- Real OAuth shopper isolation: **15 rejected operations** across four task states; unchanged owner data, hidden history, safe error-only denial responses, no-store response headers.
- Live failure evaluation: **B SIGKILL → A continued** saved clarification; restored B read the same task. Twelve reply replays did not duplicate turns. Sixteen concurrent purchases produced one canonical order, independently counted in PostgreSQL. Plain yes, forged total, low approval, stale approval, foreign payment, wrong owner rejected. Both replicas restored healthy.
- Simulated committed-order response loss through buyer/replica HTTP transport: first commit on A, response lost, identical retry on B returned A's order; one database order. This lost-response case uses the real application with a test transport and isolated DB, not a live network drop.

## Browser acceptance

Real Keycloak login; 13,341 listings/14 categories and 106 shampoo matches; saved grape/bath-towel list; short clarification preserved the towel; task-specific DB expiry caused purchase rejection without an order; reload showed expired choices and recovery message; revision retained list, $10 budget required explicit tea-towel substitution; fresh selection/approval. Temporarily stopping both replicas produced an unavailable error and safe retry control; after restoring them, the same approved operation confirmed **ORD-614446E0BF2C** at $4.09 on B. Browser NLIP trace showed authentication redacted, conversation correlation, and structured placeOrder. Screenshot: `review-browser-confirmation.png`. Only the explicitly created browser test task's offers were expired; catalog/unrelated tasks were not altered.

## Timing boundaries and limitations

Final simple list samples: **12 sequential OAuth/NLIP HTTP requests, 26.67–56.95 ms**, medians by wording 54.46/30.68/27.71/28.00 ms. Excludes browser rendering and OAuth login. Earlier concurrent test/build activity produced an initial 540 ms request; the prior 24–71 ms range was not a guarantee.

Separate model-only planner samples inside Docker: **cold 21.10 s; warm 12.18 and 14.64 s**, three verified Ollama calls. Explicitly unloaded the model before the cold sample. These exclude HTTP/NLIP, DB, authentication and UI, so they are not directly comparable to the simple-path HTTP samples. An earlier cold probe failed with interpreter_unavailable while other tests/builds ran; HTTP timeout configured at 75 s, exact elapsed not saved. Model-dependent latency remains a limitation; no production throughput or unrestricted-language claim.

Catalog remains 13,229 historical PromptCloud listings + 96 USDA observations + 16 UCI records, with mocked availability/payment/order execution. No live retail/payment integration, external deployment, full NLIP certification, or production-scale evaluation was performed.

## Reproduce

From the repository root with Docker Desktop running:

```bash
docker compose up -d --build
.venv/bin/python -m pytest -q -p no:cacheprovider
docker compose run --rm --no-deps -e TEST_DATABASE_URL=postgresql+psycopg://demo:local-demo-password@postgres/shopping buyer python -m pytest -q -p no:cacheprovider
docker compose run --rm --no-deps -v "$PWD/docs:/demo/docs" buyer python scripts/check_conversation_language.py
.venv/bin/python scripts/review_shopping_requests.py
.venv/bin/python scripts/check_shopper_isolation.py
.venv/bin/python scripts/evaluate_conversation.py
.venv/bin/python scripts/check_request_latency.py
docker compose run --rm --no-deps -v "$PWD/docs:/demo/docs" buyer python scripts/review_model_latency.py
```

The failure script stops/restores one replica and creates mock orders; other live scripts create synthetic tasks and the isolation script creates one mock order. Avoid simultaneous model timing, language evaluation, builds, or failure evaluation when comparing latency. Evidence is in the corresponding JSON files in this directory. The following sections are historical baselines.

# Shopping authorization follow-up — November 28, 2026

Following professor feedback, verified shopping ownership rather than adding broad prompt-injection work. All 116 SQLite tests passed in 38.43 seconds. Live Keycloak + PKCE/NLIP evaluation rejected 15 cross-shopper operations across clarifying, review, declined, and ordered tasks; the owner's state stayed unchanged and those tasks were absent from the other shopper's history. Private API/auth/NLIP responses now have no-store headers. Evidence: `shopper-isolation.json`; reproduce with `scripts/check_shopper_isolation.py`. Both replicas are healthy. All 116 PostgreSQL tests passed in 58.82 seconds using isolated schemas. Docker build passed.

The expanded regression suite also checks both replicas, foreign offers on one's own task, per-shopper retry namespaces, foreign payment references, logout, and private success/error response caching. These tests establish the covered local authorization behavior; they are not a comprehensive security certification.

# Current app validation — November 24, 2026

Runnable local app validation; no submission report or video was authored.

| Check | Actual result |
|---|---|
| SQLite behavior tests | 106 passed, 34.62 seconds |
| PostgreSQL behavior tests, isolated schemas | 106 passed, 75.00 seconds |
| Qwen2.5:3B conversational language cases | 14/14 |
| TypeScript/Vite and Docker builds | Passed |
| Real sourced catalog | 13,341 listings, 14 categories |
| Replica continuity | A killed; B continued the saved clarification |
| Duplicate conversation replies | 12 replays, no duplicated turns |
| Concurrent purchases | 16 requests, one canonical order |
| Stale approval, wrong owner, foreign payment, missing approval | Rejected |
| Post-order revision and unrelated prompt | Rejected |
| Catalog HTTP timing, 20 requests | p50 30.45 ms; p95 59.79 ms |

Evidence: `conversation-evaluation.json` (22:14 UTC), `conversation-language.json`, and executable scripts in `scripts/`. Catalog timing includes HTTP/authentication; it is not model throughput or a production-scale benchmark. Both replicas were restored healthy.

Real browser acceptance used Keycloak login, searched 106 shampoo matches, clarified “1 unit of grape, 1 packet of bath towel” with “one serving,” revised the same task to a $10 budget, explicitly accepted a cheaper tea-towel alternative, and approved a fresh $4.09 basket. Confirmation: ORD-7440D42CE8E6 on replica B. Screenshots: `catalog-search.png`, `conversation-clarification.png`, `conversation-alternatives.png`, and `conversation-confirmation.png`.

Run commands are in README.md. Product descriptions/prices are historical source snapshots. Shopper identities, payment references, and execution are test fixtures. Package quantities are used only when supported by catalog metadata; unsupported quantities require clarification. Language coverage is finite.

# Historical validation before catalog/conversation expansion

The following earlier results concern smaller datasets and older model/parser configurations; they do not describe current throughput or catalog size.

# Final app validation — November 24, 2026

This record concerns the runnable app, not a submission report or video.

| Check | Actual result |
|---|---|
| SQLite behavior tests | **76 passed in 1.85s** |
| Real PostgreSQL behavior tests, isolated schemas | **76 passed in 5.64s** |
| Real local-model language acceptance set | **50 / 50 matched** |
| React/TypeScript build and Docker build | Passed |
| Real browser Keycloak login | Passed |
| Free-form request with spelled-out dollar budget | Correct constraints and USDA-priced offers |
| Browser decline-all | Draft closed; no order placed |
| Browser abrupt replica failure | A saved offers; A killed; B placed the approved order |
| Browser purchase retry | Same canonical order ID |
| Automated frozen-build SIGKILL test | B killed; A continued the task; B restored |
| Concurrent approved-order requests | 16 requests, **one distinct order** |
| Wrong shopper, tampered token, foreign payment, missing approval | Rejected |
| Final service health | Both replicas restored; Keycloak, PostgreSQL, local model running |

The real-model acceptance cases and expected/actual output are in `language-evaluation.json`; the end-to-end record is `evaluation.json`. The catalog uses 96 dated USDA produce-price observations (16 organic), plus 16 product-only UCI retail records with explicitly illustrative USD prices. The source rows, original PDF, and SHA-256 are bundled. Customer accounts, payment references, orders, and the acceptance requests remain intentionally synthetic/test artifacts.

## Earlier single-product warmed local baseline

Twelve timed tasks, three clients, eight untimed warmup tasks per configuration, with the real local model and market catalog enabled.

| Configuration | Correct tasks | Tasks/sec | Task p50 | Task p95 |
|---|---:|---:|---:|---:|
| One replica + PostgreSQL + local model | 12 / 12 | 0.76 | 3,775 ms | 4,101 ms |
| Two replicas + PostgreSQL + local model | 12 / 12 | 0.69 | 4,243 ms | 4,569 ms |

Ten two-replica tasks changed replicas between rounds and preserved their offers. There is no measured speedup here: both replicas share one CPU model server, which dominates latency. This small run demonstrates correctness/continuity, not production capacity or statistical significance. The earlier deterministic-parser baseline is retained separately as `evaluation-rules.json`; it must not be described as model-backed performance.

Tested environment: Docker Desktop, arm64, 10 virtual CPUs and approximately 8 GiB assigned memory. The Ollama container is pinned by digest; Qwen2.5 1.5B model ID was `65ec06548149` (986 MB). No GPU or paid API was required.

## Important checks found during development

- Real Keycloak import needed configured scopes and an explicit access-token subject mapper. Startup synchronizes this client's mappings without deleting users or tasks.
- HAProxy must refresh Docker DNS after replica container rebuilds.
- A first language run matched 25/30 cases. Literal USD budgets and unsupported currency, bag-count-only, mixed-fruit and allergy requests now have deterministic checks; the rerun matched 30/30. This finite set is not a guarantee of general language understanding.
- Package weights retain precision; displayed servings use total weight rather than rounding each package first.
- One evaluation attempt was interrupted by an app redeployment. The successful final record was run against the frozen build, after deployments finished.

## Reproduce

```bash
.venv/bin/python -m pytest -q
docker compose run --rm --no-deps \
  -e TEST_DATABASE_URL=postgresql+psycopg://demo:local-demo-password@postgres/shopping \
  buyer python -m pytest -q -p no:cacheprovider
.venv/bin/python scripts/check_language.py
.venv/bin/python scripts/evaluate.py --benchmark --tasks 12 --clients 3
```

PostgreSQL tests create/drop only their own uniquely named test schemas. The evaluation temporarily kills/restores app replicas and creates mock tasks/orders. It does not make purchases or save tokens.

Verified screenshot: `demo-current.png`. Deployment is local development, not a public production service. Host, load-balancer, database, or shared-model high availability; instant JWT revocation; cryptographic human-consent proof; external payment execution; and full ECMA security-profile conformance are not claimed.

## Expanded-fruit validation

Commands: `.venv/bin/python -m pytest -q`; `npm --prefix frontend run build`; `docker compose up -d --build buyer`; `scripts/check_language.py`. PostgreSQL tests use the same isolated-schema command above, with the current tests mounted read-only when the image predates a test-only edit.

Mixed baskets retain per-line source/prices, continue on replica B, enforce combined spending limits, reject a changed second-line price, and produce one order under 12 concurrent retries. Bare fruit counts ask for units. Browser verified grapes + apples suggestions and the disabled approval button until explicit consent; screenshot `mixed-fruit-demo.png`. No new browser purchase was made.

The first expanded-language run passed 36/38; enum-constrained fruit names improved it to 37/38. Explicit per-fruit servings/weights now ground basket quantities in code to prevent duplicated model lines. These finite acceptance tests do not promise arbitrary wording. Earlier failover/performance figures above describe the earlier single-product build; they are not new basket benchmarks.

Final expanded-language run: **38/38 passed**, including singular grape wording, bananas, mixed servings, mixed weights, “each”, ambiguous counts, and under-budget rejection. SQLite: 60 passed in 1.41s; PostgreSQL: 60 passed in 9.01s. Browser basket total checked: $2.53 grapes + $2.99 apples = $5.52; purchase stayed unapproved.

## General-shopping final validation — November 24

Scope: groceries, household supplies, and personal care in a bounded 112-record demonstration catalog. The app does not promise every product or arbitrary wording. USDA produces 96 source records; UCI contributes 16 attributed product-only records. Historical GBP retail prices use a clearly disclosed illustrative 1.25 USD/GBP conversion. Customer/invoice fields are not bundled.

- SQLite: **76 passed in 1.85s**. PostgreSQL isolated schemas: **76 passed in 5.64s**.
- Frontend TypeScript/Vite and final Docker build passed.
- Final live acceptance set: **50/50 passed** (`language-evaluation.json`). Includes fruit, vegetables, household/personal-care combinations, units, package counts, mixed produce/nonfood, and unsupported requests.
- An initial expanded run passed 44/50: the small model asked for inappropriate fruit quantities for nonfood. Explicit known catalog quantities now use deterministic parsing; the UI labels this accurately. More varied phrasing can still use the bounded local model. Unknown capacities are never invented, and spelled-out budgets are not bypassed by the literal parser.
- Browser: real Keycloak login → two tea towels + one bath sponge → exact $4.68 combined total → explicit approval → mock order ORD-A9D2905A0DA4. Retry returned the same order. Screenshot `general-shopping-demo.png`.
- New generic tests cover counts/pack rounding, no invented nonfood weights, generic fruit filtering, mixed-category continuation, concurrent retries, unavailable products, explicit interpretation labels, and spelled-out budget handling.

Commands: `.venv/bin/python -m pytest -q`; `npm --prefix frontend run build`; `docker compose up -d --build buyer`; PostgreSQL test command above; `.venv/bin/python scripts/check_language.py`; `.venv/bin/python scripts/evaluate.py --general-shopping`. The general end-to-end record is separate (`evaluation-general.json`); older performance results are not recast as new multi-category measurements.

Final live general-shopping check: B was killed with SIGKILL; A continued the same stored basket and placed the approved order. Wrong shopper, tampered token, foreign payment reference, and missing approval were rejected. Lost-response retry returned the same order; 16 concurrent submissions produced one distinct order. Both replicas were restored healthy. Actual result: `evaluation-general.json`, 2026-11-24T17:48:19Z.

## Final NLIP/UI audit

See `PROTOCOL_CHECK.md` for authoritative sources, actual SDK-versus-standard differences, and corrections. Final behavior/protocol suite: 74 SQLite tests (1.96s), 74 PostgreSQL tests (6.08s); frontend/Docker builds passed. Updated real-flow record: `evaluation-general.json`, 2026-11-24T17:55:28Z, B → A after SIGKILL, 16 concurrent submissions → one order, both replicas healthy. The prior 50/50 language record predates these protocol/UI-only changes; interpretation code was not changed during this audit.

Removed repeated wording, manual task-ID input, category example buttons, and post-confirmation retry-test UI. Price sources, activity, and redacted protocol messages remain available in collapsed details. Signed-out page checked in browser. Fresh browser sign-in was blocked by automatic approval review's usage limit, so post-cleanup authenticated browser interaction is not claimed; authenticated HTTP and buyer-service integration checks passed.

## Page-flow and basket-price validation

Final SQLite suite: 76 passed in 1.85s; PostgreSQL isolated schemas: 76 passed in 5.64s. TypeScript/Vite and Docker builds passed. Added assertions that the default basket has exact authoritative totals $4.68/$5.25, and three same-priced sponge designs yield one $1.56 option, with original GBP provenance unchanged.

Browser gate usage restriction from the earlier audit had elapsed. Real Keycloak sign-in now passed. Verified request-only page → review URL → $4.68/$5.25 options; refreshing review loaded the same task from the other replica; back/forward restored the request/review pages. Selecting a basket kept purchase disabled until explicit approval. Approval navigated to a separate confirmation URL; refresh returned canonical order ORD-A7D8F253377A ($4.68), with no purchase form. Saved review screenshot: `review-page.png`. This supersedes the earlier browser-verification limitation for the current flow.

Fresh live evaluation (`evaluation-general.json`, 2026-11-24T20:26:01Z): B killed; A continued the basket, 16 concurrent submissions produced one order, lost-response retry returned that order, misuse rejected, and both replicas restored healthy.

Commands: `.venv/bin/python -m pytest -q`; `npm --prefix frontend run build`; `docker compose up -d --build buyer`; PostgreSQL test command above; `.venv/bin/python scripts/evaluate.py --general-shopping`. Prior language and performance records remain labeled by their scope; no unnecessary model/performance rerun was performed for these page/offer-selection changes.

## Subsequent latency fix

After the current-flow baseline above, 110 SQLite tests passed (35.50 s), the Docker/frontend build passed, and 12 real OAuth/NLIP explicit-list requests took 24.36–70.61 ms. See request-latency.json and DECISIONS.md. PostgreSQL's 106-test result above predates the four new parser-only cases; it was not rerun for this change.
