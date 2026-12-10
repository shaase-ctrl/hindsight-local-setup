"""Two-way document sync between two Hindsight banks over HTTP (laptop <-> workstation).

Each side keeps its own instance. New or changed documents move as transfer archives:
the target re-embeds them, no LLM extraction runs. Deletions are not propagated.
Observations, mental models and knowledge pages stay per instance.
"""
import argparse
import datetime as dt
import json
import logging
import os
import sys
import time
from pathlib import Path
from urllib.parse import quote

import requests
from dotenv import dotenv_values

OVERLAP = dt.timedelta(minutes=5)  # re-list a little before the watermark
SETTLE = dt.timedelta(minutes=3)  # leave documents that are still being written
BATCH = 50
STATE_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "hindsight-sync"
log = logging.getLogger("hindsight-sync")


def ts(value):
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))


class Side:
    def __init__(self, name, url, bank, key):
        self.name, self.base, self.bank = name, url.rstrip("/"), bank
        self.http = requests.Session()
        self.http.headers["Authorization"] = "Bearer " + key

    def url(self, path):
        return f"{self.base}/v1/default/banks/{quote(self.bank, safe='')}{path}"

    def healthy(self):
        try:
            return self.http.get(self.base + "/health", timeout=5).ok
        except requests.RequestException:
            return False

    def list_since(self, since):
        docs, offset = [], 0
        while True:
            params = {"time_field": "updated_at", "limit": 200, "offset": offset}
            if since:
                params["start_date"] = since.isoformat()
            r = self.http.get(self.url("/documents"), params=params, timeout=60)
            r.raise_for_status()
            page = r.json()
            docs += page["items"]
            offset += len(page["items"])
            if not page["items"] or offset >= page["total"]:
                return docs

    def get(self, doc_id):
        r = self.http.get(self.url("/documents/" + quote(doc_id, safe="")), timeout=30)
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.json()

    def wait(self, op_id, timeout=3600):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            r = self.http.get(self.url("/operations/" + op_id), timeout=30)
            r.raise_for_status()
            op = r.json()
            if op["status"] == "completed":
                return op.get("result_metadata") or {}
            if op["status"] in ("failed", "cancelled"):
                raise RuntimeError(f"{self.name} operation {op_id} {op['status']}: {op.get('error_message')}")
            time.sleep(2)
        raise TimeoutError(f"{self.name} operation {op_id} still running after {timeout}s")

    def export(self, ids):
        r = self.http.post(self.url("/document-transfer/export"), params={"document_id": ids}, timeout=60)
        r.raise_for_status()
        meta = self.wait(r.json()["operation_id"])
        r = self.http.get(f"{self.base}/v1/default/files/download/{quote(meta['storage_key'], safe='')}", timeout=600)
        r.raise_for_status()
        return r.content

    def exists(self):
        r = self.http.get(self.url("/stats"), timeout=30)
        return r.ok and r.json().get("total_documents", 0) > 0

    def export_bank(self):
        params = {"include_data": "true", "include_bank_config": "true", "include_history": "false"}
        r = self.http.post(self.url("/transfer/export"), params=params, timeout=60)
        r.raise_for_status()
        meta = self.wait(r.json()["operation_id"], timeout=7200)
        r = self.http.get(f"{self.base}/v1/default/files/download/{quote(meta['storage_key'], safe='')}", timeout=3600)
        r.raise_for_status()
        return r.content

    def restore_bank(self, archive, staging="sync-seed-staging"):
        """Create this bank from a whole-bank archive. The server refuses an existing bank.

        The import is filed under an existing bank in the URL path, so an empty staging bank
        carries the operation and is removed afterwards.
        """
        via = Side(self.name, self.base, staging, "")
        via.http = self.http
        self.http.put(f"{self.base}/v1/default/banks/{staging}", json={}, timeout=30).raise_for_status()
        r = self.http.post(
            via.url("/transfer/import"),
            params={"mode": "restore", "target_bank_id": self.bank},
            files={"file": ("seed.zip", archive, "application/zip")},
            timeout=3600,
        )
        r.raise_for_status()
        result = via.wait(r.json()["operation_id"], timeout=7200)
        if not via.exists():
            self.http.delete(f"{self.base}/v1/default/banks/{staging}", timeout=60)
        return result

    def import_archive(self, archive, on_conflict):
        r = self.http.post(
            self.url("/document-transfer"),
            params={"on_conflict": on_conflict},
            files={"file": ("sync.zip", archive, "application/zip")},
            timeout=600,
        )
        r.raise_for_status()
        return self.wait(r.json()["operation_id"])


