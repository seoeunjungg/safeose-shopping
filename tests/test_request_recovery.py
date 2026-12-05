"""Initial interpretation is durable/idempotent; product ambiguity stays explicit."""
from concurrent.futures import ThreadPoolExecutor
import json
import threading
import time
import pytest
from sqlalchemy import select, func
from app.auth import preview_token
from app.config import ALICE, BOB
from app.database import Task, TaskDialog, TaskTurn
from app.errors import Problem
from app.protocol import message
from test_shopping import system, payload, purchase, count_orders
from test_conversation import chat, start, reply


def saved(chat, text='1 unit of grape, 1 packet of bath towel', key='initial-key-123', replica=None):
    settings, _, a, _ = chat
    return payload((replica or a).handle(message(text, preview_token(ALICE, settings), operation={
        'schemaVersion':'1.0','api':'startShopping','text':text,'requestKey':key})))


def test_refresh_same_initial_request_resumes_one_task_on_other_replica(chat, monkeypatch):
    settings, database, a, b = chat
    entered, release = threading.Event(), threading.Event()
    original = a.conversation.planner.plan
    def slow(*args, **kwargs):
        entered.set()
        assert release.wait(10)
        return original(*args, **kwargs)
    monkeypatch.setattr(a.conversation.planner, 'plan', slow)
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(saved, chat)
        try:
            assert entered.wait(5)
            resumed = saved(chat, replica=b)
            assert resumed['status'] == 'processing' and resumed['replica'] == 'B'
            assert resumed['messages'][0]['text'] == '1 unit of grape, 1 packet of bath towel'
            history = payload(b.handle(message('History', preview_token(ALICE, settings), operation={'schemaVersion':'1.0','api':'listTasks'})))
            assert [item['id'] for item in history['tasks']] == [resumed['taskId']]
            with pytest.raises(Problem) as error:
                b.get_task(BOB, resumed['taskId'])
            assert error.value.status == 404
            with pytest.raises(Problem) as conflict:
                saved(chat, text='1 packet of rice', replica=b)
            assert conflict.value.code == 'request_conflict'
            with pytest.raises(Problem) as blocked:
                reply(chat, resumed, 'one serving', replica=b)
            assert blocked.value.code == 'still_processing'
        finally:
            release.set()
        done = first.result()
    assert done['taskId'] == resumed['taskId'] and done['status'] == 'clarifying'
    assert saved(chat, replica=b)['taskId'] == done['taskId']
    ready = reply(chat, done, 'one serving')
    assert ready['status'] == 'awaiting_approval' and ready['order'] is None
    with database.sessions() as db:
        assert db.scalar(select(func.count()).select_from(Task)) == 1
        assert db.scalar(select(func.count()).select_from(TaskTurn)) == 4


def test_model_timeout_keeps_original_task_and_can_be_replied_to(chat, monkeypatch):
    _, _, a, b = chat
    def timeout(*args, **kwargs):
        raise Problem(503,'interpreter_unavailable','I could not interpret that message.')
    with monkeypatch.context() as patch:
        patch.setattr(a.conversation.planner, 'plan', timeout)
        task = saved(chat, text='Please help me plan fruit for lunch under $15.')
        assert task['status'] == 'clarifying' and task['revision'] == 2
        assert task['messages'][0]['text'] == 'Please help me plan fruit for lunch under $15.'
        assert 'original request is saved' in task['draft']['question']
        assert task['draft']['retryOriginal'] is True
        assert saved(chat, text='Please help me plan fruit for lunch under $15.', replica=b)['taskId'] == task['taskId']
    recovered = reply(chat, task, 'one serving of grapes')
    assert recovered['taskId'] == task['taskId'] and recovered['status'] == 'awaiting_approval'
    assert recovered['order'] is None and recovered['draft']['budgetCents'] == 1500


