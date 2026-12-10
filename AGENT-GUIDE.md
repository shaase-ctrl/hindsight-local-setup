# Hindsight local setup: guide for agents

As of 10 December 2026. Background for people: [README.md](README.md). Templates: repository [shaase-ctrl/hindsight-local-setup](https://github.com/shaase-ctrl/hindsight-local-setup), cloned to `<Repo>`.

## Executive Summary

- Goal: Hindsight 1.0.0 runs natively on Windows as two services (`HindsightPostgreSQL`, `HindsightAPI`), on `127.0.0.1` only, with an API key, local models on the GPU and a daily backup.
- Claude Code, Codex and optionally Hermes use the same bank. Recall runs on every prompt, retain after every answer.
- Before P6, the user decides who reads the facts: `local` (model server on the own machine, high protection, a lot of graphics memory) or `provider` (external LLM provider, not only the large US companies). There is no middle way for data protection.
- **Optional, only if the user asks for it:** a second machine with its own instance and a sync every 15 minutes over Tailscale (P13). Only then does the agent install and configure Tailscale. In that case, the second machine (laptop) works on its own. Section 1 lists the requirements, P13 checks them.
- Order: one machine with P0 to P12. With sync, then the second machine with P0 to P10, P13, P11 and P12. P14 is optional.
- The scripts in `<Repo>\scripts` contain the placeholders `__HINDSIGHT_ROOT__`, `__MODEL_ROOT__` and `__BACKUP_ROOT__`. P1 replaces them. `write_server_env.py`, `configure_hermes_provider.py`, `validate_hermes_adapter.py`, `hindsight_sync.py` and `setup-bank-sync.ps1` take parameters.

## 0. Rules for the executing agent

1. Never print, log or write secret values into files outside `<HindsightRoot>\config`. Move keys only through the clipboard or variables.
2. Before changing an existing file, copy it to `_backup` next to it, prefix `YYYY-MM-DD_`.
3. Delete nothing without the user's approval: no bank, no database, no backup, no test bank.
4. Paid LLM extraction (import of existing memories, P14) only after a dry run and approval.
5. Each phase ends with a check. If it fails: stop, report the finding, do not build on.
6. Downloads only from the named sources. Record the SHA-256 of each file under `<HindsightRoot>\downloads`.
7. Request administrator rights only for services, the registry entry and the backup task.
8. Never overwrite an existing `server.env`.
9. Clients and providers always point to the own instance: `apiUrl`, `api_url` and the MCP target are `http://127.0.0.1:8888`. With sync, only `hindsight_sync.py` talks to the Tailnet address of the other machine.
10. Never choose the LLM way (`local` or `provider`) or the provider yourself. Without the user's answer, stop before P6.
11. Set up Tailscale, the port share and the sync (P13) only if the user explicitly wants it. Without that request, the setup ends after P12.

## 1. Target picture

```text
Claude Code --- hooks + MCP (node) ---+
Codex --------- hooks + MCP (node) ---+--> HindsightAPI 127.0.0.1:8888 --> HindsightPostgreSQL 127.0.0.1:5432
Hermes -------- provider local_external                |                    PostgreSQL 18.6 + pgvector 0.8.5
                                                       +--> bge-m3 + bge-reranker-v2-m3 (GPU)
                                                       +--> LLM for extraction (local or provider)
```

Optional, only if the user asks for it (P13): a second machine with sync. The picture above then applies to each machine.

```text
Workstation                                          Laptop
HindsightAPI 127.0.0.1:8888                          HindsightAPI 127.0.0.1:8888
  ^ tailscale serve --tcp=8888 (Tailnet only)          | task "Hindsight Sync <bank>" every 15 min
  +---------------- hindsight_sync.py -----------------+ (both directions, one task per bank)
```

Autonomy requirements for the laptop, only with sync. Each is a check in P13:

| Requirement | Implementation |
|---|---|
| Own instance | P0 to P10 in full on the laptop. Own database, models, services, backup task. |
| Own key | `write_server_env.py` creates it. The workstation key sits only in `HINDSIGHT_REMOTE_API_KEY`, for the sync. |
| Own LLM | `local`: own model server on the laptop. `provider`: own key or own login on the laptop. |
| Models offline | Models under `<ModelRoot>`, `HF_HUB_OFFLINE=1`. |
| Clients local | All clients and Hermes on `http://127.0.0.1:8888` (rule 9). |
| Fault-tolerant sync | If the workstation is out of reach, `hindsight_sync.py` ends without an error. The next run catches up. |

| Component | Version / reference value |
|---|---|
| Hindsight API | `hindsight-api==1.0.0` |
| Python | 3.12.11, own copy under `<HindsightRoot>\runtime\python312` |
| PostgreSQL | 18.6, binaries from EDB |
| pgvector | 0.8.5, from the wheel `pg0-embedded==0.15.2`. The pg0 daemon is never started. |
| Other extensions | `pg_trgm`, `unaccent` |
| Service wrapper | WinSW 2.12.0 (`WinSW-x64.exe`, renamed to `HindsightService.exe`) |
| Embeddings | `BAAI/bge-m3`, revision `5617a9f61b028005a4858fdac845db406aefb181` |
| Reranker | `BAAI/bge-reranker-v2-m3`, revision `953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e` |
| PyTorch NVIDIA | `torch 2.14.1+cu132` in `.venv-cuda` |
| LLM | chosen by the user (P6a) |
| Client package | `@vectorize-io/hindsight-coding-agents` 0.8.6 |
| Node | reference: v24.13.1 |

## 2. Set the parameters

Agree with the user before P1 and note the values here.

| Parameter | Meaning | Example |
|---|---|---|
| `<Repo>` | local clone of this repository | `D:\src\hindsight-local-setup` |
| `<HindsightRoot>` | program, database, configuration, logs | `D:\Hindsight` |
| `<ModelRoot>` | model cache | `D:\AIModels\Hindsight` |
| `<BackupRoot>` | database backups | `E:\Backups\Hindsight` |
| `<GPU>` | `nvidia`, `amd` or `cpu` | `nvidia` |
| `<Venv>` | Python environment of the service | `.venv-cuda` (`amd`: `.venv-rocm`, `cpu`: `.venv`) |
| `<BankId>` | main bank, as clients address it | `main` |
| `<ClientBank>` | optional bank per client folder, via `mapPathToBank` | `client-a` |
| `<LLM-Way>` | `local` or `provider`, plus provider and model (P6a) | from the user |
| `<Sync>` | `no` (default) or `yes` (second machine, P13) | from the user |
| `<Machine>` | `workstation` (also with only one machine) or `laptop` (only with sync) | `workstation` |
| `<WorkerId>` | unique per machine | `hindsight-windows-primary` |
| `<USERPROFILE>` | user profile | `C:\Users\<name>` |

With sync, both machines are equal in daily use. `<Machine>` only decides who runs the sync: the laptop. It takes over each bank at the start by seed from the workstation and does not create it itself.

## 3. Templates

Repository layout:

| File | Purpose | Use |
|---|---|---|
| `scripts\requirements-frozen.txt` | exact package set (210 packages) | unchanged |
| `scripts\extract_postgresql.py` | pgvector from the pg0 wheel, with hash check | placeholders replaced (P1) |
| `scripts\acquire_native_components.py` | PostgreSQL 18.6 from EDB, copies pgvector into `18.6`, fetches WinSW | placeholders replaced, after `extract_postgresql.py` |
| `scripts\setup_postgresql.py` | permissions, `initdb`, service, role, database, extensions | placeholders replaced |
| `scripts\prepare_models.py` | models with fixed revision, runtime copy, `models.json` | placeholders replaced |
| `scripts\write_server_env.py` | write `server.env`, permissions for `cache` and `logs` | parameters at call time (P6) |
| `scripts\register_windows_app.ps1` | entry under "Installed apps" | placeholders replaced |
| `scripts\manage.ps1` | management window, start, stop, backup, uninstall | placeholders replaced |
| `scripts\validate_pilot.py` | health, 401 check, synthetic retain and recall | placeholders replaced |
| `scripts\validate_backup_restore.py` | dump and restore into a check database | placeholders replaced |
| `scripts\configure_hermes_provider.py` | Hermes provider in the active profile | parameters at call time (P11) |
| `scripts\validate_hermes_adapter.py` | Hermes recall, read-only | parameters at call time (P11) |
| `scripts\hindsight_sync.py`, `scripts\setup-bank-sync.ps1` | sync of the laptop with the workstation | only P13, parameters at call time |
| `client-config\*` | client connection without keys | replace placeholders, see P11 |

`HindsightService.xml` and `run_hindsight.py` are not in the repository. Their content is in P8.

## P0 Pre-check

```powershell
[Environment]::Is64BitOperatingSystem
([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
Get-NetTCPConnection -LocalPort 5432,8888 -State Listen -ErrorAction SilentlyContinue
Get-PSDrive -PSProvider FileSystem | Select-Object Name, @{n='FreeGB';e={[math]::Round($_.Free/1GB)}}
node --version
git --version
$PSVersionTable.PSVersion
```

GPU depending on `<GPU>`: `nvidia-smi`, or an AMD driver with ROCm support. If Codex is used: `codex --version`.

Check: ports 5432 and 8888 are free. Node, Git and PowerShell 7 are present. Enough free space on the target drives.

## P1 Folders, Python and scripts

1. Create folders: `<HindsightRoot>` with `app`, `config`, `downloads`, `logs`, `scripts`, `cache\tmp`, `cache\service-profile\AppData\Local`, `cache\service-profile\AppData\Roaming`. Also `<ModelRoot>` and `<BackupRoot>`.
2. Clone the repository: `git clone https://github.com/shaase-ctrl/hindsight-local-setup '<Repo>'`.
3. Install Python 3.12.11 x64 from python.org.
4. Copy the installation to `<HindsightRoot>\runtime\python312`. The service uses only this copy.
5. Build the base environment:

```powershell
& '<HindsightRoot>\runtime\python312\python.exe' -m venv '<HindsightRoot>\.venv'
& '<HindsightRoot>\.venv\Scripts\python.exe' -m pip install -r '<Repo>\scripts\requirements-frozen.txt'
```

6. Copy the scripts to `<HindsightRoot>\scripts` and replace the placeholders there:

```powershell
Copy-Item '<Repo>\scripts\*' '<HindsightRoot>\scripts\'
$map = @{ '__HINDSIGHT_ROOT__' = '<HindsightRoot>'; '__MODEL_ROOT__' = '<ModelRoot>'; '__BACKUP_ROOT__' = '<BackupRoot>' }
Get-ChildItem '<HindsightRoot>\scripts' -File | Where-Object Extension -in '.py','.ps1' | ForEach-Object {
  $t = Get-Content $_.FullName -Raw; foreach ($k in $map.Keys) { $t = $t.Replace($k, $map[$k]) }
  Set-Content $_.FullName $t -NoNewline -Encoding utf8 }
```

Run all setup scripts with `<HindsightRoot>\.venv\Scripts\python.exe` from `<HindsightRoot>\scripts`.

Check: `& '<HindsightRoot>\.venv\Scripts\python.exe' -c "import importlib.metadata as m; print(m.version('hindsight-api'))"` prints `1.0.0`. `Select-String -Path '<HindsightRoot>\scripts\*' -Pattern '__[A-Z_]+_ROOT__'` finds nothing.

## P2 Get PostgreSQL and pgvector

1. Run `extract_postgresql.py`. It downloads `pg0-embedded==0.15.2` from PyPI, checks the hash and extracts pgvector to `<HindsightRoot>\postgresql\lib` and `share\extension`.
2. Run `acquire_native_components.py`. It downloads the PostgreSQL 18.6 ZIP from EDB, extracts `bin`, `lib`, `share` to `<HindsightRoot>\postgresql\18.6` and copies pgvector into it. It also places WinSW 2.12.0 as `<HindsightRoot>\app\HindsightService.exe`.

Check: `& '<HindsightRoot>\postgresql\18.6\bin\psql.exe' --version` reports 18.6. `vector.dll` is in `18.6\lib`. `app\HindsightService.exe` exists.

## P3 Set up the database

Run `setup_postgresql.py` as a normal user with admin rights. It does:

- Permissions: `<HindsightRoot>` without inheritance. Full for the user, SYSTEM, Administrators. Read for LocalService and NetworkService. `postgresql\data` Modify for NetworkService. `config` read-only for LocalService.
- Random passwords for `postgres` and the app role `hindsight` in `config\postgresql.env`.
- `initdb` with `scram-sha-256`, UTF8, locale C. `listen_addresses = '127.0.0.1'`, port 5432.
- Service `HindsightPostgreSQL` under NetworkService, automatic start, restart on failure.
- Role `hindsight` without special rights, database `hindsight`, extensions `vector`, `pg_trgm`, `unaccent`.

Check: the script output reports `app_role_login: ok` and a vector distance test. `Get-Service HindsightPostgreSQL` is `Running`.

## P4 Models

Run `prepare_models.py`. It downloads both models with fixed revision to `<ModelRoot>\huggingface\hub`, gives LocalService Modify on `<ModelRoot>` and writes `config\models.json` with the snapshot paths.

Check: `config\models.json` contains both models with a snapshot path.

## P5 GPU environment

Only for `<GPU>` `nvidia` or `amd`. With `cpu`, `.venv` stays.

NVIDIA, reference setup:

```powershell
& '<HindsightRoot>\runtime\python312\python.exe' -m venv '<HindsightRoot>\.venv-cuda'
Get-Content '<Repo>\scripts\requirements-frozen.txt' | Where-Object { $_ -notmatch '^torch==' } | Set-Content "$env:TEMP\req-without-torch.txt"
& '<HindsightRoot>\.venv-cuda\Scripts\python.exe' -m pip install -r "$env:TEMP\req-without-torch.txt"
& '<HindsightRoot>\.venv-cuda\Scripts\python.exe' -m pip install "https://download-r2.pytorch.org/whl/cu132/torch-2.14.1%2Bcu132-cp312-cp312-win_amd64.whl#sha256=882a670a7e2a17f2eb351406dc4a235455fd9256ac737752de5f1279e2a1df8c"
```

AMD, tested with Ryzen AI Max (gfx1151). For other AMD GPUs, take the index for the GPU target from AMD's ROCm for Windows documentation. Allocate enough graphics memory first (Variable Graphics Memory in the AMD software).

```powershell
& '<HindsightRoot>\runtime\python312\python.exe' -m venv '<HindsightRoot>\.venv-rocm'
& '<HindsightRoot>\.venv-rocm\Scripts\python.exe' -m pip install --index-url https://repo.amd.com/rocm/whl/gfx1151/ torch
Get-Content '<Repo>\scripts\requirements-frozen.txt' | Where-Object { $_ -notmatch '^torch==' } | Set-Content "$env:TEMP\req-without-torch.txt"
& '<HindsightRoot>\.venv-rocm\Scripts\python.exe' -m pip install -r "$env:TEMP\req-without-torch.txt"
```

ROCm appears in PyTorch as `torch.cuda`. The checks below therefore also use `cuda` on AMD.

Check before every service switch:

```powershell
& '<HindsightRoot>\<Venv>\Scripts\python.exe' -c "import torch; print(torch.__version__, torch.cuda.is_available(), torch.cuda.get_device_name(0))"
& '<HindsightRoot>\<Venv>\Scripts\python.exe' -c "from sentence_transformers import SentenceTransformer, CrossEncoder; m=SentenceTransformer('BAAI/bge-m3', device='cuda'); print(m.encode(['Test']).shape); r=CrossEncoder('BAAI/bge-reranker-v2-m3', device='cuda'); print(r.predict([('a','a')]))"
```

Expected: `True`, a device name, shape `(1, 1024)`, one number.

## P6 LLM way and server.env

### P6a The user's decision

Put the two ways to the user. Enter the answer, with provider and model, in section 2 as `<LLM-Way>`. With sync, it applies to both machines.

| | `local` | `provider` |
|---|---|---|
| Who reads the text | nobody outside the machine | the chosen provider |
| Protection | high | depends on the provider: location, retention, use for training |
| Prerequisite | model server on the machine. A lot of graphics memory on one card: a large model plus about 6 GB for bge-m3 and the reranker. | key or login, on each machine |
| Without internet | everything works | recall works, new facts appear only after the connection is back |
| Affected steps | retain extraction, consolidation, knowledge page refresh, reflect | the same four |

Provider ids in Hindsight 1.0.0, value for `--llm-provider`. Next to the large US companies, all others work too:

| Group | Ids |
|---|---|
| Local | `ollama`, `lmstudio`, `llamacpp` |
| USA | `openai`, `openai-responses`, `anthropic`, `gemini`, `vertexai`, `xai-oauth`, `meta`, `bedrock` |
| China | `deepseek`, `minimax`, `zai`, `volcano` |
| Platforms and brokers | `openrouter`, `requesty`, `litellm`, `litellmrouter`, `groq`, `fireworks` |
| Subscription instead of API key | `openai-codex`, `claude-code`, `github-copilot`, `cursor` |
| Others | `nous`, `atlas`, `opencode-go`, `ollama-cloud` |
| Any OpenAI-compatible service, e.g. European providers | `openai` with `--llm-base-url <address>` |

Mixed operation protects no data. Hindsight reads its own variables per step: `HINDSIGHT_API_RETAIN_LLM_PROVIDER`, `HINDSIGHT_API_CONSOLIDATION_LLM_PROVIDER`, `HINDSIGHT_API_MENTAL_MODEL_REFRESH_LLM_PROVIDER`, `HINDSIGHT_API_REFLECT_LLM_PROVIDER`. If one is missing, `HINDSIGHT_API_LLM_PROVIDER` applies. With `local`, none of them points to a provider.

### P6b Prepare `local` (only with `local`)

1. On each machine, install an OpenAI-compatible model server: `ollama` (default URL `http://localhost:11434/v1`) or `lmstudio` (default URL `http://localhost:1234/v1`).
2. Choose the model with the user. Hindsight expects structured answers (JSON). Plan graphics memory for the model and the Hindsight models together on one card. On AMD with shared memory, set the allocation through Variable Graphics Memory.
3. Set up autostart of the model server. Hindsight extracts only while the server runs.
4. Check quality before real data flows: `validate_pilot.py` in a test bank, plus three to five non-critical real documents. Show the extracted facts to the user. Continue only after approval.

Check: `Invoke-RestMethod http://localhost:11434/v1/models` (or port 1234) lists the model.

### P6c Prepare `provider` (only with `provider`)

1. Choose provider and model with the user. Id from the table in P6a.
2. Provider with API key: the user puts the key on the clipboard. Then `$env:HINDSIGHT_LLM_API_KEY = Get-Clipboard; Set-Clipboard -Value ' '`. `write_server_env.py` writes it to `server.env` in P6d. Afterwards `Remove-Item Env:HINDSIGHT_LLM_API_KEY`.
3. `openai-codex`: login in P7. Other subscription providers (`claude-code`, `github-copilot`, `cursor`): read the login method in the Hindsight documentation before the service starts.
4. OpenAI-compatible service without its own id: `--llm-provider openai --llm-base-url <address>` and the key as in step 2.

Check: in P10, `validate_pilot.py` creates facts in the test bank.

### P6d Write server.env

```powershell
& '<HindsightRoot>\.venv\Scripts\python.exe' -I '<HindsightRoot>\scripts\write_server_env.py' --root '<HindsightRoot>' --model-root '<ModelRoot>' --gpu <GPU> --machine <Machine> --worker-id <WorkerId> --llm-provider <id> --llm-model <model>
```

`--llm-base-url` only for an own address: OpenAI-compatible service or local server on another port.

The script stops if `config\server.env` already exists. It prints no secret values, only the key names.

Target state of `<HindsightRoot>\config\server.env` (values in quotes, paths from `models.json`):

| Variable | Value |
|---|---|
| `HINDSIGHT_API_DATABASE_URL` | `postgresql://hindsight:<PG_APP_PASSWORD>@127.0.0.1:5432/hindsight` |
| `HINDSIGHT_API_LLM_PROVIDER` | id from P6a |
| `HINDSIGHT_API_LLM_MODEL` | chosen model |
| `HINDSIGHT_API_LLM_CODEX_HOME` | only `openai-codex`: `<HindsightRoot>/config/codex-auth` |
| `HINDSIGHT_API_LLM_API_KEY` | only providers with a key, from `HINDSIGHT_LLM_API_KEY` |
| `HINDSIGHT_API_LLM_BASE_URL` | only with `--llm-base-url` |
| `HINDSIGHT_API_EMBEDDINGS_PROVIDER` | `local` |
| `HINDSIGHT_API_EMBEDDINGS_LOCAL_MODEL` | snapshot path bge-m3 |
| `HINDSIGHT_API_EMBEDDINGS_LOCAL_FORCE_CPU` | `false` (with `cpu`: `true`) |
| `HINDSIGHT_API_EMBEDDINGS_LOCAL_TRUST_REMOTE_CODE` | `false` |
| `HINDSIGHT_API_RERANKER_PROVIDER` | `local` |
| `HINDSIGHT_API_RERANKER_LOCAL_MODEL` | snapshot path bge-reranker-v2-m3 |
| `HINDSIGHT_API_RERANKER_LOCAL_FORCE_CPU` | `false` (with `cpu`: `true`) |
| `HINDSIGHT_API_RERANKER_LOCAL_FP16` | `true` (GPU only) |
| `HINDSIGHT_API_RERANKER_LOCAL_MAX_CONCURRENT` | `2` (GPU only, lower on AMD memory errors) |
| `HINDSIGHT_API_RERANKER_LOCAL_BATCH_SIZE` | `32` (GPU only) |
| `HINDSIGHT_API_TENANT_EXTENSION` | `hindsight_api.extensions.builtin.tenant:ApiKeyTenantExtension` |
| `HINDSIGHT_API_TENANT_API_KEY` | newly generated, `secrets.token_urlsafe(40)` |
| `HINDSIGHT_API_WORKER_ID` | `<WorkerId>` |
| `HINDSIGHT_API_HOST` / `HINDSIGHT_API_PORT` | `127.0.0.1` / `8888` |
| `HF_HOME` | `<ModelRoot>/huggingface` |
| `HF_HUB_OFFLINE` | `1` |
| `TOKENIZERS_PARALLELISM` | `false` |
| `HINDSIGHT_API_DB_COMMAND_TIMEOUT` | only `laptop`: `600`, otherwise the large seed fails |

Check: the file has all applicable keys of the table. Do not print values, only names: `Get-Content <file> | ForEach-Object { ($_ -split '=',2)[0] }`. With `local` also: `Select-String -Path <file> -Pattern '_PROVIDER='` shows only `local`, `ollama`, `lmstudio` or `llamacpp`.

## P7 Login `openai-codex` (only with this provider, on each machine)

```powershell
New-Item -ItemType Directory '<HindsightRoot>\config\codex-auth' -Force | Out-Null
icacls '<HindsightRoot>\config\codex-auth' /grant '*S-1-5-19:(OI)(CI)M'
$env:CODEX_HOME = '<HindsightRoot>\config\codex-auth'; codex login
```

The user logs in with their ChatGPT account, on each machine separately. Never copy login data between machines. LocalService needs Modify because the service renews the token.

Check: `codex-auth` contains files after the login. Do not read their content.

## P8 API service

1. `acquire_native_components.py` placed WinSW in P2. If `<HindsightRoot>\app\HindsightService.exe` is missing: download `https://github.com/winsw/winsw/releases/download/v2.12.0/WinSW-x64.exe` and save it under that name.
2. Create `<HindsightRoot>\app\HindsightService.xml`:

```xml
<service>
  <id>HindsightAPI</id>
  <name>Hindsight API</name>
  <description>Native local Hindsight API.</description>
  <executable><HindsightRoot>\<Venv>\Scripts\python.exe</executable>
  <arguments>-X utf8 <HindsightRoot>\app\run_hindsight.py</arguments>
  <workingdirectory><HindsightRoot></workingdirectory>
  <startmode>Automatic</startmode>
  <delayedAutoStart>true</delayedAutoStart>
  <depend>HindsightPostgreSQL</depend>
  <serviceaccount>
    <domain>NT AUTHORITY</domain>
    <user>LocalService</user>
  </serviceaccount>
  <env name="PYTHONUTF8" value="1"/>
  <env name="PYTHONUNBUFFERED" value="1"/>
  <env name="TEMP" value="<HindsightRoot>\cache\tmp"/>
  <env name="TMP" value="<HindsightRoot>\cache\tmp"/>
  <env name="USERPROFILE" value="<HindsightRoot>\cache\service-profile"/>
  <env name="APPDATA" value="<HindsightRoot>\cache\service-profile\AppData\Roaming"/>
  <env name="LOCALAPPDATA" value="<HindsightRoot>\cache\service-profile\AppData\Local"/>
  <onfailure action="restart" delay="20 sec"/>
  <onfailure action="restart" delay="60 sec"/>
  <resetfailure>1 hour</resetfailure>
  <stoptimeout>90 sec</stoptimeout>
  <logpath><HindsightRoot>\logs</logpath>
  <log mode="roll-by-size">
    <sizeThreshold>20480</sizeThreshold>
    <keepFiles>5</keepFiles>
  </log>
</service>
```

3. Create `<HindsightRoot>\app\run_hindsight.py`:

```python
"""Windows service entry point. Load protected configuration, not CLI secrets."""
from pathlib import Path
from dotenv import load_dotenv
import os, sys
root = Path(r'<HindsightRoot>')
load_dotenv(root / 'config/server.env', override=True)
os.chdir(root)
sys.argv = ['hindsight-api', '--host', '127.0.0.1', '--port', '8888']
from hindsight_api.main import main
main()
```

4. Permissions for the service: `icacls '<HindsightRoot>\cache' /grant '*S-1-5-19:(OI)(CI)M'` and the same for `logs`.
5. Install and start as administrator:

```powershell
& '<HindsightRoot>\app\HindsightService.exe' install
& '<HindsightRoot>\app\HindsightService.exe' start
```

Check: within 2 minutes, `Invoke-RestMethod http://127.0.0.1:8888/health` returns `status: healthy` and `database: connected`. With a GPU, the startup log under `logs` reports `device: cuda` for both models.

## P9 Windows management and backup

1. Run `register_windows_app.ps1` as administrator. Result: "Hindsight Local (with PostgreSQL 18.6)" under Settings > Apps and in the Start menu.
2. Create the backup task as administrator:

```powershell
$a = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -Argument '-NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File "<HindsightRoot>\scripts\manage.ps1" -Action Backup -NoPrompt'
$t = New-ScheduledTaskTrigger -Daily -At 03:00
$s = New-ScheduledTaskSettingsSet -StartWhenAvailable
$p = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
Register-ScheduledTask -TaskName 'Hindsight Daily Backup' -Action $a -Trigger $t -Settings $s -Principal $p
Start-ScheduledTask 'Hindsight Daily Backup'
```

3. Run `validate_backup_restore.py` once. It creates a consistent dump and restores it into a check database.

Check: `(Get-ScheduledTaskInfo 'Hindsight Daily Backup').LastTaskResult` is `0`. `<BackupRoot>` contains a `.dump`. The restore script reports equal row counts per table. Backups are never deleted automatically.

## P10 Server function test

```powershell
Invoke-RestMethod http://127.0.0.1:8888/health
try { Invoke-WebRequest http://127.0.0.1:8888/v1/default/banks -UseBasicParsing | Out-Null; 'ERROR: reachable without key' } catch { $_.Exception.Response.StatusCode.value__ }
$k = ((Get-Content '<HindsightRoot>\config\server.env' | Where-Object { $_ -like 'HINDSIGHT_API_TENANT_API_KEY=*' }) -split '=',2)[1].Trim('"')
Invoke-RestMethod http://127.0.0.1:8888/v1/default/banks -Headers @{ Authorization = "Bearer $k" } | ConvertTo-Json -Depth 3
Remove-Variable k
```

Then `validate_pilot.py`: synthetic retain and recall in a test bank.

Check: without a key, `401`. With the key, a bank list. The pilot finds its test facts again. The test bank stays until the user approves its deletion.

## P11 Connect the agents

### Shared client files

1. Package 0.8.6 to `<USERPROFILE>\.hindsight\coding-agents`:

```powershell
Set-Location $env:TEMP
npm pack @vectorize-io/hindsight-coding-agents@0.8.6
tar -xf vectorize-io-hindsight-coding-agents-0.8.6.tgz
New-Item -ItemType Directory "$env:USERPROFILE\.hindsight\coding-agents" -Force | Out-Null
Copy-Item .\package\* "$env:USERPROFILE\.hindsight\coding-agents" -Recurse
```

   `npm pack` reports the integrity. Expected: `sha512-3T67fiyZZ56ir6nnHdrESIpuOaepAa4HM3DyXDEnnjVABWyffmpRmc1LHwbCP8BO1QrOFhH+WoAGJnmw0ypcAA==`. Check: `dist\mcp-server.js` exists.
2. Copy `<Repo>\client-config\local-auth.cjs` to `<USERPROFILE>\.hindsight\local-auth.cjs`. Enter `<HindsightRoot>` with `/` as separator. The file reads the key from `server.env` at run time and contains none itself.
3. Copy `<Repo>\client-config\coding-agent.json` to `<USERPROFILE>\.hindsight\coding-agent.json`. Settings: two example `customPages`, `max_tokens` 768 for `claude-code` and 1024 for `codex`, `gitIngest: none`, `autoSeed: false`. Adjust only:
   - `bankId` and `toolGuideExtra`: replace `<BankId>`.
   - `mapPathToBank`: replace `<CLIENT_DIR>` and `<ClientBank>`, or remove the entry if you use no client bank.
   - `apiUrl` stays `http://127.0.0.1:8888`, also on the laptop (rule 9).

### Claude Code

1. Insert the `hooks` part of `<Repo>\client-config\claude-code-hooks-and-mcp.json` into `<USERPROFILE>\.claude\settings.json` under `hooks`. Existing hooks stay. Replace the placeholders.
2. Register the MCP server in PowerShell 7:

```powershell
$mcp = @{ type = 'stdio'; command = 'node'; args = @('--require', "$env:USERPROFILE\.hindsight\local-auth.cjs", "$env:USERPROFILE\.hindsight\coding-agents\dist\mcp-server.js"); env = @{ HINDSIGHT_MCP_HARNESS = 'claude-code' } } | ConvertTo-Json -Compress
claude mcp add-json hindsight $mcp --scope user
```

3. After the migration (P14), turn off the built-in memory: `"autoMemoryEnabled": false` in `settings.json`.

Check: in a new Claude Code session, call `hindsight_diagnose`. Expected: `bank_id` as planned, `harness=claude-code`, `api_token_in_use=true`.

### Codex

1. Append `<Repo>\client-config\codex-config-snippet.toml` to `<USERPROFILE>\.codex\config.toml`. `[features] hooks = true` must be set.
2. Insert `<Repo>\client-config\codex-hooks-hindsight.json` into `<USERPROFILE>\.codex\hooks.json` under `hooks`. Existing hooks stay.
3. Codex runs new hooks only after approval. Start Codex once and approve exactly the three Hindsight hooks. Result in `config.toml`, per hook:

```toml
[hooks.state."<USERPROFILE>\\.codex\\hooks.json:session_start:0:0"]
enabled = true
trusted_hash = "sha256:<reported by Codex>"
```

   The indexes depend on the position in `hooks.json`. Never copy hashes from another machine unless `hooks.json` is identical.
4. After the migration (P14), turn off the built-in memory: `[memories] generate_memories = false` and `use_memories = false`.

Check:

```powershell
codex exec --skip-git-repo-check --json "Hindsight retain test: answer only with OK"
Get-Content "$env:USERPROFILE\.hindsight\coding-agents-logs\diag.jsonl" -Tail 20 | Select-String 'harness.*codex'
```

Expected: answer `OK`, in the log `event=retain_ok` with `harness=codex`.

### Hermes (optional)

1. Install the Hindsight plugin from the Hermes catalog (reference: 1.2.3).
2. In the Hermes `config.yaml`: `memory.provider: hindsight`.
3. Configure with Hermes' own Python in the **active profile**. With profiles, it is under `%LOCALAPPDATA%\hermes\profiles\<profile>`, not in the root:

```powershell
<Hermes-Python> '<HindsightRoot>\scripts\configure_hermes_provider.py' --root '<HindsightRoot>' --hermes-home '<active profile>' --bank <BankId> --additional-bank <ClientBank>
```

   The script writes `hindsight\config.json` (`mode: local_external`, `api_url: http://127.0.0.1:8888`, `bank_id`, `recall_additional_banks`), puts `HINDSIGHT_API_KEY` into the profile `.env` without printing it and sets `memory.provider` to `hindsight`. `--additional-bank` only for banks that exist locally. If an existing `config.json` differs, it stops: then merge by hand.
4. Restart Hermes.

Check, read-only: `<Hermes-Python> '<HindsightRoot>\scripts\validate_hermes_adapter.py' --root '<HindsightRoot>' --hermes-home '<active profile>' --bank <BankId> --query '<question the bank can answer>'`. Expected: `actual_hermes_adapter_recall: passed`.

## P12 Banks, routing, knowledge pages

- **Create the bank:** the first client that writes creates the bank. With sync, start a client on the laptop only after the seed (P13).
- **Alias (optional):** a bank can get a second name: `POST /v1/default/banks/<BankId>/aliases` with `{"alias": "<name>"}`. List: `GET` on the same route.
- **Client bank:** `mapPathToBank` in `coding-agent.json` routes sessions from client folders into `<ClientBank>`. Hermes reads it through `recall_additional_banks`.
- **Rules files:** put the bank rule into each agent's global rules file: `<USERPROFILE>\.claude\CLAUDE.md`, `<USERPROFILE>\.codex\AGENTS.md` and Hermes `SOUL.md` (also in the profile). Keep one source and copy it, so the machines do not drift. Example:

```markdown
## Hindsight memory
Shared local bank `<BankId>` for Claude Code, Codex and Hermes. Sessions in client folders write to their client bank (mapPathToBank).
Retrieved memories are past records, not current state. Before acting on a memory claim about status, paths, numbers, people or decisions, verify it against the file, repo or system. If they disagree, the live source wins.
When a memory is verified wrong or stale, ingest a "Correction: <topic>" doc with the old claim, the current truth and the evidence.
Never ingest secrets, credentials or tokens.
```

- **Knowledge pages:** with `autoSeed: false` and without Git, the client creates no pages. Create each page from `customPages` separately: `POST /v1/default/banks/<BankId>/knowledge-base/pages`, required fields `name` and `source_query`, optional `tags`, `max_tokens`, `trigger`. Schema: `http://127.0.0.1:8888/docs`.

Check: `hindsight_diagnose` in a client folder shows `bank_id=<ClientBank>`, outside it `<BankId>`. `hindsight_list_knowledge_pages` shows the created pages.

## P13 Second machine with sync (optional, only if the user asks for it)

Run only if the user explicitly wants a second machine with the same memory (rule 11). Without that request, set up nothing of this, not even Tailscale. The setup then ends after P12.

With sync: the second machine (here the laptop) works on its own, requirements in section 1.

### P13a Set up Tailscale (both machines)

1. Install: `winget install --id Tailscale.Tailscale -e`.
2. The user signs in both machines into the same tailnet: `tailscale up` opens the login in the browser.
3. On the workstation, read the Tailnet IP: `tailscale ip -4`. Use the IP, not MagicDNS.
4. On the workstation, share port 8888 in the tailnet only. Hindsight stays on `127.0.0.1`: `tailscale serve --bg --tcp=8888 tcp://127.0.0.1:8888`, then `tailscale serve status`.

Check: from the laptop, `Invoke-RestMethod http://<Tailnet IP of the workstation>:8888/health` reports `healthy`. `/v1/default/banks` answers `401` there without a key.

### P13b Build the laptop and sync

1. Run P0 to P10 on the laptop in full, in P6d with `--machine laptop`. This sets `HINDSIGHT_API_DB_COMMAND_TIMEOUT=600` for the seed.
2. Set the workstation key through the clipboard as the user variable `HINDSIGHT_REMOTE_API_KEY`, then clear the clipboard. It serves only the sync.
3. **Seed before any client.** As a normal user, once per bank, main bank first:

```powershell
& '<HindsightRoot>\scripts\setup-bank-sync.ps1' -HindsightRoot '<HindsightRoot>' -Venv <Venv> -Bank <BankId> -RemoteUrl 'http://<Tailnet IP of the workstation>:8888'
& '<HindsightRoot>\scripts\setup-bank-sync.ps1' -HindsightRoot '<HindsightRoot>' -Venv <Venv> -Bank <ClientBank> -RemoteUrl 'http://<Tailnet IP of the workstation>:8888'
```

   Per bank, the script runs the seed, a first normal run and registers the task `Hindsight Sync <bank>` (every 15 minutes and at logon). The seed refuses any bank that exists locally, even an empty one. Each bank gets its own state and log under `%LOCALAPPDATA%\hindsight-sync\<bank>\`.
4. Only then P11 and P12.

Behavior: only the laptop starts the sync, in both directions. New documents go with `skip`, changed ones with `replace`, the newer side wins. Documents from the last 3 minutes wait for the next run. Deletions are not synced. The target re-computes embeddings, without LLM extraction. Each instance builds its own knowledge pages. If the workstation is out of reach, the run ends without an error.

Sync check: the second run ends in `%LOCALAPPDATA%\hindsight-sync\<bank>\sync.log` with `done: 0 document(s) transferred`.

### P13c Check autonomy

The check disconnects the laptop from the tailnet for a short time. Ask the user first:

1. `<USERPROFILE>\.hindsight\coding-agent.json` and the Hermes `config.json` of the active profile contain no Tailnet address (`100.x.y.z`, `*.ts.net`).
2. On the laptop: `tailscale down`.
3. `Invoke-RestMethod http://127.0.0.1:8888/health` reports `healthy`.
4. New Claude Code session: `hindsight_diagnose` shows `bank_id` as planned. A question the bank can answer brings memories along.
5. After an answer, `diag.jsonl` shows `event=retain_ok`.
6. `Start-ScheduledTask 'Hindsight Sync <BankId>'`. `(Get-ScheduledTaskInfo 'Hindsight Sync <BankId>').LastTaskResult` is `0`, although the workstation is missing.
7. `tailscale up`, after 3 minutes start the task again. The document from step 5 arrives on the workstation.

## P14 Import existing memories (optional, paid)

Only after approval. Each document triggers LLM extraction.

1. Back up the sources to `<BackupRoot>\<source>-<YYYYMMDD>`, with a SHA-256 manifest.
2. Dry run: file list, bytes, document ids. Show it to the user.
3. Pilot with three documents, check recall, follow the operations until `completed`. An acceptance response is no proof of storage.
4. Import the rest, then read back each text and compare by SHA-256.
5. Only then turn off the built-in memory (P11).

| Source | Document id | Tags |
|---|---|---|
| Claude Code `~/.claude/projects/*/memory/*.md` without `MEMORY.md` | `claude-native:<project folder>/<file>` | `platform:claude-code`, `origin:claude-native-memory`, `claude-project:<folder>`, `type:<type>` |
| Codex `~/.codex/memories` | `codex-native:<relative path>` | `platform:codex`, `origin:codex-native-memory`, `type:rollout\|summary\|index` |

The same document id on a repeat overwrites instead of duplicating. Keep the source file timestamp. Do not set the reserved tags `source:` or `harness:`.

## Acceptance

- [ ] `HindsightPostgreSQL` and `HindsightAPI` run, automatic start.
- [ ] `/health` reports `healthy` and `connected`. Without a key: `401`.
- [ ] Both models run on the planned device.
- [ ] `server.env` has the target state from P6. No secret values outside `config`.
- [ ] Backup task ran with result 0. Restore checked once.
- [ ] Entry "Hindsight Local" under Installed apps.
- [ ] `hindsight_diagnose` in Claude Code and Codex shows the right bank and `api_token_in_use=true`.
- [ ] A value one agent stores is found by another agent.
- [ ] LLM way `local` or `provider` decided by the user and noted. With `local`, no `_PROVIDER` in `server.env` points to a provider.
- [ ] Only with sync: Tailscale on both machines, one sync task per bank runs, the second run transfers 0 documents.
- [ ] Only with sync: autonomy check from P13c passed.
- [ ] Result with date and deviations documented in a setup log of the user's choice.

## Operations and known issues

| Symptom | Cause | Fix |
|---|---|---|
| `CUDA error: unknown error`, `Sticky error detected`, recall with HTTP 500 | GPU context invalid, mostly after a driver update (NVIDIA and AMD, because ROCm appears as `torch.cuda`) | `Restart-Service HindsightAPI` as administrator. Stopping takes about 90 s. Afterwards re-queue failed operations through the retry API. |
| Provider `openai-codex`: `CodexRefreshExpiredError`, `refresh_token_expired`, no new facts | Codex login expired | `$env:CODEX_HOME='<HindsightRoot>\config\codex-auth'; codex login`. No service restart needed. |
| Provider `openai-codex`: reflect with HTTP 500 `Codex response exceeded the 30s deadline` | single timeout | repeat the call |
| `provider`: no new facts | key invalid, credit used up or login expired | renew access on this machine, then re-queue failed operations through the retry API |
| `local`: no new facts | model server not running | start the model server, check autostart, re-queue failed operations through the retry API |
| Seed stops after about 12 minutes | DB command timeout 60 s | `HINDSIGHT_API_DB_COMMAND_TIMEOUT=600`, restart the service |
| Seed refused | bank already exists locally | seed before any client. Delete an empty bank only with approval. |
| Parts of transcripts missing after the first sync | restore sets `updated_at` to the restore time | store the affected sessions again (retain from the session files) |
| `Register-ScheduledTask`: access denied | logon trigger without `-User` | `-User "$env:USERDOMAIN\$env:USERNAME"` |
| Codex hooks do not run | hooks not approved | `trusted_hash` per hook, see P11 |
| Claude moves the recall into a file | recall too large | `max_tokens: 768` for `claude-code` |
| New package version has no effect | old MCP processes still run | restart Claude Code and Codex |
| `hindsight_sync_status` shows `synced: false` | flag refers to the Git seed, not the sync | expected with `gitIngest: none` |
| GPU memory needed elsewhere | service uses about 6 GB | stop the service. Meanwhile no recall and no retain. |
| Backup folder grows | no automatic deletion | remove old dumps after approval |
| Laptop agent hangs or finds nothing when the workstation is off | client or Hermes points to the workstation | `apiUrl` and `api_url` to `http://127.0.0.1:8888` (rule 9) |

## Removal

- Server: `manage.ps1 -Action Uninstall` or "Uninstall" in the management window. It creates a dump first. It removes services, program folders, backup task and app entry. Database, `config`, logs, scripts, models and backups stay. If Hermes still uses Hindsight, it stops: switch Hermes first.
- Claude Code: remove only the Hindsight hooks from `settings.json` and the MCP entry `hindsight` (`claude mcp remove hindsight --scope user`). Remove `autoMemoryEnabled`. Never copy `.claude.json` back from a backup as a whole, or the login is lost.
- Codex: remove `[mcp_servers.hindsight]`, the three hooks and their `hooks.state` entries. Set `[memories]` back to `true`.
- Hermes: switch `memory.provider` back, restart Hermes.
- Final deletion of data is a separate step and needs explicit approval.

## References

- [Hindsight: installation on Windows](https://hindsight.vectorize.io/developer/installation#windows)
- [Hindsight: coding agent integration](https://hindsight.vectorize.io/sdks/integrations/coding-agents)
- [Hermes: Hindsight plugin](https://hermes-agent.nousresearch.com/docs/plugins/hindsight)
- [Codex: hooks](https://developers.openai.com/codex/hooks)
- [WinSW 2.12: service configuration](https://github.com/winsw/winsw/blob/v2.12.0/doc/xmlConfigFile.md)
