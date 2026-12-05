"""Conversation durability, revision/approval races, and real-catalog retrieval."""
import json
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
import pytest
from sqlalchemy import select, func
from test_shopping import system, payload, purchase, count_orders
from app.auth import TokenVerifier, preview_token
from app.config import ALICE, BOB
from app.database import Database, TaskTurn, TaskDialog
from app.errors import Problem
from app.planner import ShoppingPlanner
from app.protocol import message
from app.seed import seed
from app.shopping import ShoppingService

@pytest.fixture
def chat(system):
    s, db, _, _ = system
    seed(db, 'market')
    a = ShoppingService(db, TokenVerifier(s), 'A', conversation_planner=ShoppingPlanner(s))
    b = ShoppingService(Database(s.database_url), TokenVerifier(s), 'B', conversation_planner=ShoppingPlanner(s))
    return s, db, a, b


def start(chat, text='1 unit of grape, 1 packet of bath towel'):
    s, _, a, _ = chat
    return payload(a.handle(message(text, preview_token(ALICE, s))))


def reply(chat, task, text='one serving', owner=ALICE, key=None, replica=None, revision=None):
    s, _, _, b = chat
    command = {'schemaVersion': '1.0', 'api': 'continueShopping', 'taskId': task['taskId'],
               'expectedRevision': revision or task['revision'], 'messageKey': key or str(uuid4()), 'text': text}
    return payload((replica or b).handle(message(text, preview_token(owner, s), task['taskId'], command)))


def order(chat, task, owner=ALICE):
    s, _, _, b = chat
    return payload(b.handle(message('Approve this exact basket', preview_token(owner, s), task['taskId'], purchase(task))))


def test_ambiguous_request_becomes_a_saved_conversation(chat):
    task = start(chat)
    assert task['status'] == 'clarifying' and task['revision'] == 1
    assert len(task['draft']['items']) == 2 and len(task['messages']) == 2
    assert task['draft']['items'][1]['query'] == 'bath towel'
    assert task['draft']['items'][1]['unit'] == 'packages'
    assert not task['offers'] and not task['order']
    assert 'serving' in task['draft']['question']


def test_short_reply_on_another_replica_preserves_other_items(chat):
    initial = start(chat)
    task = reply(chat, initial)
    assert task['status'] == 'awaiting_approval' and task['revision'] == 2
    assert task['replica'] == 'B' and len(task['messages']) == 4
    assert task['draft']['items'][0]['unit'] == 'servings'
    assert task['draft']['items'][1] == initial['draft']['items'][1]
    assert task['offers']
    for offer in task['offers']:
        towel = offer['items'][1]
        assert 'bath towel' in towel['name'].lower() and 'tea towel' not in towel['name'].lower()
        assert towel['source']['license'] == 'CC0: Public Domain'
    assert task['offers'][0]['totalCents'] == 1653


def test_resume_after_restarting_replica_keeps_clarification(chat):
    initial = start(chat)
    s, _, _, _ = chat
    restarted = ShoppingService(Database(s.database_url), TokenVerifier(s), 'restarted', conversation_planner=ShoppingPlanner(s))
    result = reply(chat, initial, replica=restarted)
    assert result['status'] == 'awaiting_approval'
    assert result['messages'][0]['text'] == '1 unit of grape, 1 packet of bath towel'
    assert result['messages'][-1]['replica'] == 'restarted'


def test_other_shopper_cannot_continue_conversation(chat):
    task = start(chat)
    with pytest.raises(Problem) as error: reply(chat, task, owner=BOB)
    assert error.value.status == 404
    with chat[1].sessions() as db:
        assert db.scalar(select(func.count()).select_from(TaskTurn)) == 2


def test_add_and_remove_are_durable_explicit_revisions(chat):
    task = reply(chat, start(chat))
    task = reply(chat, task, 'add one bottle of shampoo')
    assert len(task['draft']['items']) == 3
    assert task['draft']['items'][-1]['query'] == 'shampoo'
    task = reply(chat, task, 'remove shampoo')
    assert len(task['draft']['items']) == 2 and task['revision'] == 4
    assert all(offer['version'] == 4 for offer in task['offers'])


def test_changed_list_invalidates_old_approval(chat):
    task = reply(chat, start(chat))
    updated = reply(chat, task, 'set budget to $30')
    assert updated['revision'] == 3
    with pytest.raises(Problem) as error: order(chat, task)
    assert error.value.code == 'stale_approval'
    assert count_orders(chat[1]) == 0
    assert order(chat, updated)['order']['totalCents'] == updated['offers'][0]['totalCents']


