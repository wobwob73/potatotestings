"""Verify a pulled session against its manifest."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass
class SessionView:
    root: Path
    manifest: dict
    taps: list[Path]
    sdr_steps: list[Path]
    rf_power: Path | None


def load(session_dir: Path) -> SessionView:
    manifest = json.loads((session_dir / "manifest.json").read_text())
    taps = sorted((session_dir / "taps").glob("*.bin")) if (session_dir / "taps").exists() else []
    sdr = sorted((session_dir / "sdr").glob("*"))
    rf = session_dir / "rf_power.bin"
    return SessionView(
        root=session_dir,
        manifest=manifest,
        taps=taps,
        sdr_steps=sdr,
        rf_power=rf if rf.exists() else None,
    )
