"""Monotonic + GPS UTC time source.

The monotonic stream is always available. GPS UTC is populated once the
GPS service reports a valid fix (filled in by `gps_tap` as it parses
ZDA / RMC sentences). Until then, callers see `t_gps_ns is None`.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from threading import Lock


@dataclass(frozen=True)
class Stamp:
    t_mono_ns: int
    t_gps_ns: int | None


class Clock:
    def __init__(self) -> None:
        self._lock = Lock()
        # Offset = (gps_utc_ns at sample) - (monotonic_ns at sample).
        self._gps_offset_ns: int | None = None

    def update_gps_anchor(self, mono_ns: int, gps_utc_ns: int) -> None:
        with self._lock:
            self._gps_offset_ns = gps_utc_ns - mono_ns

    def now(self) -> Stamp:
        mono = time.monotonic_ns()
        offset = self._gps_offset_ns
        return Stamp(mono, mono + offset if offset is not None else None)


_GLOBAL = Clock()


def global_clock() -> Clock:
    return _GLOBAL
