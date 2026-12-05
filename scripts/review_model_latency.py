"""Measure actual local-model planner calls, separately from HTTP/NLIP latency."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
import httpx
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import Settings
from app.planner import ShoppingPlanner
from app.errors import Problem

settings = Settings()
planner = ShoppingPlanner(settings)
post = httpx.post
calls = []
def measured_post(*args, **kwargs):
    started = time.perf_counter()
    response = post(*args, **kwargs)
    data = response.json()
    calls.append({'wallMs': round((time.perf_counter()-started)*1000, 2),
                  **{name: data.get(name) for name in ('load_duration', 'prompt_eval_duration', 'eval_duration', 'eval_count')}})
    return response

# Explicitly unload only this model to distinguish cold loading from warmed requests.
response = post(settings.model_url+'/api/generate', json={'model': settings.model_name, 'keep_alive': 0}, timeout=60)
response.raise_for_status()
httpx.post = measured_post
rows = []
try:
    for index in range(3):
        started = time.perf_counter()
        error = None
        try:
            draft = planner.plan('Could you find some shampoo and conditioner for under twenty dollars?')
            assert len(draft['items']) == 2 and draft['budgetCents'] == 2000
        except Problem as failure:
            error = failure.code
        rows.append({'condition': 'cold model load' if index == 0 else 'warm model',
                     'plannerMs': round((time.perf_counter()-started)*1000, 2), 'error': error, 'model': calls[-1] if calls and not error else None})

finally:
    httpx.post = post
result = {'recordedAt': datetime.now(timezone.utc).isoformat(), 'model': settings.model_name,
          'samples': rows, 'boundary': 'Planner only inside Docker; three verified Ollama calls; excludes OAuth, HTTP/NLIP, DB and UI. Model explicitly unloaded before first sample. No concurrency.'}
path = Path(__file__).resolve().parents[1]/'docs/model-latency-review.json'
path.write_text(json.dumps(result, indent=2)+'\n')
print(json.dumps(result, indent=2))
