"""Offline test suite for FORENSIQ core forensic modules and FastAPI endpoints.

Runs without PyTorch, EasyOCR, or external network calls by testing the
deterministic forensic modules directly and stubbing only the heavy neural/OCR
adapters when exercising ``backend/main.py``.
"""
from __future__ import annotations

import base64
import importlib
import io
import os
import sys
import time
import types
from pathlib import Path

import fitz
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from model.ela import NUM_STRIPS, compute_ela  # noqa: E402
from model.font_analysis import analyze_fonts  # noqa: E402
from model.metadata_check import check_image, check_metadata, check_pdf  # noqa: E402
from utils.report import (  # noqa: E402
    TRAINED_WEIGHTS,
    UNTRAINED_WEIGHTS,
    build_timeline,
    classify,
    ensemble_score,
    generate_reason,
    select_weights,
)


def _make_pdf_bytes(
    text: str = "FORENSIQ test page",
    author: str = "Verifier",
    producer: str = "PyMuPDF",
    creator: str = "UnitTest",
    creation_date: str = "D:20260101120000Z",
    mod_date: str = "D:20260101120000Z",
    pages: int = 1,
) -> bytes:
    doc = fitz.open()
    for i in range(pages):
        page = doc.new_page(width=400, height=300)
        page.insert_text((40, 80), f"{text} #{i + 1}", fontsize=14)
    doc.set_metadata(
        {
            "author": author,
            "producer": producer,
            "creator": creator,
            "creationDate": creation_date,
            "modDate": mod_date,
        }
    )
    data = doc.tobytes()
    doc.close()
    return data


def _make_zero_page_pdf_bytes() -> bytes:
    """Construct a syntactically valid PDF with /Count 0 pages."""
    return (
        b"%PDF-1.4\n"
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
        b"2 0 obj << /Type /Pages /Kids [] /Count 0 >> endobj\n"
        b"xref\n0 3\n"
        b"0000000000 65535 f \n"
        b"0000000009 00000 n \n"
        b"0000000058 00000 n \n"
        b"trailer << /Size 3 /Root 1 0 R >>\n"
        b"startxref\n109\n%%EOF\n"
    )


def _make_png_bytes(width: int = 240, height: int = 240, color=(245, 245, 245)) -> bytes:
    img = Image.new("RGB", (width, height), color)
    draw = ImageDraw.Draw(img)
    draw.rectangle([20, 20, width - 20, 60], fill=(30, 30, 30))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def main_module(tmp_path, monkeypatch):
    """Import ``backend/main.py`` with lightweight stubs for torch/easyocr modules."""
    fake_inference = types.ModuleType("model.inference")
    fake_inference.is_trained = lambda: False
    fake_inference.predict = lambda image_path: {
        "score": np.float32(0.5),
        "confidence": np.float32(0.15),
        "trained": False,
        "backbone": "EfficientNet-B0 (stub)",
    }

    fake_gradcam = types.ModuleType("model.gradcam")

    def _stub_gradcam(image_path: str, heatmap_dir: str):
        os.makedirs(heatmap_dir, exist_ok=True)
        out_name = f"gc_stub_{os.path.basename(image_path)}.png"
        out_path = os.path.join(heatmap_dir, out_name)
        Image.new("RGB", (32, 32), (120, 40, 40)).save(out_path, "PNG")
        return {
            "heatmap_path": out_path,
            "heatmap_url": f"/static/heatmaps/{out_name}",
            "bounding_boxes": [],
        }

    fake_gradcam.generate_gradcam = _stub_gradcam

    fake_ocr = types.ModuleType("model.ocr_pipeline")
    fake_ocr.run_ocr = lambda image_path: {
        "detected": False,
        "script": "latin",
        "language_name": "English",
        "confidence": 0.9,
        "ocr_text": "",
        "ocr_lines": [],
        "flagged_characters": [],
        "glyph_count": 0,
        "source": "stub",
    }

    monkeypatch.setitem(sys.modules, "model.inference", fake_inference)
    monkeypatch.setitem(sys.modules, "model.gradcam", fake_gradcam)
    monkeypatch.setitem(sys.modules, "model.ocr_pipeline", fake_ocr)
    sys.modules.pop("main", None)

    mod = importlib.import_module("main")
    temp_dir = tmp_path / "temp"
    static_dir = tmp_path / "static"
    heatmaps_dir = static_dir / "heatmaps"
    originals_dir = static_dir / "originals"
    for d in (temp_dir, heatmaps_dir, originals_dir):
        d.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(mod, "TEMP_DIR", str(temp_dir))
    monkeypatch.setattr(mod, "STATIC_DIR", str(static_dir))
    monkeypatch.setattr(mod, "HEATMAP_DIR", str(heatmaps_dir))
    monkeypatch.setattr(mod, "ORIGINALS_DIR", str(originals_dir))
    monkeypatch.setattr(mod.gemini_ocr, "is_available", lambda: False)
    return mod


