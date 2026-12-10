"""Write <root>/config/server.env for the Hindsight Windows service.

Never overwrites an existing file and never prints a secret value.
The LLM provider and model are the user's choice and have no default.
Provider API key, if the provider needs one: environment variable HINDSIGHT_LLM_API_KEY.
"""
import argparse
import json
import os
import secrets
import subprocess
from pathlib import Path

from dotenv import dotenv_values

p = argparse.ArgumentParser()
p.add_argument('--root', required=True, help='<HindsightRoot>')
p.add_argument('--model-root', required=True, help='<ModelRoot>')
p.add_argument('--gpu', choices=['nvidia', 'amd', 'cpu'], required=True)
p.add_argument('--machine', choices=['workstation', 'laptop'], required=True)
p.add_argument('--worker-id', required=True, help='unique per machine, e.g. hindsight-windows-laptop')
p.add_argument('--llm-provider', required=True, help='local: ollama, lmstudio, llamacpp; otherwise a provider id, e.g. anthropic, deepseek, openrouter')
p.add_argument('--llm-model', required=True)
p.add_argument('--llm-base-url', help='own address: OpenAI-compatible service or local server on another port')
a = p.parse_args()

root = Path(a.root)
target = root / 'config/server.env'
assert not target.exists(), 'server.env exists; do not overwrite'
pg = dotenv_values(root / 'config/postgresql.env')
models = json.loads((root / 'config/models.json').read_text(encoding='utf-8'))
gpu = a.gpu != 'cpu'

values = {
    'HINDSIGHT_API_DATABASE_URL': f"postgresql://hindsight:{pg['PG_APP_PASSWORD']}@127.0.0.1:5432/hindsight",
    'HINDSIGHT_API_LLM_PROVIDER': a.llm_provider,
    'HINDSIGHT_API_LLM_MODEL': a.llm_model,
}
if a.llm_provider == 'openai-codex':
    values['HINDSIGHT_API_LLM_CODEX_HOME'] = (root / 'config/codex-auth').as_posix()
if a.llm_base_url:
    values['HINDSIGHT_API_LLM_BASE_URL'] = a.llm_base_url
if os.environ.get('HINDSIGHT_LLM_API_KEY'):
    values['HINDSIGHT_API_LLM_API_KEY'] = os.environ['HINDSIGHT_LLM_API_KEY']
values.update({
    'HINDSIGHT_API_EMBEDDINGS_PROVIDER': 'local',
    'HINDSIGHT_API_EMBEDDINGS_LOCAL_MODEL': models['BAAI/bge-m3']['snapshot'],
    'HINDSIGHT_API_EMBEDDINGS_LOCAL_FORCE_CPU': str(not gpu).lower(),
    'HINDSIGHT_API_EMBEDDINGS_LOCAL_TRUST_REMOTE_CODE': 'false',
    'HINDSIGHT_API_RERANKER_PROVIDER': 'local',
    'HINDSIGHT_API_RERANKER_LOCAL_MODEL': models['BAAI/bge-reranker-v2-m3']['snapshot'],
    'HINDSIGHT_API_RERANKER_LOCAL_FORCE_CPU': str(not gpu).lower(),
})
if gpu:
    values.update({
        'HINDSIGHT_API_RERANKER_LOCAL_FP16': 'true',
        'HINDSIGHT_API_RERANKER_LOCAL_MAX_CONCURRENT': '2',
        'HINDSIGHT_API_RERANKER_LOCAL_BATCH_SIZE': '32',
    })
values.update({
    'HINDSIGHT_API_TENANT_EXTENSION': 'hindsight_api.extensions.builtin.tenant:ApiKeyTenantExtension',
    'HINDSIGHT_API_TENANT_API_KEY': secrets.token_urlsafe(40),
    'HINDSIGHT_API_WORKER_ID': a.worker_id,
    'HINDSIGHT_API_HOST': '127.0.0.1',
    'HINDSIGHT_API_PORT': '8888',
    'HF_HOME': (Path(a.model_root) / 'huggingface').as_posix(),
    'HF_HUB_OFFLINE': '1',
    'TOKENIZERS_PARALLELISM': 'false',
})
if a.machine == 'laptop':
    values['HINDSIGHT_API_DB_COMMAND_TIMEOUT'] = '600'  # the full seed from the workstation fails with the 60 s default

target.write_text(''.join(f'{k}={json.dumps(v)}\n' for k, v in values.items()), encoding='utf-8')
for sub in ['cache/service-profile/AppData/Local', 'cache/service-profile/AppData/Roaming', 'cache/tmp', 'logs']:
    (root / sub).mkdir(parents=True, exist_ok=True)
for folder in [root / 'cache', root / 'logs']:
    subprocess.run(['icacls', str(folder), '/grant', '*S-1-5-19:(OI)(CI)M'], capture_output=True, check=True)
print(json.dumps({'env_file': str(target), 'keys': list(values), 'llm': f'{a.llm_provider} {a.llm_model}',
                  'device': a.gpu, 'machine': a.machine, 'secret_values_printed': False}))