def test_conversation_retry_is_idempotent_under_concurrency(chat):
    initial = start(chat)
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(lambda _: reply(chat, initial, key='same-message-key'), range(10)))
    assert all(task['revision'] == 2 for task in results)
    assert all(len(task['messages']) == 4 for task in results)
    with chat[1].sessions() as db:
        assert db.get(TaskDialog, initial['taskId']).revision == 2


def test_different_concurrent_replies_cannot_overwrite_each_other(chat):
    initial = start(chat)
    def submit(text):
        try: return reply(chat, initial, text)['revision']
        except Problem as error: return error.code
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, ['one serving', 'two servings']))
    assert 2 in results and 'revision_conflict' in results


def test_reusing_message_key_with_changed_content_is_rejected(chat):
    initial = start(chat)
    reply(chat, initial, key='message-key-bound-to-content')
    with pytest.raises(Problem) as error: reply(chat, initial, 'two servings', key='message-key-bound-to-content')
    assert error.value.code == 'message_conflict'


def test_order_and_revision_are_serialized_by_shared_task_lock(chat):
    task = reply(chat, start(chat))
    def approve():
        try: return ('ordered', order(chat, task)['status'])
        except Problem as error: return ('order_rejected', error.code)
    def revise():
        try: return ('revised', reply(chat, task, 'set budget to $25')['revision'])
        except Problem as error: return ('revision_rejected', error.code)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.submit(approve), pool.submit(revise)
        results = [first.result(), second.result()]
    assert count_orders(chat[1]) <= 1
    assert sum(label in {'ordered', 'revised'} for label, _ in results) == 1


def test_unavailable_products_are_not_silently_substituted(chat):
    task = start(chat, 'one package of nonexistent unicorn widget')
    assert task['status'] == 'clarifying' and not task['offers']
    assert task['draft']['items'][0]['query'] == 'nonexistent unicorn widget'
    updated = reply(chat, task, 'replace nonexistent unicorn widget with bath towel')
    assert updated['status'] == 'awaiting_approval'
    assert all('bath towel' in offer['name'].lower() for offer in updated['offers'])


def test_budget_changes_preserve_items_and_cannot_raise_account_limit(chat):
    task = reply(chat, start(chat))
    updated = reply(chat, task, '100 packages of bath towel under $500')
    assert updated['status'] == 'clarifying' and not updated['offers']
    assert updated['draft']['items'][1]['amount'] == 100
    assert updated['limitCents'] == 5000


def test_closed_conversation_cannot_be_revised(chat):
    task = reply(chat, start(chat))
    order(chat, task)
    with pytest.raises(Problem) as error: reply(chat, task, 'add one shampoo')
    assert error.value.code == 'task_closed'


def test_catalog_is_searchable_paginated_and_precise(chat):
    s, _, a, _ = chat
    query = {'schemaVersion': '1.0', 'api': 'searchCatalog', 'query': 'bath towels', 'limit': 20, 'offset': 0}
    result = payload(a.handle(message('Browse products', preview_token(ALICE, s), operation=query)))
    assert result['total'] == 2
    assert all('bath towel' in item['name'].lower() for item in result['products'])
    query.update(query='', limit=20, offset=20)
    result = payload(a.handle(message('Browse products', preview_token(ALICE, s), operation=query)))
    assert result['total'] == 13341 and len(result['products']) == 20
    assert any(group['name'] == 'Personal Care' and group['count'] > 2000 for group in result['categories'])


@pytest.mark.parametrize('phrase, unit', [('1 packet of bath towel', 'packages'), ('one pack of bath towel', 'packages'),
                                        ('one package of bath towel', 'packages'), ('one bottle of shampoo', 'packages'),
                                        ('one tube of toothpaste', 'packages')])
def test_common_package_wordings(phrase, unit):
    from app.config import Settings
    draft = ShoppingPlanner(Settings()).plan(phrase)
    assert draft['items'][0]['unit'] == unit and draft['items'][0]['amount'] == 1


def test_polite_short_reply_resolves_only_pending_item():
    from app.config import Settings
    planner = ShoppingPlanner(Settings())
    draft = planner.plan('1 unit of grape, 1 packet of bath towel')
    revised = planner.plan('one serving please', draft)
    assert revised['items'][0]['unit'] == 'servings'
    assert revised['items'][1] == draft['items'][1]


def test_budget_and_quantity_change_are_not_confused():
    from app.config import Settings
    planner = ShoppingPlanner(Settings())
    draft = planner.plan('one serving of grapes, one package of bath towel')
    changed = planner.plan('100 packages of bath towel under $500', draft)
    assert changed['items'][1]['amount'] == 100 and changed['budgetCents'] == 50000