def decide(src, dst, state, key, now, settle):
    """Return ({'skip'|'replace': [ids]}, new watermark) for one direction."""
    watermark = ts(state["watermarks"][key]) if state["watermarks"].get(key) else None
    plan, newest = {"skip": [], "replace": []}, watermark
    for doc in src.list_since(watermark - OVERLAP if watermark else None):
        updated = ts(doc["updated_at"])
        if now - updated < settle:
            continue
        newest = max(newest, updated) if newest else updated
        other = dst.get(doc["id"])
        if other is None:
            plan["skip"].append(doc["id"])  # new on target; skip-on-conflict guards races
            continue
        if doc.get("content_hash") and doc["content_hash"] == other.get("content_hash"):
            continue
        seen = state["synced"].get(doc["id"], {})
        if seen.get(src.name) == doc["updated_at"] and seen.get(dst.name) == other["updated_at"]:
            continue  # unchanged since our last transfer (covers documents without a hash)
        if updated > ts(other["updated_at"]):
            plan["replace"].append(doc["id"])  # last writer wins
        else:
            log.info("%s -> %s: %s is newer on %s, left for the other direction", src.name, dst.name, doc["id"], dst.name)
    return plan, newest


def transfer(src, dst, plan, state, dry_run):
    moved = 0
    for mode, ids in plan.items():
        for i in range(0, len(ids), BATCH):
            batch = ids[i : i + BATCH]
            log.info("%s -> %s: %s %d doc(s)%s", src.name, dst.name, mode, len(batch), " [dry-run]" if dry_run else "")
            if dry_run:
                continue
            result = dst.import_archive(src.export(batch), mode)
            log.info("%s -> %s: result %s", src.name, dst.name, json.dumps(result, default=str)[:500])
            for doc_id in batch:
                a, b = src.get(doc_id), dst.get(doc_id)
                if a and b:
                    state["synced"][doc_id] = {src.name: a["updated_at"], dst.name: b["updated_at"]}
            moved += len(batch)
    return moved


def main():
    here = Path(__file__).resolve().parent
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--local-url", default="http://127.0.0.1:8888")
    p.add_argument("--local-bank", required=True)
    p.add_argument("--local-env", default=str(here.parent / "config" / "server.env"), help="server.env holding the local key")
    p.add_argument("--remote-url", required=True, help="workstation address; use the Tailnet IP, e.g. http://100.x.y.z:8888")
    p.add_argument("--remote-bank", help="defaults to --local-bank")
    p.add_argument("--remote-key-env", default="HINDSIGHT_REMOTE_API_KEY", help="environment variable holding the remote key")
    p.add_argument("--remote-env", help="read the remote key from this server.env instead (same-machine tests)")
    p.add_argument("--state", default=str(STATE_DIR / "state.json"))
    p.add_argument("--since", help="ISO time to start from when the state has no watermark (e.g. the seed time)")
    p.add_argument("--settle", type=float, default=SETTLE.total_seconds() / 60, help="minutes a document must be idle")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--seed", action="store_true", help="one-time: restore the local bank from the remote bank, then exit")
    args = p.parse_args()
    args.remote_bank = args.remote_bank or args.local_bank

    state_path = Path(args.state)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    handlers = [logging.FileHandler(state_path.parent / "sync.log", encoding="utf-8")]
    if sys.stdout is not None:  # None under pythonw.exe (scheduled task)
        handlers.append(logging.StreamHandler(sys.stdout))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", handlers=handlers)

    local_key = dotenv_values(args.local_env).get("HINDSIGHT_API_TENANT_API_KEY")
    remote_key = dotenv_values(args.remote_env).get("HINDSIGHT_API_TENANT_API_KEY") if args.remote_env else os.environ.get(args.remote_key_env)
    if not local_key or not remote_key:
        log.error("missing key: local=%s remote=%s", bool(local_key), bool(remote_key))
        return 1

    local = Side("local", args.local_url, args.local_bank, local_key)
    remote = Side("remote", args.remote_url, args.remote_bank, remote_key)
    for side in (local, remote):
        if not side.healthy():
            log.info("%s %s unreachable, nothing to do", side.name, side.base)
            return 0

    if args.seed:
        if local.exists():
            log.error("local bank %s already has documents; seed only restores into an empty bank", local.bank)
            return 1
        archive = remote.export_bank()
        log.info("seed: %d bytes exported from remote %s", len(archive), remote.bank)
        log.info("seed: restore result %s", json.dumps(local.restore_bank(archive), default=str)[:800])
        log.info("seed done; the next normal run reconciles everything written since the export")
        return 0

    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {"watermarks": {}, "synced": {}}
    if args.since:
        for key in ("local->remote", "remote->local"):
            state["watermarks"].setdefault(key, args.since)

    now = dt.datetime.now(dt.timezone.utc)
    total = 0
    for src, dst in ((local, remote), (remote, local)):
        key = f"{src.name}->{dst.name}"
        plan, newest = decide(src, dst, state, key, now, dt.timedelta(minutes=args.settle))
        total += transfer(src, dst, plan, state, args.dry_run)
        if newest and not args.dry_run:
            state["watermarks"][key] = newest.isoformat()
    if not args.dry_run:
        tmp = state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, indent=1), encoding="utf-8")
        tmp.replace(state_path)
    log.info("done: %d document(s) transferred", total)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        log.exception("sync failed; state not advanced, next run retries")  # stderr is gone under pythonw
        sys.exit(1)
