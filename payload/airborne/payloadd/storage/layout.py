"""Session directory + manifest management."""
from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from typing import Any


@dataclass
class Session:
    root: Path
    manifest_path: Path
    _lock: Lock = field(default_factory=Lock)
    _manifest: dict[str, Any] = field(default_factory=dict)

    def taps_dir(self) -> Path:
        return self.root / "taps"

    def sdr_dir(self) -> Path:
        return self.root / "sdr"

    def rf_power_path(self) -> Path:
        return self.root / "rf_power.parquet"

    def update_manifest(self, **patch: Any) -> None:
        with self._lock:
            self._manifest.update(patch)
            tmp = self.manifest_path.with_suffix(".json.new")
            tmp.write_text(json.dumps(self._manifest, indent=2, default=str))
            os.replace(tmp, self.manifest_path)


def open_session(base_dir: str, mission_id: str, mission_yaml: Path) -> Session:
    root = Path(base_dir) / mission_id
    (root / "taps").mkdir(parents=True, exist_ok=True)
    (root / "sdr").mkdir(parents=True, exist_ok=True)
    shutil.copy2(mission_yaml, root / "mission.yaml")
    session = Session(root=root, manifest_path=root / "manifest.json")
    session.update_manifest(mission_id=mission_id, status="started")
    return session


def free_gb(path: str | Path) -> float:
    usage = shutil.disk_usage(path)
    return usage.free / 1e9
