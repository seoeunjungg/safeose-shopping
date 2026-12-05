"""Durable clarification/revision loop. All commits use the same task lock as orders."""
from dataclasses import asdict
import hashlib
import json
import math
import time
from uuid import uuid4
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from .database import Task, TaskDialog, TaskTurn, TaskNeed, TaskEvent
from .errors import Problem
from .interpret import ShoppingNeed
from .planner import Draft, is_produce, pending_index
from .model import literal_budget
from .product_search import food_kind


def constraints(draft):
    lines = []
    for item in draft['items']:
        amount, unit = item['amount'], item['unit']
        if unit in {'servings', 'kilograms', 'pounds', 'ounces'}:
            amount *= {'servings': 150, 'kilograms': 1000, 'pounds': 453.59237, 'ounces': 28.349523125}[unit]
            unit = 'grams'
        elif unit == 'liters':
            amount *= 1000
            unit = 'milliliters'
        if unit in {'units', 'packages'} and not float(amount).is_integer():
            raise Problem(422, 'quantity_clarification', 'Please use whole unit/package counts, or a supported weight or volume.')
        if amount > (15000 if unit == 'grams' else 100000 if unit == 'milliliters' else 100):
            raise Problem(422, 'quantity_clarification', 'Please reduce that quantity to at most 100 units/packages, 15 kg, or 100 liters.')
        lines.append({'query': item['query'], 'kind': food_kind(item['query']), 'amount': amount,
                      'unit': unit, 'organic': item['organic'], 'seasonal': item['seasonal']})
    grams = sum(line['amount'] for line in lines if line['unit'] == 'grams')
    return ShoppingNeed(math.ceil(grams / 150), draft['budgetCents'] or 5000, False, False, None,
                        grams=grams or None, items=lines, interpretation='Conversational catalog planner')

