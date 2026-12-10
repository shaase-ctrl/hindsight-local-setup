"""Point the Hermes Hindsight provider at the local server.

Run with Hermes' own Python. --hermes-home is the ACTIVE profile, e.g. %LOCALAPPDATA%\\hermes\\profiles\\<profile>.
Writes the API key into the profile .env without printing it.
"""
import argparse
import csv
import io
import json
import os
import re
import subprocess
from pathlib import Path

import yaml
from dotenv import dotenv_values

p = argparse.ArgumentParser()
p.add_argument('--root', required=True, help='<HindsightRoot>')
p.add_argument('--hermes-home', default=os.environ.get('HERMES_HOME'))
p.add_argument('--bank', required=True, help='<BankId>')
p.add_argument('--additional-bank', action='append', default=[], help='repeat per bank, e.g. client-a; only banks that exist locally')
a = p.parse_args()
assert a.hermes_home, '--hermes-home or HERMES_HOME required'

home = Path(a.hermes_home)
folder = home / 'hindsight'
folder.mkdir(exist_ok=True)
sid = subprocess.run(['whoami', '/user', '/fo', 'csv', '/nh'], capture_output=True, text=True, check=True).stdout
sid = next(csv.reader(io.StringIO(sid.strip())))[1]
r = subprocess.run(['icacls', str(folder), '/inheritance:r', '/grant:r', f'*{sid}:(OI)(CI)F', '*S-1-5-18:(OI)(CI)F', '*S-1-5-32-544:(OI)(CI)F'], capture_output=True, text=True)
assert r.returncode == 0, 'Configuration ACL setup failed'

config = {'mode': 'local_external', 'api_url': 'http://127.0.0.1:8888', 'bank_id': a.bank, 'memory_mode': 'hybrid',
          'auto_retain': True, 'auto_recall': True, 'retain_async': True, 'recall_sync': True,
          'recall_types': ['observation', 'world', 'experience'], 'recall_budget': 'mid', 'recall_max_tokens': 4096,
          'timeout': 180, 'retain_source': 'hermes', 'trusted_project_dirs': []}
if a.additional_bank:
    config['recall_additional_banks'] = a.additional_bank
f = folder / 'config.json'
if f.exists():
    assert json.loads(f.read_text(encoding='utf-8')) == config, 'Existing provider configuration differs; merge by hand'
else:
    f.write_text(json.dumps(config, indent=2) + '\n', encoding='utf-8')

key = dotenv_values(Path(a.root) / 'config/server.env')['HINDSIGHT_API_TENANT_API_KEY']
envfile = home / '.env'
lines = envfile.read_text(encoding='utf-8').splitlines() if envfile.exists() else []
existing = [i for i, l in enumerate(lines) if l.startswith('HINDSIGHT_API_KEY=')]
assert len(existing) <= 1, 'Ambiguous local API key setting'
line = 'HINDSIGHT_API_KEY=' + json.dumps(key)
if existing:
    lines[existing[0]] = line
else:
    lines.append(line)
envfile.write_text('\n'.join(lines) + '\n', encoding='utf-8')

settings = home / 'config.yaml'
text = settings.read_text(encoding='utf-8')
current = yaml.safe_load(text)['memory']['provider']
if current != 'hindsight':
    block = re.search(r'(?ms)^memory:\r?\n(?:(?:[ \t]+[^\r\n]*|)[\r\n])+', text)
    assert block, 'Memory block not found'
    updated, count = re.subn(r'''(?m)^(  provider:)[ \t]+(['"]?)''' + re.escape(current) + r'''\2[ \t]*$''', r'\1 hindsight', block.group(0))
    assert count == 1, 'Provider selector was not unique'
    new = text[:block.start()] + updated + text[block.end():]
    expected = yaml.safe_load(text)
    expected['memory']['provider'] = 'hindsight'
    assert yaml.safe_load(new) == expected, 'Unexpected YAML modifications'
    settings.write_text(new, encoding='utf-8')

readback = yaml.safe_load(settings.read_text(encoding='utf-8'))
assert readback['memory']['provider'] == 'hindsight'
assert dotenv_values(envfile)['HINDSIGHT_API_KEY'] == key
print(json.dumps({'provider': 'hindsight', 'previous_provider': current, 'config': config,
                  'api_key_stored': 'profile .env; value not logged', 'new_session_required': True}))
