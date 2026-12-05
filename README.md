# Orchard — secure continuity for NLIP shopping agents

A local shopping-agent app with **13,341 sourced catalog listings, saved multi-turn conversations, two interchangeable replicas, and shared PostgreSQL state**. It clarifies quantities, remembers list changes, suggests explicit alternatives, and requires approval of an exact, versioned basket before creating one mock order.

Product data is a historical snapshot, not live store inventory. Checkout/payment execution is mocked. This is an independent SafeOSE research prototype, not a Walmart integration.

## Submission artifacts

Author: Seoeun Jung, University of Illinois Urbana-Champaign. [ACM-format report](output/pdf/report.pdf), [author recording script](submission/DEMO_SCRIPT.md), and [submission packet/status](submission/SUBMISSION.md). The demo video is pending author recording; the script is not a video.

## Run

Start Docker Desktop and run these commands from the directory containing `compose.yaml`:

```bash
docker compose up -d --build
```

Open **http://localhost:8000**. Sign in through Keycloak:

| Shopper | Local demo password |
|---|---|
| alice | alice-demo-password |
| bob | bob-demo-password |

First startup downloads container images and local Qwen2.5 3B weights (about 1.9 GB). Allow several minutes; approximately 8 GiB of Docker memory is recommended for the tested local setup. The model runs locally without a paid API key. Model weights and runtime databases are not included in the source ZIP. Later starts preserve tasks and orders.

```bash
docker compose ps
docker compose logs --tail 30 buyer replica-a replica-b init
# Stop without deleting the database volume:
docker compose down
```

Ports **8000, 8001, 8080 and 8404** must be free. Use `localhost`, not `127.0.0.1`, because OAuth redirect and origin checks use that host. These addresses are deliberately local defaults, not machine-specific file paths. Refresh after a UI update. A buyer-container restart expires its in-memory browser session; sign in again and reopen a saved request.

## Fast judge demo (about 60 seconds after sign-in)

1. Request **“Could you find some shampoo and conditioner for under twenty dollars?”**
2. The saved clarification retains both products and the $20 budget. In **NLIP messages**, note the response replica. Stop that replica (`docker compose stop replica-a` if it was A; otherwise use replica-b).
3. Refresh the same task URL. Reply **“one bottle each”**, then explicitly choose **hair conditioner**.
4. Review the full listing names, package quantities, line prices and basket total. The LOreal pair in the pinned snapshot costs **$8.87**; use the amount actually displayed.
5. Select the basket, check its approval box and click **Place mock order**. The confirmation identifies the surviving replica.
6. Reopen the order from **Recent requests & orders**; the same order ID returns. Reset with `docker compose start replica-a replica-b`.

The first round produces catalog suggestions after any necessary clarification. The second round is an explicit current-offer approval sent as structured JSON `placeOrder`; chat text alone cannot purchase. All traffic continues through the same buyer/load-balanced endpoint.

## Try revision and recovery

1. Request **“1 unit of grape, 1 packet of bath towel.”**
2. The agent saves both items and asks whether the grape quantity means a serving, weight, or package.
3. Reply **“one serving.”** The bath towel remains on the list; another replica can continue the conversation.
4. Review matching baskets. Choose **Revise request** and say **“set budget to $10.”**
5. The agent explains why the current basket does not fit and proposes explicitly labeled different products. Nothing is substituted until you choose one or ask for a replacement.
6. Review the new products/packages/total, tick approval, and place the mock order. Earlier quotes/approvals cannot authorize a revised list.

Other examples: “two bottles of shampoo,” “one tube of toothpaste,” “500 ml of Head and Shoulders shampoo,” “add one packet of rice,” “remove shampoo,” or “replace bath towel with tea towels.” Missing quantities trigger a question. Whole listings/packages are rounded up; individual produce-piece weights are not invented. If a source count and size do not establish a per-item or whole-listing size, the catalog says **total unspecified** and does not use that size to fulfill a weight/volume request. Package-count purchases remain available.

**Browse the product catalog** supports keyword/phrase search, category filters, pagination, source-sized packages and snapshot prices. Language coverage is finite; allergies, unverifiable exclusions, and non-USD currency requests are not silently treated as satisfied.

## Architecture and code

```text
React request → conversation/review → explicit approval → confirmation
     |
Python buyer client (OAuth code + PKCE; token held server-side)
     | NLIP text + authentication token + conversation token/application JSON
HAProxy (no sticky sessions)
     |                              |
Replica A                       Replica B
     +--------- PostgreSQL ----------+
       task drafts, turns, revisions, immutable offers, orders, retry keys
```

| File | Responsibility |
|---|---|
| `app/planner.py` | Interpret initial requests and revisions; normalize quantities; bound model output |
| `app/conversation.py` | Save clarification history, handle reply retries, and commit revisions under the task lock |
| `app/product_search.py` | Search actual product names/brands with conservative token/phrase matching |
| `app/shopping.py` | Calculate/store offers and enforce ownership, payment access, approval, limits and one order per task |
| `app/database.py` | Shared durable records, indexes, constraints and transactions |
| `app/protocol.py` | Real SDK envelopes, standard token naming/echo, validation and redaction |
| `app/client.py` | Browser sessions/CSRF and buyer-to-shopping NLIP requests |
| `frontend/src/ConversationPanel.tsx` | Saved dialogue, clarification choices and explicit alternative selection |

