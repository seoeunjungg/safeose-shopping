"""Predeclared realistic-request expectations via the real OAuth/NLIP endpoint."""
from datetime import datetime, timezone
import json
from pathlib import Path
from evaluate import send
from live_support import oauth_tokens

CASES = [
    ('Could you please get 1 packet of grape, 1 packet of bath towel?', 'awaiting_approval', 2),
    ('500 g of grapes and 1 packet of bath towel under $25', 'awaiting_approval', 2),
    ('2 tubes of toothpaste and 1 bottle of shampoo under $20', 'awaiting_approval', 2),
    ('1 packet of Dove shampoo', 'awaiting_approval', 1),
    ('1 unit of grapes and 1 packet of rice', 'clarifying', 2),
    ('1 package of nonexistent unicorn widget', 'clarifying', 1),
    ('1.5 packets of bath towel', 'rejected', None),
    ('1 package of grape juice', 'awaiting_approval', 1),
]

EXPECTED_ITEMS = [
    [('grape',1,'packages'), ('bath towel',1,'packages')],
    [('grapes',500,'grams'), ('bath towel',1,'packages')],
    [('toothpaste',2,'packages'), ('shampoo',1,'packages')],
    [('dove shampoo',1,'packages')],
    [('grapes',1,'units'), ('rice',1,'packages')],
    [('nonexistent unicorn widget',1,'packages')],
    [],
    [('grape juice',1,'packages')],
]

def main():
    token = oauth_tokens()['access_token']
    rows = []
    for (text, expected, count), expected_items in zip(CASES, EXPECTED_ITEMS):
        status, task = send(token, text)
        good = status == 422 if expected == 'rejected' else status == 200 and task['status'] == expected and len(task['draft']['items']) == count
        if status == 200:
            good &= task['order'] is None
            good &= [(item['query'],item['amount'],item['unit']) for item in task['draft']['items']] == expected_items
            if expected == 'awaiting_approval':
                for offer in task['offers']:
                    lines = offer['items'] or [offer]
                    for line, (_, amount, unit) in zip(lines, expected_items):
                        capacity = 1 if unit == 'packages' else line['source'].get('packageGrams')
                        good &= bool(capacity and line['quantity'] * capacity >= amount)
            if expected == 'clarifying': good &= not task['offers']
            if expected == 'awaiting_approval': good &= bool(task['offers']) and all(offer['totalCents'] <= 5000 for offer in task['offers'])
        rows.append({'request': text, 'expected': expected, 'expectedItemCount': count, 'expectedItems': expected_items,
                     'status': status, 'actual': task['status'] if task else 'rejected', 'passed': bool(good),
                     'draft': task['draft'] if task else None,
                     'offers': [[line['name'] for line in offer['items']] or [offer['name']] for offer in task['offers']] if task else []})
    result = {'recordedAt': datetime.now(timezone.utc).isoformat(), 'passed': sum(row['passed'] for row in rows), 'total': len(rows), 'cases': rows}
    (Path(__file__).resolve().parents[1]/'docs/shopping-request-review.json').write_text(json.dumps(result, indent=2)+'\n')
    for row in rows: print(('PASS ' if row['passed'] else 'FAIL ')+row['request'], flush=True)
    assert all(row['passed'] for row in rows)

if __name__ == '__main__': main()
