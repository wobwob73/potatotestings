"""Generic passive UART tap.

Reads bytes from a serial device and writes length-framed records to a
binary file. The wire format is documented in docs/mission-protocol.md.

The port is opened in read-only mode (`O_RDONLY` on POSIX) so even a
misbehaving caller cannot drive the TX line.
"""
from __future__ import annotations

import asyncio
import os
import struct
from enum import IntEnum
from pathlib import Path

import serial_asyncio

from ..clock import global_clock
from ..config import UartTap

# 1 (ver) + 1 (src) + 8 (mono) + 8 (gps) + 2 (len)
_HEADER = struct.Struct("<BBQQH")
_VER = 0x01
_MAX_CHUNK = 4096


class SourceCode(IntEnum):
    UNKNOWN = 0
    FC_TO_C2 = 1
    C2_TO_FC = 2
    GPS = 3
    AUX = 4


_NAME_TO_CODE = {
    "fc_to_c2": SourceCode.FC_TO_C2,
    "c2_to_fc": SourceCode.C2_TO_FC,
    "gps": SourceCode.GPS,
}


def source_code_for(name: str) -> SourceCode:
    return _NAME_TO_CODE.get(name, SourceCode.AUX)


async def run(tap: UartTap, out_dir: Path) -> None:
    out_path = out_dir / f"{tap.name}.bin"
    src = source_code_for(tap.name)
    clk = global_clock()

    fd = os.open(tap.device, os.O_RDONLY | os.O_NOCTTY)
    try:
        reader, _ = await serial_asyncio.open_serial_connection(
            url=f"/dev/fd/{fd}", baudrate=tap.baud, rtscts=False, dsrdtr=False
        )
    except Exception:
        os.close(fd)
        raise

    with out_path.open("ab", buffering=0) as out:
        while True:
            chunk = await reader.read(_MAX_CHUNK)
            if not chunk:
                await asyncio.sleep(0.01)
                continue
            stamp = clk.now()
            out.write(
                _HEADER.pack(_VER, int(src), stamp.t_mono_ns, stamp.t_gps_ns or 0, len(chunk))
            )
            out.write(chunk)
