# FORENSIQ

[![CI](https://github.com/Yeetl3r/FORENSIQ/actions/workflows/ci.yml/badge.svg)](https://github.com/Yeetl3r/FORENSIQ/actions/workflows/ci.yml)

Document forgery localization platform that combines five independent forensic signals into a single explainable verdict with spatial heatmaps and a 10-strip regional confidence timeline.

**Built for ThinkRoot x Vortex'26, NIT Trichy.**

![FORENSIQ analysis](docs/screenshots/analysis.png)

## Problem and Engineering Rationale

Document tampering in financial and administrative records is local rather than global: an altered digit in an amount, a substituted name, a spliced signature, or a shifted date surrounded by genuine content. Relying on any single forensic detector exposes a predictable blind spot:

| Forensic Signal | Module | Target Tampering Artifact | Intrinsic Blind Spot |
|---|---|---|---|
| Error-Level Analysis (ELA) | `backend/model/ela.py` | Local regions re-encoded at a different JPEG compression quality (`q=95`, `10x` residual amplification) | Single-pass flattened PDFs or lossless renders |
| CNN + GradCAM | `backend/model/inference.py`, `gradcam.py` | Learned spatial texture and splice boundaries via EfficientNet-B0 | Opaque without GradCAM spatial attribution; requires fine-tuned weights |
| Font Consistency | `backend/model/font_analysis.py` | Substituted or re-typeset glyph runs via OpenCV MSER blob detection + KMeans clustering (`z > 2.0` area outliers) | Forgeries matching exact source typeface metrics or pure erasures |
| Metadata Forensics | `backend/model/metadata_check.py` | Editing software traces and timestamp anomalies in Pillow EXIF tags and PyMuPDF PDF dictionaries | Stripped or sanitized metadata headers |
| Multilingual OCR & Script Forensics | `backend/model/ocr_pipeline.py`, `utils/gemini_ocr.py` | Text-layer and script inconsistencies across 6 scripts (Tamil, Hindi, Telugu, Kannada, Malayalam, English) | Non-textual image splices |

FORENSIQ runs all five detectors on Page 1 to compute the document-level verdict, while pages 2..N of multi-page PDFs generate per-page ELA and GradCAM overlays with 10-strip confidence timelines. The four quantitative forgery scores are merged through a **trained-aware weighted ensemble** (`select_weights()` in `backend/utils/report.py`). Because no fine-tuned CNN checkpoint is committed to this repository, the out-of-the-box EfficientNet-B0 backbone is ImageNet-pretrained only; `select_weights(cnn_trained)` automatically shifts weight away from the untuned classifier onto the deterministic forensic signals rather than emitting uncalibrated neural confidence:

| Signal Key | Weight (`cnn_trained = True`) | Weight (`cnn_trained = False`, default clone) |
|---|---|---|
| `ela` | `0.35` | `0.55` |
| `cnn` | `0.40` | `0.00` |
| `font` | `0.15` | `0.25` |
| `metadata` | `0.10` | `0.20` |

Verdict thresholds (`VERDICT_THRESHOLDS` in `backend/utils/report.py`): `< 0.40` -> `GENUINE`, `0.40 to < 0.70` -> `SUSPICIOUS`, `>= 0.70` -> `FORGED`. Every verdict ships with pixel-level ELA and GradCAM overlays plus a 10-strip vertical confidence profile so a human reviewer can inspect the exact region driving the score.

## System Architecture

```mermaid
flowchart LR
    subgraph Client["React 18 + Vite 5 (:5173)"]
        UI["Upload / Batch Queue"] --> Viewer["Heatmap Wipe Viewer & 10-Strip Timeline"]
        Viewer --> Stress["Adversarial Stress UI & jsPDF Report Export"]
    end

    subgraph API["Async FastAPI Service (:8000)"]
        Ingest["POST /analyze & POST /adversarial/apply"]
        Static["GET /static/heatmaps & /static/originals"]
    end

    subgraph Signals["5 Independent Forensic Signals"]
        S1["1. ELA (q=95 JPEG residual, 10 strips)"]
        S2["2. EfficientNet-B0 + GradCAM"]
        S3["3. MSER + KMeans Font Forensics"]
        S4["4. EXIF & PyMuPDF Metadata Check"]
        S5["5. 6-Script OCR (Gemini 2.5 Vision -> EasyOCR fallback)"]
    end

    subgraph Fusion["Ensemble & Explainability (report.py)"]
        W["select_weights(cnn_trained) Weighted Fusion"]
        V["GENUINE / SUSPICIOUS / FORGED + Top-Signal Reason"]
    end

    UI -- "Multipart FormData" --> Ingest
    Ingest --> S1 & S2 & S3 & S4 & S5
    S1 & S2 & S3 & S4 --> W
    S5 --> V
    W --> V
    S1 & S2 -. "PNG artifacts" .-> Static
    V -- "JSON verdict + regional_scores" --> Viewer
    Static -- "Overlay renders" --> Viewer
```

Full HTTP endpoint contracts are documented in [`docs/API.md`](docs/API.md). Keyboard shortcuts and operational notes are in [`docs/OPERATIONS.md`](docs/OPERATIONS.md).

## Capabilities

- **Multi-page PDF and batch processing:** Runs the full 5-signal ensemble on Page 1 to establish the document verdict, generates independent per-page ELA and GradCAM heatmaps plus 10-strip timelines for pages 2..N, and supports queued batch uploads.
- **Spatial explainability:** Original-vs-heatmap wipe slider (`ComparativeSlider.jsx`), bounding-box localization for font anomalies, and a 10-strip Recharts confidence timeline (`ConfidenceTimeline.jsx`).
- **Adversarial robustness probing (`POST /adversarial/apply`):** Applies controlled brightness shifts, JPEG recompression, or copy-move perturbations to an uploaded document and re-runs the full pipeline to compare pre- and post-perturbation scores.
- **Offline-capable OCR fallback:** Uses Gemini 2.5 Vision when `GEMINI_API_KEY` is present for Indic-script extraction and narrative enrichment, degrading cleanly to local EasyOCR when unset.
- **Client-side audit PDF export:** Generates downloadable forensic reports with embedded heatmaps via `jsPDF` and `html2canvas` (`frontend/src/utils/exportPdf.js`).

## Visual Walkthrough

### Staged analysis workflow
![FORENSIQ landing](docs/screenshots/hero.png)

### Live per-signal execution log
![Upload](docs/screenshots/upload.png)

### End-to-end verdict on committed `samples/multi_test.pdf` (`GENUINE @ 0.3%`)
![Analysis result](docs/screenshots/analysis.png)

## Tech Stack

| Layer | Technology | Role |
|---|---|---|
| Frontend | React 18, Vite 5, Recharts | Stateful forensic workspace, wipe comparator, 10-strip confidence timeline |
| Client PDF Export | `jsPDF`, `html2canvas` | Browser-side report generation with embedded heatmaps |
| Backend API | FastAPI 0.115, Uvicorn, Pydantic | Async multipart ingestion, static heatmap serving, adversarial perturbation endpoints |
| Vision & Deep Learning | PyTorch 2.6, `torchvision` | EfficientNet-B0 inference and GradCAM activation mapping |
| Classical Image & Font Forensics | Pillow, OpenCV (`cv2`), `scikit-learn`, NumPy | JPEG `q=95` ELA residual strips, `MSER` text-blob extraction, `KMeans` glyph clustering |
| OCR | Gemini 2.5 Vision, EasyOCR | 6-script regional OCR with automatic local fallback |

## Setup and Local Execution

### Prerequisites
- Python 3.11+
- Node.js 18+
- Optional: `GEMINI_API_KEY` in `backend/.env` (only needed for Gemini Vision OCR and narrative text; core forensic analysis and EasyOCR run offline without an API key).

### Installation

```bash
git clone https://github.com/Yeetl3r/FORENSIQ.git
cd FORENSIQ

python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt      # macOS / Linux
# backend\.venv\Scripts\python -m pip install -r backend\requirements.txt  # Windows

cd frontend && npm install && cd ..
```

### Run Backend and Frontend

Terminal 1 (FastAPI on port `8000`):
```bash
cd backend
.venv/bin/python -m uvicorn main:app --port 8000
```

Terminal 2 (Vite dev server on port `5173`):
```bash
cd frontend
npm run dev
```

Verify service health and CNN checkpoint detection:
```bash
curl http://localhost:8000/health
# {"ok":true,"cnn_trained":false}
```

## Project Layout

```
FORENSIQ/
├── backend/
│   ├── main.py                  # FastAPI endpoints (/analyze, /adversarial/apply, /health)
│   ├── model/
│   │   ├── ela.py               # JPEG q=95 residual analysis and 10-strip spatial scoring
│   │   ├── font_analysis.py     # OpenCV MSER text-region extraction + KMeans outlier detection
│   │   ├── inference.py         # EfficientNet-B0 wrapper and checkpoint state check
│   │   ├── gradcam.py           # GradCAM spatial attribution overlay generator
│   │   ├── metadata_check.py    # Pillow EXIF & PyMuPDF PDF dictionary inspection
│   │   ├── ocr_pipeline.py      # 6-script OCR router with EasyOCR fallback
│   │   └── train.py             # Fine-tuning entrypoint for labelled document corpora
│   └── utils/
│       ├── report.py            # Trained-aware weighted ensemble, thresholds, reason builder
│       ├── gemini_ocr.py        # Optional Gemini 2.5 Vision OCR adapter
│       └── gemini_enrich.py     # Optional narrative summary generator
├── frontend/src/                # React 18 UI components, hooks, context, PDF exporter
├── samples/                     # Clean synthetic multi-page PDF fixture (multi_test.pdf)
├── tests/                       # Offline pytest suite (ELA, font, report, metadata isolation)
└── docs/                        # API.md, OPERATIONS.md, pipeline screenshots
```

## Limitations

- **No fine-tuned CNN checkpoint committed:** On a fresh clone `cnn_trained` is `false`; `select_weights()` zeroes the CNN weight and relies on ELA, font consistency, and metadata until `backend/model/train.py` is run on a labelled dataset.
- **No committed accuracy benchmark:** No labelled holdout corpus or evaluation script is committed in this repository, so no detection-accuracy percentage is claimed here.
- **Synthetic validation scope:** Development tested synthetic edits and the built-in brightness, JPEG-recompression, and copy-move perturbations rather than adversarially laundered print-scan forgeries.
- **Single-pass flattened PDFs attenuate ELA:** Documents rasterized once without localized JPEG re-saving leave minimal compression-residual contrast.
- **Hardcoded local API origin:** `frontend/src/services/api.js` targets `http://localhost:8000`.

## Team and Module Ownership

Built at **ThinkRoot x Vortex'26 (NIT Trichy)** by **V Varadharajan** (Team Lead), **Abishek V.P.T**, and **L Prashanth**.

*(Note on Git history: hackathon commits were consolidated on a single workstation upstream under `V Varadharajan` and mirrored into this repository under `Abishek V.P.T`, so `git blame` does not reflect per-author file boundaries.)*

**Abishek V.P.T (Individual Module Ownership):**
- **Error-Level Analysis Engine (`backend/model/ela.py`):** Implemented in-memory `q=95` JPEG re-encoding residual extraction (`AMPLIFY = 10.0`), 10-strip horizontal spatial partitioning (`NUM_STRIPS = 10`) powering the UI confidence timeline, inter-strip variance confidence calibration, and ELA heatmap generation.
- **MSER + KMeans Font-Consistency Forensics (`backend/model/font_analysis.py`):** Built glyph-region detection via OpenCV `MSER_create` (area-bounded and capped at 500 regions to prevent dense-form stalls), per-region `[area, aspect_ratio, mean_intensity]` feature extraction, `KMeans` (`k <= 3`) majority-cluster estimation, and `z > 2.0` standard-deviation outlier localization for spliced or re-typeset text runs.