The local model extracts proposed shopping constraints; it cannot set catalog prices, change identity, approve or place an order. Deterministic parsing grounds clear quantities. Missing/uncertain requirements stay in a durable `clarifying` task. Every revision creates fresh offers and resets approval. Snapshot fingerprints detect product/package changes even when price stays the same.

NLIP uses `text/english`, `token/authentication`, `token/conversation`, and `structured/JSON`. The pinned SDK's legacy authorization-token helper is adapted to ECMA-430; credentials are redacted from both directions of the browser trace. See [the protocol audit](docs/PROTOCOL_CHECK.md). Production ECMA-434/security-profile conformance is not claimed.

## Data

- **13,229** selected listings from PromptCloud's *Walmart Product Data 2019*, dataset version 1, publisher-declared CC0. Names, brands, prices and source URLs are retained; no customer/location fields are imported.
- **96** USDA fruit/vegetable price observations from November 20, 2026.
- **16** attributed UCI retail records; their historical GBP prices use a clearly disclosed illustrative USD conversion. These are distinct from the direct USD retail snapshot.
- Fourteen normalized categories. Source rows/metadata, import scripts, licenses and SHA-256 records are described in [data/README.md](data/README.md).

The original small synthetic catalog is retained only for explicit preview and isolated baseline tests. It is not the default Compose catalog. `CONVERSATION_MODE=true` enables the current multi-turn flow; the prior one-shot handler remains for compatibility/baseline tests and shares the same offer/order enforcement.

## Reproduce checks

```bash
# Optional host test tools; the Docker app itself needs no host Python or Node:
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest -q

# PostgreSQL tests own and remove only their isolated test schemas:
docker compose run --rm --no-deps \
  -e TEST_DATABASE_URL=postgresql+psycopg://demo:local-demo-password@postgres/shopping \
  buyer python -m pytest -q -p no:cacheprovider

# Real Keycloak/NLIP, clarification failover, stale-approval and retry checks:
.venv/bin/python scripts/evaluate_conversation.py

# Local-model multi-turn wording cases; mount output documentation directory:
docker compose run --rm --no-deps -v "$PWD/docs:/demo/docs" \
  buyer python scripts/check_conversation_language.py

# Portable source archive (no sessions, database, credentials or model weights):
.venv/bin/python scripts/package_app.py
```

The live evaluation temporarily kills/restores one replica and creates mock tasks/orders. Current results: **137 Python tests passed on each database** plus **2 frontend regression tests**. The prior **14/14 multi-turn language scenarios** remain a bounded language baseline. A fresh-stack replica-failure/retry check also produced one order from 16 concurrent submissions. See [validation](docs/VALIDATION.md), [the short demo](docs/DEMO.md), and [the code walkthrough](docs/WALKTHROUGH.md). Earlier single-turn language/throughput measurements are retained as historical records, not current model-capacity claims.

## Shopping authorization check

After starting Docker, run `.venv/bin/python scripts/check_shopper_isolation.py` with the local Python dependencies installed. It signs in as the synthetic Alice/Bob accounts, verifies task/history isolation across the shopping lifecycle, and creates one mock order. Results are saved to `docs/shopper-isolation.json`. Unit/regression tests cover both replicas, foreign offers/payment references, revision/retry ownership, and logout. Private API/auth/NLIP responses carry `Cache-Control: no-store`.

## Reproducibility and deployment limits

The current source was verified as a clean local Git checkout of the packaged working snapshot, with no `.venv`, `node_modules`, runtime databases or model weights, a no-cache application build, and newly created Compose PostgreSQL/model volumes. Fresh seeding, OAuth login and a full mock purchase were tested. An MIT software license is included. The public repository is https://github.com/seoeunjungg/safeose-shopping (published and anonymously accessible December 4, 2026). The ACM report is included; author recording and HotCRP submission remain pending. The recorded fresh-volume build above used the local snapshot before publication.

Default Compose requires the local model service and an initial approximately 1.9 GB model download even though supported explicit requests avoid inference. It does not require an API key. `SHOPPING_MODEL` selects another model, but alternate models have not been validated. `SHOPPING_INTERPRETER=rules` is a legacy-parser setting, not a download-free mode for the current conversation flow. Startup pulls public images/dependencies/model artifacts; fully offline startup has not been verified.

For another local machine: install current Docker Desktop/Compose v2, allocate approximately 8 GiB of Docker memory, allow download time and keep the four local ports free. The verified host is macOS with ARM64 Docker containers; other architectures have not been exercised here.

Hosting remains unverified and requires coordinated HTTPS hostname/origin/OAuth redirect/issuer settings, production identity-provider configuration and replacement of demo credentials, secure secrets, persistent database/model storage, database migrations and backups, and a durable buyer-session store if the buyer itself is replicated. Local Keycloak uses development mode; local HTTP/cookies are not a production security profile. The shopping replicas share durable tasks, but restarting the buyer signs its browser sessions out.

The closest project framing is **Area 06: single-agent access control**, with structured NLIP content as supporting work. This is an inference about fit, not a category confirmed by the professor. The replicas run the same agent implementation; independently developed-agent interoperability, privilege-delegation chains, token revocation beyond expiry/session logout, tamper-evident audit logs, and full ECMA-434 certification are not claimed. The official [SafeOSE judging framework](https://safe-ose.github.io/hackathons.html) weights problem definition 10%, ecosystem use 20%, implementation 30%, evaluation 25%, and reproducibility/clarity 15%.

Frontend selection regression checks (Docker only):

```bash
docker run --rm -v "$PWD/frontend:/work:ro" -w /work node:24-alpine node --test test/catalogRequest.test.ts
```
