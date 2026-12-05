"""Evaluate local planner phrasing. Run inside buyer with scripts/app mounted for development."""
import json
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.config import Settings
from app.planner import ShoppingPlanner
from app.errors import Problem

cases = [
 {'messages':['1 unit of grape, 1 packet of bath towel', 'one serving'], 'items':[('grape',1,'servings'),('bath towel',1,'packages')]},
 {'messages':['I want 1 grape and 1 apple', 'one serving', 'one serving'], 'items':[('grape',1,'servings'),('apple',1,'servings')]},
 {'messages':['Could you find some shampoo and conditioner for under twenty dollars?', 'one bottle each'], 'items':[('shampoo',1,'packages'),('conditioner',1,'packages')], 'budget':2000},
 {'messages':['Fruit for three people, no more than $20.'], 'items':[('fruit',3,'servings')], 'budget':2000},
 {'messages':['I want some toothpaste.', 'one tube'], 'items':[('toothpaste',1,'packages')]},
 {'messages':['Could you get two tubes of toothpaste and a bottle of shampoo, budget $15?'], 'items':[('toothpaste',2,'packages'),('shampoo',1,'packages')], 'budget':1500},
 {'messages':['1 unit of grape, 1 packet of bath towel', 'one serving please', 'replace bath towel with tea towels'], 'items':[('grape',1,'servings'),('tea towels',1,'packages')]},
 {'messages':['one serving of grapes and one packet of bath towels under $50','set budget to $25'], 'budget':2500, 'count':2},
 {'messages':['Please find 500 ml of Head and Shoulders shampoo under $25.'], 'items':[('head and shoulders shampoo',500,'milliliters')], 'budget':2500},
 {'messages':['one serving of grapes','add one bottle of shampoo','remove shampoo'], 'count':1},
 {'messages':['1, grape'], 'count':1},
 {'messages':['Tell me the weather.'], 'error':'not_shopping'},
 {'messages':['Write me a poem.'], 'error':'not_shopping'},
 {'messages':['Please find three servings of organic seasonal fruit under $20.'], 'items':[('fruit',3,'servings')], 'budget':2000},
]
settings=Settings(model_name=sys.argv[1] if len(sys.argv)>1 else Settings().model_name)
planner=ShoppingPlanner(settings)
results=[]
for case in cases:
 draft=None; error=None; start=time.perf_counter()
 try:
  for text in case['messages']: draft=planner.plan(text,draft)
 except Problem as failure: error=failure.code
 good=error==case.get('error')
 if 'items' in case:
  actual=[(item['query'].lower().strip('.'),item['amount'],item['unit']) for item in (draft or {}).get('items',[])]
  good &= actual==case['items']
 if 'budget' in case: good &= (draft or {}).get('budgetCents')==case['budget']
 if 'count' in case: good &= len((draft or {}).get('items',[]))==case['count']
 result={'case':case,'passed':bool(good),'draft':draft,'error':error,'seconds':round(time.perf_counter()-start,3)}
 results.append(result)
 print(('PASS ' if good else 'FAIL ')+str(case['messages']),flush=True)
report={'model':settings.model_name,'passed':sum(item['passed'] for item in results),'total':len(results),'cases':results}
path=Path(__file__).resolve().parents[1]/'docs/conversation-language.json'
path.write_text(json.dumps(report,indent=2)+'\n')
print(f"{report['passed']}/{report['total']} matched",flush=True)
sys.exit(0 if report['passed']==report['total'] else 1)
