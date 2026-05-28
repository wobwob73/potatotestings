"""GPS tap that doubles as the time-anchor source.

Wraps the generic UART tap, but also peeks at the byte stream to look
for NMEA RMC or ZDA sentences so it can update the global clock with a
GPS UTC anchor. The raw bytes are still written verbatim to disk for
post-flight decoding.
"""
from __future__ import annotations

import asyncio
import os
import re
import struct
from pathlib import Path

import serial_asyncio

from ..clock import global_clock
from ..config import UartTap
from .uart_tap import SourceCode, _HEADER, _MAX_CHUNK, _VER

_RMC_RE = re.compile(
    rb"\$G[NPLA]RMC,(\d{6}\.\d+),A,[^,]*,[NS],[^,]*,[EW],[^,]*,[^,]*,(\d{6}),"
)


def _parse_rmc_utc_ns(line: bytes) -> int | None:
    m = _RMC_RE.search(line)
    if not m:
        return None
    hhmmss, ddmmyy = m.group(1).decode(), m.group(2).decode()
    hh, mm, ss = int(hhmmss[:2]), int(hhmmss[2:4]), float(hhmmss[4:])
    dd, mo, yy = int(ddmmyy[:2]), int(ddmmyy[2:4]), int(ddmmyy[4:6]) + 2000
    import datetime as dt

    t = dt.datetime(yy, mo, dd, hh, mm, int(ss), int((ss % 1) * 1e6), tzinfo=dt.timezone.utc)
    return int(t.timestamp() * 1e9)


async def run(tap: UartTap, out_dir: Path) -> None:
    out_path = out_dir / f"{tap.name}.bin"
    clk = global_clock()

    fd = os.open(tap.device, os.O_RDONLY | os.O_NOCTTY)
    try:
        reader, _ = await serial_asyncio.open_serial_connection(
            url=f"/dev/fd/{fd}", baudrate=tap.baud
        )
    except Exception:
        os.close(fd)
        raise

    line_buf = bytearray()
    with out_path.open("ab", buffering=0) as out:
        while True:
            chunk = await reader.read(_MAX_CHUNK)
            if not chunk:
                await asyncio.sleep(0.01)
                continue
            stamp = clk.now()
            out.write(
                _HEADER.pack(_VER, int(SourceCode.GPS), stamp.t_mono_ns, stamp.t_gps_ns or 0, len(chunk))
            )
            out.write(chunk)

            line_buf.extend(chunk)
            while (nl := line_buf.find(b"\n")) != -1:
                line, line_buf[:] = bytes(line_buf[: nl + 1]), line_buf[nl + 1 :]
                if (utc_ns := _parse_rmc_utc_ns(line)) is not None:
                    clk.update_gps_anchor(stamp.t_mono_ns, utc_ns)
