"""Behavior tests: actual NLIP envelopes, durable DB, authentication, and races."""
import copy
import os
from uuid import uuid4
import time
from concurrent.futures import ThreadPoolExecutor
import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, func
from nlip_sdk.nlip import NLIP_Message, NLIP_SubMessage
from app.config import Settings, ALICE, BOB
from app.auth import TokenVerifier, preview_token
from app.database import Database, Order, Shopper, Product, Offer
from app.seed import seed
from app.shopping import ShoppingService
from app.protocol import message
from app.errors import Problem

@pytest.fixture
def system(tmp_path):
    # Each PostgreSQL test owns a fresh schema, never the application's tables.
    postgres = os.getenv("TEST_DATABASE_URL")
    admin = schema = None
    if postgres:
        from sqlalchemy import create_engine, text
        from sqlalchemy.engine import make_url
        admin = create_engine(postgres)
        schema = "test_" + uuid4().hex
        with admin.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        url = make_url(postgres).update_query_dict({"options": "-csearch_path=" + schema}).render_as_string(hide_password=False)
    else:
        url = "sqlite:///" + str(tmp_path / "test.db")
    s = Settings(auth_mode="preview", preview_secret="test-secret-only-" * 4, database_url=url, catalog="synthetic", interpreter="rules")
    db = Database(url)
    seed(db)
    other = Database(url)
    yield s, db, ShoppingService(db, TokenVerifier(s), "A"), ShoppingService(other, TokenVerifier(s), "B")
    db.engine.dispose()
    other.engine.dispose()
    if admin:
        from sqlalchemy import text
        with admin.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()

def payload(msg):
    return msg.extract_field_list("structured", "JSON")[0]

def search(system, owner=ALICE, text="Find three servings of organic seasonal fruit under $20."):
    s, _, a, _ = system
    return payload(a.handle(message(text, preview_token(owner, s))))

def purchase(task, key="retry-key-123", offer_index=0):
    offer = task["offers"][offer_index]
    return {"schemaVersion": "1.0", "api": "placeOrder", "arguments": {
        "taskId": task["taskId"], "offerId": offer["id"], "offerVersion": offer["version"],
        "paymentAccount": "mock_alice", "currency": "USD",
        "approval": {"approved": True, "maxTotalCents": offer["totalCents"]}, "idempotencyKey": key}}

def submit(system, task, operation=None, owner=ALICE, replica=None):
    s, _, _, b = system
    return payload((replica or b).handle(message("Approved", preview_token(owner, s), task["taskId"], operation or purchase(task))))

def count_orders(db):
    with db.sessions() as session:
        return session.scalar(select(func.count()).select_from(Order))

def test_real_sdk_serialization():
    envelope = message("Fruit", "secret", "task-1", {"api": "placeOrder"})
    wire = envelope.model_dump(mode="json", exclude_none=True)
    assert "submessages" in wire and "subexchanges" not in wire
    from app.protocol import parts
    assert parts(NLIP_Message.model_validate(wire))[0] == "secret"
    assert wire['submessages'][0]['subformat'] == 'authentication'

def test_two_rounds_on_independent_replicas(system):
    task = search(system)
    assert task["replica"] == "A"
    assert len(task["offers"]) == 3
    assert all(o["organic"] and o["seasonal"] for o in task["offers"])
    assert task["order"] is None
    done = submit(system, task)
    assert done["replica"] == "B" and done["status"] == "ordered"
    assert done["order"]["mock"] is True
    assert count_orders(system[1]) == 1

def test_restart_retains_state(system):
    task = search(system)
    s = system[0]
    restarted = ShoppingService(Database(s.database_url), TokenVerifier(s), "restarted")
    assert submit(system, task, replica=restarted)["order"]["createdByReplica"] == "restarted"

def test_wrong_shopper_cannot_read_or_order(system):
    task = search(system)
    s, _, _, b = system
    with pytest.raises(Problem, match="Task not found"):
        b.handle(message("resume", preview_token(BOB, s), task["taskId"],
                         {"schemaVersion": "1.0", "api": "getTask", "taskId": task["taskId"]}))
    with pytest.raises(Problem, match="Task not found"):
        submit(system, task, owner=BOB)
    assert count_orders(system[1]) == 0

@pytest.mark.parametrize('change', ['expired', 'wrong_audience', 'wrong_issuer', 'tampered', 'missing_scope'])
def test_invalid_credentials(system, change):
    s, _, a, _ = system
    token = preview_token(ALICE, s)
    if change == 'tampered':
        token = token[:-8] + 'abcdefgh'
    else:
        claims = jwt.decode(token, options={"verify_signature": False})
        if change == 'expired': claims['exp'] = int(time.time()) - 5
        if change == 'wrong_audience': claims['aud'] = 'another-service'
        if change == 'wrong_issuer': claims['iss'] = 'another-issuer'
        if change == 'missing_scope': claims['scope'] = ''
        token = jwt.encode(claims, s.preview_secret, algorithm='HS256')
    with pytest.raises(Problem):
        a.handle(message("Find three servings of fruit under $20", token))

