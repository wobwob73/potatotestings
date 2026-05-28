"""Post-flight MAVLink decoder.

The airborne `uart_tap` writes raw bytes; protocol decoding happens on
the GCS. This module is the decoder, but is kept in the airborne package
so the wire-format helpers (frame layout, source codes) stay in one place.

Decoder input: a `taps/<name>.bin` file.
Decoder output: an iterator of (Stamp, mavlink_message_dict).
"""
from __future__ import annotations

import struct
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from .uart_tap import _HEADER


@dataclass
class DecodedFrame:
    t_mono_ns: int
    t_gps_ns: int | None
    src: int
    msg_id: int
    fields: dict


def iter_tap_records(path: Path) -> Iterator[tuple[int, int | None, int, bytes]]:
    """Yield (t_mono_ns, t_gps_ns, src, payload) tuples from a tap file."""
    with path.open("rb") as f:
        while True:
            hdr = f.read(_HEADER.size)
            if not hdr or len(hdr) < _HEADER.size:
                return
            ver, src, t_mono, t_gps, ln = _HEADER.unpack(hdr)
            if ver != 0x01:
                raise ValueError(f"unsupported tap frame version {ver}")
            payload = f.read(ln)
            if len(payload) < ln:
                return
            yield (t_mono, t_gps or None, src, payload)


def decode(path: Path) -> Iterator[DecodedFrame]:
    """Decode a MAVLink tap file. Requires `pymavlink` (extras: decode)."""
    try:
        from pymavlink import mavutil
        from pymavlink.dialects.v20 import common as mav_common
    except ImportError as e:  # pragma: no cover
        raise RuntimeError(
            "pymavlink not installed; reinstall with `pip install .[decode]`"
        ) from e

    parser = mav_common.MAVLink(file=None)
    for t_mono, t_gps, src, chunk in iter_tap_records(path):
        try:
            msgs = parser.parse_buffer(chunk) or []
        except mavutil.mavlink.MAVError:
            continue
        for m in msgs:
            yield DecodedFrame(
                t_mono_ns=t_mono,
                t_gps_ns=t_gps,
                src=src,
                msg_id=m.get_msgId(),
                fields=m.to_dict(),
            )
