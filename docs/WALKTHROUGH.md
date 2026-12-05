# Follow the implementation

## 1. Request → bounded draft

The React request page calls the buyer's `/api/search`. The buyer builds an SDK NLIP message with English text and an OAuth token submessage. HAProxy forwards it to either replica.

`ShoppingService.handle()` authenticates the token, checks scope and registered shopper, then dispatches. Compose enables the conversational planner; the old one-shot path is kept only for compatibility/baselines.

`ShoppingPlanner.plan()` uses explicit quantity parsing where possible and local Qwen2.5 3B for other wording. It normalizes packet/pack/package and weight/volume units, preserves other items during a revision, and grounds product queries in the user's messages. Model-generated price/identity/approval fields are not accepted. Metadata such as `budgetCents` cannot become a product. Duplicate model lines cannot duplicate basket quantities.

## 2. Save before asking a question

`ConversationService.start()` creates a Task, TaskDialog and user/assistant TaskTurn rows. An ambiguous grape count becomes `clarifying`, with the rest of the list retained. No offer/order is fabricated to fill missing information.

A reply uses structured `continueShopping` JSON inside NLIP: task ID, expected revision, text and message key. `reply()` reads the owned draft, plans outside the write lock, then takes the same task lock used by ordering. It rechecks revision/state before committing. A message-key fingerprint makes a lost-response retry idempotent. A different concurrent reply cannot overwrite the first one's state.

## 3. Retrieve → authoritative offers

`product_search.py` searches product names/brands, not arbitrary category words. It stems simple plurals, respects compound product phrases, and applies conservative category hints. Exact fresh-fruit queries use the source-backed produce kinds, so grapes do not become grape-flavored candy.

`create_offers()` uses only database prices and known package capacities. Missing capacities cannot become guessed piece weights/bottle volumes. Counts/weights round up to whole listings. It preserves the lowest-priced basket and shows different real product combinations, within both the task budget and shopper limit.

A no-match/over-budget result stays a clarification task. Related products are merely proposals; accepting a replacement is an explicit user revision, not an automatic substitution.

Offers have a revision and expiry. OfferLine records store product IDs, quantities and quoted unit prices. OfferSnapshot freezes the complete displayed contents and a catalog fingerprint; getTask continues to display that exact quote. A changed package/product/price requires new offers and approval.

## 4. Review → one order

Only the order button creates `placeOrder` JSON. Chat text and alternative selection cannot create an order.

`place_order()` verifies explicit approval, task ownership, payment-reference ownership, retry-key fingerprint and current task state under a transaction/row lock. `check_offer()` checks task/offer/version, expiry, the current conversation revision, availability, prices, snapshot integrity and the minimum of task budget, account limit and approved maximum.

`find_or_create_order()` is the sole order-creation site. Unique order-per-task and owner/retry-key constraints prevent duplicates. An order/revision race is serialized: either the order commits and closes the task, or the revision wins and the previous approval is rejected.

## 5. Shared state, no sticky sessions

PostgreSQL holds draft, turns, revision, offers, snapshots, events, orders and retry records. Replica memory contains no task continuation state. The buyer holds only its OAuth browser session and sends NLIP through one load-balanced endpoint.

The UI routes request → conversation/review → confirmation. Refresh reopens a task through authenticated getTask. Revising an existing conversation retains its task ID and resets selection/consent for fresh quotes. Price-source assumptions and technical traces are collapsed details.

## Data and bootstrap

`seed()` bulk-loads sourced records and search entries without resetting tasks/orders. Tables added for this extension are additive; no old research files or existing orders are deleted. Source URL/date/license/hash records are in `data/sources`. The original small catalog is an explicit test fixture only.

Read `tests/test_conversation.py` for ownership, message retries, revision/order races, old-approval rejection, immutable quote details, actual bath-towel matching and explicit alternatives. `scripts/evaluate_conversation.py` exercises the real OAuth/NLIP stack and process failure; `scripts/check_conversation_language.py` records finite model-wording acceptance cases.
