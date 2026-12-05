"""Verify fast missing-quantity requests over real OAuth/NLIP; no orders."""
from datetime import datetime, timezone
import json
from pathlib import Path
import time
import sys
from uuid import uuid4
from evaluate import send
from live_support import oauth_tokens

cases=[('Could you find some shampoo and conditioner for under twenty dollars?', ['shampoo','conditioner'],2000),
       ('I want some toothpaste.', ['toothpaste'],None),
       ('Can you find rice and laundry detergent under $30?', ['rice','laundry detergent'],3000)]
def main():
    token=oauth_tokens()['access_token']; rows=[]
    saved = '--saved' in sys.argv
    for _ in range(2):
        for text,queries,budget in cases:
            command={'schemaVersion':'1.0','api':'startShopping','text':text,'requestKey':str(uuid4())} if saved else None
            begin=time.perf_counter(); status,task=send(token,text,command=command); elapsed=(time.perf_counter()-begin)*1000
            assert status==200 and task['status']=='clarifying' and not task['offers'] and task['order'] is None
            assert [item['query'] for item in task['draft']['items']]==queries
            assert all(item['amount'] is None and item['unit'] is None for item in task['draft']['items'])
            assert task['draft']['budgetCents']==budget
            rows.append({'prompt':text,'ms':round(elapsed,2),'replica':task['replica'],'savedTask':True,'quantityNotGuessed':True})
    result={'recordedAt':datetime.now(timezone.utc).isoformat(),'samples':rows,'savedBeforeInterpretation':saved,
            'boundary':'Six sequential OAuth/NLIP HTTP task-creation requests, excludes login and browser rendering. No concurrent tests/builds.'}
    (Path(__file__).resolve().parents[1]/'docs'/('fast-clarification-saved.json' if saved else 'fast-clarification-live.json')).write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))

if __name__=='__main__': main()
