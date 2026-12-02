"""Admin routes for the crowd simulator: personas, launch, stop, results."""

import json
import statistics
import uuid

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin, utcnow
from app.db import get_session
from app.domain.sale import get_current_sale
from app.models import Booking, Sale, Seat, User
from app.redis_client import get_redis
from app.sim.crowd import JOBS_KEY, STOP_KEY, CrowdRequest, get_status, set_status
from app.sim.personas import BY_KEY, PERSONAS, REAL_BUYERS, persona_of

router = APIRouter(prefix="/api/admin/crowd", dependencies=[Depends(require_admin)])

ACTIVE = ("queued", "running")


@router.get("/personas")
async def personas() -> list[dict]:
    return [p.public() for p in PERSONAS]


@router.post("")
async def launch(
    req: CrowdRequest,
    session: AsyncSession = Depends(get_session),
    redis: aioredis.Redis = Depends(get_redis),
) -> dict:
    sale = await get_current_sale(session)
    if sale is None or sale.status != "running":
        raise HTTPException(409, "start a sale first")
    if (await get_status(redis)).get("state") in ACTIVE:
        raise HTTPException(409, "a crowd is already running")
    job_id = uuid.uuid4().hex[:8]
    status = {
        "state": "queued",
        "job_id": job_id,
        "sale_id": sale.id,
        "total": sum(req.counts.values()),
        "launched": 0,
        "finished": 0,
        "arrival": req.arrival,
        "spread_s": req.spread_s,
        "counts": req.counts,
        "queued_at": utcnow().isoformat(),
    }
    await set_status(redis, status)
    await redis.delete(STOP_KEY)
    await redis.rpush(JOBS_KEY, json.dumps({"job_id": job_id, "request": req.model_dump()}))
    return status


@router.post("/stop")
async def stop(redis: aioredis.Redis = Depends(get_redis)) -> dict:
    status = await get_status(redis)
    if status.get("state") == "queued":
        await redis.delete(JOBS_KEY)
        status["state"] = "stopped"
        await set_status(redis, status)
    elif status.get("state") == "running":
        await redis.set(STOP_KEY, "1", ex=120)
    return status


@router.get("")
async def crowd(
    session: AsyncSession = Depends(get_session),
    redis: aioredis.Redis = Depends(get_redis),
) -> dict:
    sale = await get_current_sale(session)
    return {
        "status": await get_status(redis),
        "results": await crowd_results(session, sale) if sale else None,
    }


def _outcome(state: str, reason: str | None, section: str | None) -> str:
    if state == "booked":
        return f"booked:{section}"
    if state in ("left", "rejected"):
        return reason or state
    return "in_progress"  # waiting, offered or browsing


async def crowd_results(session: AsyncSession, sale: Sale) -> dict:
    """Who got what, per persona: outcomes, ticket types, waits, place in the queue."""
    rows = (
        await session.execute(
            select(
                User.name,
                User.state,
                User.reason,
                User.joined_at,
                User.queue_seq,
                Seat.section,
                Booking.created_at,
            )
            .select_from(User)
            .outerjoin(Booking, Booking.user_id == User.id)
            .outerjoin(Seat, Seat.id == Booking.seat_id)
            .where(User.sale_id == sale.id)
            .order_by(User.queue_seq.nulls_last(), User.joined_at)
        )
    ).all()

    groups: dict[str, dict] = {}
    waits: dict[str, list[float]] = {}
    points = []
    for pos, (name, state, reason, joined, _seq, section, booked_at) in enumerate(rows, start=1):
        key = persona_of(name)
        outcome = _outcome(state, reason, section)
        g = groups.setdefault(key, {"key": key, "users": 0, "outcomes": {}})
        g["users"] += 1
        g["outcomes"][outcome] = g["outcomes"].get(outcome, 0) + 1
        if booked_at is not None:
            waits.setdefault(key, []).append((booked_at - joined).total_seconds())
        points.append({"pos": pos, "persona": key, "outcome": outcome})

    order = [p.key for p in PERSONAS] + [REAL_BUYERS]
    out = []
    for key in order:
        if key not in groups:
            continue
        g = groups[key]
        w = waits.get(key, [])
        g["label"] = BY_KEY[key].label if key in BY_KEY else REAL_BUYERS
        g["wants"] = BY_KEY[key].wants if key in BY_KEY else None
        g["booked"] = sum(n for o, n in g["outcomes"].items() if o.startswith("booked:"))
        g["wait_p50"] = statistics.median(w) if w else None
        out.append(g)
    return {"sale_id": sale.id, "mode": sale.mode, "groups": out, "points": points}
