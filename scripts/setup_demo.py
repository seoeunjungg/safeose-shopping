#!/usr/bin/env python3
"""Install dependencies and compile UI. Downloads from PyPI/npm only.

python3 scripts/setup_demo.py
Then: .venv/bin/python scripts/run_demo.py --preview
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import venv

root = Path(__file__).resolve().parents[1]
venv_dir = root / '.venv'
if not venv_dir.exists():
    venv.create(venv_dir,with_pip=True)
python = venv_dir / 'bin/python'
subprocess.run([str(python),'-m','pip','install','-r',str(root/'requirements.txt')],check=True)

# The default Node executable on the original machine had an incompatible CPU
# architecture. Prefer it if it works; otherwise use the bundled desktop runtime.
candidates = [shutil.which('node'),str(Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node')]
node = None
for candidate in candidates:
    if not candidate or not Path(candidate).exists(): continue
    try:
        result = subprocess.run([candidate,'--version'],capture_output=True,text=True)
        if result.returncode == 0:
            node = candidate
            break
    except OSError: pass
npm = shutil.which('npm')
if not node or not npm:
    sys.exit('Install a compatible Node.js LTS runtime (22.12+ or 24), then rerun setup.')
npm_cli = str(Path(npm).resolve())
env = {**os.environ,'PATH':str(Path(node).parent)+os.pathsep+os.environ.get('PATH','')}
for args in [['ci','--no-audit','--no-fund'],['run','build']]:
    subprocess.run([node,npm_cli,*args],cwd=root/'frontend',env=env,check=True)
print('\nReady. Run: .venv/bin/python scripts/run_demo.py --preview')
