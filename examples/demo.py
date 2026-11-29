"""Deterministic demo with assertions. No Flagsmith required.

Run from the repo root:  python examples/demo.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from toolsmith.demo import run_demo  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(run_demo())
