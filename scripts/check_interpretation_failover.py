"""Local final check: SIGKILL the replica during real Qwen interpretation.

Uses actual OAuth/NLIP/HAProxy and PostgreSQL. Waits for the real 120s recovery
window; never edits timestamps or purchases anything. Always restores replica.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import time
from uuid import uuid4
import httpx
from evaluate import send, compose, wait_for
from live_support import oauth_tokens, operation
from evaluate_conversation import continuation
from app.config import ALICE

ROOT=Path(__file__).resolve().parents[1]
PROBE = """import json,sys,time
from sqlalchemy import select,func
from app.config import Settings
from app.database import Database,Task,TaskDialog,TaskTurn,Order
with Database(Settings().database_url).sessions() as db:
 task=db.get(Task,sys.argv[1])
 if task is None: print('null')
 else:
  dialog=db.get(TaskDialog,task.id)
  first=db.scalar(select(TaskTurn).where(TaskTurn.task_id==task.id,TaskTurn.role=='user').order_by(TaskTurn.id))
  print(json.dumps({'taskId':task.id,'status':task.status,'request':task.request_text,'budgetCents':task.budget_cents,
   'ageSeconds':int(time.time())-task.created_at,'firstReplica':first.replica,'revision':dialog.revision,
   'taskCount':db.scalar(select(func.count()).select_from(Task).where(Task.id==task.id)),
   'originalUserTurns':db.scalar(select(func.count()).select_from(TaskTurn).where(TaskTurn.task_id==task.id,TaskTurn.role=='user',TaskTurn.revision==1)),
   'orderCount':db.scalar(select(func.count()).select_from(Order).where(Order.task_id==task.id))}))
"""
def probe(identifier):
 result=subprocess.run(['docker','compose','exec','-T','buyer','python','-c',PROBE,identifier],cwd=ROOT,check=True,capture_output=True,text=True)
 return json.loads(result.stdout)

def main():
 wait_for({'A':True,'B':True})
 # A cold model makes the before-finish interruption observable, without fake delays.
 compose('exec','-T','buyer','python','-c',"import httpx; httpx.post('http://ollama:11434/api/generate',json={'model':'qwen2.5:3b','keep_alive':0},timeout=60).raise_for_status()")
 token=oauth_tokens()['access_token']; key=str(uuid4())
 text='I am packing lunches for three people; please find fruit for each of them under $13.37.'
 identifier='task_'+hashlib.sha256(json.dumps([ALICE,key]).encode()).hexdigest()[:32]
 command={'schemaVersion':'1.0','api':'startShopping','text':text,'requestKey':key}
 failed=None; began=time.monotonic()
 with ThreadPoolExecutor(max_workers=1) as pool:
  first=pool.submit(send,token,text,None,command)
  try:
   saved=None
   for _ in range(30):
    saved=probe(identifier)
    if saved: break
    time.sleep(.2)
   assert saved and saved['status']=='processing' and saved['budgetCents']==1337
   failed=saved['firstReplica']
   # Reservation has committed and the request is now in the verified model path.
   time.sleep(.5)
   before=probe(identifier); assert before['status']=='processing'
   print('Saved processing task on '+failed+'; stopping before completion.',flush=True)
   compose('kill','-s','SIGKILL','replica-'+failed.lower())
   wait_for({failed:False})
   status,opened=send(token,'Reopen saved task',identifier,{'schemaVersion':'1.0','api':'getTask','taskId':identifier})
   assert status==200 and opened['replica']!=failed and opened['status']=='processing'
   assert opened['request']==text and opened['budgetCents']==1337 and not opened['order']
   reopened_replica=opened['replica']; next_update=30
   while opened['status']=='processing':
    elapsed=time.monotonic()-began
    assert elapsed<150, 'Recovery window did not finish'
    if elapsed>=next_update:
     print(f'Survivor {reopened_replica} retains request/budget; waiting for existing recovery deadline ({elapsed:.0f}s).',flush=True)
     next_update+=30
    time.sleep(1)
    status,opened=send(token,'Check saved task',identifier,{'schemaVersion':'1.0','api':'getTask','taskId':identifier})
    assert status==200 and opened['replica']==reopened_replica
   recovery_seconds=round(time.monotonic()-began,2)
   assert opened['status']=='clarifying' and opened['draft']['retryOriginal'] is True
   assert opened['draft']['budgetCents']==1337 and opened['request']==text
   print(f'Original-request retry available after {recovery_seconds}s; retrying same task.',flush=True)
   status,ready=send(token,text,identifier,continuation(opened,text))
   assert status==200 and ready['status']=='awaiting_approval' and ready['taskId']==identifier
   assert ready['budgetCents']==1337 and ready['order'] is None and ready['offers']
   assert all(offer['totalCents']<=1337 for offer in ready['offers'])
   no_approval=operation(ready,str(uuid4())); no_approval['arguments']['approval']['approved']=False
   assert send(token,'No approval',identifier,no_approval)[0]==403
   final=probe(identifier)
   assert final['taskCount']==1 and final['originalUserTurns']==1 and final['orderCount']==0
   assert final['request']==text and final['budgetCents']==1337
   try: original_result=first.result(timeout=5)[0]
   except (httpx.HTTPError,ValueError): original_result='connection lost'
   result={'recordedAt':datetime.now(timezone.utc).isoformat(),'taskId':identifier,
    'request':text,'failedReplica':failed,'survivingReplica':ready['replica'],
    'savedBeforeStop':before,'originalHttpOutcome':original_result,'recoverySeconds':recovery_seconds,
    'recovery':'Existing 120-second interrupted-interpretation retry; original request sent as continueShopping on same task.',
    'offerCount':len(ready['offers']),'approvalRequired':True,'postgres':final,'mockOnly':True}
   (ROOT/'docs/final-interpretation-failover.json').write_text(json.dumps(result,indent=2)+'\n')
   print(json.dumps(result,indent=2),flush=True)
  finally:
   if failed:
    compose('start','replica-'+failed.lower())
    wait_for({'A':True,'B':True})

if __name__=='__main__': main()
