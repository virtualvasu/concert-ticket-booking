"""Crowd simulator: launches persona-driven buyers against the real API.

The admin dashboard queues a job in Redis; the ``simulator`` service
(``python -m app.simulator``) picks it up and runs it with :func:`run_crowd`.
Simulated buyers use the same HTTP endpoints as the buyer page, so they go
through the queue, the bucket, holds and the payment gateway like anyone else.
"""

import asyncio
import json
import logging
import random
import time
import uuid
from datetime import datetime, timezone
from typing import Literal

import httpx
from pydantic import BaseModel, Field, field_validator
from redis.asyncio import Redis

from app.sim.personas import BY_KEY, Persona

log = logging.getLogger("crowd")

JOBS_KEY = "crowd:jobs"
STATUS_KEY = "crowd:status"
STOP_KEY = "crowd:stop"

MAX_USERS = 3000
MAX_RUN_S = 900  # hard cap on one crowd run
TERMINAL = {"booked", "left", "rejected"}

Arrival = Literal["rush", "waves", "trickle"]


class CrowdRequest(BaseModel):
    counts: dict[str, int]  # persona key -> number of buyers
    arrival: Arrival = "rush"
    spread_s: float = Field(default=5, ge=0.5, le=300)
    seed: int | None = None

    @field_validator("counts")
    @classmethod
    def _check_counts(cls, counts: dict[str, int]) -> dict[str, int]:
        unknown = set(counts) - set(BY_KEY)
        if unknown:
            raise ValueError(f"unknown persona(s): {', '.join(sorted(unknown))}")
        if any(n < 0 for n in counts.values()):
            raise ValueError("counts must be >= 0")
        total = sum(counts.values())
        if not 1 <= total <= MAX_USERS:
            raise ValueError(f"total buyers must be between 1 and {MAX_USERS}")
        return counts


def arrival_offsets(arrival: Arrival, n: int, spread_s: float, rng: random.Random) -> list[float]:
    """Sorted arrival offsets (seconds after launch), one per buyer.

    rush: everyone within ``spread_s``. waves: three bursts (50 %, 30 %, 20 %)
    at 0, 0.4 and 0.75 of ``spread_s``, each about 3 s wide. trickle: an even
    stream over ``spread_s``.
    """
    if arrival == "rush":
        times = [rng.uniform(0, spread_s) for _ in range(n)]
    elif arrival == "trickle":
        times = [spread_s * (i + rng.random()) / n for i in range(n)]
    else:
        first = round(n * 0.5)
        second = round(n * 0.3)
        sizes = [(0.0, first), (0.4, second), (0.75, n - first - second)]
        width = min(3.0, spread_s / 4)
        times = [
            rng.uniform(at * spread_s, at * spread_s + width) for at, size in sizes for _ in range(size)
        ]
    return sorted(times)


def build_roster(req: CrowdRequest, rng: random.Random) -> list[tuple[float, Persona, int]]:
    """(arrival offset, persona, number within persona) for every buyer, by arrival.

    Personas are shuffled together so every kind of buyer arrives throughout the run.
    """
    people = [(BY_KEY[key], i + 1) for key, n in req.counts.items() for i in range(n)]
    rng.shuffle(people)
    times = arrival_offsets(req.arrival, len(people), req.spread_s, rng)
    return [(t, persona, num) for t, (persona, num) in zip(times, people)]


async def get_status(redis: Redis) -> dict:
    raw = await redis.get(STATUS_KEY)
    return json.loads(raw) if raw else {"state": "idle"}


