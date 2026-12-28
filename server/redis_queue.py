"""Redis-backed harness queue with leases and worker heartbeats.

The SQLite queue remains the default for single-process development. Setting
DEX_QUEUE_BACKEND=redis switches the harness to a Redis instance shared by API
and worker processes (including remote hosts).

Keys are namespaced under DEX_REDIS_PREFIX (default dex:queue:).
"""

from __future__ import annotations

import json
import os
import socket
import time
import uuid
from datetime import datetime, timedelta, timezone

import redis
import redis.sentinel
import redis.cluster

SCHEMA = "cinti-dex.harness-redis-queue/1"
JOB_STATUSES = {"queued", "leased", "completed", "failed", "cancelled"}
WORKER_STATUSES = {"starting", "idle", "busy", "draining", "stopped"}


class RedisQueueError(RuntimeError):
    pass


from dex_util import utcnow as _utcnow

def _epoch(seconds: float) -> float:
    return time.time() + seconds


def _float(value, default=0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _int(value, default=0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


class RedisQueue:
    CLAIM_SCRIPT = """
    local ready = KEYS[1]
    local leases = KEYS[2]
    local queued_time = KEYS[3]
    local jobs = KEYS[4]
    local queued_set = KEYS[5]
    local leased_set = KEYS[6]
    local worker_key = KEYS[7]
    local worker = ARGV[1]
    local expires = ARGV[2]
    local now = ARGV[3]
    local worker_caps = ARGV[4] or ''
    local capacity = tonumber(redis.call('HGET', worker_key, 'capacity') or '1')
    if capacity < 1 then capacity = 1 end
    local active = 0
    for _, lid in ipairs(redis.call('ZRANGE', leases, 0, -1)) do
      if redis.call('HGET', jobs .. lid, 'lease_owner') == worker then
        active = active + 1
      end
    end
    if active >= capacity then return nil end
    local ids = redis.call('ZRANGE', ready, 0, 99)
    local selected = nil
    for _, id in ipairs(ids) do
      local key = jobs .. id
      local required = redis.call('HGET', key, 'capabilities') or ''
      local supported = true
      -- Declaring capabilities opts a worker into routing; workers without
      -- capabilities stay generalists (backward compatible).
      if required ~= '' and worker_caps ~= '' then
        local wrapped = ',' .. worker_caps .. ','
        for cap in string.gmatch(required, '[^,]+') do
          if not string.find(wrapped, ',' .. cap .. ',', 1, true) then
            supported = false
            break
          end
        end
      end
      if supported then selected = id; break end
    end
    if not selected then return nil end
    local id = selected
    redis.call('ZREM', ready, id)
    redis.call('ZREM', queued_time, id)
    local key = jobs .. id
    local attempts = tonumber(redis.call('HGET', key, 'attempts') or '0') + 1
    redis.call('HSET', key,
      'status', 'leased',
      'lease_owner', worker,
      'lease_expires_at', expires,
      'attempts', attempts,
      'started_at', redis.call('HGET', key, 'started_at') or now,
      'updated_at', now)
    redis.call('ZADD', leases, expires, id)
    redis.call('SREM', queued_set, id)
    redis.call('SADD', leased_set, id)
    return id
    """

    def __init__(self, url: str | None = None, prefix: str | None = None,
                 client=None, sentinels: str | None = None,
                 service: str | None = None, cluster: str | None = None):
        self.url = url or os.environ.get("DEX_REDIS_URL", "redis://127.0.0.1:6379/0")
        self.prefix = prefix or os.environ.get("DEX_REDIS_PREFIX", "dex:queue:")
        raw_sentinels = (sentinels if sentinels is not None
                         else os.environ.get("DEX_REDIS_SENTINELS") or "")
        self.sentinels = [item.strip() for item in raw_sentinels.split(",")
                          if item.strip()]
        self.service = (service if service is not None
                        else os.environ.get("DEX_REDIS_SERVICE") or "mymaster")
        raw_cluster = (cluster if cluster is not None
                       else os.environ.get("DEX_REDIS_CLUSTER") or "")
        self.cluster_nodes = [item.strip() for item in raw_cluster.split(",")
                              if item.strip()]
        if self.cluster_nodes and self.sentinels:
            raise RedisQueueError(
                "configure either DEX_REDIS_CLUSTER or DEX_REDIS_SENTINELS, not both")
        if self.cluster_nodes and "{" not in self.prefix:
            raise RedisQueueError(
                "Redis Cluster requires a hash-tagged prefix, e.g. {dex:queue:}")
        self.tls = self.url.startswith("rediss://")
        options: dict = {"decode_responses": True}
        if self.tls:
            ca = os.environ.get("DEX_REDIS_CA_CERTS")
            cert = os.environ.get("DEX_REDIS_CERTFILE")
            key = os.environ.get("DEX_REDIS_KEYFILE")
            options["ssl_cert_reqs"] = os.environ.get(
                "DEX_REDIS_SSL_CERT_REQS", "required")
            if ca:
                options["ssl_ca_certs"] = ca
            if cert:
                options["ssl_certfile"] = cert
            if key:
                options["ssl_keyfile"] = key
        if client is not None:
            self.client = client
        elif self.cluster_nodes:
            startup = []
            for item in self.cluster_nodes:
                host, _, port = item.rpartition(":")
                startup.append(redis.cluster.ClusterNode(host, int(port or 6379)))
            cluster_options = dict(options)
            if self.tls:
                cluster_options["ssl"] = True
            self.client = redis.cluster.RedisCluster(
                startup_nodes=startup, **cluster_options)
        elif self.sentinels:
            pairs = []
            for item in self.sentinels:
                host, _, port = item.rpartition(":")
                pairs.append((host, int(port or 26379)))
            sentinel_kwargs: dict = {}
            if self.tls:
                sentinel_kwargs["ssl"] = True
                for key in ("ssl_ca_certs", "ssl_certfile", "ssl_keyfile",
                            "ssl_cert_reqs"):
                    if key in options:
                        sentinel_kwargs[key] = options[key]
            self.client = redis.sentinel.Sentinel(
                pairs, sentinel_kwargs=sentinel_kwargs
            ).master_for(self.service, **options)
        else:
            self.client = redis.Redis.from_url(self.url, **options)
        self._claim_script = self.client.register_script(self.CLAIM_SCRIPT)

    def connection_info(self) -> dict:
        return {"backend": "redis", "url": self.url, "prefix": self.prefix,
                "tls": self.tls,
                "mode": ("cluster" if self.cluster_nodes
                         else "sentinel" if self.sentinels else "direct"),
                "sentinels": self.sentinels,
                "service": self.service if self.sentinels else None,
                "cluster_nodes": self.cluster_nodes}

    # -- helpers ----------------------------------------------------------
    def _key(self, suffix: str) -> str:
        return self.prefix + suffix

    def _jobs(self) -> str:
        return self._key("job:")

    def _job_key(self, job_id: str) -> str:
        return self._jobs() + job_id

    def _status_set(self, status: str) -> str:
        return self._key("status:" + status)

    def _set_status(self, job_id: str, status: str, **fields) -> None:
        old = self.client.hget(self._job_key(job_id), "status")
        pipe = self.client.pipeline()
        if old:
            pipe.srem(self._status_set(old), job_id)
        pipe.hset(self._job_key(job_id), mapping={"status": status, **fields})
        pipe.sadd(self._status_set(status), job_id)
        pipe.execute()

    def ping(self) -> bool:
        return bool(self.client.ping())

    def _job(self, job_id: str) -> dict:
        data = self.client.hgetall(self._job_key(job_id))
        if not data:
            raise RedisQueueError(f"unknown queue job: {job_id}")
        return data

    def _run_key(self, project_id: str, run_id: str) -> str:
        return self._key(f"run:{project_id}:{run_id}")

    # -- jobs -------------------------------------------------------------
    def enqueue(self, project_id: str, run_id: str, *, priority: int = 0,
                max_attempts: int = 3, job_id: str | None = None,
                capabilities: list[str] | None = None) -> dict:
        existing_id = self.client.hget(self._run_key(project_id, run_id), "job_id")
        if existing_id:
            existing = self.client.hgetall(self._job_key(existing_id))
            if existing and existing.get("status") in {"queued", "leased"}:
                return existing
        now = _utcnow()
        job_id = job_id or "JOB-" + uuid.uuid4().hex[:16]
        job = {
            "job_id": job_id,
            "project_id": project_id,
            "run_id": run_id,
            "status": "queued",
            "priority": str(int(priority)),
            "attempts": "0",
            "max_attempts": str(int(max_attempts)),
            "created_at": now,
            "updated_at": now,
            "started_at": "",
            "finished_at": "",
            "lease_owner": "",
            "lease_expires_at": "",
            "error": "",
            "capabilities": ",".join(sorted(set(capabilities or []))),
        }
        pipe = self.client.pipeline()
        pipe.hset(self._job_key(job_id), mapping=job)
        pipe.zadd(self._key("ready"), {job_id: -(int(priority) * 1_000_000_000_000) + time.time()})
        pipe.zadd(self._key("all"), {job_id: time.time()})
        pipe.zadd(self._key("queued_time"), {job_id: time.time()})
        pipe.hset(self._run_key(project_id, run_id), "job_id", job_id)
        pipe.sadd(self._status_set("queued"), job_id)
        pipe.execute()
        return job

    def find_job(self, job_id: str) -> dict | None:
        data = self.client.hgetall(self._job_key(job_id))
        return data or None

    def get_job(self, job_id: str) -> dict:
        return self._job(job_id)

    def find_by_run(self, project_id: str, run_id: str) -> dict | None:
        job_id = self.client.hget(self._run_key(project_id, run_id), "job_id")
        if not job_id:
            return None
        data = self.client.hgetall(self._job_key(job_id))
        return data or None

    def claim(self, worker_id: str, *, lease_seconds: float = 300.0,
              capabilities: list[str] | None = None) -> dict | None:
        if not worker_id:
            raise RedisQueueError("worker_id is required")
        if capabilities is None:
            try:
                capabilities = [
                    item for item in (self.get_worker(worker_id).get("capabilities") or "").split(",")
                    if item
                ]
            except RedisQueueError:
                capabilities = []
        now = _utcnow()
        expires = _epoch(lease_seconds)
        job_id = self._claim_script(
            keys=[self._key("ready"), self._key("leases"),
                  self._key("queued_time"), self._jobs(),
                  self._status_set("queued"), self._status_set("leased"),
                  self._key("worker:" + worker_id)],
            args=[worker_id, f"{expires:.6f}", now,
                  ",".join(sorted(set(capabilities)))],
        )
        if not job_id:
            return None
        return self._job(job_id)

    def heartbeat(self, job_id: str, worker_id: str, *,
                  lease_seconds: float = 300.0) -> dict:
        job = self._job(job_id)
        if job.get("status") != "leased" or job.get("lease_owner") != worker_id:
            raise RedisQueueError(f"lease for {job_id} is not owned by {worker_id}")
        expires = _epoch(lease_seconds)
        pipe = self.client.pipeline()
        pipe.hset(self._job_key(job_id), mapping={
            "lease_expires_at": f"{expires:.6f}",
            "updated_at": _utcnow(),
        })
        pipe.zadd(self._key("leases"), {job_id: expires})
        pipe.execute()
        return self._job(job_id)

    def complete(self, job_id: str, *, status: str = "completed",
                 error: str = "") -> dict:
        status = (status or "completed").lower()
        if status not in {"completed", "failed", "cancelled"}:
            raise RedisQueueError(f"invalid job completion status: {status}")
        now = _utcnow()
        self._set_status(job_id, status, finished_at=now, updated_at=now,
                         lease_owner="", lease_expires_at="", error=error or "")
        pipe = self.client.pipeline()
        pipe.zrem(self._key("leases"), job_id)
        pipe.zrem(self._key("queued_time"), job_id)
        pipe.zadd(self._key("finished"), {job_id: time.time()})
        pipe.execute()
        return self._job(job_id)

    def fail(self, job_id: str, error: str) -> dict:
        return self.complete(job_id, status="failed", error=error)

    def requeue(self, job_id: str, error: str = "worker lease expired") -> dict:
        job = self._job(job_id)
        attempts = _int(job.get("attempts"))
        max_attempts = _int(job.get("max_attempts"), 3)
        if attempts >= max_attempts:
            return self.complete(job_id, status="failed",
                                 error=error + "; max attempts reached")
        now = _utcnow()
        priority = _int(job.get("priority"))
        self._set_status(job_id, "queued", lease_owner="", lease_expires_at="",
                         updated_at=now, error=error)
        pipe = self.client.pipeline()
        pipe.zrem(self._key("leases"), job_id)
        pipe.zadd(self._key("ready"),
                  {job_id: -(priority * 1_000_000_000_000) + time.time()})
        pipe.zadd(self._key("queued_time"), {job_id: time.time()})
        pipe.execute()
        return self._job(job_id)

    def cancel_run(self, project_id: str, run_id: str,
                   error: str = "cancelled") -> dict | None:
        job = self.find_by_run(project_id, run_id)
        if job is None or job.get("status") in {"completed", "failed", "cancelled"}:
            return job
        return self.complete(job["job_id"], status="cancelled", error=error)

    def expired_jobs(self) -> list[dict]:
        now = time.time()
        ids = self.client.zrangebyscore(self._key("leases"), "-inf", now)
        return [self._job(job_id) for job_id in ids if self.client.exists(self._job_key(job_id))]

    def list_jobs(self, project_id: str | None = None, limit: int = 50) -> list[dict]:
        ids = self.client.zrevrange(self._key("all"), 0, max(0, int(limit) - 1))
        jobs = [self._job(job_id) for job_id in ids if self.client.exists(self._job_key(job_id))]
        if project_id:
            jobs = [job for job in jobs if job.get("project_id") == project_id]
        return jobs

    # -- workers ----------------------------------------------------------
    def register_worker(self, worker_id: str, *, hostname: str | None = None,
                        pid: int | None = None, capacity: int = 1,
                        capabilities: list[str] | None = None) -> dict:
        now = _utcnow()
        key = self._key("worker:" + worker_id)
        self.client.hset(key, mapping={
            "worker_id": worker_id,
            "hostname": hostname or socket.gethostname(),
            "pid": str(pid or os.getpid()),
            "capabilities": ",".join(sorted(set(capabilities or []))),
            "capacity": str(max(1, int(capacity))),
            "status": "starting",
            "current_job_id": "",
            "jobs_completed": "0",
            "jobs_failed": "0",
            "started_at": now,
            "heartbeat_at": now,
            "stopped_at": "",
            "stop_requested": "0",
            "last_error": "",
        })
        self.client.sadd(self._key("workers"), worker_id)
        return self.get_worker(worker_id)

    def get_worker(self, worker_id: str) -> dict:
        data = self.client.hgetall(self._key("worker:" + worker_id))
        if not data:
            raise RedisQueueError(f"unknown worker: {worker_id}")
        return data

    def heartbeat_worker(self, worker_id: str, *, status: str = "idle",
                         current_job_id: str | None = None) -> dict:
        status = (status or "idle").lower()
        if status not in WORKER_STATUSES:
            raise RedisQueueError(f"invalid worker status: {status}")
        key = self._key("worker:" + worker_id)
        if not self.client.exists(key):
            self.register_worker(worker_id)
        now = _utcnow()
        self.client.hset(key, mapping={
            "status": status,
            "current_job_id": current_job_id or "",
            "heartbeat_at": now,
        })
        self.client.sadd(self._key("workers"), worker_id)
        return self.get_worker(worker_id)

    def stop_worker(self, worker_id: str, *, error: str = "") -> dict:
        now = _utcnow()
        self.client.hset(self._key("worker:" + worker_id), mapping={
            "status": "stopped", "current_job_id": "", "heartbeat_at": now,
            "stopped_at": now, "stop_requested": "1", "last_error": error or "",
        })
        return self.get_worker(worker_id)

    def request_stop_worker(self, worker_id: str, *, reason: str = "scale-down") -> dict:
        key = self._key("worker:" + worker_id)
        status = self.client.hget(key, "status")
        if status in {"starting", "idle"}:
            now = _utcnow()
            self.client.hset(key, mapping={
                "status": "draining", "current_job_id": "",
                "heartbeat_at": now, "stop_requested": "1",
                "last_error": reason,
            })
        return self.get_worker(worker_id)

    def worker_should_stop(self, worker_id: str) -> bool:
        key = self._key("worker:" + worker_id)
        if not self.client.exists(key):
            return True
        return (self.client.hget(key, "stop_requested") == "1"
                or self.client.hget(key, "status") in {"draining", "stopped"})

    def record_worker_result(self, worker_id: str, *, success: bool,
                             error: str = "") -> None:
        key = self._key("worker:" + worker_id)
        field = "jobs_completed" if success else "jobs_failed"
        self.client.hincrby(key, field, 1)
        self.client.hset(key, mapping={"heartbeat_at": _utcnow(),
                                       "last_error": error or ""})

    def _all_workers(self) -> list[dict]:
        ids = self.client.smembers(self._key("workers"))
        workers = []
        for worker_id in ids:
            data = self.client.hgetall(self._key("worker:" + worker_id))
            if data:
                workers.append(data)
        return workers

    def active_workers(self, *, stale_after_seconds: float = 600.0) -> list[dict]:
        cutoff = _utcnow_from(-abs(stale_after_seconds))
        return [worker for worker in self._all_workers()
                if worker.get("status") in {"starting", "idle", "busy"}
                and (worker.get("heartbeat_at") or "") >= cutoff]

    def stale_workers(self, *, stale_after_seconds: float = 600.0) -> list[dict]:
        cutoff = _utcnow_from(-abs(stale_after_seconds))
        return [worker for worker in self._all_workers()
                if worker.get("status") in {"starting", "idle", "busy"}
                and (worker.get("heartbeat_at") or "") < cutoff]

    # -- metrics ----------------------------------------------------------
    def job_metrics(self, *, window_seconds: float = 60.0) -> dict:
        window_seconds = max(1.0, float(window_seconds))
        cutoff = time.time() - window_seconds
        ids = self.client.zrangebyscore(self._key("finished"), cutoff, "+inf")
        jobs = [self._job(job_id) for job_id in ids if self.client.exists(self._job_key(job_id))]
        completed = sum(1 for job in jobs if job.get("status") == "completed")
        failed = sum(1 for job in jobs if job.get("status") == "failed")

        def seconds(first: str, second: str) -> float | None:
            try:
                a = datetime.fromisoformat(first.replace("Z", "+00:00"))
                b = datetime.fromisoformat(second.replace("Z", "+00:00"))
                return max(0.0, (b - a).total_seconds())
            except (ValueError, TypeError, AttributeError):
                return None

        def percentile(values: list[float], ratio: float) -> float:
            if not values:
                return 0.0
            ordered = sorted(values)
            index = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * ratio))))
            return round(float(ordered[index]), 3)

        waits = [value for job in jobs if job.get("created_at") and job.get("started_at")
                 for value in [seconds(job["created_at"], job["started_at"])]
                 if value is not None]
        executions = [value for job in jobs if job.get("started_at") and job.get("finished_at")
                      for value in [seconds(job["started_at"], job["finished_at"])]
                      if value is not None]
        finished_total = completed + failed
        oldest = self.client.zrange(self._key("queued_time"), 0, 0, withscores=True)
        age = max(0.0, time.time() - oldest[0][1]) if oldest else 0.0
        return {
            "window_seconds": window_seconds,
            "completed": completed,
            "failed": failed,
            "throughput_per_minute": round(completed * 60.0 / window_seconds, 3),
            "latency_p50_seconds": percentile(waits, 0.5),
            "latency_p95_seconds": percentile(waits, 0.95),
            "execution_p50_seconds": percentile(executions, 0.5),
            "failure_rate": round(failed / finished_total, 4) if finished_total else 0.0,
            "oldest_queued_seconds": round(age, 3),
        }

    def record_metrics(self, controller_id: str, *, queued: int, active: int,
                       pending: int, desired: int, spawned: int,
                       recovered: int, cooldown_remaining: float,
                       completed: int = 0, throughput_per_minute: float = 0.0,
                       latency_p50_seconds: float = 0.0,
                       latency_p95_seconds: float = 0.0,
                       execution_p50_seconds: float = 0.0,
                       failure_rate: float = 0.0, slo_status: str = "idle",
                       drained: int = 0, error: str = "") -> dict:
        record = {
            "schema": SCHEMA, "controller_id": controller_id,
            "recorded_at": _utcnow(), "queued": int(queued),
            "active": int(active), "pending": int(pending),
            "desired": int(desired), "spawned": int(spawned),
            "recovered": int(recovered),
            "cooldown_remaining": float(cooldown_remaining),
            "completed": int(completed),
            "throughput_per_minute": float(throughput_per_minute),
            "latency_p50_seconds": float(latency_p50_seconds),
            "latency_p95_seconds": float(latency_p95_seconds),
            "execution_p50_seconds": float(execution_p50_seconds),
            "failure_rate": float(failure_rate),
            "slo_status": slo_status or "idle", "drained": int(drained),
            "error": error or "",
        }
        key = self._key("metrics:" + controller_id)
        pipe = self.client.pipeline()
        pipe.lpush(key, json.dumps(record))
        pipe.ltrim(key, 0, 99)
        pipe.execute()
        return record

    def latest_metrics(self, controller_id: str | None = None) -> dict | None:
        if controller_id:
            value = self.client.lindex(self._key("metrics:" + controller_id), 0)
        else:
            keys = self.client.keys(self._key("metrics:*"))
            values = [self.client.lindex(key, 0) for key in keys]
            values = [value for value in values if value]
            value = values[0] if values else None
        return json.loads(value) if value else None

    def metrics_history(self, controller_id: str | None = None,
                        limit: int = 50) -> list[dict]:
        if controller_id:
            values = self.client.lrange(self._key("metrics:" + controller_id), 0, max(0, int(limit) - 1))
        else:
            values = []
            for key in self.client.keys(self._key("metrics:*")):
                values.extend(self.client.lrange(key, 0, max(0, int(limit) - 1)))
        return [json.loads(value) for value in values]

    def scheduler_status(self, *, starvation_seconds: float = 60.0) -> dict:
        now = time.time()
        threshold = max(1.0, float(starvation_seconds))

        def capabilities(job: dict) -> list[str]:
            value = (job.get("capabilities") or "").strip()
            return [item for item in value.split(",") if item] or ["any"]

        def age(value: str) -> float:
            try:
                created = datetime.fromisoformat(value.replace("Z", "+00:00"))
                return max(0.0, (datetime.now(timezone.utc) - created).total_seconds())
            except (ValueError, TypeError, AttributeError):
                return 0.0

        workers = self._all_workers()
        leased_ids = self.client.zrange(self._key("leases"), 0, -1)
        leased = [self._job(job_id) for job_id in leased_ids
                  if self.client.exists(self._job_key(job_id))]
        active_by_worker: dict[str, int] = {}
        for job in leased:
            owner = job.get("lease_owner") or ""
            active_by_worker[owner] = active_by_worker.get(owner, 0) + 1
        queued_ids = self.client.zrange(self._key("ready"), 0, -1)
        queued = [self._job(job_id) for job_id in queued_ids
                  if self.client.exists(self._job_key(job_id))]
        queued_by_capability: dict[str, int] = {}
        starving = []
        waits = []
        for job in queued:
            wait = age(job.get("created_at") or "")
            waits.append(wait)
            for cap in capabilities(job):
                queued_by_capability[cap] = queued_by_capability.get(cap, 0) + 1
            if wait >= threshold:
                starving.append({"job_id": job.get("job_id"),
                                 "capabilities": capabilities(job),
                                 "wait_seconds": round(wait, 3)})
        capacity_by_capability: dict[str, int] = {}
        worker_rows = []
        total_capacity = 0
        active_capacity = 0
        for worker in workers:
            caps = [item for item in (worker.get("capabilities") or "").split(",") if item]
            capacity = max(1, int(worker.get("capacity") or 1))
            active = active_by_worker.get(worker.get("worker_id") or "", 0)
            total_capacity += capacity
            if worker.get("status") in {"starting", "idle", "busy"}:
                active_capacity += capacity
            worker_rows.append({
                "worker_id": worker.get("worker_id"),
                "hostname": worker.get("hostname"),
                "capabilities": caps or ["any"],
                "capacity": capacity,
                "active": active,
                "status": worker.get("status"),
            })
            if worker.get("status") in {"starting", "idle", "busy"}:
                for cap in (caps or ["any"]):
                    capacity_by_capability[cap] = capacity_by_capability.get(cap, 0) + capacity
        finished_ids = self.client.zrange(self._key("finished"), 0, -1)
        served_by_capability: dict[str, int] = {}
        for job_id in finished_ids:
            if not self.client.exists(self._job_key(job_id)):
                continue
            job = self._job(job_id)
            if job.get("status") != "completed":
                continue
            for cap in capabilities(job):
                served_by_capability[cap] = served_by_capability.get(cap, 0) + 1
        caps_union = set(queued_by_capability) | set(capacity_by_capability) | set(served_by_capability)
        served_values = [served_by_capability.get(cap, 0) for cap in caps_union]
        fairness_ratio = 1.0
        if len(served_values) > 1 and max(served_values) > 0:
            fairness_ratio = round(min(served_values) / max(served_values), 4)
        active = len(leased)
        status = "starving" if starving else "under_capacity" if queued and active < total_capacity else "busy" if active else "idle"
        return {
            "schema": "cinti-dex.harness-scheduler/1",
            "status": status,
            "capacity": total_capacity,
            "active_capacity": active_capacity,
            "active": active,
            "queued": len(queued),
            "utilization": round(active / active_capacity, 4) if active_capacity else 0.0,
            "oldest_wait_seconds": round(max(waits), 3) if waits else 0.0,
            "starvation_threshold_seconds": threshold,
            "starvation_count": len(starving),
            "starving_jobs": starving,
            "queued_by_capability": queued_by_capability,
            "capacity_by_capability": capacity_by_capability,
            "served_by_capability": served_by_capability,
            "fairness_ratio": fairness_ratio,
            "workers": worker_rows,
            "updated_at": _utcnow(),
        }

    def stats(self) -> dict:
        counts = {status: self.client.scard(self._status_set(status))
                  for status in sorted(JOB_STATUSES)}
        worker_counts = {status: 0 for status in sorted(WORKER_STATUSES)}
        for worker in self._all_workers():
            status = worker.get("status", "stopped")
            worker_counts[status] = worker_counts.get(status, 0) + 1
        oldest = self.client.zrange(self._key("queued_time"), 0, 0, withscores=True)
        age = max(0.0, time.time() - oldest[0][1]) if oldest else 0.0
        return {
            "schema": SCHEMA,
            "jobs": counts,
            "workers": worker_counts,
            "active_workers": len(self.active_workers()),
            "queue_depth": counts.get("queued", 0),
            "oldest_queued_seconds": round(age, 2),
            "connection": self.connection_info(),
            "updated_at": _utcnow(),
        }


def _utcnow_from(seconds: float) -> str:
    return (datetime.now(timezone.utc) + timedelta(seconds=seconds)).isoformat().replace(
        "+00:00", "Z"
    )


def create_queue(db_path=None) -> object:
    backend = os.environ.get("DEX_QUEUE_BACKEND", "sqlite").strip().lower()
    if backend == "redis":
        return RedisQueue()
    from harness_queue import HarnessQueue
    return HarnessQueue(db_path)