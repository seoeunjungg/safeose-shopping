"""The shopping rules. Read search(), then place_order() to follow both rounds."""
import hashlib
import json
import math
from itertools import product as combinations
from dataclasses import asdict
import time
from uuid import uuid4
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from .config import TRANSACTION_LIMIT_CENTS
from .auth import TokenVerifier
from .database import Database, Shopper, PaymentReference, Product, Task, Offer, Order, RetryRecord, TaskEvent, ProductSource, TaskNeed, OfferLine, TaskDialog, TaskTurn, OfferSnapshot
from .schemas import PlaceOrder, GetTask, ListTasks, OrderArguments, DeclineOffers, ContinueShopping, SearchCatalog, StartShopping
from .errors import Problem
from .interpret import interpret
from .catalog import FRUIT, VEGETABLES
from .protocol import parts, response

class ShoppingService:
    def __init__(self, database: Database, verifier: TokenVerifier, replica_id="A", interpreter=None, conversation_planner=None):
        self.database = database
        self.verifier = verifier
        self.replica_id = replica_id
        self.interpreter = interpreter
        from .conversation import ConversationService
        self.conversation = ConversationService(self, conversation_planner) if conversation_planner else None

    def handle(self, msg):
        token, conversation, command = parts(msg)
        claims = self.verifier.verify(token)
        owner = claims["sub"]
        with self.database.sessions() as db:
            if db.get(Shopper, owner) is None:
                raise Problem(403, "unknown_shopper", "This identity has no demo shopping account.")
        if msg.messagetype and msg.messagetype.lower() == 'control':
            reply = response('This shopping demo does not negotiate control parameters.', {'error': {'code': 'unsupported_control'}})
            reply.messagetype = 'control'
            return reply
        scopes = claims.get("scope", "").split()
        needed = "shopping:order" if command and command.get("api") in {"placeOrder", "declineOffers"} else "shopping:read"
        if needed not in scopes:
            raise Problem(403, "missing_scope", "The access token does not permit this operation.")
        try:
            if command is None:
                if conversation:
                    raise Problem(422, "invalid_operation", "Use a structured getTask or placeOrder operation for a follow-up.")
                return self.conversation.start(owner, msg.extract_text()) if self.conversation else self.search(owner, msg.extract_text())
            if command.get('api') == 'startShopping':
                query = StartShopping.model_validate(command)
                if conversation or not self.conversation:
                    raise Problem(422, 'invalid_operation', 'Start a new conversation without a task handle.')
                return self.conversation.start_saved(owner, query.text, query.requestKey)
            if command.get('api') == 'searchCatalog':
                query = SearchCatalog.model_validate(command)
                from .product_search import browse
                from .database import ProductSearch
                from sqlalchemy import func
                with self.database.sessions() as db:
                    count, products = browse(db, query.query, query.category, query.offset, query.limit)
                    items = [{'id': product.id, **self.product_data(db, product.id, 1)} for product in products]
                    categories = [{'name': name, 'count': amount} for name, amount in db.execute(
                        select(ProductSearch.category, func.count()).join(Product, Product.id == ProductSearch.product_id)
                        .where(Product.available.is_(True)).group_by(ProductSearch.category).order_by(ProductSearch.category))]
                return response('Catalog snapshot results.', {'products': items, 'total': count, 'categories': categories, 'offset': query.offset, 'replica': self.replica_id})
            if command.get('api') == 'continueShopping':
                query = ContinueShopping.model_validate(command)
                if conversation != query.taskId:
                    raise Problem(422, 'task_mismatch', 'The conversation and task handles must match.')
                if not self.conversation:
                    raise Problem(422, 'unsupported_operation', 'Conversation mode is not enabled.')
                return self.conversation.reply(owner, query)
            if command.get("api") == "listTasks":
                ListTasks.model_validate(command)
                return self.list_tasks(owner)
            if command.get("api") == "getTask":
                query = GetTask.model_validate(command)
                if conversation != query.taskId:
                    raise Problem(422, "task_mismatch", "The conversation and task handles must match.")
                return self.get_task(owner, query.taskId)
            if command.get("api") == "declineOffers":
                query = DeclineOffers.model_validate(command)
                if conversation != query.taskId:
                    raise Problem(422, "task_mismatch", "The conversation and task handles must match.")
                return self.decline(owner, query.taskId)
            if command.get("api") == "placeOrder":
                order = PlaceOrder.model_validate(command)
                if conversation != order.arguments.taskId:
                    raise Problem(422, "task_mismatch", "The conversation and task handles must match.")
                return self.place_order(owner, order.arguments)
            raise Problem(422, "unknown_operation", "Unsupported shopping operation.")
        except ValidationError:
            raise Problem(422, "invalid_arguments", "The structured request does not match the versioned order schema.") from None

    def search(self, owner: str, text: str):
        if not isinstance(text, str) or not 1 <= len(text) <= 1000:
            raise Problem(422, "invalid_request", "Use a shopping request between 1 and 1,000 characters.")
        need = self.interpreter.parse(text) if self.interpreter else interpret(text)
        now = int(time.time())
        task_id = "task_" + uuid4().hex
        with self.database.sessions.begin() as db:
            shopper = db.get(Shopper, owner)
            db.add(Task(id=task_id, owner=owner, request_text=text, budget_cents=need.budget_cents,
                        status="awaiting_approval", created_at=now))
            db.flush()
            db.add(TaskNeed(task_id=task_id, constraints_json=json.dumps(asdict(need)),
                            interpreter=need.interpretation or (self.interpreter.name if self.interpreter else "rules")))
            db.add(TaskEvent(task_id=task_id, kind="offered", replica=self.replica_id, created_at=now))
            self.create_offers(db, db.get(Task, task_id), need, now)
        return self.get_task(owner, task_id)

    def create_offers(self, db, task, need, now, version=1):
        """Authoritative catalog matching/pricing, shared by single-turn and conversation flows."""
        from .product_search import product_query
        requested = need.items or [{'kind': need.kind, 'grams': need.grams or need.servings * 150}]
        choices = []
        for item in requested:
            query = item.get('query')
            statement = product_query(query) if query and not item.get('kind') else select(Product).where(Product.available.is_(True))
            if item.get('kind'):
                statement = statement.where(Product.kind == item['kind'])
            elif not query or query in {'fruit', 'fresh fruit'}:
                statement = select(Product).where(Product.available.is_(True), Product.kind.in_(FRUIT))
            if item.get('organic', need.organic): statement = statement.where(Product.organic.is_(True))
            if item.get('seasonal', need.seasonal): statement = statement.where(Product.seasonal.is_(True))
            products = list(db.scalars(statement))
            metadata = {row.product_id: json.loads(row.metadata_json) for row in db.scalars(
                select(ProductSource).where(ProductSource.product_id.in_([product.id for product in products])))}
            options = []
            for product in products:
                unit = item.get('unit', 'grams')
                amount = item.get('amount', item.get('grams'))
                source = metadata.get(product.id, {})
                capacity = 1 if unit == 'packages' else source.get({'grams': 'packageGrams', 'units': 'packageUnits', 'milliliters': 'packageMilliliters'}[unit])
                if capacity is None and unit == 'grams' and product.id not in metadata:
                    capacity = product.servings * 150
                if not capacity:
                    continue
                quantity = math.ceil(amount / capacity)
                options.append((product.price_cents * quantity, product.id, product, quantity))
            if not options:
                raise Problem(422, 'no_options', f"No matching {query or item.get('kind') or 'product'} is available with those units/preferences. Try a listed package/count or supported weight; organic/seasonal applies only where sourced.", {'query': query or item.get('kind')})
            choices.append(self.distinct_prices(options))
        shopper = db.get(Shopper, task.owner)
        candidates = []
        for basket in combinations(*choices):
            total = sum(option[0] for option in basket)
            if total <= min(need.budget_cents, shopper.limit_cents, TRANSACTION_LIMIT_CENTS):
                candidates.append((total, tuple(option[1] for option in basket), basket))
        if not candidates:
            minimum = sum(options[0][0] for options in choices)
            largest = max(range(len(choices)), key=lambda index: choices[index][0][0])
            raise Problem(422, 'no_options', f'The lowest matching basket is ${minimum / 100:.2f}, above the ${min(need.budget_cents, shopper.limit_cents, TRANSACTION_LIMIT_CENTS) / 100:.2f} budget/account limit.',
                          {'query': requested[largest].get('query') or requested[largest].get('kind')})
        for total, _, basket in self.basket_options(candidates):
            _, _, first, quantity = basket[0]
            offer = Offer(id='offer_' + uuid4().hex, task_id=task.id, product_id=first.id,
                          quantity=quantity, total_cents=total, version=version, expires_at=now + 1800)
            db.add(offer)
            if len(basket) > 1:
                db.flush()
                for _, _, product, quantity in basket:
                    db.add(OfferLine(offer_id=offer.id, product_id=product.id, quantity=quantity,
                                     unit_price_cents=product.price_cents))
            db.flush()
            contents = self.current_contents(db, offer)
            encoded = json.dumps(contents, sort_keys=True, separators=(',', ':'))
            db.add(OfferSnapshot(offer_id=offer.id, contents_json=encoded,
                                 catalog_hash=hashlib.sha256(encoded.encode()).hexdigest()))

    @staticmethod
    def basket_options(candidates):
        """Keep the cheapest basket, then expose different real product combinations."""
        by_total = {}
        for candidate in sorted(candidates):
            by_total.setdefault(candidate[0], candidate)
        pool = list(by_total.values())
        selected = pool[:1]
        pool = pool[1:]
        while pool and len(selected) < 3:
            def diversity(candidate):
                return min(sum(left != right for left, right in zip(candidate[1], chosen[1])) for chosen in selected)
            choice = min(pool, key=lambda candidate: (-diversity(candidate), candidate[0], candidate[1]))
            selected.append(choice); pool.remove(choice)
        return sorted(selected)

    @staticmethod
    def distinct_prices(options):
        """Choose up to three real price alternatives, not cosmetic same-price clones."""
        selected, totals = [], set()
        for option in sorted(options):
            if option[0] not in totals:
                selected.append(option)
                totals.add(option[0])
                if len(selected) == 3:
                    break
        return selected

    @staticmethod
    def owned_task(db, owner, task_id, lock=False):
        query = select(Task).where(Task.id == task_id, Task.owner == owner)
        if lock:
            query = query.with_for_update()
        task = db.scalar(query)
        if task is None:
            # Identical answer for a nonexistent task or someone else's task.
            raise Problem(404, "task_not_found", "Task not found for this shopper.")
        return task

    def get_task(self, owner, task_id):
        with self.database.sessions() as db:
            task = self.owned_task(db, owner, task_id)
            if self.conversation and task.status == 'processing' and int(time.time()) - task.created_at >= 120:
                db.close()
                self.conversation.expire_processing(owner, task_id)
                return self.get_task(owner, task_id)
            dialog = db.get(TaskDialog, task.id)
            draft = json.loads(dialog.draft_json) if dialog else None
            current_revision = dialog.revision if dialog else 1
            offers = []
            for offer in db.scalars(select(Offer).where(Offer.task_id == task.id, Offer.version == current_revision).order_by(Offer.total_cents, Offer.id)):
                snapshot = db.get(OfferSnapshot, offer.id)
                contents = json.loads(snapshot.contents_json) if snapshot else self.current_contents(db, offer)
                basket = len(contents) > 1
                details = contents[0] if not basket else {
                    'name': 'Shopping basket', 'package': f'{len(contents)} product types', 'quantity': 1,
                    'servings': sum(item['servings'] for item in contents) if all(item['servings'] is not None for item in contents) else None,
                    'organic': all(item['organic'] for item in contents),
                    'seasonal': all(item['seasonal'] for item in contents), 'source': contents[0]['source']}
                offers.append({**details, 'items': contents if basket else [], 'id': offer.id,
                               'version': offer.version, 'totalCents': offer.total_cents, 'expiresAt': offer.expires_at})
            order = db.scalar(select(Order).where(Order.task_id == task_id))
            shopper = db.get(Shopper, owner)
            extracted = db.get(TaskNeed, task.id)
            data = {"revision": current_revision, "draft": draft,
                    "messages": [{"id": turn.id, "role": turn.role, "text": turn.content, "replica": turn.replica, "revision": turn.revision}
                                 for turn in db.scalars(select(TaskTurn).where(TaskTurn.task_id == task.id).order_by(TaskTurn.id))],
                    "constraints": json.loads(extracted.constraints_json) if extracted else None,
                    "interpreter": extracted.interpreter if extracted else "rules", "taskId": task.id, "request": task.request_text, "status": task.status,
                    "budgetCents": task.budget_cents, "limitCents": min(shopper.limit_cents, TRANSACTION_LIMIT_CENTS),
                    "offers": offers, "replica": self.replica_id,
                    "catalog": "market" if dialog or any(offer["source"] for offer in offers) else "synthetic",
                    "paymentReferences": list(db.scalars(select(PaymentReference.reference).where(PaymentReference.owner == owner))),
                    "order": self.order_data(order) if order else None,
                    "events": [{"kind": event.kind, "replica": event.replica, "at": event.created_at}
                               for event in db.scalars(select(TaskEvent).where(TaskEvent.task_id == task_id)
                                                       .order_by(TaskEvent.id))]}
        text = "Your request is saved and being interpreted." if task.status == "processing" else "Your mock order is confirmed." if order else (draft.get('question') or 'Please clarify your shopping request.') if task.status == 'clarifying' and draft else "These offers were declined; no order was placed." if task.status == "declined" else "Here are package options. Review one and explicitly approve its total to place a mock order."
        if task.status == 'awaiting_approval':
            descriptions = []
            for index, offer in enumerate(offers, 1):
                contents = offer.get('items') or [offer]
                names = ' + '.join(f"{item['quantity']} × {item['name']}" for item in contents)
                descriptions.append(f"Option {index}: {names}, total ${offer['totalCents'] / 100:.2f} USD.")
            text = 'Here are matching shopping options:\n' + '\n'.join(descriptions) + '\nSelect an option and explicitly approve its exact total to place a mock order.'
        return response(text, data, task_id)

    @staticmethod
    def current_contents(db, offer):
        lines = list(db.scalars(select(OfferLine).where(OfferLine.offer_id == offer.id).order_by(OfferLine.id)))
        selections = [(line.product_id, line.quantity) for line in lines] if lines else [(offer.product_id, offer.quantity)]
        return [{'productId': identifier, **ShoppingService.product_data(db, identifier, quantity)} for identifier, quantity in selections]

    @staticmethod
    def product_data(db, product_id, quantity):
        product = db.get(Product, product_id)
        provenance = db.get(ProductSource, product_id)
        source = json.loads(provenance.metadata_json) if provenance else None
        servings = math.floor(source['packageGrams'] * quantity / 150) if source and source.get('packageGrams') and product.kind in (FRUIT | VEGETABLES) else None if source else product.servings * quantity
        return {'name': product.name, 'category': source.get('category', 'Groceries') if source else 'Groceries', 'package': product.package, 'quantity': quantity,
                'servings': servings, 'organic': product.organic, 'seasonal': product.seasonal,
                'source': source, 'totalCents': product.price_cents * quantity}

    def decline(self, owner, task_id):
        with self.database.write_transaction() as db:
            task = self.owned_task(db, owner, task_id, lock=True)
            if task.status == "ordered":
                raise Problem(409, "already_ordered", "This order was already placed and cannot be declined.")
            if task.status != "declined":
                task.status = "declined"
                db.add(TaskEvent(task_id=task.id, kind="declined", replica=self.replica_id, created_at=int(time.time())))
            db.commit()
        return self.get_task(owner, task_id)

    def list_tasks(self, owner):
        with self.database.sessions() as db:
            tasks = db.scalars(select(Task).where(Task.owner == owner)
                               .order_by(Task.created_at.desc(), Task.id).limit(20))
            items = [{"id": task.id, "request": task.request_text, "status": task.status,
                      "createdAt": task.created_at} for task in tasks]
        return response("Your recent shopping tasks.", {"tasks": items, "replica": self.replica_id})

    @staticmethod
    def order_data(order):
        return {"id": order.id, "offerId": order.offer_id, "totalCents": order.total_cents,
                "currency": order.currency, "createdAt": order.created_at,
                "createdByReplica": order.created_by_replica, "mock": True}

    def place_order(self, owner: str, args: OrderArguments):
        if not args.approval.approved:
            raise Problem(403, "approval_required", "Explicit approval is required; no order was placed.")
        body = args.model_dump(exclude={"idempotencyKey"})
        fingerprint = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        for attempt in range(2):
            try:
                with self.database.write_transaction() as db:
                    task = self.owned_task(db, owner, args.taskId, lock=True)
                    self.check_payment(db, owner, args.paymentAccount)
                    previous = db.scalar(select(RetryRecord).where(
                        RetryRecord.owner == owner, RetryRecord.key == args.idempotencyKey))
                    if previous:
                        if previous.request_hash != fingerprint:
                            raise Problem(409, "retry_conflict", "This retry key was already used with different arguments.")
                    else:
                        order = self.find_or_create_order(db, task, args)
                        db.add(RetryRecord(owner=owner, key=args.idempotencyKey,
                                           request_hash=fingerprint, order_id=order.id))
                    db.commit()
                return self.get_task(owner, args.taskId)
            except IntegrityError:
                # Different task locks can race for the same owner/key. Roll back,
                # then read the winner's committed retry record on the next attempt.
                if attempt == 1:
                    raise Problem(409, "concurrent_update", "Another request changed this task. Retry the same operation.") from None

    @staticmethod
    def check_payment(db, owner, reference):
        payment = db.get(PaymentReference, reference)
        if payment is None or payment.owner != owner:
            raise Problem(403, "payment_not_allowed", "This payment reference is not available to this shopper.")

    def find_or_create_order(self, db, task, args):
        existing = db.scalar(select(Order).where(Order.task_id == task.id))
        if existing:
            same = (existing.offer_id == args.offerId and existing.offer_version == args.offerVersion
                    and existing.payment_reference == args.paymentAccount and existing.currency == args.currency
                    and existing.approved_max_cents == args.approval.maxTotalCents)
            if not same:
                raise Problem(409, "already_ordered", "This task already has a different approved order.")
            return existing

        offer = self.check_offer(db, task, args)
        # The only order-creation site. No external payment or shipping side effect.
        order = Order(id="ORD-" + uuid4().hex[:12].upper(), task_id=task.id, owner=task.owner,
                      offer_id=offer.id, offer_version=offer.version, payment_reference=args.paymentAccount,
                      total_cents=offer.total_cents, approved_max_cents=args.approval.maxTotalCents,
                      currency="USD", created_at=int(time.time()), created_by_replica=self.replica_id)
        db.add(order)
        db.add(TaskEvent(task_id=task.id, kind="ordered", replica=self.replica_id, created_at=int(time.time())))
        task.status = "ordered"
        db.flush()
        return order

    @staticmethod
    def check_offer(db, task, args):
        if task.status != "awaiting_approval":
            raise Problem(409, "invalid_task_state", "This task is not awaiting approval.")
        offer = db.get(Offer, args.offerId)
        if offer is None or offer.task_id != task.id or offer.version != args.offerVersion:
            raise Problem(409, "invalid_offer", "The selected offer does not belong to this task or its version changed.")
        dialog = db.get(TaskDialog, task.id)
        if dialog and offer.version != dialog.revision:
            raise Problem(409, 'stale_approval', 'The request changed after these offers. Review the latest basket and approve again.')
        if offer.expires_at <= int(time.time()):
            raise Problem(409, "expired_offer", "This offer expired. Please request fresh suggestions.")
        lines = list(db.scalars(select(OfferLine).where(OfferLine.offer_id == offer.id)))
        total = 0
        for product_id, quantity, quoted_price in ([(line.product_id, line.quantity, line.unit_price_cents) for line in lines]
                                                  if lines else [(offer.product_id, offer.quantity, None)]):
            product = db.get(Product, product_id)
            if not product.available or quoted_price is not None and quoted_price != product.price_cents:
                raise Problem(409, 'offer_changed', 'A product or price changed. Request fresh suggestions and approve again.')
            total += product.price_cents * quantity
        if total != offer.total_cents:
            raise Problem(409, 'offer_changed', 'The price changed. Request fresh suggestions and approve again.')
        snapshot = db.get(OfferSnapshot, offer.id)
        if snapshot:
            encoded = json.dumps(ShoppingService.current_contents(db, offer), sort_keys=True, separators=(',', ':'))
            if hashlib.sha256(encoded.encode()).hexdigest() != snapshot.catalog_hash:
                raise Problem(409, 'offer_changed', 'Product details changed. Request fresh offers and approve again.')
        shopper = db.get(Shopper, task.owner)
        if total > min(task.budget_cents, shopper.limit_cents, TRANSACTION_LIMIT_CENTS, args.approval.maxTotalCents):
            raise Problem(403, "spending_limit", "The current price exceeds the task budget, shopper limit, or approved amount.")
        return offer
