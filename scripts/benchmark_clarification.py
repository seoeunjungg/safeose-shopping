"""Same-input planner timings before/after catalog-backed clarification."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
import httpx
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.replica import app
from app.config import Settings
from app.errors import Problem
from app.planner import Draft

PROMPTS = ['Could you find some shampoo and conditioner for under twenty dollars?',
           'I want some toothpaste.', 'Can you find rice and laundry detergent under $30?']
settings=Settings(); post=httpx.post; calls=[]
def measured(*args, **kwargs):
    started=time.perf_counter(); response=post(*args,**kwargs); data=response.json()
    calls.append({'wallMs':round((time.perf_counter()-started)*1000,2),
                  **{key:data.get(key) for key in ['load_duration','prompt_eval_duration','eval_duration','eval_count']}})
    return response
post(settings.model_url+'/api/generate',json={'model':settings.model_name,'keep_alive':0},timeout=60).raise_for_status()
httpx.post=measured
rows=[]
try:
 for repeat in range(2):
  for prompt in PROMPTS:
   before=len(calls); start=time.perf_counter(); error=None; draft=None
   try:
    # Omit the catalog resolver to reproduce the pre-change model path.
    planner=app.state.service.conversation
    draft=Draft.model_validate(planner.planner.plan(prompt)).model_dump() if sys.argv[1]=='before' else planner.plan(prompt)
   except Problem as failure: error=failure.code
   row={'prompt':prompt,'repeat':repeat,'ms':round((time.perf_counter()-start)*1000,2),
        'modelCalls':len(calls)-before,'draft':draft,'error':error,'model':calls[-1] if len(calls)>before else None}
   rows.append(row);print(json.dumps(row),flush=True)
finally: httpx.post=post
result={'recordedAt':datetime.now(timezone.utc).isoformat(),'phase':sys.argv[1], 'samples':rows,
        'boundary':'Conversation planner in Docker, same catalog/model/inputs, no concurrent tests or builds. Model explicitly unloaded before sample 1; later samples warm when inference occurs. Excludes OAuth/NLIP HTTP, offer creation, UI.'}
(Path(__file__).resolve().parents[1]/'docs'/('clarification-'+sys.argv[1]+'.json')).write_text(json.dumps(result,indent=2)+'\n')
