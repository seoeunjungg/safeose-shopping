"""Test-only proxy: forward to HAProxy, lose one committed purchase response.

Run only for local acceptance tests; never enabled by the normal Compose stack.
GET /evidence exposes order IDs/replicas only, never credentials or message bodies.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import socket
import threading
import httpx
from nlip_sdk.nlip import NLIP_Message

lock = threading.Lock()
evidence = {}
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def do_GET(self):
        data = json.dumps(evidence).encode()
        self.send_response(200); self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_POST(self):
        body = self.rfile.read(int(self.headers['Content-Length']))
        operations = NLIP_Message.model_validate_json(body).extract_field_list('structured', 'JSON')
        purchase = any(isinstance(value, dict) and value.get('api') == 'placeOrder' for value in operations)
        response = httpx.post('http://load-balancer:8001/nlip/', content=body,
                              headers={'Content-Type':'application/json'}, timeout=90)
        data = NLIP_Message.model_validate(response.json()).extract_field_list('structured', 'JSON')[0]
        with lock:
            drop = purchase and response.status_code == 200 and data.get('order') and not evidence
            if drop:
                evidence.update(taskId=data['taskId'], orderId=data['order']['id'], replica=data['replica'])
        if drop:
            self.connection.shutdown(socket.SHUT_RDWR); self.connection.close(); return
        self.send_response(response.status_code); self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(response.content))); self.end_headers(); self.wfile.write(response.content)

if __name__ == '__main__':
    ThreadingHTTPServer(('0.0.0.0',8012), Handler).serve_forever()
