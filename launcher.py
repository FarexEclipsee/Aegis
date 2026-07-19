"""Cluster launcher for horizontal scaling.

For a single small/medium bot, just run `python bot.py` directly — it
shards internally via AutoShardedBot.

Once you're running enough guilds that one process can't comfortably
hold every shard, use this launcher instead. It splits TOTAL_SHARDS
across CLUSTER_COUNT worker processes, launches each as a subprocess
of bot.py with its own SHARD_COUNT/SHARD_IDS, and restarts any cluster
that crashes (with backoff) so one bad exception doesn't take down
your whole fleet.

Usage:
    TOTAL_SHARDS=8 CLUSTER_COUNT=4 python launcher.py

Each of the 4 clusters here would own 2 shards. If you only set
TOTAL_SHARDS (no CLUSTER_COUNT), it defaults to one cluster per shard.
"""
from __future__ import annotations

import asyncio
import os
import signal
import sys

from utils.logger import setup_logging

log = setup_logging(os.getenv("LOG_LEVEL", "INFO"), process_name="launcher")

TOTAL_SHARDS = int(os.getenv("TOTAL_SHARDS", "1"))
CLUSTER_COUNT = int(os.getenv("CLUSTER_COUNT", str(TOTAL_SHARDS)))
MAX_RESTART_BACKOFF = 60


def _shard_slices(total_shards: int, cluster_count: int) -> list[list[int]]:
    """Split shard ids as evenly as possible across clusters."""
    shard_ids = list(range(total_shards))
    slices: list[list[int]] = [[] for _ in range(cluster_count)]
    for i, shard_id in enumerate(shard_ids):
        slices[i % cluster_count].append(shard_id)
    return [s for s in slices if s]


async def _run_cluster(cluster_id: int, shard_ids: list[int]) -> None:
    env = os.environ.copy()
    env["SHARD_COUNT"] = str(TOTAL_SHARDS)
    env["SHARD_IDS"] = ",".join(str(s) for s in shard_ids)

    backoff = 5
    while True:
        log.info("[cluster %d] starting with shards %s", cluster_id, shard_ids)
        process = await asyncio.create_subprocess_exec(sys.executable, "bot.py", env=env)
        return_code = await process.wait()

        if return_code == 0:
            log.info("[cluster %d] exited cleanly, not restarting.", cluster_id)
            return

        log.warning("[cluster %d] crashed (exit %s) — restarting in %ds", cluster_id, return_code, backoff)
        await asyncio.sleep(backoff)
        backoff = min(backoff * 2, MAX_RESTART_BACKOFF)


async def main() -> None:
    slices = _shard_slices(TOTAL_SHARDS, CLUSTER_COUNT)
    log.info("Launching %d cluster(s) covering %d total shard(s).", len(slices), TOTAL_SHARDS)

    tasks = [asyncio.create_task(_run_cluster(i, shards)) for i, shards in enumerate(slices)]

    loop = asyncio.get_running_loop()
    stop = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:
            pass  # Windows

    await stop.wait()
    log.info("Shutdown signal received — stopping all clusters.")
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


if __name__ == "__main__":
    if TOTAL_SHARDS <= 1:
        log.info("TOTAL_SHARDS is 1 — just run `python bot.py` directly instead of the launcher.")
    asyncio.run(main())
