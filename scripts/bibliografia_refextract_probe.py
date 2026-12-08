#!/usr/bin/env python3
"""Prueba offline de refextract sobre texto completo y páginas de bibliografía."""
from __future__ import annotations

import importlib.metadata
import json
import re
import sys
import time
from pathlib import Path

from refextract.references.api import extract_references_from_string


def measure(text: str, *, only_references: bool) -> dict:
    started = time.perf_counter()
    refs = extract_references_from_string(text, is_only_references=only_references)
    return {
        "duration_seconds": time.perf_counter() - started,
        "is_only_references": only_references,
        "reference_count": len(refs),
        "references": refs,
    }


def main() -> None:
    full_text = Path(sys.argv[1]).read_text(encoding="utf-8")
    section_text = Path(sys.argv[2]).read_text(encoding="utf-8")
    package = importlib.metadata.distribution("refextract")
    dependency_metadata = []
    for requirement in importlib.metadata.requires("refextract") or []:
        name_match = re.match(r"\s*([A-Za-z0-9_.-]+)", requirement)
        name = name_match.group(1) if name_match else requirement
        try:
            distribution = importlib.metadata.distribution(name)
            dependency_metadata.append({"requirement": requirement, "name": distribution.metadata.get("Name"),
                                        "version": distribution.version,
                                        "license": distribution.metadata.get("License"),
                                        "license_expression": distribution.metadata.get("License-Expression")})
        except importlib.metadata.PackageNotFoundError:
            dependency_metadata.append({"requirement": requirement, "installed": False})
    print(json.dumps({
        "version": package.version,
        "license": package.metadata.get("License"),
        "requires": importlib.metadata.requires("refextract"),
        "dependency_metadata": dependency_metadata,
        "full_document": measure(full_text, only_references=False),
        "gold_section_pages": measure(section_text, only_references=True),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
