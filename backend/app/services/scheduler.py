"""The Scheduler actor: starts the Policy Agent's daily monitoring cycle (UC P01 trigger)."""

from __future__ import annotations

import asyncio
import logging

from .store import store

log = logging.getLogger("scheduler")


async def policy_cycle_loop(policy_agent, interval_s: int) -> None:
    while True:
        for business_id in list(store.profiles):
            try:
                cycle = await policy_agent.run_cycle(business_id)
                log.info("policy cycle %s for %s: %d new change(s), %d warning(s)",
                         cycle.cycle_id, business_id, len(cycle.new_changes), len(cycle.warnings))
            except Exception:  # one business failing must not stop the others
                log.exception("policy cycle failed for %s", business_id)
        if interval_s <= 0:
            return
        await asyncio.sleep(interval_s)
