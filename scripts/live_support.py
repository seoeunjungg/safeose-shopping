"""OAuth test client and NLIP helpers for reproducible local integration checks.

Uses only the repository's synthetic accounts. Never logs credentials or tokens.
"""
import base64
import hashlib
from html.parser import HTMLParser
import secrets
from urllib.parse import parse_qs, urlparse
import httpx

class LoginForm(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.action = None
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'form' and attrs.get('id') == 'kc-form-login':
            self.action = attrs['action']


def oauth_tokens(name='alice'):
    """Authorization-code + PKCE login as a synthetic client, not password grant."""
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    base = 'http://localhost:8080/realms/safeose/protocol/openid-connect'
    with httpx.Client(timeout=20) as client:
        response = client.get(base + '/auth', params={
            'client_id':'buyer-client', 'redirect_uri':'http://localhost:8000/auth/callback',
            'response_type':'code','scope':'openid shopping:read shopping:order',
            'state':state,'nonce':secrets.token_urlsafe(32),'code_challenge':challenge,
            'code_challenge_method':'S256','prompt':'login'})
        response.raise_for_status()
        action = LoginForm(response.text).action
        if not action or urlparse(action).netloc != 'localhost:8080':
            raise RuntimeError('Expected the local Keycloak login form.')
        # Browsers treat localhost as a secure context. HTTPX does not, so its
        # synthetic loopback-only test must send Keycloak's local Secure cookies.
        for cookie in client.cookies.jar:
            cookie.secure = False
        response = client.post(action, data={'username':name,'password':name+'-demo-password'})
        if response.status_code not in {302,303}:
            raise RuntimeError('Synthetic Keycloak login failed.')
        query = parse_qs(urlparse(response.headers['location']).query)
        if query.get('state') != [state] or 'code' not in query:
            raise RuntimeError('OAuth callback state or code was invalid.')
        response = client.post(base + '/token', data={
            'grant_type':'authorization_code','client_id':'buyer-client','code':query['code'][0],
            'redirect_uri':'http://localhost:8000/auth/callback','code_verifier':verifier})
        response.raise_for_status()
        return response.json()


def operation(task, key):
    offer = task['offers'][0]
    return {'schemaVersion':'1.0','api':'placeOrder','arguments':{
        'taskId':task['taskId'],'offerId':offer['id'],'offerVersion':offer['version'],
        'paymentAccount':'mock_alice','currency':'USD',
        'approval':{'approved':True,'maxTotalCents':offer['totalCents']},'idempotencyKey':key}}