def test_duplicate_tokens_rejected(system):
    s, _, a, _ = system
    msg = message("Find three servings of fruit under $20", preview_token(ALICE, s))
    msg.add_submessage(NLIP_SubMessage(format="token", subformat="authorization", content=preview_token(BOB, s)))
    with pytest.raises(Problem): a.handle(msg)

@pytest.mark.parametrize('change', ['no_approval','foreign_payment','wrong_offer','wrong_version','wrong_currency','extra_price','low_approval','task_mismatch'])
def test_order_misuse(system, change):
    task = search(system)
    operation = purchase(task)
    args = operation['arguments']
    if change == 'no_approval': args['approval']['approved'] = False
    if change == 'foreign_payment': args['paymentAccount'] = 'mock_bob'
    if change == 'wrong_offer': args['offerId'] = 'not-offered'
    if change == 'wrong_version': args['offerVersion'] = 99
    if change == 'wrong_currency': args['currency'] = 'EUR'
    if change == 'extra_price': args['totalCents'] = 1
    if change == 'low_approval': args['approval']['maxTotalCents'] = 1
    if change == 'task_mismatch': args['taskId'] = 'another-task'
    with pytest.raises(Problem): submit(system, task, operation)
    assert count_orders(system[1]) == 0

def test_expired_or_changed_offer(system):
    task = search(system)
    with system[1].sessions.begin() as db:
        db.get(Offer, task['offers'][0]['id']).expires_at = 1
    with pytest.raises(Problem, match='expired'): submit(system, task)
    task = search(system)
    with system[1].sessions.begin() as db:
        offer = db.get(Offer, task['offers'][0]['id'])
        db.get(Product, offer.product_id).price_cents += 100
    with pytest.raises(Problem, match='price changed'): submit(system, task)

def test_current_policy_rechecked(system):
    task = search(system)
    with system[1].sessions.begin() as db:
        db.get(Shopper, ALICE).limit_cents = 1
    with pytest.raises(Problem, match='exceeds'): submit(system, task)

@pytest.mark.parametrize('cents,allowed', [(4999, True),(5000, True),(5001, False)])
def test_fifty_dollar_boundary(system, cents, allowed):
    with system[1].sessions.begin() as db:
        db.get(Shopper, ALICE).limit_cents = 6000
        db.get(Product, 'apples-organic').price_cents = cents
    if allowed:
        task = search(system, text='Find three servings of organic apples under $60')
        operation = purchase(task)
        operation['arguments']['approval']['maxTotalCents'] = 6000
        assert task['limitCents'] == 5000
        assert submit(system, task, operation)['order']['totalCents'] == cents
    else:
        with pytest.raises(Problem, match='limit'):
            search(system, text='Find three servings of organic apples under $60')
        assert count_orders(system[1]) == 0

def test_same_key_and_new_key_retry_return_one_order(system):
    task = search(system)
    first = submit(system, task)['order']['id']
    assert submit(system, task)['order']['id'] == first
    assert submit(system, task, purchase(task, key='different-key-456'))['order']['id'] == first
    assert count_orders(system[1]) == 1

def test_changed_retry_rejected(system):
    task = search(system)
    submit(system, task)
    changed = purchase(task)
    changed['arguments']['approval']['maxTotalCents'] += 1
    with pytest.raises(Problem, match='different arguments'): submit(system, task, changed)
    changed['arguments']['idempotencyKey'] = 'new-changed-key'
    with pytest.raises(Problem, match='different approved order'): submit(system, task, changed)

def test_concurrent_retries_across_replicas(system):
    task = search(system)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda i: submit(system, task, purchase(task, key='key-'+str(i%3)+'-abcdefgh'), replica=system[2+i%2])['order']['id'], range(16)))
    assert len(set(results)) == 1 and count_orders(system[1]) == 1

@pytest.mark.parametrize('text', ['Buy a laptop','Fruit please','Find three servings of fruit','Find 3 oz of fruit under $20','Find three servings of not organic fruit under $20','Find three servings of apples or pears under $20'])
def test_ambiguous_requests_request_clarification(system, text):
    with pytest.raises(Problem) as caught: search(system, text=text)
    assert caught.value.code == 'clarification_needed'

def test_http_errors_do_not_echo_credentials(system):
    from app.replica import create_app
    with TestClient(create_app(system[0], system[1])) as client:
        result = client.post('/nlip/', json={'secret': 'DO-NOT-ECHO'})
        assert result.status_code == 422
        assert 'DO-NOT-ECHO' not in result.text

