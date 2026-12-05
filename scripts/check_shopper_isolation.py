"""Real Keycloak/NLIP ownership checks. Uses synthetic shoppers and one mock order."""
from datetime import datetime, timezone
import copy
import json
from pathlib import Path
from uuid import uuid4
import httpx
from evaluate import send
from live_support import oauth_tokens, operation
from app.protocol import message
from nlip_sdk.nlip import NLIP_Message


def main():
    alice, bob = (oauth_tokens(name)['access_token'] for name in ('alice', 'bob'))
    results = []
    for state in ('clarifying', 'awaiting_approval', 'declined', 'ordered'):
        text = '1 unit of grape, 1 packet of bath towel' if state == 'clarifying' else '1 packet of grape, 1 packet of bath towel'
        status, task = send(alice, text)
        assert status == 200
        task_id = task['taskId']
        if state == 'declined':
            status, task = send(alice, 'Decline', task_id, {'schemaVersion': '1.0', 'api': 'declineOffers', 'taskId': task_id})
        elif state == 'ordered':
            status, task = send(alice, 'Explicit approval', task_id, operation(task, str(uuid4())))
        assert status == 200 and task['status'] == state
        before = copy.deepcopy(task)
        commands = [
            {'schemaVersion': '1.0', 'api': 'getTask', 'taskId': task_id},
            {'schemaVersion': '1.0', 'api': 'declineOffers', 'taskId': task_id},
            {'schemaVersion': '1.0', 'api': 'continueShopping', 'taskId': task_id,
             'expectedRevision': task['revision'], 'messageKey': str(uuid4()), 'text': 'add 1 package of soap'}]
        if task['offers']:
            purchase = operation(task, str(uuid4()))
            purchase['arguments']['paymentAccount'] = 'mock_bob'
            commands.append(purchase)
        for command in commands:
            envelope = message('Shopping operation', bob, task_id, command)
            denied = httpx.post('http://localhost:8001/nlip/',
                json=envelope.model_dump(mode='json', exclude_none=True), timeout=20)
            assert denied.status_code == 404
            data = NLIP_Message.model_validate(denied.json()).extract_field_list('structured', 'JSON')[0]
            assert set(data) == {'error', 'replica'}
            assert data['error'] == {'code':'task_not_found','message':'Task not found for this shopper.'}
            assert alice not in denied.text and bob not in denied.text and task_id not in denied.text
        status, after = send(alice, 'Resume', task_id, commands[0])
        assert status == 200
        for key in ('status', 'revision', 'draft', 'messages', 'offers', 'order', 'events', 'paymentReferences'):
            assert before[key] == after[key], key
        status, history = send(bob, 'My tasks', command={'schemaVersion': '1.0', 'api': 'listTasks'})
        assert status == 200 and task_id not in [entry['id'] for entry in history['tasks']]
        results.append({'state': state, 'foreignOperationsRejected': len(commands), 'ownerStateUnchanged': True, 'hiddenFromForeignHistory': True, 'deniedResponsesContainNoPrivateTaskData': True})
    for path in ('/api/me', '/api/tasks'):
        response = httpx.get('http://localhost:8000' + path) if path.endswith('/me') else httpx.post('http://localhost:8000' + path)
        assert response.headers.get('cache-control') == 'no-store'
    result = {'recordedAt': datetime.now(timezone.utc).isoformat(), 'authentication': 'Keycloak authorization code + PKCE',
              'results': results, 'privateResponsesNoStore': True, 'limits': 'Local app, synthetic Alice/Bob, historical catalog, one mock order. No real payment.'}
    path = Path(__file__).resolve().parents[1] / 'docs' / 'shopper-isolation.json'
    path.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))

if __name__ == '__main__':
    main()
