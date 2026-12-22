"""Bounded local queue. A leased attempt may publish results only while it owns the job."""

import logging
import sqlite3
import threading
import time

from . import evidence as e
from .store import Vault

LEASE = 30


def submit(vault, key, kind, params):
    if kind not in ("verify", "benchmark") or not 1 <= len(key) <= 128:
        raise ValueError("Invalid job")
    payload = e.canonical(params)
    fingerprint = e.digest(e.canonical([kind, params]))
    job = e.uid()
    with vault.db as db:
        db.execute("begin immediate")
        old = db.execute(
            "select id,fingerprint from jobs where request_key=?", (key,)
        ).fetchone()
        if old:
            if old[1] != fingerprint:
                raise FileExistsError("Idempotency conflict")
            return old[0]
        if (
            db.execute(
                "select count(*) from jobs where state in ('queued','running')"
            ).fetchone()[0]
            >= 32
        ):
            raise BufferError("Queue full")
        db.execute(
            "insert into jobs(id,request_key,fingerprint,kind,payload,created,state) values(?,?,?,?,?,?,'queued')",
            (job, key, fingerprint, kind, payload, e.now()),
        )
    return job


def lookup(vault, job):
    row = vault.db.execute(
        "select kind,created,state,attempts,progress,result from jobs where id=?",
        (job,),
    ).fetchone()
    if not row:
        raise KeyError(job)
    return {
        "id": job,
        "kind": row[0],
        "created": row[1],
        "state": row[2],
        "attempts": row[3],
        "progress": row[4],
        "result": e.parse(row[5]) if row[5] else None,
    }


def cancel(vault, job):
    with vault.db as db:
        db.execute(
            "update jobs set state='cancelled',lease=null,worker=null where id=? and state in ('queued','running')",
            (job,),
        )
    return lookup(vault, job)


def claim(vault):
    with vault.db as db:
        db.execute("begin immediate")
        db.execute(
            """update jobs set state=case when attempts>=3 then 'failed' else 'queued' end,
        worker=null,lease=null where state='running' and lease<?""",
            (time.time(),),
        )
        if db.execute("select 1 from jobs where state='running'").fetchone():
            return None
        row = db.execute(
            "select id,kind,payload from jobs where state='queued' order by rowid limit 1"
        ).fetchone()
        if not row:
            return None
        token = e.uid()
        db.execute(
            "update jobs set state='running',attempts=attempts+1,progress=1,worker=?,lease=? where id=?",
            (token, time.time() + LEASE, row[0]),
        )
    return *row, token


def publish(vault, job, token, result, failed=False):
    with vault.db as db:
        return db.execute(
            """update jobs set state=?,progress=100,result=?,lease=null,worker=null
        where id=? and worker=? and state='running' and lease>=?""",
            (
                "failed" if failed else "succeeded",
                e.canonical(result),
                job,
                token,
                time.time(),
            ),
        ).rowcount


def run_one(vault):
    row = claim(vault)
    if not row:
        return False
    job, kind, raw, token = row
    done = threading.Event()

    def heartbeat():
        with Vault(vault.root) as other:
            while not done.wait(LEASE / 3):
                with other.db as db:
                    if not db.execute(
                        "update jobs set lease=? where id=? and worker=? and state='running' and lease>=?",
                        (time.time() + LEASE, job, token, time.time()),
                    ).rowcount:
                        return

    def tick(n):
        with vault.db as db:
            if not db.execute(
                "update jobs set progress=? where id=? and worker=? and state='running'",
                (n, job, token),
            ).rowcount:
                raise InterruptedError

    thread = threading.Thread(target=heartbeat, daemon=True)
    thread.start()
    try:
        params = e.parse(raw)
        if kind == "benchmark":
            from .research import run

            result = run(tick)
        else:
            version = params["version"]
            root = params["root"]

            def read(group, h):
                tick(40)
                return vault.read(group, h)

            result = e.verify(root, read, vault.policy(), params.get("expected"))
            if not any(
                o["version_id"] == version for o in result["claims"][0]["outputs"]
            ):
                result["issues"].append("Version unavailable at selected root")
                if result["claims"][0]["outputs"]:
                    result["lineage"] = "INVALID"
        publish(vault, job, token, result)
    except InterruptedError:
        pass
    except Exception:  # noqa: BLE001 - isolate worker failures and redact exception contents
        publish(vault, job, token, {"code": "JOB_FAILED"}, True)
    finally:
        done.set()
        thread.join()
    return True


def worker(root, stop):
    with Vault(root) as vault:
        while not stop.is_set():
            try:
                if not run_one(vault):
                    stop.wait(0.4)
            except sqlite3.Error:
                logging.getLogger(__name__).warning("Queue database unavailable")
                stop.wait(1)
