"""Run the bundled request acceptance set against the real app/model.

Creates offer tasks only, never orders. Saves full expected/actual results.
"""
import json
from pathlib import Path
import sys
import time
import httpx
from live_support import oauth_tokens

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app.protocol import message
from nlip_sdk.nlip import NLIP_Message

token=oauth_tokens()['access_token']
results=[]
with httpx.Client(timeout=90) as client:
    for line in (ROOT/'data/shopping_requests.jsonl').read_text().splitlines():
        case=json.loads(line)
        start=time.perf_counter()
        result=client.post('http://localhost:8001/nlip/',json=message(case['text'],token).model_dump(mode='json',exclude_none=True))
        data=NLIP_Message.model_validate(result.json()).extract_field_list('structured','JSON')[0]
        actual=data.get('constraints',{})
        matches=result.status_code==case['status']
        for field,expected in case.get('constraints',{}).items():
            value=actual.get(field)
            matches &= abs(value-expected)<.001 if isinstance(expected,(float,int)) and not isinstance(expected,bool) and isinstance(value,(float,int)) else value==expected
        if result.status_code==200:
            matches &= data.get('order') is None and data.get('catalog')=='market'
        results.append({'request':case['text'],'expected':case,'actualStatus':result.status_code,
                        'actualConstraints':actual,'error':data.get('error'),
                        'seconds':round(time.perf_counter()-start,3),'passed':bool(matches)})
        print(('PASS' if matches else 'FAIL')+' '+case['text'],flush=True)
report={'system':httpx.get('http://localhost:8000/api/system').json(),
        'passed':sum(item['passed'] for item in results),'total':len(results),'cases':results}
(ROOT/'docs/language-evaluation.json').write_text(json.dumps(report,indent=2)+'\n')
print(f'{report["passed"]}/{report["total"]} acceptance cases matched.')
sys.exit(0 if report['passed']==report['total'] else 1)
