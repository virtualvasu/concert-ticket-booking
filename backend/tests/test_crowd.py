import json
import random
from collections import Counter

import pytest

from app.api.deps import get_gateway
from app.domain.dispatcher import run_tick
from app.main import app
from app.sim.crowd import JOBS_KEY, STATUS_KEY, CrowdRequest, arrival_offsets, build_roster
from app.sim.personas import BY_KEY, PERSONAS, REAL_BUYERS, persona_of
from fakes import FakeGateway
from test_admin_api import ADMIN, _create_and_start, _now


@pytest.mark.parametrize("kind", ["rush", "waves", "trickle"])
def test_arrival_offsets_are_sorted_and_within_spread(kind):
    times = arrival_offsets(kind, 200, 20, random.Random(1))
    assert len(times) == 200
    assert times == sorted(times)
    assert 0 <= times[0] and times[-1] <= 20


def test_waves_come_in_three_bursts():
    times = arrival_offsets("waves", 100, 40, random.Random(1))
    assert sum(t < 3 for t in times) == 50
    assert sum(16 <= t < 19 for t in times) == 30
    assert sum(30 <= t < 33 for t in times) == 20


def test_roster_has_every_buyer_and_mixes_personas():
    req = CrowdRequest(counts={"vip_fan": 30, "budget_fan": 30, "slow_payer": 0}, spread_s=10)
    roster = build_roster(req, random.Random(3))
    assert Counter(p.key for _, p, _ in roster) == {"vip_fan": 30, "budget_fan": 30}
    first_half = {p.key for _, p, _ in roster[:30]}
    assert first_half == {"vip_fan", "budget_fan"}  # shuffled, not one persona after the other
    assert [t for t, _, _ in roster] == sorted(t for t, _, _ in roster)


def test_persona_of_maps_names_back():
    for p in PERSONAS:
        assert persona_of(f"{p.label} #12") == p.key
    assert persona_of("Vasu") == REAL_BUYERS
    assert persona_of("Someone #3") == REAL_BUYERS


@pytest.mark.parametrize(
    "counts", [{"nobody": 3}, {"vip_fan": -1, "early_bird": 2}, {"vip_fan": 0}, {"vip_fan": 5000}]
)
def test_bad_crowd_requests_are_rejected(counts):
    with pytest.raises(ValueError):
        CrowdRequest(counts=counts)


async def test_crowd_routes_need_admin_token(client):
    assert (await client.get("/api/admin/crowd/personas")).status_code == 401
    assert (await client.post("/api/admin/crowd", json={"counts": {"vip_fan": 1}})).status_code == 401


async def test_personas_listed(client):
    r = await client.get("/api/admin/crowd/personas", headers=ADMIN)
    assert [p["key"] for p in r.json()] == [p.key for p in PERSONAS]


async def test_launch_needs_running_sale(client):
    r = await client.post("/api/admin/crowd", json={"counts": {"vip_fan": 5}}, headers=ADMIN)
    assert r.status_code == 409


async def test_launch_queues_one_job_at_a_time_and_stop_cancels_it(client, redis):
    await _create_and_start(client)
    body = {"counts": {"vip_fan": 5, "budget_fan": 3}, "arrival": "waves", "spread_s": 12}
    r = await client.post("/api/admin/crowd", json=body, headers=ADMIN)
    assert r.status_code == 200, r.text
    assert r.json()["state"] == "queued" and r.json()["total"] == 8
    job = json.loads((await redis.lrange(JOBS_KEY, 0, -1))[0])
    assert job["request"]["counts"] == body["counts"]

    again = await client.post("/api/admin/crowd", json=body, headers=ADMIN)
    assert again.status_code == 409

    r = await client.post("/api/admin/crowd/stop", headers=ADMIN)
    assert r.json()["state"] == "stopped"
    assert await redis.llen(JOBS_KEY) == 0
    assert json.loads(await redis.get(STATUS_KEY))["state"] == "stopped"


async def test_results_group_buyers_by_persona(client, session, redis):
    gateway = FakeGateway()
    app.dependency_overrides[get_gateway] = lambda: gateway
    sale_id = await _create_and_start(client, seats_per_tick=2)
    vip = BY_KEY["vip_fan"].label
    ids = []
    for name in [f"{vip} #1", f"{vip} #2", "Vasu", f"{vip} #3"]:
        ids.append((await client.post("/api/queue/join", json={"name": name})).json()["user_id"])
    await run_tick(session, redis, _now())  # releases 2 seats, offers them to the first two

    h = {"X-User-Id": ids[0]}
    offer = (await client.get("/api/me", headers=h)).json()["offer"]
    r = await client.post(
        "/api/pay", json={"hold_id": offer["hold_id"], "idempotency_key": "k", "force": "success"}, headers=h
    )
    assert r.json()["status"] == "confirmed"

    res = (await client.get("/api/admin/crowd", headers=ADMIN)).json()["results"]
    assert res["sale_id"] == sale_id
    groups = {g["key"]: g for g in res["groups"]}
    assert groups["vip_fan"]["users"] == 3
    assert groups["vip_fan"]["booked"] == 1
    assert groups["vip_fan"]["outcomes"] == {"booked:GA": 1, "in_progress": 2}
    assert groups[REAL_BUYERS]["users"] == 1
    assert [p["persona"] for p in res["points"]] == ["vip_fan", "vip_fan", REAL_BUYERS, "vip_fan"]
    assert [p["pos"] for p in res["points"]] == [1, 2, 3, 4]