def test_interrupted_worker_recovery_cannot_be_overwritten_by_late_result(chat, monkeypatch):
    _, database, a, b = chat
    entered, release = threading.Event(), threading.Event()
    original = a.conversation.planner.plan
    def slow(*args, **kwargs):
        entered.set(); assert release.wait(10)
        return original(*args, **kwargs)
    monkeypatch.setattr(a.conversation.planner,'plan',slow)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(saved, chat)
        try:
            assert entered.wait(5)
            processing = saved(chat, replica=b)
            with database.sessions.begin() as db:
                db.get(Task, processing['taskId']).created_at = int(time.time()) - 121
            interrupted = payload(b.get_task(ALICE, processing['taskId']))
            assert interrupted['status'] == 'clarifying' and interrupted['revision'] == 2
            revised = reply(chat, interrupted, 'one package of bath towel')
            assert revised['status'] == 'awaiting_approval' and revised['revision'] == 3
        finally:
            release.set()
        late = future.result()
    assert late['revision'] == revised['revision'] and late['draft'] == revised['draft']
    assert late['offers'] == revised['offers'] and count_orders(database) == 0


def test_conditioner_type_requires_explicit_choice_and_new_offers(chat):
    task = start(chat,'one bottle of shampoo and one bottle of conditioner under $20')
    assert task['status'] == 'clarifying' and not task['offers']
    assert 'Which conditioner' in task['draft']['question']
    assert task['draft']['items'][1]['query'] == 'conditioner'
    selected = reply(chat, task, 'Replace "conditioner" with "hair conditioner"')
    assert selected['status'] == 'awaiting_approval' and selected['draft']['budgetCents'] == 2000
    assert selected['draft']['items'][0] == task['draft']['items'][0]
    assert selected['draft']['items'][1]['amount'] == 1
    for offer in selected['offers']:
        assert 'hair' in offer['items'][1]['name'].lower()
        assert 'fabric' not in offer['items'][1]['name'].lower()
    ambiguous = reply(chat, selected, 'Replace "hair conditioner" with "conditioner"')
    assert ambiguous['status'] == 'clarifying' and not ambiguous['offers']
    with pytest.raises(Problem):
        chat[3].handle(message('Approve old offer',preview_token(ALICE,chat[0]),selected['taskId'],purchase(selected)))
    assert count_orders(chat[1]) == 0


def test_buyer_refresh_key_is_forwarded_and_repeated_search_keeps_one_task(chat):
    import httpx
    from fastapi.testclient import TestClient
    from app.client import create_app as buyer_app
    from app.replica import create_app as replica_app
    settings, database, _, _ = chat
    settings.conversation_mode = True
    transport = httpx.ASGITransport(app=replica_app(settings,database))
    with TestClient(buyer_app(settings,transport)) as browser:
        headers = {'origin':settings.origin}
        browser.post('/auth/preview/alice',headers=headers)
        headers['x-csrf-token'] = browser.get('/api/me').json()['csrf']
        body = {'text':'1 packet of grape','requestKey':'browser-refresh-key'}
        first = browser.post('/api/search',headers=headers,json=body)
        second = browser.post('/api/search',headers=headers,json=body)
        assert first.status_code == second.status_code == 200
        assert first.json()['data']['taskId'] == second.json()['data']['taskId']
        assert first.json()['trace']['request']['submessages'][-1]['content']['api'] == 'startShopping'
        with database.sessions() as db:
            assert db.scalar(select(func.count()).select_from(Task)) == 1


def test_simultaneous_initial_submissions_reserve_only_one_task(chat):
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda i: saved(chat, text='1 packet of grape', replica=chat[2+i%2]), range(16)))
    assert len({task['taskId'] for task in results}) == 1
    final = payload(chat[3].get_task(ALICE, results[0]['taskId']))
    assert final['status'] == 'awaiting_approval' and final['order'] is None
    with chat[1].sessions() as db:
        assert db.scalar(select(func.count()).select_from(Task)) == 1
        assert db.scalar(select(func.count()).select_from(TaskTurn)) == 2
