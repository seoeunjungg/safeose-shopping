"""Time explicit-list requests through real OAuth/NLIP; creates drafts, never orders."""
from datetime import datetime, timezone
import json
from pathlib import Path
import statistics
import time
from evaluate import send
from live_support import oauth_tokens


def main():
    token = oauth_tokens()['access_token']
    prompts = [
        '1 packet of grape, 1 packet of bath towel',
        'Can you find 1 packet of grape and 1 packet of bath towel?',
        'Could you please get 1 packet of grape, 1 packet of bath towel?',
        'I would like to buy 1 packet of grape and 1 packet of bath towel.',
    ]
    rows = []
    for prompt in prompts:
        timings = []
        for _ in range(3):
            start = time.perf_counter()
            status, task = send(token, prompt)
            timings.append(round((time.perf_counter() - start) * 1000, 2))
            assert status == 200 and task['status'] == 'awaiting_approval'
            assert len(task['draft']['items']) == 2 and task['offers']
        rows.append({'prompt': prompt, 'requestMs': timings, 'medianMs': statistics.median(timings)})
    result = {'recordedAt': datetime.now(timezone.utc).isoformat(), 'results': rows,
              'limits': 'Local sequential HTTP/OAuth/NLIP draft requests. No purchases; not a load benchmark. Model-free parser verified separately by regression tests.'}
    path = Path(__file__).resolve().parents[1] / 'docs' / 'request-latency.json'
    path.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))

if __name__ == '__main__':
    main()