class ConversationService:
    def __init__(self, shopping, planner):
        self.shopping, self.planner = shopping, planner
        self.database = shopping.database

    def plan(self, text, previous=None):
        try:
            return Draft.model_validate(self.planner.plan(text, previous, product_exists=self.product_exists)).model_dump()
        except ValidationError:
            raise Problem(422, 'invalid_quantity', 'Please use positive quantities and at most eight products.') from None

    def product_exists(self, query):
        from .product_search import product_query
        # Close the lookup transaction before any slower model fallback.
        with self.database.sessions() as db:
            return db.scalar(product_query(query).limit(1)) is not None

    def refresh(self, db, task, draft, revision):
        """Resolve only what is known. Never offer a partial or silently substituted basket."""
        draft['suggestions'] = []
        draft['alternatives'] = []
        index = pending_index(draft['items'])
        if not draft['items']:
            task.status = 'clarifying'
            draft['question'] = 'What products would you like? Name an item such as shampoo, rice, or bath towels.'
        elif any(item['query'].lower().strip() in {'food', 'groceries', 'dinner', 'essentials', 'products'} for item in draft['items']):
            task.status = 'clarifying'
            draft['question'] = 'Which specific products would you like? For example, rice, shampoo, or bath towels. I have saved your other items.'
        elif index is not None:
            item = draft['items'][index]
            query = item['query']
            task.status = 'clarifying'
            if is_produce(query) and item.get('amount') and item.get('unit') == 'units':
                serving_label = 'serving' if item['amount'] == 1 else 'servings'
                draft['question'] = f'For {query}, do you mean {item["amount"]:g} {serving_label}, a weight, or whole packages? Individual produce pieces are not priced separately. I have kept the rest of your list.'
                draft['suggestions'] = [f'Use {item["amount"]:g} serving of {query}', f'Use {item["amount"]:g} package of {query}']
            else:
                draft['question'] = f'What quantity of {query} would you like? Use servings or weight for produce, or items/packages for other products. The rest of your list is saved.'
                draft['suggestions'] = [f'Use 1 {"serving" if is_produce(query) else "package"} of {query}']
        elif any(item['query'].lower().strip() == 'conditioner' for item in draft['items']):
            task.status = 'clarifying'
            draft['question'] = 'Which conditioner do you mean: hair, fabric, or skin conditioner? Your quantities, budget and other items are saved.'
            draft['suggestions'] = [f'Replace "conditioner" with "{kind} conditioner"' for kind in ['hair', 'fabric', 'skin']]
        else:
            need = constraints(draft)
            existing = db.get(TaskNeed, task.id)
            if existing:
                existing.constraints_json, existing.interpreter = json.dumps(asdict(need)), need.interpretation
            else:
                db.add(TaskNeed(task_id=task.id, constraints_json=json.dumps(asdict(need)), interpreter=need.interpretation))
            try:
                self.shopping.create_offers(db, task, need, int(time.time()), version=revision)
                task.status = 'awaiting_approval'
                draft['question'] = 'I found matching baskets. Review the exact products, package sizes and total before approving. You can also change your list below.'
                db.add(TaskEvent(task_id=task.id, kind='offered', replica=self.shopping.replica_id, created_at=int(time.time())))
            except Problem as error:
                if error.code != 'no_options': raise
                task.status = 'clarifying'
                draft['question'] = error.message + ' Your list is saved. You can change the quantity or explicitly choose a different product.'
                from .product_search import product_query, words
                from .database import Product
                query = error.details.get('query') or ''
                terms = words(query)
                if terms:
                    related = db.scalars(product_query(terms[-1]).where(Product.price_cents <= min(draft['budgetCents'] or 5000, 5000))
                                         .order_by(Product.price_cents, Product.name).limit(20))
                    for product in related:
                        if set(terms).issubset(set(words(product.name))): continue
                        title = product.name[:170]
                        draft['alternatives'].append({'name': title, 'priceCents': product.price_cents,
                            'message': f'Replace "{query}" with "{title}"'})
                        if len(draft['alternatives']) == 3: break
        task.budget_cents = draft['budgetCents'] or 5000
        return draft

    def start(self, owner, text):
        draft = self.plan(text)
        import re
        from .planner import NUMBER
        if not re.search(r'\b(buy|find|get|shop|need|want|looking|order|show|suggest)\b|\b' + NUMBER + r'\b', text.lower()):
            from .product_search import product_query
            from .database import Product
            with self.database.sessions() as db:
                if not any(is_produce(item['query']) or db.scalar(product_query(item['query']).limit(1)) is not None for item in draft['items']):
                    raise Problem(422, 'not_shopping', 'I can help with shopping requests. What product would you like to find?')
        now, identifier = int(time.time()), 'task_' + uuid4().hex
        with self.database.sessions.begin() as db:
            task = Task(id=identifier, owner=owner, request_text=text, budget_cents=draft['budgetCents'] or 5000,
                        status='clarifying', created_at=now)
            db.add(task); db.flush()
            draft = self.refresh(db, task, draft, 1)
            db.add(TaskDialog(task_id=identifier, revision=1, draft_json=json.dumps(draft)))
            db.add_all([TaskTurn(task_id=identifier, role='user', content=text, revision=1, replica=self.shopping.replica_id, created_at=now),
                        TaskTurn(task_id=identifier, role='assistant', content=draft['question'], revision=1, replica=self.shopping.replica_id, created_at=now)])
        return self.shopping.get_task(owner, identifier)

    def start_saved(self, owner, text, request_key):
        """Reserve one owned task before inference; repeated submissions resume it."""
        identifier = 'task_' + hashlib.sha256(json.dumps([owner, request_key]).encode()).hexdigest()[:32]
        now = int(time.time())
        draft = Draft(items=[], budgetCents=literal_budget(text), question='Understanding your request. It is saved; you can refresh safely.').model_dump()
        created = False
        try:
            with self.database.write_transaction() as db:
                task = db.get(Task, identifier)
                if task is None:
                    db.add(Task(id=identifier, owner=owner, request_text=text, budget_cents=draft['budgetCents'] or 5000, status='processing', created_at=now))
                    db.flush()
                    db.add(TaskDialog(task_id=identifier, revision=1, draft_json=json.dumps(draft)))
                    db.add(TaskTurn(task_id=identifier, role='user', content=text, revision=1, replica=self.shopping.replica_id, created_at=now))
                    created = True
                elif task.owner != owner or task.request_text != text:
                    raise Problem(409, 'request_conflict', 'This request key was used for a different shopping request.')
                db.commit()
        except IntegrityError:
            created = False
            # Another replica reserved the same owner/key; read its durable task.
            with self.database.sessions() as db:
                task = self.shopping.owned_task(db, owner, identifier)
                if task.request_text != text:
                    raise Problem(409, 'request_conflict', 'This request key was used for a different shopping request.') from None
        if not created:
            return self.shopping.get_task(owner, identifier)
        try:
            draft = self.plan(text)
            with self.database.write_transaction() as db:
                task = self.shopping.owned_task(db, owner, identifier, lock=True)
                dialog = db.get(TaskDialog, identifier)
                if task.status == 'processing' and dialog.revision == 1:
                    draft = self.refresh(db, task, draft, 1)
                    dialog.draft_json = json.dumps(draft)
                    db.add(TaskTurn(task_id=identifier, role='assistant', content=draft['question'], revision=1,
                                   replica=self.shopping.replica_id, created_at=int(time.time())))
                db.commit()
        except Problem as error:
            self.finish_interrupted(owner, identifier, error.message + ' Your original request is saved. Reply below to try again or change it.')
        return self.shopping.get_task(owner, identifier)

    def finish_interrupted(self, owner, task_id, question):
        with self.database.write_transaction() as db:
            task = self.shopping.owned_task(db, owner, task_id, lock=True)
            dialog = db.get(TaskDialog, task_id)
            if task.status == 'processing':
                task.status = 'clarifying'
                dialog.revision += 1  # A late interpreter result cannot overwrite recovery.
                previous = json.loads(dialog.draft_json)
                draft = Draft(items=[], budgetCents=previous.get('budgetCents'), question=question).model_dump()
                draft['retryOriginal'] = True
                dialog.draft_json = json.dumps(draft)
                db.add(TaskTurn(task_id=task_id, role='assistant', content=question, revision=dialog.revision,
                               replica=self.shopping.replica_id, created_at=int(time.time())))
            db.commit()

    def expire_processing(self, owner, task_id):
        # The model HTTP deadline is 75s. A crashed/frozen worker gets 120s before recovery.
        self.finish_interrupted(owner, task_id, 'Interpretation was interrupted. Your original request is saved. Reply below to try again or change it.')

    def previous(self, db, task):
        dialog = db.get(TaskDialog, task.id)
        if dialog:
            draft = json.loads(dialog.draft_json)
            return dialog.revision, {key: value for key, value in draft.items() if key in Draft.model_fields}
        # An old one-shot task can be revised without deleting its original quotes.
        need = db.get(TaskNeed, task.id)
        data = json.loads(need.constraints_json) if need else {}
        lines = data.get('items') or [{'kind': data.get('kind') or 'fruit', 'grams': data.get('grams') or data.get('servings', 1) * 150}]
        items = [{'query': line.get('query') or line.get('kind') or 'fruit', 'amount': line.get('amount', line.get('grams')),
                  'unit': line.get('unit', 'grams'), 'organic': line.get('organic', data.get('organic', False)),
                  'seasonal': line.get('seasonal', data.get('seasonal', False))} for line in lines]
        return 1, {'intent': 'shopping', 'items': items, 'budgetCents': task.budget_cents, 'question': ''}

    def reply(self, owner, args):
        fingerprint = hashlib.sha256(json.dumps({'text': args.text, 'revision': args.expectedRevision}, sort_keys=True).encode()).hexdigest()
        with self.database.sessions() as db:
            task = self.shopping.owned_task(db, owner, args.taskId)
            prior = db.scalar(select(TaskTurn).where(TaskTurn.task_id == task.id, TaskTurn.message_key == args.messageKey))
            if prior:
                if prior.request_hash != fingerprint: raise Problem(409, 'message_conflict', 'This message key was used for different content.')
                return self.shopping.get_task(owner, task.id)
            if task.status in {'ordered', 'declined'}:
                raise Problem(409, 'task_closed', 'This task is closed. Start a new request for another purchase.')
            if task.status == 'processing':
                raise Problem(409, 'still_processing', 'Your saved request is still being interpreted. Please wait or reload it.')
            revision, previous = self.previous(db, task)
            if revision != args.expectedRevision:
                raise Problem(409, 'revision_conflict', 'This conversation changed. Reload it before replying.')
        draft = self.plan(args.text, previous)
        with self.database.write_transaction() as db:
            task = self.shopping.owned_task(db, owner, args.taskId, lock=True)
            prior = db.scalar(select(TaskTurn).where(TaskTurn.task_id == task.id, TaskTurn.message_key == args.messageKey))
            if prior:
                if prior.request_hash != fingerprint: raise Problem(409, 'message_conflict', 'This message key was used for different content.')
            else:
                current = db.get(TaskDialog, task.id)
                if task.status == 'processing':
                    raise Problem(409, 'still_processing', 'Your saved request is still being interpreted.')
                if task.status in {'ordered', 'declined'}:
                    raise Problem(409, 'task_closed', 'The task was closed while you were replying. Reload its status.')
                if (current.revision if current else 1) != args.expectedRevision:
                    raise Problem(409, 'revision_conflict', 'Another message updated this conversation. Reload before replying.')
                revision = args.expectedRevision + 1
                draft = self.refresh(db, task, draft, revision)
                if current:
                    current.revision, current.draft_json = revision, json.dumps(draft)
                else:
                    db.add(TaskDialog(task_id=task.id, revision=revision, draft_json=json.dumps(draft)))
                now = int(time.time())
                db.add_all([TaskTurn(task_id=task.id, role='user', content=args.text, revision=revision, replica=self.shopping.replica_id,
                                    created_at=now, message_key=args.messageKey, request_hash=fingerprint),
                            TaskTurn(task_id=task.id, role='assistant', content=draft['question'], revision=revision,
                                     replica=self.shopping.replica_id, created_at=now)])
                db.add(TaskEvent(task_id=task.id, kind='revised', replica=self.shopping.replica_id, created_at=now))
            db.commit()
        return self.shopping.get_task(owner, args.taskId)
