# Short app demonstration

Start `docker compose up -d --build`, open http://localhost:8000, and sign in as `alice` / `alice-demo-password`.

1. Open **Browse the product catalog**, search `shampoo`, and show the source-backed products, snapshot prices, pagination, and fourteen categories. The catalog has 13,341 listings; it is not live stock.
2. Request **“1 unit of grape, 1 packet of bath towel.”** The agent saves the list and asks about the grape quantity. Both items appear in Saved list.
3. For a failure demonstration, note the replica in the redacted NLIP response or task activity, then run `docker compose kill -s SIGKILL replica-a` (or `replica-b`, whichever handled it). Wait for its status to become unavailable.
4. Reply **“one serving.”** The surviving replica continues the same task and keeps the bath towel. Actual bath-towel products appear, not an unannounced tea-towel substitution.
5. Select **Revise request** and say **“set budget to $10.”** The task ID is unchanged. The agent explains the minimum matching total and offers different products as explicit alternatives. The list remains unchanged until an alternative is selected.
6. Choose an acceptable alternative or change the quantity yourself. New quotes require fresh approval; review exact packages and total, tick the checkbox, and place a mock order. No payment or shipment occurs.
7. Restore both replicas: `docker compose start replica-a replica-b`.

Expand **Task activity** and **NLIP messages** to show replica participation, conversation correlation, structured `continueShopping`/`placeOrder` JSON, and credential redaction.

For reproducible verification, run `.venv/bin/python scripts/evaluate_conversation.py`. It checks clarification failover, twelve replayed replies without duplicate turns, rejection of old approvals after revision, ownership/payment/approval misuse, sixteen concurrent purchases producing one order, and catalog-search timing. It restores the failed replica in `finally`.

Describe the contribution as secure continuity of a conversational task and its approval state across replicas. It is not a new load-balancing algorithm, a live Walmart integration, or a production commerce system. The public retail snapshot is sourced data; accounts, stock availability and order execution are intentionally local/demo artifacts.
