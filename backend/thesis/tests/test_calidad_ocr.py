from pathlib import Path
from unittest.mock import patch

from thesis.integraciones.ocr import medir_confianza_ocr


def test_ocr_confidence_reports_measured_low_pages_without_claiming_accuracy():
    class Resultado:
        stdout = "level\tconf\ttext\n5\t42\tpalabra\n5\t-1\t\n5\t44\totra\n"

    with patch("thesis.integraciones.ocr.shutil.which", return_value="/bin/tool"), \
         patch("thesis.integraciones.ocr.subprocess.run", return_value=Resultado()):
        medicion = medir_confianza_ocr(Path("/tmp/documento.pdf"), [2])
    assert medicion["quality_metric"] == "TESSERACT_MEAN_WORD_CONFIDENCE"
    assert medicion["page_confidence"][0]["mean_word_confidence"] == 43
    assert medicion["low_confidence_pages"] == [2]
    assert medicion["requires_visual_review"] is True