def test_each_resolves_multiple_missing_counts():
    from app.config import Settings
    planner = ShoppingPlanner(Settings())
    draft = {'intent': 'shopping', 'items': [{'query': query, 'amount': None, 'unit': None, 'organic': False, 'seasonal': False}
                                         for query in ['shampoo', 'conditioner']], 'budgetCents': 2000, 'question': 'How much?'}
    changed = planner.plan('one bottle each', draft)
    assert len(changed['items']) == 2 and all(item['amount'] == 1 and item['unit'] == 'packages' for item in changed['items'])


def test_buyer_conversation_and_catalog_routes_use_nlip_and_csrf(chat):
    import copy, httpx
    from fastapi.testclient import TestClient
    from app.replica import create_app as replica_app
    from app.client import create_app as buyer_app
    settings = copy.copy(chat[0]); settings.catalog = 'market'; settings.conversation_mode = True
    transport = httpx.ASGITransport(app=replica_app(settings, chat[1]))
    with TestClient(buyer_app(settings, transport)) as client:
        origin = {'origin': 'http://localhost:8000'}
        client.post('/auth/preview/alice', headers=origin)
        headers = {**origin, 'x-csrf-token': client.get('/api/me').json()['csrf']}
        first = client.post('/api/search', headers=headers, json={'text': '1 unit of grape, 1 packet of bath towel'})
        assert first.status_code == 200 and first.json()['data']['status'] == 'clarifying'
        task = first.json()['data']
        path = '/api/conversation/' + task['taskId']
        body = {'text': 'one serving', 'messageKey': 'browser-message-retry', 'expectedRevision': 1}
        assert client.post(path, headers=origin, json=body).status_code == 403
        result = client.post(path, headers=headers, json=body)
        assert result.status_code == 200 and result.json()['data']['status'] == 'awaiting_approval'
        assert result.json()['data']['revision'] == 2
        assert client.post(path, headers=headers, json=body).json()['data']['revision'] == 2
        for direction in ['request', 'response']:
            assert next(part['content'] for part in result.json()['trace'][direction]['submessages'] if part['subformat'] == 'authentication') == '[REDACTED]'
        catalog = client.post('/api/catalog/search', headers=headers, json={'query': 'bath towel', 'limit': 20})
        assert catalog.status_code == 200 and catalog.json()['data']['total'] == 2


def test_model_schema_fields_never_become_products(monkeypatch):
    import httpx
    from app.config import Settings
    fake = {'intent': 'shopping', 'items': [{'query': 'fruit servings', 'amount': 3, 'unit': 'units'},
                                          {'query': 'USD 20', 'amount': 2000, 'unit': 'units'},
                                          {'query': 'budgetCents', 'amount': 2000, 'unit': 'units'}],
            'budgetCents': 2000, 'question': ''}
    monkeypatch.setattr(httpx, 'post', lambda *a, **k: httpx.Response(200,
        json={'message': {'content': json.dumps(fake)}}, request=httpx.Request('POST', 'http://local/api/chat')))
    draft = ShoppingPlanner(Settings()).plan('Fruit for three people, no more than $20.')
    assert len(draft['items']) == 1 and draft['items'][0]['query'] == 'fruit'
    assert draft['items'][0]['amount'] == 3 and draft['items'][0]['unit'] == 'servings'
    assert draft['budgetCents'] == 2000


def test_repeated_explicit_products_and_additions_are_counted_correctly():
    from app.config import Settings
    planner = ShoppingPlanner(Settings())
    draft = planner.plan('one bottle of shampoo and two bottles of shampoo')
    assert len(draft['items']) == 1 and draft['items'][0]['amount'] == 3
    draft = planner.plan('add one bottle of shampoo', draft)
    assert draft['items'][0]['amount'] == 4
    draft = planner.plan('make it two bottles of shampoo', draft)
    assert draft['items'][0]['amount'] == 2


def test_duplicate_model_lines_never_duplicate_basket_quantities(monkeypatch):
    import httpx
    from app.config import Settings
    items = [{'query': query, 'amount': None, 'unit': None} for query in ['shampoo', 'conditioner']]*2
    fake = {'intent': 'shopping', 'items': items, 'budgetCents': 2000, 'question': ''}
    monkeypatch.setattr(httpx, 'post', lambda *a, **k: httpx.Response(200,
        json={'message': {'content': json.dumps(fake)}}, request=httpx.Request('POST', 'http://local/api/chat')))
    planner = ShoppingPlanner(Settings())
    draft = planner.plan('Could you find some shampoo and conditioner under twenty dollars?')
    assert len(draft['items']) == 2
    draft = planner.plan('one bottle each', draft)
    assert len(draft['items']) == 2 and all(item['amount'] == 1 for item in draft['items'])


