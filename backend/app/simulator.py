"""Crowd simulator service: ``python -m app.simulator``.

Waits for crowd jobs queued by the admin dashboard and runs them one at a time
against the API (``SIM_TARGET_URL``). Kept out of the API and the worker so the
simulated load never competes with the tick loop for the same event loop.
"""

import asyncio
import json
import logging

from app.config import get_settings
from app.redis_client import get_redis
from app.sim.crowd import JOBS_KEY, STOP_KEY, CrowdRequest, get_status, run_crowd, set_status

log = logging.getLogger("simulator")


async def _run() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    redis = get_redis()
    target = get_settings().sim_target_url
    status = await get_status(redis)
    if status.get("state") in ("queued", "running"):
        # left over from a previous container: nobody is running that job any more
        status["state"] = "interrupted"
        await set_status(redis, status)
    logging.getLogger("httpx").setLevel(logging.WARNING)  # one line per request is too noisy
    log.info("simulator ready, target %s", target)
    while True:
        try:
            item = await redis.blpop([JOBS_KEY], timeout=5)
            if item is None:
                continue
            job = json.loads(item[1])
            await redis.delete(STOP_KEY)
            await run_crowd(redis, CrowdRequest.model_validate(job["request"]), target, job["job_id"])
        except Exception:
            log.exception("crowd job failed")
            status = await get_status(redis)
            status["state"] = "failed"
            await set_status(redis, status)


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