# ---------------------------------------------------------------------------
# ELA tests
# ---------------------------------------------------------------------------
def test_compute_ela_produces_ten_strips_and_heatmap(tmp_path):
    img_path = tmp_path / "doc.png"
    img = Image.new("RGB", (200, 200), (240, 240, 240))
    draw = ImageDraw.Draw(img)
    # High-frequency checkerboard patch in bottom strip to trigger JPEG residual
    for y in range(160, 200, 4):
        for x in range(20, 180, 4):
            color = (255, 0, 0) if ((x + y) // 4) % 2 == 0 else (0, 0, 255)
            draw.rectangle([x, y, x + 3, y + 3], fill=color)
    img.save(img_path, "PNG")

    heatmap_dir = tmp_path / "heatmaps"
    res = compute_ela(str(img_path), str(heatmap_dir))

    assert len(res["regional_scores"]) == NUM_STRIPS
    assert 0.0 <= res["score"] <= 1.0
    assert 0.0 <= res["confidence"] <= 1.0
    assert os.path.isfile(res["heatmap_path"])
    assert res["heatmap_url"].startswith("/static/heatmaps/ela_")
    # Bottom region with sharp color transitions should produce higher residual than uniform top
    assert max(res["regional_scores"][-2:]) > res["regional_scores"][0]


# ---------------------------------------------------------------------------
# Font analysis tests
# ---------------------------------------------------------------------------
def test_analyze_fonts_blank_and_synthetic_blocks(tmp_path):
    blank = tmp_path / "blank.png"
    Image.new("RGB", (200, 200), (255, 255, 255)).save(blank, "PNG")
    res_blank = analyze_fonts(str(blank))
    assert res_blank["score"] == 0.0
    assert res_blank["total_regions"] == 0
    assert res_blank["flagged_regions"] == []

    doc_img = tmp_path / "blocks.png"
    img = Image.new("RGB", (400, 300), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    # 16 uniform glyph-like blobs
    for row in range(2):
        for col in range(8):
            x0 = 20 + col * 42
            y0 = 30 + row * 40
            draw.rectangle([x0, y0, x0 + 14, y0 + 18], fill=(10, 10, 10))
    # One oversized substituted block
    draw.rectangle([40, 160, 110, 220], fill=(10, 10, 10))
    img.save(doc_img, "PNG")

    res_doc = analyze_fonts(str(doc_img))
    assert res_doc["total_regions"] >= 3
    assert 0.0 <= res_doc["score"] <= 1.0
    assert 0.0 <= res_doc["confidence"] <= 1.0
    assert isinstance(res_doc["flagged_regions"], list)


# ---------------------------------------------------------------------------
# Report ensemble tests
# ---------------------------------------------------------------------------
def test_report_weights_scoring_classification_and_timeline():
    assert select_weights(True) == TRAINED_WEIGHTS
    assert select_weights(False) == UNTRAINED_WEIGHTS
    assert select_weights(False)["cnn"] == 0.0

    signals = {
        "ela": {"score": 0.8, "confidence": 0.9, "regional_scores": [0.1] * 9 + [0.9]},
        "cnn": {"score": 0.5, "confidence": 0.15},
        "font": {"score": 0.2, "confidence": 0.5, "flagged_regions": []},
        "metadata": {"score": 0.0, "confidence": 0.35, "anomalies": []},
    }
    score = ensemble_score(signals, UNTRAINED_WEIGHTS)
    expected = (0.8 * 0.55 + 0.2 * 0.25 + 0.0 * 0.20) / (0.55 + 0.25 + 0.20)
    assert score == pytest.approx(expected)

    assert classify(0.0) == "GENUINE"
    assert classify(0.399) == "GENUINE"
    assert classify(0.40) == "SUSPICIOUS"
    assert classify(0.699) == "SUSPICIOUS"
    assert classify(0.70) == "FORGED"
    assert classify(1.0) == "FORGED"

    reason = generate_reason(signals, "SUSPICIOUS", UNTRAINED_WEIGHTS)
    assert "strip 10/10" in reason

    genuine_reason = generate_reason(signals, "GENUINE", UNTRAINED_WEIGHTS)
    assert "No significant forgery signal" in genuine_reason

    timeline = build_timeline(signals["ela"], num_strips=10)
    assert len(timeline) == 10
    assert timeline[-1]["status"] == "suspicious"
    assert timeline[0]["status"] == "clean"
    assert len(build_timeline({}, num_strips=10)) == 10


# ---------------------------------------------------------------------------
# Metadata tests & cross-user isolation
# ---------------------------------------------------------------------------
def test_metadata_check_pdf_and_image_exif(tmp_path):
    clean_pdf = tmp_path / "clean.pdf"
    clean_pdf.write_bytes(_make_pdf_bytes(author="Ministry of Finance", producer="ReportLab"))
    clean_res = check_pdf(str(clean_pdf))
    assert clean_res["source"] == "pdf"
    assert clean_res["anomalies"] == []
    assert clean_res["score"] == 0.0

    tampered_pdf = tmp_path / "tampered.pdf"
    tampered_pdf.write_bytes(
        _make_pdf_bytes(
            author="",
            producer="Adobe Photoshop 24.0",
            creation_date="D:20260501120000Z",
            mod_date="D:20250101120000Z",
        )
    )
    tampered_res = check_metadata(str(tampered_pdf), is_pdf=True)
    assert tampered_res["score"] == pytest.approx(0.9)
    assert any("photoshop" in a.lower() for a in tampered_res["anomalies"])
    assert any("precedes creation" in a for a in tampered_res["anomalies"])

    jpg_path = tmp_path / "exif.jpg"
    img = Image.new("RGB", (64, 64), (100, 150, 200))
    exif = img.getexif()
    exif[0x0131] = "Adobe Photoshop CC"  # Software
    exif[0x0132] = "2026:05:01 12:05:00"  # DateTime
    img.save(jpg_path, "JPEG", exif=exif.tobytes())
    img_res = check_image(str(jpg_path))
    assert img_res["source"] == "image"
    assert any("photoshop" in a.lower() for a in img_res["anomalies"])


def test_pdf_metadata_isolation_never_reads_other_temp_pdfs(main_module):
    """Uploading a clean PDF must never leak metadata from another PDF in TEMP_DIR."""
    poison_pdf = Path(main_module.TEMP_DIR) / "0000_other_user.pdf"
    poison_pdf.write_bytes(
        _make_pdf_bytes(
            author="",
            producer="Adobe Photoshop",
            creation_date="D:20260501120000Z",
            mod_date="D:20250101120000Z",
        )
    )

    clean_bytes = _make_pdf_bytes(author="Trusted Issuer", producer="PyMuPDF", pages=2)
    client = TestClient(main_module.app)
    resp = client.post(
        "/analyze",
        files={"file": ("clean_upload.pdf", clean_bytes, "application/pdf")},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["signals"]["metadata"]["source"] == "pdf"
    assert body["signals"]["metadata"]["anomalies"] == []
    assert body["signals"]["metadata"]["score"] == 0.0
    assert len(body["pages"]) == 2

    # Ensure only the pre-existing poison file remains (uploaded PDF + rendered PNGs were cleaned up)
    remaining = sorted(os.listdir(main_module.TEMP_DIR))
    assert remaining == ["0000_other_user.pdf"]


def test_zero_page_pdf_rejected_with_http_400(main_module):
    client = TestClient(main_module.app)
    resp = client.post(
        "/analyze",
        files={"file": ("empty.pdf", _make_zero_page_pdf_bytes(), "application/pdf")},
    )
    assert resp.status_code == 400
    assert "no pages" in resp.json()["detail"].lower() or "pdf" in resp.json()["detail"].lower()
    assert os.listdir(main_module.TEMP_DIR) == []


def test_upload_validation_size_and_extension(main_module, monkeypatch):
    client = TestClient(main_module.app)

    # Unsupported extension -> 400
    bad_ext = client.post(
        "/analyze",
        files={"file": ("payload.svg", b"<svg></svg>", "image/svg+xml")},
    )
    assert bad_ext.status_code == 400

    # Size limit -> 413
    monkeypatch.setattr(main_module, "MAX_UPLOAD_BYTES", 1024)
    too_big = client.post(
        "/analyze",
        files={"file": ("big.png", b"\x89PNG\r\n\x1a\n" + b"0" * 2048, "image/png")},
    )
    assert too_big.status_code == 413


def test_static_directory_eviction_caps_at_limit(main_module, tmp_path):
    d = tmp_path / "artifacts"
    d.mkdir()
    now = time.time()
    for i in range(65):
        p = d / f"file_{i:03d}.png"
        p.write_bytes(b"x")
        os.utime(p, (now + i, now + i))

    main_module._prune_directory(str(d), max_files=50)
    remaining = sorted(os.listdir(d))
    assert len(remaining) == 50
    # Oldest 15 (file_000..file_014) evicted, newest 50 retained
    assert remaining[0] == "file_015.png"
    assert remaining[-1] == "file_064.png"


def test_adversarial_apply_serializes_numpy_and_cleans_temp(main_module):
    client = TestClient(main_module.app)
    png_b64 = base64.b64encode(_make_png_bytes()).decode("ascii")
    resp = client.post(
        "/adversarial/apply",
        json={
            "file_base64": png_b64,
            "operation": "brightness",
            "intensity": 0.25,
            "filename": "sample.png",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["source_operation"] == "brightness"
    assert isinstance(body["signals"]["cnn"]["score"], float)
    assert "modified_image_base64" in body
    assert os.listdir(main_module.TEMP_DIR) == []


def test_error_responses_do_not_leak_raw_exceptions(main_module, monkeypatch):
    secret = "SECRET_INTERNAL_STACK_TOKEN_98765"

    def _boom(*args, **kwargs):
        raise RuntimeError(secret)

    monkeypatch.setattr(main_module, "enrich_verdict", _boom)
    monkeypatch.setattr(main_module, "enrich_ocr", _boom)
    monkeypatch.setattr(main_module, "run_ocr", _boom)

    client = TestClient(main_module.app)
    r1 = client.post("/enrich", json={"result": {}})
    assert secret not in r1.text
    r2 = client.post("/enrich/ocr", json={"result": {}})
    assert secret not in r2.text

    png_b64 = base64.b64encode(_make_png_bytes()).decode("ascii")
    r3 = client.post("/ocr", json={"file_base64": png_b64, "filename": "a.png"})
    assert r3.status_code == 500
    assert secret not in r3.text


def test_committed_sample_multi_test_pdf_is_valid(main_module):
    sample_path = REPO_ROOT / "samples" / "multi_test.pdf"
    assert sample_path.is_file()
    client = TestClient(main_module.app)
    resp = client.post(
        "/analyze",
        files={"file": ("multi_test.pdf", sample_path.read_bytes(), "application/pdf")},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["page_info"]["total_pages"] >= 1
    assert len(body["pages"]) == body["page_info"]["total_pages"]