def test_buyer_client_ui_flow_and_csrf(system):
    import httpx
    from app.replica import create_app as replica_app
    from app.client import create_app as buyer_app
    transport = httpx.ASGITransport(app=replica_app(system[0], system[1]))
    with TestClient(buyer_app(system[0], transport)) as client:
        origin = {'origin':'http://localhost:8000'}
        assert client.post('/api/search', json={'text':'fruit'}).status_code == 401
        assert client.post('/auth/preview/alice', headers=origin).status_code == 200
        me = client.get('/api/me').json()
        assert me['signedIn'] and me['name'] == 'Alice'
        headers = {**origin,'x-csrf-token':me['csrf']}
        assert client.post('/api/search', headers=origin, json={'text':'fruit'}).status_code == 403
        result = client.post('/api/search', headers=headers, json={'text':'Find three servings of organic fruit under $20'})
        assert result.status_code == 200, result.text
        task = result.json()['data']
        assert '[REDACTED]' in result.text
        assert 'access_token' not in result.text
        offer = task['offers'][0]
        body = {'taskId':task['taskId'],'offerId':offer['id'],'offerVersion':offer['version'],'paymentAccount':'mock_alice','approvedMaxCents':offer['totalCents'],'idempotencyKey':'browser-retry-key'}
        first = client.post('/api/order',headers=headers,json=body)
        assert first.status_code == 200, first.text
        assert client.post('/api/order',headers=headers,json=body).json()['data']['order']['id'] == first.json()['data']['order']['id']
        assert client.post('/api/logout',headers=headers).status_code == 200
        assert not client.get('/api/me').json()['signedIn']

def test_preview_login_disabled_in_keycloak_mode(system):
    from app.client import create_app
    settings = copy.copy(system[0]); settings.auth_mode='keycloak'
    with TestClient(create_app(settings)) as client:
        assert client.post('/auth/preview/alice',headers={'origin':'http://localhost:8000'}).status_code == 404


def test_keycloak_mode_verifies_real_rsa_signature(system, monkeypatch):
    """Offline cryptographic check; this does not claim a running Keycloak server."""
    from cryptography.hazmat.primitives.asymmetric import rsa
    from types import SimpleNamespace
    settings = copy.copy(system[0]); settings.auth_mode = 'keycloak'
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    verifier = TokenVerifier(settings)
    monkeypatch.setattr(verifier.keys, 'get_signing_key_from_jwt', lambda token: SimpleNamespace(key=private.public_key()))
    now = int(time.time())
    claims = {'sub':ALICE,'iss':settings.issuer,'aud':settings.audience,'iat':now,'exp':now+60}
    token = jwt.encode(claims,private,algorithm='RS256')
    assert verifier.verify(token)['sub'] == ALICE
    # A locally signed preview credential can never pass real Keycloak mode.
    with pytest.raises(Problem): verifier.verify(preview_token(ALICE,system[0]))


