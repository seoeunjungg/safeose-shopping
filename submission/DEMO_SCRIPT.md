# Author-recorded demo: target 3 minutes 40 seconds

Record your own screen and voice. This is the author-presented pitch/demo required by SafeOSE; it is not an automated or synthetic narration. Use a normal browser and a terminal side by side. Do not show real passwords, tokens, unrelated tabs, or notifications. The seeded local demo credentials are public fixtures.

## Before recording (not part of the video)

From the project directory:

```bash
docker compose up -d --build
curl -fsS http://localhost:8000/api/system
docker compose start replica-a replica-b
```

Wait for all services/model download. Sign in at http://localhost:8000 as Alice. Make a rehearsal request if needed, then start a NEW request for recording. Keep a terminal in this same directory; have both stop commands ready but run only the one matching the first replica. Set text size so the task URL, replica badge, products, consent and confirmation are readable.

On macOS press Shift-Command-5, choose Record Selected Portion or Entire Screen, open Options and select your microphone. Save to a location you can find. Do a ten-second microphone test first, listen to it, then record the real take. No face camera is necessary unless the organizers separately request one. Aim for 3–5 minutes INCLUDING opening and closing; do not speed up the failover so much that reviewers cannot see it.

## 0:00–0:30 — problem and contribution

Say: “I'm Seoeun Jung from the University of Illinois Urbana-Champaign. This is Secure Task Continuity for Load-Balanced NLIP Shopping Agents. A shopper should be able to start on one replica and finish on another, keeping the basket and creating at most one mock order. The security question is whether ownership, approval, and spending restrictions survive that handoff.”

Show the app's Task continuity diagram. Say: “The buyer sends NLIP through one load-balanced endpoint to either replica. Both use shared PostgreSQL. Purchases are mocked.”

## 0:30–1:00 — realistic catalog and saved request

Briefly expand the catalog; search shampoo. Say: “The app has 13,341 sourced historical listings across fourteen categories. These are snapshot prices, not live stock. The model helps interpret requests, while code controls offers and purchases.”

Close the catalog. Submit exactly:

> I need shampoo and conditioner under $20

Show the saved list, both unresolved quantities, and the $20 budget.

## 1:00–1:35 — prove the switch

Expand NLIP messages. Point to the initial response's replica, unchanged task/conversation ID, authentication token REDACTED and conversation token. Do not read the entire JSON aloud.

Say: “This task was saved on replica A [or B]. I'm stopping that process now.”

Run the matching command:

```bash
docker compose stop replica-a
# OR, if the first response was B:
docker compose stop replica-b
```

Refresh the SAME URL. Show the first replica as unavailable. Say: “I have not changed endpoints or rebuilt my basket. The surviving replica loads the same owned task.”

## 1:35–2:20 — clarify, review, approve

Reply `one bottle each`; choose the explicit hair-conditioner option. Point to original request/current products and $20 budget. Choose the LOreal pair ($3.42 + $5.45 = $8.87 in the pinned catalog; use the displayed total if different).

Say: “Conditioner was ambiguous, so the agent asked rather than substituting. Here are the exact products, quantities, package sizes, and total. Selecting a basket does not buy it. I must explicitly approve this current offer.”

Check the approval box, then Place mock order. Show canonical order ID and surviving replica. Say: “The second round sends structured JSON placeOrder inside NLIP. The server checks the owner, payment-reference access, current offer, and independent fifty-dollar ceiling. A database transaction and unique task-order constraint prevent duplicate mock orders.”

## 2:20–2:55 — saved history and one-order proof

Copy the TASK_ID from the URL. Start a new request and reopen this completed order from Recent requests & orders. Show the SAME order ID, amount, and original request. Optionally show the redacted placeOrder trace immediately after purchase before history overwrites the last exchange.

Run (replace TASK_ID first):

```bash
docker compose exec -T postgres psql -U demo -d shopping -c "SELECT revision,role,replica FROM task_turns WHERE task_id='TASK_ID' ORDER BY id; SELECT id,total_cents,created_by_replica FROM orders WHERE task_id='TASK_ID'; SELECT count(*) AS order_count FROM orders WHERE task_id='TASK_ID';"
```

Say: “The shared turns show the replica switch. PostgreSQL has exactly one order for this task.”

## 2:55–3:40 — evidence, limits, closing

Show docs/readiness-browser.json or the report's results table. Label these as recorded checks, not a second live experiment.

Say: “Separate recorded checks sent sixteen concurrent purchase requests and got one order. A deliberately lost purchase response recovered the same confirmation without reapproval. The final suite passed 137 tests on SQLite and 137 on PostgreSQL, plus two frontend regressions. Unauthorized shoppers could not read or change another shopper's tasks. A fresh-volume setup also passed.”

Say: “This is a reproducible local Docker Compose prototype. It does not execute real payments or claim production hosting. In-flight model failure uses a bounded 120-second retry window; that slower experiment is documented separately. The main result is secure continuity of the same shopping task and approval across replicas. The code, setup, tests, and evidence are in the public repository.”

Stop recording. Restore both replicas:

```bash
docker compose start replica-a replica-b
```

## Recording handoff

Save as `safeose-shopping-demo.mov` or `.mp4`. Watch the entire take: duration 3–5 minutes, your voice audible, URL/task and replica change readable, approval shown, canonical confirmation and one-order count visible. Do not claim a different task's evidence is this live task. Send Codex the file path to check duration/format and package or link it. A script is not a finished video.
