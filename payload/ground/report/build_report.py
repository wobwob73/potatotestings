"""Build an HTML report from a pulled session directory.

Skeleton: lays out the report sections and stubs in the per-section
renderers. Real plotting / decoding is filled in once we have sample
captures to drive layout decisions.
"""
from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

from payload.ground.ingest.manifest import load as load_session


_RF_RECORD = struct.Struct("<QQff")


def _rf_power_summary(path: Path) -> dict:
    if not path.exists():
        return {"samples": 0}
    n = 0
    dbm_min = float("inf")
    dbm_max = float("-inf")
    dbm_sum = 0.0
    with path.open("rb") as f:
        while chunk := f.read(_RF_RECORD.size):
            if len(chunk) < _RF_RECORD.size:
                break
            _, _, _, dbm = _RF_RECORD.unpack(chunk)
            dbm_min = min(dbm_min, dbm)
            dbm_max = max(dbm_max, dbm)
            dbm_sum += dbm
            n += 1
    return {
        "samples": n,
        "dbm_min": dbm_min if n else None,
        "dbm_max": dbm_max if n else None,
        "dbm_mean": (dbm_sum / n) if n else None,
    }


def _render(session_dir: Path, out_path: Path) -> None:
    view = load_session(session_dir)
    rf = _rf_power_summary(view.rf_power) if view.rf_power else {"samples": 0}

    lines = [
        "<!doctype html><meta charset=utf-8>",
        f"<title>UAV RF Report — {view.manifest.get('mission_id', '?')}</title>",
        "<h1>UAV RF Payload — Session Report</h1>",
        f"<p><b>Mission:</b> {view.manifest.get('mission_id', '?')}</p>",
        f"<p><b>Status:</b> {view.manifest.get('status', '?')}</p>",
        "<h2>RF Power (broadband)</h2>",
        f"<pre>{rf}</pre>",
        "<h2>Avionics Taps</h2><ul>",
        *[f"<li>{p.name} — {p.stat().st_size} bytes</li>" for p in view.taps],
        "</ul>",
        "<h2>SDR Captures</h2><ul>",
        *[f"<li>{p.name}</li>" for p in view.sdr_steps],
        "</ul>",
    ]
    out_path.write_text("\n".join(lines))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("session", type=Path)
    parser.add_argument("-o", "--out", type=Path, default=None)
    args = parser.parse_args(argv)
    out = args.out or (args.session / "report.html")
    _render(args.session, out)
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