def test_oidc_code_flow_pkce_nonce_and_browser_state(system, monkeypatch):
    """Protocol plumbing using a fake token endpoint and a genuine RSA signature."""
    import httpx
    from urllib.parse import urlparse, parse_qs
    from cryptography.hazmat.primitives.asymmetric import rsa
    from types import SimpleNamespace
    from app.client import create_app
    settings = copy.copy(system[0]); settings.auth_mode = 'keycloak'
    private = rsa.generate_private_key(public_exponent=65537,key_size=2048)
    monkeypatch.setattr(jwt.PyJWKClient,'get_signing_key_from_jwt',lambda self,token:SimpleNamespace(key=private.public_key()))
    requested = {}
    class TokenEndpoint:
        def __init__(self, **kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def post(self, url, data):
            import base64, hashlib
            assert data['grant_type'] == 'authorization_code'
            assert data['code'] == 'one-time-code'
            assert base64.urlsafe_b64encode(hashlib.sha256(data['code_verifier'].encode()).digest()).decode().rstrip('=') == requested['code_challenge'][0]
            now = int(time.time())
            common = {'sub':ALICE,'iss':settings.issuer,'iat':now,'exp':now+60}
            tokens = {'access_token':jwt.encode({**common,'aud':settings.audience,'scope':'shopping:read shopping:order'},private,algorithm='RS256'),
                      'id_token':jwt.encode({**common,'aud':settings.client_id,'nonce':requested['nonce'][0],'preferred_username':'alice'},private,algorithm='RS256')}
            return httpx.Response(200,json=tokens,request=httpx.Request('POST',url))
    monkeypatch.setattr(httpx,'AsyncClient',TokenEndpoint)
    with TestClient(create_app(settings)) as client:
        redirect = client.get('/auth/login',follow_redirects=False)
        requested.update(parse_qs(urlparse(redirect.headers['location']).query))
        assert requested['code_challenge_method'] == ['S256']
        assert not client.get('/api/me').json()['signedIn']
        callback = '/auth/callback?state='+requested['state'][0]+'&code=one-time-code'
        assert client.get(callback,follow_redirects=False).status_code == 303
        assert client.get('/api/me').json()['name'] == 'Alice'
        # The consumed state/code cannot be replayed.
        assert client.get(callback,follow_redirects=False).status_code == 400
    with TestClient(create_app(settings)) as other_browser:
        assert other_browser.get(callback,follow_redirects=False).status_code == 400


def test_history_is_owned_and_events_are_durable(system):
    task = search(system)
    s, _, a, b = system
    query = {"schemaVersion":"1.0","api":"listTasks"}
    alice = payload(a.handle(message("history", preview_token(ALICE, s), operation=query)))
    bob = payload(b.handle(message("history", preview_token(BOB, s), operation=query)))
    assert [item["id"] for item in alice["tasks"]] == [task["taskId"]]
    assert bob["tasks"] == []
    done = submit(system, task)
    assert [(event["kind"], event["replica"]) for event in done["events"]] == [("offered", "A"), ("ordered", "B")]
    assert len(submit(system, task)["events"]) == 2


def test_exported_schema_matches_order_contract(system):
    from app.replica import create_app
    with TestClient(create_app(system[0], system[1])) as client:
        schema = client.get('/schemas/place-order.json').json()
        assert schema['properties']['api']['const'] == 'placeOrder'
        assert schema['additionalProperties'] is False


def test_market_data_replaces_synthetic_catalog(system):
    import json
    from app.database import ProductSource
    seed(system[1], catalog='market')
    task = search(system)
    assert all(offer['source']['publisher'] == 'USDA Agricultural Marketing Service' for offer in task['offers'])
    assert all(offer['source']['date'] == '2026-11-20' for offer in task['offers'])
    with system[1].sessions() as db:
        active=list(db.scalars(select(Product).where(Product.available.is_(True))))
        assert len(active)==13341 and all(product.id.startswith(('usda-', 'uci-', 'walmart-snapshot-')) for product in active)
        assert all(db.get(ProductSource,product.id) for product in active)
        assert not db.get(Product,'apples-organic').available


def test_model_extracts_constraints_but_not_orders(system, monkeypatch):
    import httpx
    from app.model import ShoppingInterpreter
    settings=copy.copy(system[0]); settings.interpreter='ollama'
    result={'supported':True,'amount':3.0,'unit':'servings','budget_cents':2000,
            'organic':True,'seasonal':True,'kind':'any','clarification':''}
    monkeypatch.setattr(httpx,'post',lambda *args,**kwargs:httpx.Response(200,
        json={'message':{'content':__import__('json').dumps(result)}},request=httpx.Request('POST','http://local/api/chat')))
    service=ShoppingService(system[1],TokenVerifier(settings),'model-test',ShoppingInterpreter(settings))
    task=search(system)  # Still ordinary rules in the test's default service.
    modeled=payload(service.handle(message('Organic fruit for three people please',preview_token(ALICE,settings))))
    assert modeled['constraints']['grams']==450
    assert modeled['order'] is None and count_orders(system[1])==0
    result['supported']=False;result['clarification']='This shop sells fruit.'
    with pytest.raises(Problem,match='catalog'):
        service.handle(message('Buy three servings of laptop',preview_token(ALICE,settings)))


def test_model_weight_request_does_not_double_exact_package(system):
    from app.interpret import ShoppingNeed
    seed(system[1],catalog='market')
    class WeightInterpreter:
        name='weight-test'
        def parse(self,text):
            return ShoppingNeed(7,5000,True,False,'apples',grams=907.18474)
    service=ShoppingService(system[1],TokenVerifier(system[0]),'A',WeightInterpreter())
    task=payload(service.handle(message('Two pounds of organic apples',preview_token(ALICE,system[0]))))
    assert task['offers'][0]['quantity']==1


def test_declined_offers_cannot_be_ordered(system):
    task=search(system)
    s,db,a,b=system
    command={'schemaVersion':'1.0','api':'declineOffers','taskId':task['taskId']}
    closed=payload(b.handle(message('Decline',preview_token(ALICE,s),task['taskId'],command)))
    assert closed['status']=='declined' and closed['order'] is None
    with pytest.raises(Problem,match='not awaiting approval'):
        submit(system,task)
    again=payload(a.handle(message('Decline',preview_token(ALICE,s),task['taskId'],command)))
    assert len(again['events'])==2
    assert count_orders(db)==0


def test_committed_order_cannot_be_declined(system):
    task=search(system);submit(system,task)
    s,_,_,b=system
    with pytest.raises(Problem,match='already placed'):
        b.handle(message('Decline',preview_token(ALICE,s),task['taskId'],
                         {'schemaVersion':'1.0','api':'declineOffers','taskId':task['taskId']}))


@pytest.mark.parametrize('text', [
    'Three servings of apples under 20 euros.',
    'Three servings of apples and pears under $20.',
    'Three servings of allergy-safe fruit under $20.',
    'Three servings of fruit without apples under $20.',
])
def test_unsupported_model_requests_are_blocked_before_inference(system, monkeypatch, text):
    from app.model import ShoppingInterpreter
    import httpx
    settings=copy.copy(system[0]);settings.interpreter='ollama'
    def unexpected_call(*args,**kwargs):
        raise AssertionError('Unsupported input must not call the model')
    monkeypatch.setattr(httpx,'post',unexpected_call)
    with pytest.raises(Problem) as failure:
        ShoppingInterpreter(settings).parse(text)
    assert failure.value.status==422


def test_literal_dollar_budget_is_grounded_in_code(system, monkeypatch):
    import httpx,json
    from app.model import ShoppingInterpreter
    settings=copy.copy(system[0]);settings.interpreter='ollama'
    wrong={'supported':True,'amount':3.0,'unit':'servings','budget_cents':50,
           'organic':False,'seasonal':False,'kind':'any','clarification':''}
    monkeypatch.setattr(httpx,'post',lambda *a,**k:httpx.Response(200,
        json={'message':{'content':json.dumps(wrong)}},request=httpx.Request('POST','http://local/api/chat')))
    assert ShoppingInterpreter(settings).parse('Find three servings of fruit under $50.').budget_cents==5000


def test_market_servings_use_total_weight_not_rounded_package_count(system):
    from app.interpret import ShoppingNeed
    seed(system[1],catalog='market')
    class BlueberryInterpreter:
        name='weight-test'
        def parse(self,text): return ShoppingNeed(3,5000,False,False,'blueberries',grams=450)
    service=ShoppingService(system[1],TokenVerifier(system[0]),'A',BlueberryInterpreter())
    task=payload(service.handle(message('450 grams of blueberries',preview_token(ALICE,system[0]))))
    for offer in task['offers']:
        assert offer['source']['packageGrams'] * offer['quantity'] >= 450
        assert offer['servings'] >= 3

@pytest.fixture
def basket_task(system):
    from app.interpret import ShoppingNeed
    seed(system[1], catalog='market')
    class BasketInterpreter:
        name = 'basket-test'
        def parse(self, text):
            return ShoppingNeed(2, 1000, False, False, None, grams=300,
                                items=[{'kind': 'grapes', 'grams': 150}, {'kind': 'apples', 'grams': 150}])
    service = ShoppingService(system[1], TokenVerifier(system[0]), 'A', BasketInterpreter())
    return payload(service.handle(message('One serving of grapes and one serving of apples under $10', preview_token(ALICE, system[0]))))


def test_mixed_basket_continues_and_orders_once(system, basket_task):
    task = basket_task
    assert len(task['offers']) == 3
    for offer in task['offers']:
        assert len(offer['items']) == 2
        assert offer['totalCents'] == sum(item['totalCents'] for item in offer['items'])
        assert all(item['source'] for item in offer['items'])
    first = submit(system, task)
    again = submit(system, task)
    assert first['order']['id'] == again['order']['id']
    assert first['order']['totalCents'] == task['offers'][0]['totalCents']
    assert count_orders(system[1]) == 1


def test_basket_checks_every_line_price(system, basket_task):
    from app.database import OfferLine
    with system[1].sessions.begin() as db:
        lines = list(db.scalars(select(OfferLine).where(OfferLine.offer_id == basket_task['offers'][0]['id']).order_by(OfferLine.id)))
        db.get(Product, lines[-1].product_id).price_cents += 1
    with pytest.raises(Problem, match='price changed'):
        submit(system, basket_task)
    assert count_orders(system[1]) == 0


def test_basket_cannot_bypass_limit_with_small_first_line(system, basket_task):
    with system[1].sessions.begin() as db:
        db.get(Shopper, ALICE).limit_cents = basket_task['offers'][0]['totalCents'] - 1
    with pytest.raises(Problem, match='limit'):
        submit(system, basket_task)
    assert count_orders(system[1]) == 0


def test_concurrent_basket_retries_make_one_order(system, basket_task):
    with ThreadPoolExecutor(max_workers=8) as pool:
        orders = list(pool.map(lambda _: submit(system, basket_task)['order']['id'], range(12)))
    assert len(set(orders)) == count_orders(system[1]) == 1


@pytest.mark.parametrize('phrase', ['1, grape', 'I want 1 grape and 1 apple', 'grapes please'])
def test_bare_fruit_counts_ask_for_units(system, phrase):
    from app.model import ShoppingInterpreter
    settings = copy.copy(system[0]); settings.interpreter = 'ollama'
    with pytest.raises(Problem) as error:
        ShoppingInterpreter(settings).parse(phrase)
    assert error.value.status == 422


def test_market_contains_common_weight_priced_fruits(system):
    seed(system[1], catalog='market')
    with system[1].sessions() as db:
        kinds = set(db.scalars(select(Product.kind).where(Product.available.is_(True))))
    assert {'grapes', 'bananas', 'apples', 'pears', 'oranges', 'mandarins', 'strawberries', 'blueberries'} <= kinds


def test_literal_basket_quantities_replace_duplicate_model_lines(system, monkeypatch):
    import httpx, json
    from app.model import ShoppingInterpreter
    settings = copy.copy(system[0]); settings.interpreter = 'ollama'
    result = {'supported': True, 'items': [{'amount': 1.0, 'unit': 'servings', 'kind': 'grapes'}] * 2,
              'budget_cents': 1000, 'organic': False, 'seasonal': False, 'clarification': ''}
    monkeypatch.setattr(httpx, 'post', lambda *a, **k: httpx.Response(200,
        json={'message': {'content': json.dumps(result)}}, request=httpx.Request('POST', 'http://local/api/chat')))
    need = ShoppingInterpreter(settings).parse('I need one serving of grapes and two servings of apples under $10.')
    assert sorted(need.items, key=lambda item: item['kind']) == [{'kind': 'apples', 'grams': 300}, {'kind': 'grapes', 'grams': 150}]

@pytest.fixture
def general_task(system):
    from app.interpret import ShoppingNeed
    seed(system[1], catalog='market')
    class GeneralInterpreter:
        name = 'shopping-test'
        def parse(self, text):
            return ShoppingNeed(0, 1500, False, False, None, items=[
                {'kind': 'tea_towels', 'amount': 2, 'unit': 'units'},
                {'kind': 'bath_sponges', 'amount': 1, 'unit': 'units'}])
    service = ShoppingService(system[1], TokenVerifier(system[0]), 'A', GeneralInterpreter())
    return payload(service.handle(message('Two tea towels and one bath sponge under $15.', preview_token(ALICE, system[0]))))


def test_nonfood_basket_uses_counts_not_fruit_servings(system, general_task):
    task = general_task
    assert task['offers'] and all(offer['servings'] is None for offer in task['offers'])
    assert all(len(offer['items']) == 2 for offer in task['offers'])
    with ThreadPoolExecutor(max_workers=6) as pool:
        orders = list(pool.map(lambda _: submit(system, task)['order']['id'], range(12)))
    assert len(set(orders)) == count_orders(system[1]) == 1
    assert submit(system, task)['replica'] == 'B'


def test_nonfood_count_rounds_to_labeled_pack(system):
    from app.interpret import ShoppingNeed
    seed(system[1], catalog='market')
    class Counts:
        name = 'count-test'
        def parse(self, text):
            return ShoppingNeed(0, 1500, False, False, None, items=[{'kind': 'tissues', 'amount': 13, 'unit': 'units'}])
    task = payload(ShoppingService(system[1], TokenVerifier(system[0]), 'A', Counts()).handle(message('13 tissues', preview_token(ALICE, system[0]))))
    assert all(offer['quantity'] == 2 and offer['source']['packageUnits'] == 12 for offer in task['offers'])


def test_unknown_weight_of_nonfood_is_not_invented(system):
    from app.interpret import ShoppingNeed
    seed(system[1], catalog='market')
    class BadUnits:
        name = 'weight-test'
        def parse(self, text):
            return ShoppingNeed(1, 1500, False, False, None, items=[{'kind': 'tea_towels', 'amount': 500, 'unit': 'grams'}])
    with pytest.raises(Problem, match='units/preferences'):
        ShoppingService(system[1], TokenVerifier(system[0]), 'A', BadUnits()).handle(message('500 grams of towels', preview_token(ALICE, system[0])))


def test_general_parser_grounds_counts_and_budget(system, monkeypatch):
    import httpx, json
    from app.model import ShoppingInterpreter
    settings = copy.copy(system[0]); settings.interpreter = 'ollama'
    extracted = {'supported': True, 'items': [{'kind': 'tea_towels', 'amount': 99.0, 'unit': 'units'}],
                 'organic': False, 'seasonal': False, 'budget_cents': 15, 'clarification': ''}
    monkeypatch.setattr(httpx, 'post', lambda *a, **k: httpx.Response(200,
        json={'message': {'content': json.dumps(extracted)}}, request=httpx.Request('POST', 'http://local/api/chat')))
    need = ShoppingInterpreter(settings).parse('Two tea towels and one bath sponge under $15.')
    assert need.items == [{'kind': 'tea_towels', 'amount': 2.0, 'unit': 'units'}, {'kind': 'bath_sponges', 'amount': 1.0, 'unit': 'units'}]
    assert need.budget_cents == 1500


def test_generic_fruit_request_never_returns_nonfood(system):
    seed(system[1], catalog='market')
    task = search(system, text='Three servings of fruit under $50.')
    assert all('packageGrams' in offer['source'] and offer['source']['foodGroup'] == 'fruit' for offer in task['offers'])


def test_unavailable_item_never_becomes_another_product(system):
    from app.model import ShoppingInterpreter
    settings = copy.copy(system[0]); settings.interpreter = 'ollama'
    with pytest.raises(Problem, match='catalog'):
        ShoppingInterpreter(settings).parse('I want two bottles of shampoo under $10.')


def test_explicit_catalog_counts_work_without_model(system, monkeypatch):
    import httpx
    from app.model import ShoppingInterpreter
    settings = copy.copy(system[0]); settings.interpreter = 'ollama'
    monkeypatch.setattr(httpx, 'post', lambda *a, **k: pytest.fail('Explicit catalog counts need no model call'))
    need = ShoppingInterpreter(settings).parse('Two packs of tissues and a bath sponge under $10.')
    assert need.budget_cents == 1000
    assert need.interpretation == 'Catalog parser (explicit quantities)'
    assert {line['kind'] for line in need.items} == {'tissues', 'bath_sponges'}


def test_spelled_out_general_budget_is_not_discarded(system, monkeypatch):
    import httpx, json
    from app.model import ShoppingInterpreter
    settings = copy.copy(system[0]); settings.interpreter = 'ollama'
    result = {'supported': True, 'items': [{'kind': 'bath_sponges', 'amount': 2.0, 'unit': 'units'}],
              'budget_cents': 300, 'organic': False, 'seasonal': False, 'clarification': ''}
    monkeypatch.setattr(httpx, 'post', lambda *a, **k: httpx.Response(200,
        json={'message': {'content': json.dumps(result)}}, request=httpx.Request('POST', 'http://local/api/chat')))
    assert ShoppingInterpreter(settings).parse('Two bath sponges under three dollars.').budget_cents == 300


def test_standard_auth_token_and_legacy_duplicate_are_rejected(system):
    from app.protocol import parts
    msg = message('Fruit', 'first')
    msg.add_submessage(NLIP_SubMessage(format='token', subformat='authentication_JWT', content='second'))
    with pytest.raises(Problem, match='Exactly one'):
        parts(msg)


def test_standard_token_prefixes_accept_suffixes():
    from app.protocol import parts
    msg = NLIP_Message(format='text', subformat='English', content='Resume', submessages=[
        NLIP_SubMessage(format='token', subformat='Authentication_JWT', content='opaque-case-SENSITIVE'),
        NLIP_SubMessage(format='token', subformat='Conversation_shopping', content='Task_CASE')])
    assert parts(msg) == ('opaque-case-SENSITIVE', 'Task_CASE', None)


def test_http_echoes_peer_tokens_exactly_and_accepts_field_case(system):
    from app.replica import create_app
    s, db, _, _ = system
    token = preview_token(ALICE, s)
    wire = {'Format': 'Text', 'Subformat': 'English', 'Content': 'Three servings of fruit under $20.',
            'Submessages': [{'Format': 'Token', 'Subformat': 'authentication_JWT', 'Content': token},
                            {'Format': 'token', 'Subformat': 'client_tracking', 'Content': 'Opaque_CASE', 'Label': 'trace'}]}
    with TestClient(create_app(s, db)) as client:
        result = client.post('/nlip', json=wire, follow_redirects=False)
        assert result.status_code == 200
        reply = NLIP_Message.model_validate(result.json())
        assert reply.extract_conversation_token().startswith('task_')
        assert any(p.subformat == 'authentication_JWT' and p.content == token for p in reply.submessages)
        assert any(p.subformat == 'client_tracking' and p.content == 'Opaque_CASE' and p.label == 'trace' for p in reply.submessages)


def test_nlip_normalization_does_not_change_application_arguments():
    from app.protocol import parse_envelope
    wire = {'FORMAT': 'structured', 'SUBFORMAT': 'JSON', 'CONTENT': {'taskId': 'Task_CASE', 'approval': {'maxTotalCents': 100}}}
    assert parse_envelope(wire).content == wire['CONTENT']
    with pytest.raises(Problem):
        parse_envelope({'format': 'text', 'Format': 'token', 'subformat': 'English', 'content': 'ambiguous'})


def test_redacted_trace_masks_standard_legacy_and_opaque_tokens():
    from app.protocol import redacted
    msg = message('Example', 'standard-secret', 'task_public')
    for subformat in ['authorization', 'authentication_JWT', 'private_token']:
        msg.add_submessage(NLIP_SubMessage(format='token', subformat=subformat, content='other-secret'))
    wire = str(redacted(msg))
    assert 'standard-secret' not in wire and 'other-secret' not in wire
    assert 'task_public' in wire


def test_control_request_is_not_a_shopping_order(system):
    from app.replica import create_app
    s, db, _, _ = system
    msg = message('Three servings of fruit under $20.', preview_token(ALICE, s))
    msg.messagetype = 'Control'
    with TestClient(create_app(s, db)) as client:
        result = client.post('/nlip/', json=msg.model_dump(mode='json', exclude_none=True))
        assert result.status_code == 200
        assert result.json()['messagetype'] == 'control'
        assert payload(NLIP_Message.model_validate(result.json()))['error']['code'] == 'unsupported_control'
    from app.database import Task
    with db.sessions() as session:
        assert session.scalar(select(func.count()).select_from(Task)) == 0


def test_buyer_never_receives_echoed_credentials(system):
    import httpx
    from app.replica import create_app as replica_app
    from app.client import create_app as buyer_app
    s = system[0]
    transport = httpx.ASGITransport(app=replica_app(s, system[1]))
    with TestClient(buyer_app(s, transport)) as client:
        origin = {'origin': 'http://localhost:8000'}
        client.post('/auth/preview/alice', headers=origin)
        me = client.get('/api/me').json()
        result = client.post('/api/search', headers={**origin, 'x-csrf-token': me['csrf']},
                             json={'text': 'Three servings of fruit under $20.'})
        assert result.status_code == 200
        for direction in ['request', 'response']:
            tokens = result.json()['trace'][direction]['submessages']
            assert next(p['content'] for p in tokens if p['subformat'] == 'authentication') == '[REDACTED]'


def test_same_price_variants_do_not_fill_basket_options(general_task):
    offers = general_task['offers']
    assert [offer['totalCents'] for offer in offers] == [468, 525]
    assert len({offer['totalCents'] for offer in offers}) == len(offers)
    assert all(offer['totalCents'] == sum(line['totalCents'] for line in offer['items']) for offer in offers)


def test_only_one_real_price_produces_one_option(system):
    from app.interpret import ShoppingNeed
    seed(system[1], catalog='market')
    class SpongeRequest:
        name = 'count-test'
        def parse(self, text):
            return ShoppingNeed(0, 1000, False, False, None,
                                items=[{'kind': 'bath_sponges', 'amount': 1, 'unit': 'units'}])
    task = payload(ShoppingService(system[1], TokenVerifier(system[0]), 'A', SpongeRequest()).handle(
        message('One bath sponge under $10.', preview_token(ALICE, system[0]))))
    assert len(task['offers']) == 1
    assert task['offers'][0]['totalCents'] == 156
    assert task['offers'][0]['source']['sourceUnitPrice'] == '1.25'


def test_transaction_cap_cannot_be_raised_by_shopper_configuration(system):
    with system[1].sessions.begin() as db:
        db.get(Shopper, ALICE).limit_cents = 10000
        db.get(Product, 'apples-organic').price_cents = 5001
    with pytest.raises(Problem, match='limit'):
        search(system, text='Find three servings of organic apples under $100')
    assert count_orders(system[1]) == 0


def test_hard_cap_rechecked_for_an_older_offer(system, monkeypatch):
    import app.shopping as shopping
    with system[1].sessions.begin() as db:
        db.get(Shopper, ALICE).limit_cents = 10000
        db.get(Product, 'apples-organic').price_cents = 5001
    # Simulate an offer issued under an older, less restrictive policy.
    monkeypatch.setattr(shopping, 'TRANSACTION_LIMIT_CENTS', 10000)
    task = search(system, text='Find three servings of organic apples under $100')
    monkeypatch.setattr(shopping, 'TRANSACTION_LIMIT_CENTS', 5000)
    with pytest.raises(Problem, match='exceeds'):
        submit(system, task)
    assert count_orders(system[1]) == 0


def test_committed_order_with_lost_response_retries_on_another_replica(system):
    import httpx
    from app.client import create_app as buyer_app
    from app.replica import create_app as replica_app
    settings, database, _, _ = system
    class LostResponse(httpx.AsyncBaseTransport):
        dropped = False
        async def handle_async_request(self, request):
            settings.replica_id = 'B' if self.dropped else 'A'
            response = await httpx.ASGITransport(app=replica_app(settings, database)).handle_async_request(request)
            if b'placeOrder' in request.content and not self.dropped:
                assert response.status_code == 200 and count_orders(database) == 1
                self.dropped = True
                raise httpx.ReadError('Simulated lost committed response', request=request)
            return response
    with TestClient(buyer_app(settings, LostResponse())) as browser:
        headers = {'origin': settings.origin}
        browser.post('/auth/preview/alice', headers=headers)
        headers['x-csrf-token'] = browser.get('/api/me').json()['csrf']
        task = browser.post('/api/search', headers=headers, json={'text': 'Find three servings of organic apples under $20'}).json()['data']
        offer = task['offers'][0]
        body = {'taskId': task['taskId'], 'offerId': offer['id'], 'offerVersion': offer['version'],
                'paymentAccount': 'mock_alice', 'approvedMaxCents': offer['totalCents'], 'idempotencyKey': 'lost-response-key'}
        assert browser.post('/api/order', headers=headers, json=body).status_code == 502
        retried = browser.post('/api/order', headers=headers, json=body)
        assert retried.status_code == 200
        data = retried.json()['data']
        assert data['replica'] == 'B' and data['order']['createdByReplica'] == 'A'
        assert count_orders(database) == 1
