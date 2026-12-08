#!/usr/bin/env python3
"""Parse existing citation strings in refparse's documented Scopus format."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import refparse


def main() -> int:
    if len(sys.argv) != 2:
        raise SystemExit("usage: bibliografia_refparse_probe.py CANDIDATES_JSON")
    candidates = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    rows = []
    for candidate in candidates:
        raw_text = str(candidate.get("raw_text") or "")
        try:
            parsed = refparse.parse(raw_text, "scopus")
            rows.append({"reference_id": candidate.get("reference_id"), "raw_text": raw_text,
                         "parsed": parsed, "error": None})
        except Exception as exc:  # Preserve per-candidate failures for inspection.
            rows.append({"reference_id": candidate.get("reference_id"), "raw_text": raw_text,
                         "parsed": None, "error": f"{type(exc).__name__}: {exc}"[:300]})
    print(json.dumps({"probe": "refparse 0.5.0 source=scopus per existing candidate",
                      "source_format": "scopus", "reference_count": len(rows),
                      "parsed_nonempty_count": sum(bool(row["parsed"]) for row in rows),
                      "references": rows}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