def test_offer_snapshot_keeps_quote_details_and_rejects_changed_pack(chat):
    from app.database import Product
    task = reply(chat, start(chat))
    chosen = task['offers'][0]
    original_package = chosen['items'][1]['package']
    with chat[1].sessions.begin() as db:
        db.get(Product, chosen['items'][1]['productId']).package = 'Changed listing size'
    resumed = chat[3].get_task(ALICE, task['taskId'])
    assert payload(resumed)['offers'][0]['items'][1]['package'] == original_package
    with pytest.raises(Problem) as error: order(chat, task)
    assert error.value.code == 'offer_changed' and count_orders(chat[1]) == 0


def test_nlip_reply_contains_natural_language_product_suggestions(chat):
    task = reply(chat, start(chat))
    english = chat[3].get_task(ALICE, task['taskId']).extract_text()
    assert '$16.53' in english and 'bath towel' in english.lower() and 'Grapes' in english
    assert 'explicitly approve' in english and count_orders(chat[1]) == 0


def test_baskets_include_a_real_alternative_not_only_grape_colors(chat):
    task = reply(chat, start(chat))
    towel_ids = {offer['items'][1]['productId'] for offer in task['offers']}
    assert len(towel_ids) == 2
    assert task['offers'][0]['totalCents'] == 1653
    assert all(offer['totalCents'] <= 5000 for offer in task['offers'])


def test_alternative_requires_explicit_replacement_before_new_offers(chat):
    task = start(chat, 'one serving of grapes and one package of bath towel under $10')
    assert task['status'] == 'clarifying' and not task['offers']
    assert '16.53' in task['draft']['question']
    assert task['draft']['items'][1]['query'] == 'bath towel'
    assert task['draft']['alternatives']
    replacement = task['draft']['alternatives'][0]
    updated = reply(chat, task, replacement['message'])
    assert updated['revision'] == 2
    assert updated['draft']['items'][1]['query'] == replacement['name'].lower()
    assert updated['status'] == 'awaiting_approval'
    assert count_orders(chat[1]) == 0


@pytest.mark.parametrize('text', [
    '1 packet of grape, 1 packet of bath towel',
    'Can you find 1 packet of grape and 1 packet of bath towel?',
    'Could you please get 1 packet of grape, 1 packet of bath towel?',
    "I would like to buy 1 packet of grape and 1 packet of bath towel.",
])
def test_explicit_lists_skip_model_even_with_polite_wrappers(monkeypatch, text):
    import httpx
    from app.config import Settings
    def unexpected_model(*args, **kwargs):
        pytest.fail('Explicit product lists must not wait for model inference')
    monkeypatch.setattr(httpx, 'post', unexpected_model)
    draft = ShoppingPlanner(Settings()).plan(text)
    assert [(item['query'], item['amount'], item['unit']) for item in draft['items']] == [
        ('grape', 1, 'packages'), ('bath towel', 1, 'packages')]


@pytest.mark.parametrize('text,queries,budget', [
    ('Could you find some shampoo and conditioner for under twenty dollars?', ['shampoo','conditioner'], 2000),
    ('I want some toothpaste.', ['toothpaste'], None),
    ('Can you find rice and laundry detergent under $30?', ['rice','laundry detergent'], 3000),
])
def test_known_products_ask_quantity_without_model_and_survive_handoff(chat, monkeypatch, text, queries, budget):
    import httpx
    def no_model(*args, **kwargs):
        pytest.fail('Known missing-quantity list must clarify without inference')
    monkeypatch.setattr(httpx, 'post', no_model)
    task = start(chat, text)
    assert task['status'] == 'clarifying' and task['order'] is None and task['offers'] == []
    assert [item['query'] for item in task['draft']['items']] == queries
    assert all(item['amount'] is None and item['unit'] is None for item in task['draft']['items'])
    assert task['draft']['budgetCents'] == budget
    ready = reply(chat, task, 'one package each')
    assert ready['replica'] == 'B'
    if 'conditioner' in queries:
        assert ready['status'] == 'clarifying' and 'Which conditioner' in ready['draft']['question']
    else:
        assert ready['status'] == 'awaiting_approval'
    assert all(item['amount'] == 1 and item['unit'] == 'packages' for item in ready['draft']['items'])
    assert [item['query'] for item in ready['draft']['items']] == queries
    assert ready['order'] is None


def test_catalog_clarification_leaves_unknown_or_complex_phrases_to_model():
    from app.planner import catalog_list
    exists = lambda query: query in {'shampoo', 'conditioner', 'head', 'shoulders shampoo'}
    assert catalog_list('some shampoo and unicorn', None, exists) is None
    assert catalog_list('head and shoulders shampoo', None, exists) is None
    assert catalog_list('organic shampoo', None, exists) is None
    assert catalog_list('shampoo or conditioner', None, exists) is None
    assert catalog_list('two shampoo', None, exists) is None
