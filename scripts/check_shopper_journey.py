"""Real OAuth/NLIP first-shopper acceptance; one mock purchase, no real payment."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import time
from uuid import uuid4
from evaluate import send
from live_support import oauth_tokens, operation
from evaluate_conversation import continuation


def begin(token,text,key):
    return send(token,text,command={'schemaVersion':'1.0','api':'startShopping','text':text,'requestKey':key})

def main():
    alice=oauth_tokens()['access_token'];bob=oauth_tokens('bob')['access_token']
    text='Could you find some shampoo and conditioner for under twenty dollars?'; key=str(uuid4())
    start=time.perf_counter();status,task=begin(alice,text,key); elapsed=round((time.perf_counter()-start)*1000,2)
    assert status==200 and task['status']=='clarifying' and task['draft']['budgetCents']==2000
    identifier=task['taskId']
    assert begin(alice,text,key)[1]['taskId']==identifier
    status,typed=send(alice,'one bottle each',identifier,continuation(task,'one bottle each'))
    assert status==200 and typed['status']=='clarifying' and not typed['offers'] and 'Which conditioner' in typed['draft']['question']
    choice='Replace "conditioner" with "hair conditioner"'
    status,ready=send(alice,choice,identifier,continuation(typed,choice))
    assert status==200 and ready['status']=='awaiting_approval'
    assert ready['draft']['items'][0]==typed['draft']['items'][0]
    assert all('hair' in offer['items'][1]['name'].lower() for offer in ready['offers'])
    status,revised=send(alice,'set budget to $18',identifier,continuation(ready,'set budget to $18'))
    assert status==200 and revised['status']=='awaiting_approval'
    assert send(alice,'Old approval',identifier,operation(ready,str(uuid4())))[0]==409
    approved=operation(revised,str(uuid4()))
    status,done=send(alice,'Explicit approval',identifier,approved)
    assert status==200 and done['order'] and send(alice,'Retry',identifier,approved)[1]['order']['id']==done['order']['id']
    assert begin(alice,text,key)[1]['order']['id']==done['order']['id']
    assert send(bob,'Resume',identifier,{'schemaVersion':'1.0','api':'getTask','taskId':identifier})[0]==404
    code='''import sys,json
from sqlalchemy import select,func
from app.database import Database,Order,Task
from app.config import Settings
with Database(Settings().database_url).sessions() as db:
 print(json.dumps({'orders':db.scalar(select(func.count()).select_from(Order).where(Order.task_id==sys.argv[1])), 'tasks':db.scalar(select(func.count()).select_from(Task).where(Task.id==sys.argv[1]))}))'''
    stored=json.loads(subprocess.run(['docker','compose','exec','-T','buyer','python','-c',code,identifier],cwd=Path(__file__).resolve().parents[1],check=True,capture_output=True,text=True).stdout)
    assert stored=={'orders':1,'tasks':1}
    status,limited=begin(alice,'one serving of grapes and one package of bath towel under $10',str(uuid4()))
    assert status==200 and limited['status']=='clarifying' and len(limited['draft']['items'])==2
    alternative=limited['draft']['alternatives'][0]['message']
    status,changed=send(alice,alternative,limited['taskId'],continuation(limited,alternative))
    assert status==200 and changed['status']=='awaiting_approval' and changed['draft']['budgetCents']==1000
    assert changed['draft']['items'][0]==limited['draft']['items'][0] and changed['order'] is None
    result={'recordedAt':datetime.now(timezone.utc).isoformat(),'taskId':identifier,'orderId':done['order']['id'],
            'initialFastRequestMs':elapsed,'conditionerTypeExplicit':True,'staleApprovalRejected':True,'wrongOwnerRejected':True,
            'repeatInitialSubmissionResumedOrder':True,'postgres':stored,'overBudgetTask':limited['taskId'],
            'explicitAlternativePreservedOtherItemAndBudget':True,'mock':True}
    (Path(__file__).resolve().parents[1]/'docs/shopper-journey.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))

if __name__=='__main__': main()
