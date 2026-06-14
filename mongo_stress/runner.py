"""PyMongo-based workload runners — no external tool dependency."""
from __future__ import annotations
import random, time, threading, uuid
from typing import Callable
from pymongo import MongoClient
from .models import StressResult

WORKLOADS = ["insert", "find", "update", "aggregate", "mixed"]

_FIRST_NAMES = ["Alice","Bob","Carol","Dave","Eve","Frank","Grace","Hank","Iris","Jack"]
_DOMAINS     = ["example.com","test.org","demo.net","lab.io"]

def _rand_doc() -> dict:
    return {
        "name": random.choice(_FIRST_NAMES) + f" {random.randint(1,9999)}",
        "email": f"user{random.randint(1,100000)}@{random.choice(_DOMAINS)}",
        "status": random.choice(["active","inactive","pending"]),
        "value": round(random.uniform(1, 1000), 2),
        "ts": time.time(),
    }

def _run_worker(
    uri: str, db_name: str, coll_name: str,
    op_fn: Callable, duration: int,
    results: list,
) -> None:
    client = MongoClient(uri, serverSelectionTimeoutMS=3000)
    coll   = client[db_name][coll_name]
    ops = 0; errors = 0; latencies: list[float] = []
    end = time.time() + duration
    while time.time() < end:
        t0 = time.perf_counter()
        try:
            op_fn(coll)
            ops += 1
        except Exception:
            errors += 1
        latencies.append((time.perf_counter() - t0) * 1000)
    client.close()
    results.append({"ops": ops, "errors": errors, "latencies": latencies})

def _ensure_collection(client: MongoClient, db: str, coll: str, seed: int = 10000) -> None:
    c = client[db][coll]
    if c.estimated_document_count() < 1000:
        docs = [_rand_doc() for _ in range(seed)]
        c.insert_many(docs, ordered=False)
        c.create_index("status")
        c.create_index("email")

def run_workload(
    workload: str, uri: str, clients: int = 10, duration: int = 60,
    db_name: str = "stress", coll_name: str = "bench",
) -> StressResult:
    if workload not in WORKLOADS:
        raise ValueError(f"Unknown workload '{workload}'. Available: {', '.join(WORKLOADS)}")

    client = MongoClient(uri, serverSelectionTimeoutMS=3000)
    _ensure_collection(client, db_name, coll_name)
    client.close()

    def insert_op(c): c.insert_one(_rand_doc())
    def find_op(c):   list(c.find({"status": random.choice(["active","inactive"])}, limit=10))
    def update_op(c): c.update_one({"status": "active"}, {"$inc": {"value": 1}})
    def agg_op(c):
        list(c.aggregate([
            {"$group": {"_id": "$status", "total": {"$sum": "$value"}, "count": {"$sum": 1}}}
        ]))
    def mixed_op(c):
        r = random.random()
        if r < 0.6:    find_op(c)
        elif r < 0.85: update_op(c)
        else:          insert_op(c)

    op_fns = {"insert": insert_op, "find": find_op, "update": update_op,
              "aggregate": agg_op, "mixed": mixed_op}
    op_fn = op_fns[workload]

    shared: list[dict] = []
    threads = [threading.Thread(target=_run_worker,
                args=(uri, db_name, coll_name, op_fn, duration, shared))
               for _ in range(clients)]
    t_start = time.time()
    for t in threads: t.start()
    for t in threads: t.join()
    elapsed = time.time() - t_start

    total_ops    = sum(r["ops"] for r in shared)
    total_errors = sum(r["errors"] for r in shared)
    all_lats     = sorted(l for r in shared for l in r["latencies"])

    def pct(arr, p):
        if not arr: return 0.0
        idx = int(len(arr) * p / 100)
        return round(arr[min(idx, len(arr)-1)], 2)

    return StressResult(
        workload=workload, uri=uri, clients=clients, duration_secs=int(elapsed),
        ops=total_ops, errors=total_errors,
        ops_per_sec=round(total_ops / elapsed, 1) if elapsed else 0,
        latency_avg_ms=round(sum(all_lats)/len(all_lats), 2) if all_lats else 0,
        latency_p95_ms=pct(all_lats, 95),
        latency_p99_ms=pct(all_lats, 99),
    )
