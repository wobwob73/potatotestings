"""Post-flight session puller.

Just an rsync wrapper. Kept as a script so the operator runs one
command instead of remembering the SSH path.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mission_id")
    parser.add_argument("--host", default="pi@payload.local")
    parser.add_argument("--remote-base", default="/data/captures")
    parser.add_argument("--local-base", default="./captures", type=Path)
    args = parser.parse_args(argv)

    args.local_base.mkdir(parents=True, exist_ok=True)
    remote = f"{args.host}:{args.remote_base}/{args.mission_id}/"
    local = args.local_base / args.mission_id
    cmd = [
        "rsync", "-avh", "--partial", "--info=progress2",
        "--exclude=*.tmp",
        remote, str(local) + "/",
    ]
    print(" ".join(cmd))
    return subprocess.call(cmd)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