async def set_status(redis: Redis, status: dict) -> None:
    await redis.set(STATUS_KEY, json.dumps(status))


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class _Buyer:
    """One simulated buyer driven by a persona."""

    def __init__(self, client: httpx.AsyncClient, persona: Persona, num: int, wants: str | None, rng: random.Random, baseline: bool):
        self.client = client
        self.persona = persona
        self.name = f"{persona.label} #{num}"
        self.wants = wants
        self.rng = rng
        self.baseline = baseline

    async def _req(self, method: str, path: str, **kw) -> httpx.Response | None:
        try:
            return await self.client.request(method, path, **kw)
        except httpx.HTTPError:
            return None

    async def run(self) -> None:
        p = self.persona
        res = await self._req("POST", "/api/queue/join", json={"name": self.name, "section": self.wants})
        if res is None or res.status_code != 200:
            return
        headers = {"X-User-Id": res.json()["user_id"]}
        decided: set[int] = set()
        while True:
            me = await self._req("GET", "/api/me", headers=headers)
            if me is None or me.status_code != 200:
                await asyncio.sleep(p.poll_seconds)
                continue
            info = me.json()
            if info["state"] in TERMINAL:
                return
            offer = info["offer"]
            if offer and offer["hold_id"] not in decided:
                decided.add(offer["hold_id"])
                if self.rng.random() >= p.abandon_prob:
                    await self._pay(headers, offer["hold_id"])
                    continue
                # walks away: the hold will expire and the seat goes to the next buyer
            elif info["state"] == "browsing" and self.baseline:
                await self._req("POST", "/api/baseline/grab", headers=headers)
            await asyncio.sleep(p.poll_seconds)

    async def _pay(self, headers: dict, hold_id: int) -> None:
        p = self.persona
        await asyncio.sleep(self.rng.uniform(*p.pay_delay_s))
        force = "fail" if p.card_declines else None
        while True:
            res = await self._req(
                "POST",
                "/api/pay",
                headers=headers,
                json={"hold_id": hold_id, "idempotency_key": str(uuid.uuid4()), "force": force},
            )
            if res is None or res.status_code != 200 or res.json()["status"] != "failed_retry":
                return
            await asyncio.sleep(self.rng.uniform(1, 2))


async def run_crowd(redis: Redis, req: CrowdRequest, base_url: str, job_id: str) -> dict:
    """Run one crowd against the API at ``base_url``; keeps STATUS_KEY up to date."""
    rng = random.Random(req.seed if req.seed is not None else time.time_ns())
    roster = build_roster(req, rng)
    status = {
        "state": "running",
        "job_id": job_id,
        "total": len(roster),
        "launched": 0,
        "finished": 0,
        "arrival": req.arrival,
        "spread_s": req.spread_s,
        "counts": req.counts,
        "started_at": _iso_now(),
    }
    limits = httpx.Limits(max_connections=1000, max_keepalive_connections=300)
    async with httpx.AsyncClient(base_url=base_url, timeout=30, limits=limits) as client:
        sale = (await client.get("/api/sale")).json()
        status["sale_id"] = sale.get("sale_id")
        if sale.get("status") != "running":
            status.update(state="failed", error="no running sale", ended_at=_iso_now())
            await set_status(redis, status)
            return status
        sections = {s["name"] for s in sale.get("sections", [])}
        baseline = sale.get("mode") == "baseline"
        await set_status(redis, status)

        launched = 0
        start = time.monotonic()

        async def one(at: float, persona: Persona, num: int) -> None:
            nonlocal launched
            await asyncio.sleep(max(0.0, start + at - time.monotonic()))
            launched += 1
            wants = persona.wants if persona.wants in sections else None
            buyer_rng = random.Random(rng.random())
            await _Buyer(client, persona, num, wants, buyer_rng, baseline).run()

        tasks = [asyncio.create_task(one(at, p, n)) for at, p, n in roster]
        state = "finished"
        while True:
            done = sum(t.done() for t in tasks)
            status.update(launched=launched, finished=done)
            await set_status(redis, status)
            if done == len(tasks):
                break
            if await redis.getdel(STOP_KEY):
                state = "stopped"
                break
            if time.monotonic() - start > MAX_RUN_S:
                state = "timed_out"
                break
            await asyncio.sleep(1)
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    status.update(state=state, launched=launched, finished=sum(t.done() for t in tasks), ended_at=_iso_now())
    await set_status(redis, status)
    log.info("crowd %s %s: %s/%s buyers", job_id, state, status["finished"], status["total"])
    return status
