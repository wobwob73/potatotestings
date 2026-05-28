"""Static RF power logger via AD8317 -> ADS1115 -> I2C.

Samples a single ADS1115 channel at the configured rate, converts mV to
dBm using the per-detector calibration, and writes one record per sample
to a binary log. Post-flight the GCS turns it into Parquet.
"""
from __future__ import annotations

import asyncio
import struct
from pathlib import Path

from ..clock import global_clock
from ..config import RfPower

# t_mono_ns (u64) | t_gps_ns (u64, 0 if no fix) | mv (f32) | dbm (f32)
_RECORD = struct.Struct("<QQff")


class _Ads1115Reader:
    """Tiny ADS1115 single-shot reader. Falls back to a synthetic reader
    if smbus2 is unavailable (e.g. on the dev workstation)."""

    def __init__(self, bus: int, addr: int, channel: int) -> None:
        self.addr = addr
        self.channel = channel
        try:
            from smbus2 import SMBus  # type: ignore

            self._bus = SMBus(bus)
            self._synthetic = False
        except (ImportError, FileNotFoundError):
            self._bus = None
            self._synthetic = True

    def read_mv(self) -> float:
        if self._synthetic:
            import math
            import time

            return 600.0 + 200.0 * math.sin(time.monotonic() / 3.0)
        # MUX = 0b100 | channel (single-ended AINx vs GND)
        mux = 0b100 | (self.channel & 0x03)
        config = (
            (1 << 15)       # OS: start single conversion
            | (mux << 12)
            | (0b001 << 9)  # PGA = ±4.096 V
            | (1 << 8)      # MODE: single-shot
            | (0b100 << 5)  # DR = 128 SPS
            | 0b00011       # comparator disabled
        )
        self._bus.write_i2c_block_data(self.addr, 0x01, [(config >> 8) & 0xFF, config & 0xFF])
        # Wait ~1/128 s for conversion.
        import time as _t
        _t.sleep(0.009)
        hi, lo = self._bus.read_i2c_block_data(self.addr, 0x00, 2)
        raw = (hi << 8) | lo
        if raw & 0x8000:
            raw -= 0x10000
        # ±4.096 V across signed 16-bit -> 0.125 mV / LSB.
        return raw * 0.125


async def run(cfg: RfPower, out_dir: Path) -> None:
    if not cfg.enabled:
        return
    reader = _Ads1115Reader(cfg.i2c_bus, cfg.i2c_addr, cfg.channel)
    period = 1.0 / cfg.sample_hz
    clk = global_clock()
    out_path = out_dir / "rf_power.bin"
    slope = cfg.detector.slope_mv_per_db
    intercept = cfg.detector.intercept_dbm

    next_t = asyncio.get_running_loop().time()
    with out_path.open("ab", buffering=0) as out:
        while True:
            mv = reader.read_mv()
            dbm = (mv - intercept) / slope if slope else float("nan")
            stamp = clk.now()
            out.write(_RECORD.pack(stamp.t_mono_ns, stamp.t_gps_ns or 0, mv, dbm))
            next_t += period
            sleep_for = next_t - asyncio.get_running_loop().time()
            if sleep_for > 0:
                await asyncio.sleep(sleep_for)
            else:
                next_t = asyncio.get_running_loop().time()
