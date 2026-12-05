# NLIP and shopping-flow check — November 24, 2026

Sources checked:
- ECMA-430 first edition, December 2025: https://ecma-international.org/wp-content/uploads/ECMA-430_1st_edition_december_2025.pdf
- ECMA-431 HTTP binding: https://ecma-international.org/wp-content/uploads/ECMA-431_1st_edition_december_2025.pdf
- Official SDK: https://github.com/nlip-project/nlip_sdk/blob/main/nlip_sdk/nlip.py
- Official session helper: https://github.com/nlip-project/nlip_server/blob/main/nlip_server/server.py
- Installed packages: `nlip-sdk==0.1.3`, `nlip-server==0.1.3`.

## Verified wire profile

The first submessage uses `format`, `subformat`, and `content`; additional parts use `submessages`. Plain English requests/replies use `text/english`. OAuth bearer credentials are carried in `token/authentication`, conversation handles in `token/conversation`, and the application-owned versioned order payload in `structured/JSON`. No `subexchanges` field or invented NLIP order field is used.

SDK 0.1.3 emits legacy `authorization` from its authentication helper. The app uses the SDK's actual SubMessage model with standard `authentication` instead. Incoming legacy forms remain accepted, but duplicate credentials across prefixes are rejected. Authentication/conversation suffixes are supported. Successful responses echo peer tokens unchanged, extending the SDK session helper's conversation-only behavior. Credentials remain server-side and are redacted from both directions of browser traces.

Envelope names/formats accept case variants. Application JSON keys and opaque tokens are not case-normalized. Both `/nlip` and `/nlip/` accept HTTP POST directly. Control requests cannot trigger shopping. Malformed/unauthenticated failures return safe NLIP errors without reflecting credentials.

The app remains a local development profile: no certification of arbitrary modalities, every mandatory exchange/error behavior, complete HTTP binding, or ECMA-434 production security-profile conformance is claimed. Prototype HTTP is local-only; public deployment requires the corresponding encrypted transport/security work.

## Verified application flow

1. Shopper signs in through Keycloak authorization code + PKCE.
2. Buyer sends text plus the OAuth token inside NLIP to the load balancer.
3. A replica verifies identity/scope, interprets the request, calculates offers from the catalog, and persists owner, constraints, offers/lines, and status in PostgreSQL.
4. Reply includes English suggestions, structured offer data, and the durable conversation handle.
5. Shopper selects an offer, reviews its exact total/payment reference, and explicitly approves. The buyer constructs versioned `placeOrder` JSON with task/offer/version, payment reference, approval, currency, and retry key.
6. Either replica verifies ownership, payment-reference access, offer availability/price/version, expiry, combined budget/$50 limit, and approval. A transaction/unique task-order constraint prevents duplicate orders.
7. Confirmation and canonical order ID are durable. Lost-response retries return that order; changed operations conflict. Recent requests reopen through authenticated `getTask`, not a new purchase.

## Actual checks

- SQLite: 74 passed in 1.96s.
- PostgreSQL isolated schemas: 74 passed in 6.08s.
- TypeScript/Vite and Docker builds: passed.
- Real Keycloak/NLIP evaluation at 2026-11-24T17:55:28Z: B killed with SIGKILL; A continued the same basket; lost-response retry returned the same order; 16 concurrent submissions produced one distinct order. Wrong owner, tampered token, foreign payment, and missing approval rejected. Both replicas restored healthy. See `evaluation-general.json`.
- New protocol tests cover authentication prefixes, suffixes, duplicates, direct HTTP endpoint, field casing, application-content preservation, token echo, response redaction, and control/data separation.
- Simplified signed-out page verified in browser. A new browser sign-in check was blocked by automatic approval review's usage limit. The authenticated flow above was verified by the live HTTP evaluation and buyer/replica tests, not a new browser run after cleanup.

Commands: `.venv/bin/python -m pytest -q`; PostgreSQL Compose test command in `VALIDATION.md`; `npm --prefix frontend run build`; `docker compose up -d --build buyer`; `.venv/bin/python scripts/evaluate.py --general-shopping`.

## Later page-flow verification

The browser usage-limit restriction noted above elapsed. Real browser sign-in and the new request/review/confirmation navigation passed, including refresh and back/forward. Current full behavior suite: 76 tests on each database. NLIP/authentication behavior is unchanged by this UI/price-option update. Latest actual flow result is `evaluation-general.json` at 2026-11-24T20:26:01Z.

## November 28 implementation review

Verified the existing SDK adapter/authentication/correlation paths in code and the real browser trace. OAuth remains token/authentication within NLIP; structured JSON placeOrder is required. Owner derives only from verified subject; browser traces redact credentials. Private buyer API/auth and replica NLIP responses have no-store headers. Live checks rejected plain yes, client-supplied total, missing/low/stale approval, wrong owner, and foreign payment. All119 tests pass on both database engines. No new full-standard certification claim; earlier numbers above remain historical.

## Final submission structure recheck — December 4, 2026

Rechecked ECMA-430 clauses5–6 and the official SDK source, then generated an actual order envelope using the installed pinned SDK (0.1.3) and validated both SDK round-trip and the application PlaceOrder schema. Current upstream uses authentication directly; the installed0.1.3 helper still reports authorization, so the existing explicit token/authentication adapter remains correct. No SDK upgrade or application code change was made.

Confirmed required format/subformat/content, ordered submessages, optional MessageType, text/english, token/authentication, token/conversation, structured/JSON with nested JSON object (not a serialized JSON string). Task ID in the conversation handle matches placeOrder.arguments.taskId; the operation is application-defined content, not an NLIP-reserved command. Exact peer-token echo, case-insensitive envelope handling without modifying application payload/opaque credentials, duplicate-token rejection, control-message separation and two-way browser credential redaction remain covered.

Focused command: `.venv/bin/python -m pytest -q tests/test_shopping.py -k 'nlip or token or envelope or redacted or control or echoed or exported_schema' -p no:cacheprovider` — **9 passed,70 deselected,0.55s**. Equivalent buyer-container command with TEST_DATABASE_URL=postgresql+psycopg://demo:local-demo-password@postgres/shopping — **9 passed,70 deselected,0.84s**, isolated test schemas. These are focused reruns, not another full137-test run or fresh live OAuth browser purchase.

The actual shopping structures are correct for this supported profile. Full protocol/security conformance remains explicitly unclaimed, including arbitrary modalities and production ECMA-434 profiles. ECMA-430§7.1 permits encryption omission for prototype development; the local HTTP setup must not be described as a deployed secure transport. Official sources: https://ecma-international.org/wp-content/uploads/ECMA-430_1st_edition_december_2025.pdf and https://github.com/nlip-project/nlip_sdk/blob/main/nlip_sdk/nlip.py .
