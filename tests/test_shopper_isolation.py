"""Shopping-specific authorization, including completed tasks and retry namespaces."""
import copy
import pytest
from fastapi.testclient import TestClient
from app.auth import TokenVerifier, preview_token
from app.config import ALICE, BOB
from app.errors import Problem
from app.planner import ShoppingPlanner
from app.protocol import message
from app.shopping import ShoppingService
from test_shopping import system, payload, purchase, count_orders


def services(system):
    settings, database, _, _ = system
    return [ShoppingService(database, TokenVerifier(settings), replica,
                            conversation_planner=ShoppingPlanner(settings)) for replica in ('A', 'B')]


def call(service, settings, owner, command, task_id=None):
    return payload(service.handle(message('Shopping operation', preview_token(owner, settings), task_id, command)))


@pytest.mark.parametrize('state', ['clarifying', 'awaiting_approval', 'declined', 'ordered'])
def test_other_shopper_cannot_read_modify_or_purchase_in_any_state(system, state):
    settings = system[0]
    a, b = services(system)
    task = payload(a.handle(message('1 unit of apple' if state == 'clarifying' else '1 serving of apple', preview_token(ALICE, settings))))
    identifier = task['taskId']
    if state == 'declined':
        task = call(a, settings, ALICE, {'schemaVersion': '1.0', 'api': 'declineOffers', 'taskId': identifier}, identifier)
    elif state == 'ordered':
        task = call(a, settings, ALICE, purchase(task), identifier)
    before = copy.deepcopy(task)
    for replica in (a, b):
        commands = [
            {'schemaVersion': '1.0', 'api': 'getTask', 'taskId': identifier},
            {'schemaVersion': '1.0', 'api': 'declineOffers', 'taskId': identifier},
            {'schemaVersion': '1.0', 'api': 'continueShopping', 'taskId': identifier,
             'expectedRevision': task['revision'], 'messageKey': 'foreign-reply-key', 'text': 'add 1 package of soap'},
        ]
        if task['offers']:
            operation = purchase(task)
            operation['arguments']['paymentAccount'] = 'mock_bob'
            commands.append(operation)
        for command in commands:
            with pytest.raises(Problem) as denied:
                call(replica, settings, BOB, command, identifier)
            assert (denied.value.status, denied.value.code, denied.value.message) == (404, 'task_not_found', 'Task not found for this shopper.')
        history = call(replica, settings, BOB, {'schemaVersion': '1.0', 'api': 'listTasks'})
        assert history['tasks'] == []
        after = call(replica, settings, ALICE, commands[0], identifier)
        for key in ('status', 'revision', 'draft', 'messages', 'offers', 'order', 'events', 'paymentReferences'):
            assert after[key] == before[key]
        assert after['paymentReferences'] == ['mock_alice']
    assert count_orders(system[1]) == (1 if state == 'ordered' else 0)


def test_foreign_offer_cannot_be_used_on_own_task_and_retry_keys_are_per_shopper(system):
    settings = system[0]
    a, b = services(system)
    alice = payload(a.handle(message('1 serving of apple', preview_token(ALICE, settings))))
    bob = payload(b.handle(message('1 serving of apple', preview_token(BOB, settings))))
    wrong = purchase(bob, 'shared-retry-key')
    wrong['arguments'].update(paymentAccount='mock_bob', offerId=alice['offers'][0]['id'])
    with pytest.raises(Problem) as denied:
        call(a, settings, BOB, wrong, bob['taskId'])
    assert denied.value.code == 'invalid_offer' and count_orders(system[1]) == 0
    done_a = call(b, settings, ALICE, purchase(alice, 'shared-retry-key'), alice['taskId'])
    own = purchase(bob, 'shared-retry-key')
    own['arguments']['paymentAccount'] = 'mock_bob'
    done_b = call(a, settings, BOB, own, bob['taskId'])
    assert done_a['order']['id'] != done_b['order']['id']
    assert done_b['paymentReferences'] == ['mock_bob']
    assert count_orders(system[1]) == 2


def test_private_success_errors_and_logout_are_not_cacheable(system):
    from app.client import create_app
    from app.replica import create_app as replica_app
    settings, database, _, _ = system
    with TestClient(create_app(settings)) as browser:
        response = browser.get('/api/me')
        assert response.headers['cache-control'] == 'no-store'
        browser.post('/auth/preview/alice', headers={'origin': settings.origin})
        csrf = browser.get('/api/me').json()['csrf']
        assert browser.post('/api/logout', headers={'origin': settings.origin, 'x-csrf-token': csrf}).headers['cache-control'] == 'no-store'
        denied = browser.post('/api/tasks', headers={'origin': settings.origin, 'x-csrf-token': csrf})
        assert denied.status_code == 401 and denied.headers['cache-control'] == 'no-store'
        assert browser.get('/api/me').json()['signedIn'] is False
    with TestClient(replica_app(settings, database)) as client:
        response = client.post('/nlip/', json=message('Find three servings of organic seasonal fruit under $20.', preview_token(ALICE, settings)).model_dump(mode='json', exclude_none=True))
        assert response.status_code == 200 and response.headers['cache-control'] == 'no-store'
        response = client.post('/nlip/', json={})
        assert response.status_code == 422 and response.headers['cache-control'] == 'no-store'
