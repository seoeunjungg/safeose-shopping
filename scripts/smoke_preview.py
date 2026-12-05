"""Live, local HTTP smoke check. Run only against the explicit preview mode.

python scripts/smoke_preview.py
Never prints credentials. Creates one task/order in the preview database.
"""
import json
from pathlib import Path
import time
import uuid
import httpx

BASE = 'http://localhost:8000'

def main():
    started = time.perf_counter()
    with httpx.Client(base_url=BASE, timeout=20) as client:
        page = client.get('/')
        page.raise_for_status()
        assert '<div id="root">' in page.text
        assert client.get('/api/me').json()['authMode'] == 'preview', 'This script is only for preview mode.'
        client.post('/auth/preview/alice', headers={'origin':BASE}).raise_for_status()
        me = client.get('/api/me').json()
        headers = {'origin':BASE, 'x-csrf-token':me['csrf']}
        result = client.post('/api/search', headers=headers, json={'text':'Find three servings of organic seasonal fruit under $20.'})
        result.raise_for_status()
        assert '[REDACTED]' in result.text
        task = result.json()['data']
        offer = task['offers'][0]
        body = {'taskId':task['taskId'], 'offerId':offer['id'], 'offerVersion':offer['version'],
                'paymentAccount':'mock_alice','approvedMaxCents':offer['totalCents'],
                'idempotencyKey':str(uuid.uuid4())}
        ordered = client.post('/api/order', headers=headers, json=body)
        ordered.raise_for_status()
        order_id = ordered.json()['data']['order']['id']
        retried = client.post('/api/order', headers=headers, json=body)
        retried.raise_for_status()
        assert retried.json()['data']['order']['id'] == order_id
        client.post('/api/logout',headers=headers).raise_for_status()
        client.post('/auth/preview/bob',headers={'origin':BASE}).raise_for_status()
        bob_headers = {'origin':BASE,'x-csrf-token':client.get('/api/me').json()['csrf']}
        forbidden = client.post('/api/task/'+task['taskId'],headers=bob_headers)
        assert forbidden.status_code == 404
        report = {'mode':'live-local-preview','database':'SQLite', 'authentication':'signed local fixture; not OAuth',
                  'uiStaticHTML':page.status_code, 'offerCount':len(task['offers']),
                  'replica':task['replica'], 'mockOrder':order_id,
                  'sameOrderOnRetry':True,'otherShopperRejected':forbidden.status_code,
                  'elapsedSeconds':round(time.perf_counter()-started,3)}
        print(json.dumps(report,indent=2))
        (Path(__file__).resolve().parents[1]/'docs/live-smoke-result.json').write_text(json.dumps(report,indent=2)+'\n')

if __name__ == '__main__': main()
