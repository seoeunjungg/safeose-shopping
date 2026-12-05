"""Exercise the real local OAuth/NLIP stack, failure recovery, and small baselines.

Run: .venv/bin/python scripts/evaluate.py --benchmark
The failure check temporarily kills one replica, then restores it in finally.
No credentials/tokens are saved. Only synthetic tasks and mock orders are created.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import statistics
import subprocess
import time
from uuid import uuid4
import sys
import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.protocol import message
from live_support import oauth_tokens, operation

BASE = 'http://localhost:8001/nlip/'
REQUESTS = [
    'Find three servings of organic seasonal fruit under $20.',
    'Find six servings of organic apples under $25.',
    'Find four servings of fruit under $15.',
]


def compose(*args):
    subprocess.run(['docker','compose',*args],cwd=ROOT,check=True,capture_output=True)


def wait_for(expected):
    for _ in range(40):
        try:
            data = httpx.get('http://localhost:8000/api/system',timeout=3).json()
            statuses = {r['id']:r['healthy'] for r in data['replicas']}
            if all(statuses.get(key) is value for key,value in expected.items()):
                return
        except (httpx.HTTPError,KeyError,ValueError):
            pass
        time.sleep(.5)
    raise RuntimeError('Timed out waiting for the expected replica health.')


def send(token, text, task_id=None, command=None):
    envelope = message(text, token, task_id, command)
    with httpx.Client(timeout=90) as client:
        result = client.post(BASE,json=envelope.model_dump(mode='json',exclude_none=True))
    # Avoid HTTPStatusError URLs/token bodies in any saved result.
    if result.status_code != 200:
        return result.status_code, None
    data = result.json()
    from nlip_sdk.nlip import NLIP_Message
    return 200, NLIP_Message.model_validate(data).extract_field_list('structured','JSON')[0]


def shop(token, text=None):
    begin = time.perf_counter()
    status, task = send(token,text or REQUESTS[0])
    assert status == 200, f'Search failed: {status}'
    status, done = send(token,'Explicit approval.',task['taskId'],operation(task,str(uuid4())))
    assert status == 200, f'Order failed: {status}'
    assert done['status'] == 'ordered' and done['offers'] == task['offers']
    return (time.perf_counter()-begin)*1000, task['replica'], done['replica']


def benchmark(token, tasks, concurrency):
    for _ in range(8):
        shop(token)  # Warm both HTTP paths and token-key caches before timing.
    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        results = list(pool.map(lambda i: shop(token,REQUESTS[i % len(REQUESTS)]),range(tasks)))
    elapsed = time.perf_counter()-start
    timings = sorted(item[0] for item in results)
    return {'completedTasks':tasks,'clients':concurrency,'warmupTasks':8,'durationSeconds':round(elapsed,3),
            'tasksPerSecond':round(tasks/elapsed,2),'p50TaskMs':round(statistics.median(timings),2),
            'p95TaskMs':round(timings[max(0,round(.95*len(timings))-1)],2),
            'taskLatenciesMs':[round(value,2) for value in timings],
            'correctContexts':tasks,'crossReplicaTasks':sum(a!=b for _,a,b in results)}


def evaluate(args):
    alice = oauth_tokens('alice')['access_token']
    bob = oauth_tokens('bob')['access_token']
    wait_for({'A':True,'B':True})
    _, task = send(alice,REQUESTS[0])
    query = {'schemaVersion':'1.0','api':'getTask','taskId':task['taskId']}
    assert send(bob,'Resume task',task['taskId'],query)[0] == 404
    assert send(alice[:-8]+'tampered','Find fruit')[0] == 401
    rejected = operation(task,str(uuid4()))
    rejected['arguments']['paymentAccount']='mock_bob'
    assert send(alice,'Approval',task['taskId'],rejected)[0] == 403
    rejected['arguments']['paymentAccount']='mock_alice'
    rejected['arguments']['approval']['approved']=False
    assert send(alice,'Approval',task['taskId'],rejected)[0] == 403

    # Kill whichever replica offered this task. HAProxy must choose its peer.
    failed = task['replica']
    try:
        compose('kill','-s','SIGKILL','replica-'+failed.lower())
        wait_for({failed:False})
        purchase = operation(task,str(uuid4()))
        status, done = send(alice,'Explicit approval',task['taskId'],purchase)
        assert status == 200 and done['replica'] != failed
        assert done['offers'] == task['offers']
        original_order = done['order']['id']
        # Lost-response simulation: discard the confirmation and resend the operation.
        assert send(alice,'Retry',task['taskId'],purchase)[1]['order']['id'] == original_order
    finally:
        compose('start','replica-'+failed.lower())
    wait_for({'A':True,'B':True})

    _, race = send(alice,REQUESTS[0])
    def retry(i):
        command=operation(race,'concurrent-'+str(i%3)+'-'+race['taskId'])
        status, result=send(alice,'Explicit approval',race['taskId'],command)
        assert status==200
        return result['order']['id']
    with ThreadPoolExecutor(max_workers=8) as pool:
        ids=list(pool.map(retry,range(16)))
    assert len(set(ids))==1

    report={'recordedAt':datetime.now(timezone.utc).isoformat(),
            'stack':'Keycloak OAuth + HAProxy + two replicas + PostgreSQL',
            'system':httpx.get('http://localhost:8000/api/system').json(),
            'catalogSource':'USDA produce snapshot + UCI historical retail; retail USD prices use illustrative conversion',
            'shoppingRequest':REQUESTS[0],
            'authFlow':'Authorization code with PKCE; access token carried inside NLIP',
            'wrongShopperRejected':True,'tamperedTokenRejected':True,'foreignPaymentRejected':True,
            'missingApprovalRejected':True,'failedReplica':failed,'survivingReplica':done['replica'],
            'contextPreservedAfterSIGKILL':True,'lostResponseRetrySameOrder':True,
            'concurrentRequests':len(ids),'distinctOrders':len(set(ids)),
            'failureScope':'One application container, not physical host or shared-database failure'}
    if args.benchmark:
        try:
            compose('stop','replica-b'); wait_for({'A':True,'B':False})
            report['singleReplica']=benchmark(alice,args.tasks,args.clients)
        finally:
            compose('start','replica-b')
        wait_for({'A':True,'B':True})
        report['twoReplicas']=benchmark(alice,args.tasks,args.clients)
        report['benchmarkLimits']='Small local workload; interpretation mode is recorded in system. Both replicas share one local model server and have more total app compute than the baseline. Not a production capacity benchmark.'
    path=ROOT/('docs/evaluation-general.json' if args.general_shopping else 'docs/evaluation.json')
    path.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--general-shopping', action='store_true', help='Use mixed household/personal-care baskets.')
    parser.add_argument('--benchmark',action='store_true')
    parser.add_argument('--tasks',type=int,default=24)
    parser.add_argument('--clients',type=int,default=4)
    args=parser.parse_args()
    if not 1<=args.tasks<=500 or not 1<=args.clients<=32:
        parser.error('Use 1–500 tasks and 1–32 clients.')
    if args.general_shopping:
        REQUESTS[:] = ['Two tea towels and one bath sponge under $15.', 'Two packs of tissues and one dish brush under $15.']
    evaluate(args)
