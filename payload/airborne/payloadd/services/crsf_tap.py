"""Post-flight CRSF / ELRS decoder.

CRSF frame layout (TBS spec):
    [sync 0xC8] [len] [type] [payload ...] [crc8]
- len  : count of bytes from `type` through `crc8` inclusive.
- crc8 : poly 0xD5 over `type` + payload.

This is a small in-tree decoder; it intentionally does not depend on
any external CRSF library.
"""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from .uart_tap import _HEADER

SYNC = 0xC8


@dataclass
class CrsfFrame:
    t_mono_ns: int
    t_gps_ns: int | None
    src: int
    frame_type: int
    payload: bytes


def _crc8_dvb_s2(data: bytes) -> int:
    crc = 0
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = ((crc << 1) ^ 0xD5) & 0xFF if (crc & 0x80) else (crc << 1) & 0xFF
    return crc


def _parse_stream(buf: bytearray) -> Iterator[tuple[int, bytes]]:
    """Yield (frame_type, payload) pairs, consuming bytes from `buf`."""
    while True:
        i = buf.find(bytes([SYNC]))
        if i < 0:
            buf.clear()
            return
        if i > 0:
            del buf[:i]
        if len(buf) < 4:
            return
        length = buf[1]
        total = 2 + length  # sync + len + (type..crc)
        if length < 2 or length > 62 or len(buf) < total:
            if length < 2 or length > 62:
                del buf[:1]
                continue
            return
        frame_type = buf[2]
        payload = bytes(buf[3 : 2 + length - 1])
        crc = buf[2 + length - 1]
        if _crc8_dvb_s2(bytes([frame_type]) + payload) != crc:
            del buf[:1]
            continue
        del buf[:total]
        yield frame_type, payload


def decode(path: Path) -> Iterator[CrsfFrame]:
    from .uart_tap import _HEADER as H  # noqa: F401

    buf = bytearray()
    with path.open("rb") as f:
        while True:
            hdr = f.read(_HEADER.size)
            if not hdr or len(hdr) < _HEADER.size:
                return
            ver, src, t_mono, t_gps, ln = _HEADER.unpack(hdr)
            chunk = f.read(ln)
            if len(chunk) < ln:
                return
            buf.extend(chunk)
            for frame_type, payload in _parse_stream(buf):
                yield CrsfFrame(
                    t_mono_ns=t_mono,
                    t_gps_ns=t_gps or None,
                    src=src,
                    frame_type=frame_type,
                    payload=payload,
                )
