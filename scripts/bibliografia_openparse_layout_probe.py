#!/usr/bin/env python3
"""Use OpenParse's PDF layout extraction with local reference segmentation."""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from openparse import DocumentParser
from thesis.integraciones.bibliografia_local import extraer_referencias_locales


def main() -> int:
    if len(sys.argv) != 2:
        raise SystemExit("usage: bibliografia_openparse_layout_probe.py PDF")
    pdf_path = Path(sys.argv[1])
    # Disable OpenParse's default token-count grouping. Its first tokenization
    # otherwise downloads cl100k_base; the experiment must remain offline.
    parsed = DocumentParser(processing_pipeline=None).parse(pdf_path)
    page_items: dict[int, list[tuple[int, float, float, str]]] = defaultdict(list)
    for node_index, node in enumerate(parsed.nodes):
        for element in node.elements:
            if not hasattr(element, "text") or not hasattr(element, "bbox"):
                continue
            bbox = element.bbox
            physical_page = int(bbox.page) + 1
            text = str(element.text or "").strip()
            if not text:
                continue
            midpoint = float(bbox.page_width) / 2
            center_x = (float(bbox.x0) + float(bbox.x1)) / 2
            column = 0 if center_x < midpoint else 1
            # Bboxes use OpenParse's declared bottom-left coordinates. Descend
            # from the top within each physical column, then move left-to-right.
            page_items[physical_page].append((column, -float(bbox.y1), float(bbox.x0), text))

    pages = []
    for physical_page in range(1, parsed.num_pages + 1):
        ordered = sorted(page_items.get(physical_page, []), key=lambda item: item[:3])
        for column in (0, 1):
            column_text = "\n".join(item[3] for item in ordered if item[0] == column)
            if column_text.strip():
                # Preserve each physical column as its own segmenting unit while
                # retaining its real page number. This avoids stitching the end
                # of the left column to the start of the right column.
                pages.append((physical_page, column_text))
    extracted = extraer_referencias_locales(pages)
    print(json.dumps({"probe": "OpenParse pdfminer layout elements + local TesisMCP section/segmenter",
                      "openparse_pipeline": "NoOp (processing_pipeline=None)",
                      "openparse_ocr": False,
                      "order_strategy": "physical page; preserve columns as separate text units; y-descending within column",
                      "pdf_pages": parsed.num_pages,
                      "text_node_count": sum(len(items) for items in page_items.values()),
                      "page_node_counts": {str(page): len(items) for page, items in sorted(page_items.items())},
                      "page_characters": {str(page): sum(len(item[3]) for item in items)
                                          for page, items in sorted(page_items.items())},
                      "extraction": extracted}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
