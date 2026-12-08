#!/usr/bin/env python3
"""Run the current TesisMCP bibliographic extractor for a paired local probe."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from scripts.evaluar_bibliografia_ab import run_local


if len(sys.argv) != 2:
    raise SystemExit("usage: bibliografia_current_fallback_probe.py PDF")
print(json.dumps(run_local(Path(sys.argv[1])), ensure_ascii=False))
