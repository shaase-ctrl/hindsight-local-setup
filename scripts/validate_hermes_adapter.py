"""Read-only check: the real Hermes adapter recalls from the local Hindsight bank. Writes nothing into the bank.

Run with Hermes' own Python. --query must be a question the bank can answer.
"""
import argparse
import importlib.metadata
import inspect
import json
import os
import time
from pathlib import Path

from dotenv import load_dotenv

p = argparse.ArgumentParser()
p.add_argument('--root', required=True, help='<HindsightRoot>, the report goes to its logs folder')
p.add_argument('--hermes-home', default=os.environ.get('HERMES_HOME'), help='active profile')
p.add_argument('--bank', required=True, help='<BankId>')
p.add_argument('--query', required=True)
a = p.parse_args()
assert a.hermes_home, '--hermes-home or HERMES_HOME required'

home = Path(a.hermes_home)
os.environ['HERMES_HOME'] = str(home)
load_dotenv(home / '.env', override=True)
from plugins.memory import load_memory_provider  # noqa: E402  (needs HERMES_HOME)

provider = load_memory_provider('hindsight', register_skills=False)
assert provider is not None and provider.is_available(), 'Hermes could not load an available Hindsight provider'
module = Path(inspect.getfile(type(provider))).resolve()
provider.initialize(session_id='provider-validation', platform='desktop', agent_identity='default')
assert provider._mode == 'local_external', provider._mode
assert provider._api_url.rstrip('/') == 'http://127.0.0.1:8888', 'Hermes must use the local server, not another machine'
assert provider._bank_id == a.bank, provider._bank_id
start = time.monotonic()
results = provider._recall(a.query)
assert results, 'The real Hermes adapter returned no memories'
report = {'provider_source': str(module), 'client_version': importlib.metadata.version('hindsight-client'),
          'mode': provider._mode, 'api_url': provider._api_url, 'bank': provider._bank_id,
          'actual_hermes_adapter_recall': 'passed', 'results': len(results),
          'seconds': round(time.monotonic() - start, 2), 'credential_values_logged': False}
(Path(a.root) / 'logs/hermes-adapter-validation.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
print(json.dumps(report), flush=True)
if hasattr(provider, 'shutdown'):
    provider.shutdown()
