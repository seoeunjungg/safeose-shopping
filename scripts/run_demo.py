#!/usr/bin/env python3
"""Run the one-replica preview with the current Python environment.

Usage: python scripts/run_demo.py --preview
Uses only loopback. Ctrl+C stops both services; the SQLite DB survives restarts.
"""
import argparse
import os
from pathlib import Path
import secrets
import signal
import socket
import subprocess
import sys
import time
import urllib.request

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--preview', action='store_true', required=True,
                    help='Explicitly use local signed test credentials and SQLite, NOT OAuth.')
args = parser.parse_args()
if not (root / 'frontend/dist/index.html').exists():
    sys.exit('Build the UI first: cd frontend && npm ci && npm run build')
for port in [8000, 8001]:
    with socket.socket() as check:
        try: check.bind(('127.0.0.1', port))
        except PermissionError: sys.exit('Local network binding is blocked by the execution sandbox.')
        except OSError: sys.exit(f'Port {port} is already occupied; stop the old demo first.')
local = root / '.local'
local.mkdir(exist_ok=True)
key_path = local / 'preview-secret'
if not key_path.exists():
    key_path.write_text(secrets.token_urlsafe(48))
    key_path.chmod(0o600)
env = {**os.environ, 'AUTH_MODE':'preview', 'PREVIEW_SECRET':key_path.read_text(),
       'DATABASE_URL':'sqlite:///' + str(local / 'shopping.db'),
       'SHOPPING_URL':'http://127.0.0.1:8001/nlip/', 'APP_ORIGIN':'http://localhost:8000'}
processes = []

def stop(*_):
    for process in reversed(processes):
        process.terminate()
    for process in processes:
        try: process.wait(timeout=5)
        except subprocess.TimeoutExpired: process.kill(); process.wait()
    sys.exit(0)

signal.signal(signal.SIGTERM, stop)
signal.signal(signal.SIGINT, stop)
try:
    # Access logs are off: OAuth callback URLs contain short-lived authorization codes.
    processes.append(subprocess.Popen([sys.executable,'-m','uvicorn','app.replica:app','--host','127.0.0.1','--port','8001','--no-access-log'], cwd=root, env=env))
    for _ in range(60):
        if processes[0].poll() is not None: raise RuntimeError('Replica failed to start')
        try:
            urllib.request.urlopen('http://127.0.0.1:8001/health',timeout=1)
            break
        except OSError: time.sleep(.25)
    else: raise RuntimeError('Replica startup timed out')
    processes.append(subprocess.Popen([sys.executable,'-m','uvicorn','app.client:app','--host','127.0.0.1','--port','8000','--no-access-log'], cwd=root, env=env))
    print('\nOrchard preview: http://localhost:8000\nLocal test credentials + SQLite. No real purchases. Ctrl+C to stop.\n',flush=True)
    while all(p.poll() is None for p in processes): time.sleep(.5)
finally:
    for process in processes: process.terminate()
