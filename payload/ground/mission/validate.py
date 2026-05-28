"""Preflight validator for mission.yaml.

Runs the same schema validation as the airborne loader, plus a few
sanity checks the airborne side cannot do:
- estimate I/Q storage required vs. SSD free space (operator-supplied)
- warn on overlapping SDR sweep ranges
- warn if two taps target the same /dev device
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from payload.airborne.payloadd import config


def _estimate_iq_bytes(mission: config.Mission) -> int:
    total = 0
    for step in mission.sdr.plan:
        if isinstance(step, config.IqCaptureStep):
            # complex int8 = 2 bytes/sample
            total += int(step.sample_rate * step.duration_s * 2)
    return total


def _check_overlapping_devices(mission: config.Mission) -> list[str]:
    seen: dict[str, str] = {}
    out: list[str] = []
    for tap in mission.uart_taps:
        if tap.device in seen:
            out.append(f"device {tap.device} used by both '{seen[tap.device]}' and '{tap.name}'")
        else:
            seen[tap.device] = tap.name
    return out


def _check_sweep_overlap(mission: config.Mission) -> list[str]:
    sweeps = [s for s in mission.sdr.plan if isinstance(s, config.SweepStep)]
    out: list[str] = []
    for i, a in enumerate(sweeps):
        for b in sweeps[i + 1 :]:
            if not (a.stop_hz <= b.start_hz or b.stop_hz <= a.start_hz):
                out.append(f"sweep ranges overlap: {a.start_hz}-{a.stop_hz} vs {b.start_hz}-{b.stop_hz}")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate a mission.yaml file")
    parser.add_argument("mission", type=Path)
    parser.add_argument("--free-gb", type=float, default=None, help="known free space on target SSD")
    args = parser.parse_args(argv)

    try:
        m = config.load(args.mission)
    except Exception as e:
        print(f"INVALID: {e}", file=sys.stderr)
        return 2

    warnings = []
    warnings += _check_overlapping_devices(m)
    warnings += _check_sweep_overlap(m)

    iq_bytes = _estimate_iq_bytes(m)
    iq_gb = iq_bytes / 1e9
    if args.free_gb is not None and iq_gb > args.free_gb:
        warnings.append(f"I/Q plan needs ~{iq_gb:.1f} GB but only {args.free_gb:.1f} GB free")

    print(f"OK  mission_id={m.mission.id}")
    print(f"    uart_taps={len(m.uart_taps)} sdr_steps={len(m.sdr.plan)} iq_estimate={iq_gb:.2f} GB")
    for w in warnings:
        print(f"WARN {w}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
