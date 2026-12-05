"""Real OAuth/NLIP conversation, failover, revision safety and catalog evaluation.

Temporarily kills one replica and restores it. Only mock orders are created.
"""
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

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from evaluate import send, compose, wait_for
from live_support import oauth_tokens, operation


def continuation(task, text, key=None):
    return {'schemaVersion':'1.0','api':'continueShopping','taskId':task['taskId'],
            'expectedRevision':task['revision'],'messageKey':key or str(uuid4()),'text':text}


def main():
    alice=oauth_tokens('alice')['access_token']; bob=oauth_tokens('bob')['access_token']
    wait_for({'A':True,'B':True})
    status,initial=send(alice,'1 unit of grape, 1 packet of bath towel')
    assert status==200 and initial['status']=='clarifying' and len(initial['draft']['items'])==2
    reply=continuation(initial,'one serving','clarification-'+initial['taskId'])
    assert send(bob,'one serving',initial['taskId'],reply)[0]==404
    failed=initial['replica']
    try:
        compose('kill','-s','SIGKILL','replica-'+failed.lower());wait_for({failed:False})
        status,ready=send(alice,'one serving',initial['taskId'],reply)
        assert status==200 and ready['replica']!=failed and ready['status']=='awaiting_approval'
        assert ready['draft']['items'][1]==initial['draft']['items'][1]
        assert len(ready['messages'])==4 and ready['revision']==2
        assert all('bath towel' in offer['items'][1]['name'].lower() for offer in ready['offers'])
    finally:
        compose('start','replica-'+failed.lower())
    wait_for({'A':True,'B':True})
    restored = None
    for _ in range(8):
        status, loaded = send(alice, 'Resume restored task', initial['taskId'],
            {'schemaVersion':'1.0','api':'getTask','taskId':initial['taskId']})
        assert status == 200 and loaded['revision'] == 2 and len(loaded['messages']) == 4
        if loaded['replica'] == failed:
            restored = loaded['replica']
            break
    assert restored == failed
    def replay(_):
        status,data=send(alice,'one serving',initial['taskId'],reply)
        assert status==200 and data['revision']==2 and len(data['messages'])==4
        return data['revision']
    with ThreadPoolExecutor(max_workers=8) as pool: repeated=list(pool.map(replay,range(12)))
    revision=continuation(ready,'set budget to $25')
    status,current=send(alice,'set budget to $25',ready['taskId'],revision)
    assert status==200 and current['revision']==3 and current['status']=='awaiting_approval'
    assert send(alice,'Old approval',ready['taskId'],operation(ready,str(uuid4())))[0]==409
    wrong=operation(current,str(uuid4()));wrong['arguments']['paymentAccount']='mock_bob'
    assert send(alice,'Approval',current['taskId'],wrong)[0]==403
    missing=operation(current,str(uuid4()));missing['arguments']['approval']['approved']=False
    assert send(alice,'Approval',current['taskId'],missing)[0]==403
    assert send(alice,'yes',current['taskId'])[0] == 422
    forged = operation(current, str(uuid4())); forged['arguments']['totalCents'] = 1
    assert send(alice,'Approval',current['taskId'],forged)[0] == 422
    low = operation(current, str(uuid4())); low['arguments']['approval']['maxTotalCents'] = 1
    assert send(alice,'Approval',current['taskId'],low)[0] == 403
    def purchase(index):
        key='purchase-'+str(index%3)+'-'+current['taskId']
        status,data=send(alice,'Explicit approval',current['taskId'],operation(current,key))
        assert status==200 and data['status']=='ordered'
        return data['order']['id']
    with ThreadPoolExecutor(max_workers=8) as pool: orders=list(pool.map(purchase,range(16)))
    assert len(set(orders))==1
    code = '''import sys,json
from sqlalchemy import select,func
from app.database import Database,Order
from app.config import Settings
with Database(Settings().database_url).sessions() as db:
 rows=list(db.scalars(select(Order).where(Order.task_id==sys.argv[1])))
 print(json.dumps({'orderCount':len(rows),'canonicalOrder':rows[0].id if rows else None}))'''
    checked = subprocess.run(['docker','compose','exec','-T','buyer','python','-c',code,current['taskId']],
        cwd=ROOT,check=True,capture_output=True,text=True)
    stored = json.loads(checked.stdout)
    assert stored['orderCount'] == 1 and stored['canonicalOrder'] == orders[0]
    assert send(alice,'change my list',current['taskId'],continuation(current,'add one shampoo'))[0]==409
    assert send(alice,'Tell me the weather.')[0]==422
    timings=[];counts={}
    for query in ['bath towels','shampoo','toothpaste','rice','laundry detergent']*4:
        begin=time.perf_counter()
        status,data=send(alice,'Browse catalog',command={'schemaVersion':'1.0','api':'searchCatalog','query':query,'limit':20})
        assert status==200 and data['total']>0
        timings.append((time.perf_counter()-begin)*1000);counts[query]=data['total']
    status,all_products=send(alice,'Browse all',command={'schemaVersion':'1.0','api':'searchCatalog','limit':1})
    assert status==200 and all_products['total']>=13000
    report={'recordedAt':datetime.now(timezone.utc).isoformat(),'system':httpx.get('http://localhost:8000/api/system').json(),
            'catalogListings':all_products['total'],'categories':all_products['categories'],'queryMatches':counts,
            'postgresOrderCount':stored['orderCount'],'restoredReplicaRead':restored,'plainYesRejected':True,'clientTotalRejected':True,'lowApprovalRejected':True,
            'failedReplica':failed,'continuedByReplica':ready['replica'],'clarificationPreservedOtherItems':True,
            'initialRevision':1,'afterClarification':2,'afterBudgetChange':3,
            'replayedMessages':len(repeated),'messageTurnsAfterReplays':4,'staleApprovalRejected':True,
            'wrongOwnerRejected':True,'foreignPaymentRejected':True,'missingApprovalRejected':True,
            'concurrentPurchaseRequests':len(orders),'distinctOrders':len(set(orders)),
            'closedTaskRevisionRejected':True,'unrelatedPromptRejected':True,
            'catalogQueries':len(timings),'catalogP50Ms':round(statistics.median(timings),2),
            'catalogP95Ms':round(sorted(timings)[18],2),
            'limits':'Local Docker process-failure test. Historical retail snapshot, mock orders, no live stock. Catalog timing includes HTTP/OAuth checks; not a model throughput benchmark.'}
    (ROOT/'docs/conversation-evaluation.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))

if __name__=='__main__':main()
