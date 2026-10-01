"""Local raster roundtrip checks: no mailbox, agent, or live Odoo access."""
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "acceptance" / "live"))
from live_stress import _render_image_pdf
from live_support import synthetic_image_pdf


@pytest.mark.parametrize("fixture", ["stress", "journey"])
@pytest.mark.parametrize("wrong_color_space", [False, True])
def test_image_only_invoice_preserves_original_raster(
    tmp_path: Path, fixture: str, wrong_color_space: bool,
) -> None:
    for command in ("convert", "compare", "pdftoppm", "pdftotext"):
        if not shutil.which(command):
            pytest.skip(f"local raster regression requires {command}")
    if fixture == "stress":
        pdf = _render_image_pdf(tmp_path, "invoice", [
            "SYNTHETIC TEST INVOICE", "Document number: SYN-00-B711-clear",
            "Net EUR 200.00 / VAT 17% EUR 34.00 / Gross EUR 234.00",
        ])
    else:
        pdf, _ = synthetic_image_pdf(tmp_path, "SYN-00-B711-clear")
    original_image = tmp_path / ("invoice.jpg" if fixture == "stress" else "synthetic-invoice.jpg")
    if wrong_color_space:
        # Equal-length substitution preserves xref offsets while reproducing
        # the original defect; all mutations are confined to this temp fixture.
        pdf.write_bytes(pdf.read_bytes().replace(b"/DeviceGray", b"/DeviceRGB "))
    text = subprocess.run(
        ["pdftotext", str(pdf), "-"], capture_output=True, check=True, timeout=30,
    )
    assert not text.stdout.strip(), "fixture must exercise image extraction, not embedded text"
    raster = tmp_path / "roundtrip"
    subprocess.run(
        ["pdftoppm", "-singlefile", "-r", "72", "-png", str(pdf), str(raster)],
        capture_output=True, check=True, timeout=30,
    )
    comparison = subprocess.run(
        ["compare", "-metric", "RMSE", str(original_image),
         str(raster.with_suffix(".png")), "null:"],
        capture_output=True, check=False, timeout=30,
    )
    assert comparison.returncode in (0, 1), "raster comparison failed"
    metric = re.search(rb"\(([0-9.eE+-]+)\)", comparison.stderr)
    assert metric is not None, "raster comparison did not return normalized RMSE"
    error = float(metric.group(1))
    # Poppler resampling introduces small edge differences even at 72 dpi.
    # The negative control proves this tolerance still rejects repeated layouts.
    if wrong_color_space:
        assert error >= 0.03, "raster gate failed to detect the historical fixture defect"
    else:
        assert error < 0.03, "PDF rendering changed the source invoice layout"
