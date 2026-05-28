"""Airborne payload entrypoint.

  $ payloadd /boot/firmware/mission.yaml

The default `payloadd.service` unit (see ops/systemd/) invokes this at
boot. Once started, the daemon reads the mission file once and never
re-reads it — there is no live control channel by design.
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import signal
import sys
from pathlib import Path

from . import config
from .services import gps_tap, rf_power, sdr_capture, uart_tap
from .storage.layout import free_gb, open_session

log = logging.getLogger("payloadd")


async def _run(mission_path: Path) -> int:
    mission = config.load(mission_path)
    base = mission.storage.base_dir
    if free_gb(base) < mission.storage.min_free_gb:
        log.error("not enough free space at %s", base)
        return 2

    session = open_session(base, mission.mission.id, mission_path)
    log.info("session: %s", session.root)

    tasks: list[asyncio.Task] = []
    for tap in mission.uart_taps:
        target = gps_tap.run if tap.protocol.value == "nmea_ubx" else uart_tap.run
        tasks.append(asyncio.create_task(target(tap, session.taps_dir()), name=f"tap:{tap.name}"))
    if mission.rf_power.enabled:
        tasks.append(asyncio.create_task(rf_power.run(mission.rf_power, session.root), name="rf_power"))
    if mission.sdr.enabled:
        tasks.append(asyncio.create_task(sdr_capture.run(mission.sdr, session.sdr_dir()), name="sdr"))

    session.update_manifest(status="capturing", services=[t.get_name() for t in tasks])

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)

    stop_task = asyncio.create_task(stop.wait(), name="stop")
    done, _ = await asyncio.wait({*tasks, stop_task}, return_when=asyncio.FIRST_COMPLETED)

    for t in tasks:
        t.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)

    session.update_manifest(status="stopped")
    failures = [t for t in done if t is not stop_task and t.exception()]
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mission", type=Path)
    parser.add_argument("-v", "--verbose", action="count", default=0)
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    return asyncio.run(_run(args.mission))


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
