"""SDR mission-plan executor.

Walks the SDR plan in order. For each step:
- `iq_capture`: shells out to `hackrf_transfer` / `rtl_sdr` to record
  raw I/Q into a SigMF-compatible pair of files.
- `sweep`: shells out to `hackrf_sweep` / `rtl_power` and stores the
  resulting power-vs-frequency CSV converted to Parquet on landing.

Shelling out keeps the airborne side robust: if the SDR tool segfaults,
the daemon just logs the exit code and moves to the next step.
"""
from __future__ import annotations

import asyncio
import json
import logging
import shutil
from pathlib import Path

from ..config import IqCaptureStep, Sdr, SweepStep

log = logging.getLogger(__name__)


async def _run_iq_hackrf(step: IqCaptureStep, out_base: Path) -> None:
    data_path = out_base.with_suffix(".sigmf-data")
    meta_path = out_base.with_suffix(".sigmf-meta")
    cmd = [
        "hackrf_transfer",
        "-r", str(data_path),
        "-f", str(step.center_hz),
        "-s", str(step.sample_rate),
        "-b", str(step.bandwidth),
        "-l", str(step.lna_gain),
        "-g", str(step.vga_gain),
        "-n", str(int(step.sample_rate * step.duration_s)),
    ]
    log.info("iq_capture: %s", " ".join(cmd))
    proc = await asyncio.create_subprocess_exec(*cmd)
    rc = await proc.wait()
    meta_path.write_text(json.dumps({
        "global": {
            "core:datatype": "ci8",
            "core:sample_rate": step.sample_rate,
            "core:hw": "HackRF One",
        },
        "captures": [{
            "core:sample_start": 0,
            "core:frequency": step.center_hz,
        }],
        "annotations": [],
        "exit_code": rc,
    }, indent=2))


async def _run_sweep_hackrf(step: SweepStep, out_base: Path) -> None:
    csv_path = out_base.with_suffix(".sweep.csv")
    cmd = [
        "hackrf_sweep",
        "-f", f"{step.start_hz // 1_000_000}:{step.stop_hz // 1_000_000}",
        "-w", str(step.step_hz),
        "-N", str(step.passes),
        "-r", str(csv_path),
    ]
    log.info("sweep: %s", " ".join(cmd))
    proc = await asyncio.create_subprocess_exec(*cmd)
    await proc.wait()


async def run(cfg: Sdr, out_dir: Path) -> None:
    if not cfg.enabled or not cfg.plan:
        return
    if cfg.driver == "hackrf" and not shutil.which("hackrf_transfer"):
        log.warning("hackrf_transfer not on PATH; SDR plan will be skipped")
        return

    for idx, step in enumerate(cfg.plan):
        base = out_dir / f"{idx:03d}"
        if isinstance(step, IqCaptureStep) and cfg.driver == "hackrf":
            await _run_iq_hackrf(step, base)
        elif isinstance(step, SweepStep) and cfg.driver == "hackrf":
            await _run_sweep_hackrf(step, base)
        else:
            log.warning("driver %s for %s not yet wired", cfg.driver, type(step).__name__)
