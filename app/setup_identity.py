"""Apply this demo client's mappers without deleting an existing realm or users.

Realm imports are ignored when the realm already exists. This bootstrap keeps the
configured client mappers current, including the explicit access-token subject.
"""
import json
import os
import time
import httpx
from .config import ROOT


def configure():
    base = os.getenv('KEYCLOAK_INTERNAL', 'http://keycloak:8080')
    with httpx.Client(base_url=base, timeout=5) as client:
        for attempt in range(60):
            try:
                ready = client.get('/realms/safeose/.well-known/openid-configuration')
                if ready.status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(1)
        else:
            raise RuntimeError('Keycloak did not become ready.')
        token = client.post('/realms/master/protocol/openid-connect/token', data={
            'grant_type':'password','client_id':'admin-cli',
            'username':os.environ['KEYCLOAK_ADMIN_USER'],
            'password':os.environ['KEYCLOAK_ADMIN_PASSWORD']})
        token.raise_for_status()
        client.headers['Authorization'] = 'Bearer ' + token.json()['access_token']
        clients = client.get('/admin/realms/safeose/clients', params={'clientId':'buyer-client'})
        clients.raise_for_status()
        path = '/admin/realms/safeose/clients/' + clients.json()[0]['id'] + '/protocol-mappers/models'
        existing = client.get(path)
        existing.raise_for_status()
        by_name = {mapper['name']: mapper for mapper in existing.json()}
        desired = json.loads((ROOT / 'infra/safeose-realm.json').read_text())['clients'][0]['protocolMappers']
        for mapper in desired:
            previous = by_name.get(mapper['name'])
            if previous:
                result = client.put(path + '/' + previous['id'], json={**mapper, 'id':previous['id']})
            else:
                result = client.post(path, json=mapper)
            result.raise_for_status()
    print('Demo identity mappers are ready (no users or tasks reset).')

if __name__ == '__main__':
    configure()
