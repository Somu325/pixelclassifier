# Wedding Photo Grouping & Quality Sorting API

A FastAPI service that ingests a batch of wedding (or any event) photos, groups them by visual similarity, detects blur, and ranks images by face-quality metrics (eye state + head tilt). The result is a structured JSON response where every group is sorted — good photos first.

---

## Table of Contents

- [Architecture Overview](#architecture-overview)
- [Project Structure](#project-structure)
- [Core Pipeline](#core-pipeline)
- [Modules](#modules)
  - [app.py](#apppy)
  - [model.py](#modelpy)
  - [blur\_detector.py](#blur_detectorpy)
  - [utils.py](#utilspy)
  - [eye\_model/](#eye_model)
- [API Reference](#api-reference)
- [Quality Scoring Logic](#quality-scoring-logic)
- [Configuration Constants](#configuration-constants)
- [Running Locally](#running-locally)
- [Dependencies](#dependencies)
- [Known Issues](#known-issues)

---

## Architecture Overview

```
Client (multipart/form-data)
        │
        ▼
  POST /upload  (FastAPI)
        │
        ├─ 1. Decode files / unzip archives
        ├─ 2. Compute CLIP embeddings  (ViT-B/32, open_clip)
        ├─ 3. DBSCAN clustering        (cosine distance)
        ├─ 4. Quality analysis per image
        │       ├─ Blur detection      (Laplacian variance)
        │       └─ Face analysis       (MediaPipe FaceMesh)
        │               ├─ Eye Aspect Ratio  → eye state
        │               └─ Landmark tilt     → head angle
        ├─ 5. Sort each cluster        (Good first, score desc)
        ├─ 6. (Optional) Persist to disk
        └─ 7. Return JSON response
```

---

## Project Structure

```
eye_classification/
├── app.py              # FastAPI application — main entry point
├── model.py            # MobileNetV2 eye-state classifier (batch inference)
├── blur_detector.py    # Standalone blur-detection helper + optional FastAPI app
├── utils.py            # File I/O helpers (save, move, unzip, clean)
└── eye_model/
    ├── config.json     # HuggingFace model config (MobileNetV2)
    └── model.safetensors  # Fine-tuned weights (~17 MB)
```

---

## Core Pipeline

### 1 — File Ingestion
`POST /upload` accepts any mix of raw image files (`.jpg`, `.jpeg`, `.png`) and `.zip` archives. Zip contents are extracted in-memory; no temporary files are written unless `store_clusters=true`.

### 2 — CLIP Embeddings
Every image is passed through **OpenCLIP ViT-B/32** (`laion2b_s34b_b79k` pretrained weights) in batches of `BATCH_SIZE=16`. Embeddings are L2-normalised so cosine distance equals Euclidean distance in the unit-sphere space.

### 3 — DBSCAN Clustering
`sklearn.cluster.DBSCAN` groups images using **cosine metric** with:
- `eps=0.05` — maximum cosine distance within a cluster (tight similarity)
- `min_samples=2` — at least 2 images to form a named group

Images that don't fit any cluster are assigned to the `"others"` bucket.

### 4 — Quality Analysis
For each image, two checks run sequentially:

| Check | Method | Threshold | Outcome on fail |
|---|---|---|---|
| Blur | Laplacian variance on 500×500 greyscale | `< 180` | Classified as **Blurry**, moved to `blur` list |
| Face quality | MediaPipe FaceMesh landmarks | EAR, tilt | Contributes to `score` |

### 5 — Sorting
Within each cluster, images are sorted by `(status_rank, -score)`:
- `Good` images (score ≥ 50, ≥ 1 face detected) sort before `Bad`
- Within the same status, higher score ranks first

### 6 — Optional Disk Persistence (`store_clusters=true`)
- Non-blurry images → `grouped/group_<N>/` with prefix `<idx>_<status>_<filename>`
- Blurry images → `blurry_rejected/blur_<score>_<filename>`
- Filename collisions are resolved with a numeric suffix counter.

---

## Modules

### `app.py`

The main FastAPI application. Owns all pipeline orchestration logic and exposes two endpoints.

**Key globals loaded at startup:**

| Symbol | Description |
|---|---|
| `model, preprocess` | OpenCLIP ViT-B/32 model and image preprocessor |
| `face_cascade` | OpenCV Haar cascade for frontal face detection |
| `face_mesh` | MediaPipe FaceMesh (up to 30 faces, landmark refinement on) |

**Internal functions:**

| Function | Signature | Purpose |
|---|---|---|
| `get_face_tilt` | `(lms) → float` | Angle between outer eye corners (landmarks 33, 263) in degrees |
| `calculate_ear` | `(lms, top, bottom, left, right) → float` | Eye Aspect Ratio from 4 landmark indices |
| `analyze_face` | `(img: np.ndarray) → list[dict]` | Runs FaceMesh on a BGR crop; returns per-face `{ear, eye_state, tilt, score}` |
| `is_blurry` | `(image_pil) → (bool, float)` | Laplacian variance blur check |
| `get_image_quality_score` | `(image_bytes) → (status, score, people, blur_score)` | Full quality pipeline for one image |
| `get_embeddings` | `(images_bytes_list) → np.ndarray` | Batch CLIP embedding computation |
| `cluster_images` | `(filenames, embeddings) → dict` | DBSCAN clustering; returns `{label: [filenames]}` |

---

### `model.py`

Loads the fine-tuned **MobileNetV2** eye-state classifier from `eye_model/` via HuggingFace `transformers`. Provides two inference helpers.

**Label map:**
- `0` → Closed eyes
- `1` → Open eyes

**Functions:**

| Function | Signature | Notes |
|---|---|---|
| `predict_image` | `(image: PIL.Image) → int` | Single-image inference; kept for compatibility |
| `predict_batch` | `(images: list[PIL.Image], batch_size=32) → list[int]` | Batched inference; significantly faster for bulk processing |

**Image transform pipeline:**
```
Resize(224×224) → ToTensor → Normalize(ImageNet mean/std)
```

> **Note:** `model.py` is currently not imported by `app.py`. The eye-state classification in `app.py` is handled directly via MediaPipe EAR, not this classifier. `model.py` is available as a standalone utility or for future integration.

---

### `blur_detector.py`

> ⚠️ **This file contains unresolved git merge conflicts** (`<<<<<<< HEAD` / `>>>>>>>` markers). It is not importable in its current state.

The intended `is_blurry` function (HEAD version) is already inlined into `app.py` and works correctly there. The conflicting branch added a standalone FastAPI app with a `/check_blur/` endpoint.

**Resolve by choosing one of:**
1. Keep only the HEAD function (no FastAPI app) — matches what `app.py` uses.
2. Keep the branch version with the `/check_blur/` endpoint for a standalone service.

---

### `utils.py`

File-system helpers. Not currently imported by `app.py` (which handles I/O inline), but available for refactoring.

| Function | Signature | Purpose |
|---|---|---|
| `save_upload_file` | `(upload_file, folder) → Path` | Saves a FastAPI `UploadFile` to disk with a UUID filename |
| `move_file_to_folder` | `(file_path, target_folder) → Path` | Moves a file; appends UUID prefix on collision |
| `unzip_to_temp` | `(zip_path) → Path` | Extracts a zip to a `tempfile` directory |
| `clean_uploads_folder` | `() → None` | Deletes all contents of `uploads/` |

**Auto-created directories on import:** `good_images/`, `bad_images/`, `uploads/`

---

### `eye_model/`

A HuggingFace-compatible fine-tuned MobileNetV2 checkpoint.

| File | Description |
|---|---|
| `config.json` | Model architecture config (`MobileNetV2ForImageClassification`, 224×224 input, 2-class output) |
| `model.safetensors` | Serialised weights (~17 MB, `float32`) |

**Key config values:**
- `depth_multiplier: 1.4` — wider than the standard MobileNetV2
- `classifier_dropout_prob: 0.2`
- `hidden_act: relu6`

---

## API Reference

### `GET /`

Health check. Returns service name and feature list.

**Response:**
```json
{
  "message": "Wedding Photo Grouping & Quality Sorting API is running",
  "features": [
    "Automatic image grouping by similarity",
    "Blur detection (blurry images separated)",
    "Quality analysis (eye state, face tilt)",
    "Sorted output (Good images first)"
  ]
}
```

---

### `POST /upload`

Upload images for grouping and quality analysis.

**Request:** `multipart/form-data`

| Field | Type | Required | Description |
|---|---|---|---|
| `files` | `UploadFile[]` | Yes | One or more `.jpg`/`.jpeg`/`.png` files, or `.zip` archives containing images |
| `store_clusters` | `bool` | No (default `false`) | If `true`, saves sorted images to disk under `grouped/` and `blurry_rejected/` |

**Response:**
```json
{
  "message": "Images grouped, analyzed, and sorted successfully",
  "total_images": 42,
  "groups": {
    "0": ["img_001.jpg", "img_005.jpg"],
    "1": ["img_002.jpg"],
    "others": ["img_099.jpg"]
  },
  "blur": [
    {
      "filename": "img_003.jpg",
      "blur_score": 45.12,
      "status": "Blurry"
    }
  ],
  "processing_time_seconds": 8.34
}
```

**Group keys:**
- Integer strings (`"0"`, `"1"`, …) — DBSCAN cluster IDs
- `"others"` — images that didn't fit any cluster (DBSCAN label `-1`)

Within each group, filenames are ordered: Good images first, then Bad, both sorted by descending quality score.

---

## Quality Scoring Logic

```
Base score = eye_score
  eye_score:  open → 100,  half-open → 50,  closed → 10

Tilt penalties (multiplicative):
  tilt > 15°  → × 0.7
  tilt > 25°  → × 0.4  (stacks with above)
  tilt > 35°  → × 0.15 (stacks with above)

If ANY face in the image has closed eyes:
  final_score × 0.3

Status:
  "Good"  if people ≥ 1  AND  final_score ≥ 50
  "Bad"   otherwise
```

Images with `blur_score < 180` are classified as **Blurry** and excluded from groups entirely — they appear only in the `blur` list.

---

## Configuration Constants

Defined at the top of `app.py`:

| Constant | Default | Description |
|---|---|---|
| `OUTPUT_FOLDER` | `"grouped"` | Root folder for saved cluster outputs |
| `BLUR_FOLDER` | `"blurry_rejected"` | Folder for blurry image saves |
| `EPS` | `0.05` | DBSCAN cosine-distance threshold |
| `MIN_SAMPLES` | `2` | Minimum cluster size |
| `BATCH_SIZE` | `16` | Images per CLIP embedding batch |

---

## Running Locally

```bash
# Install dependencies
pip install fastapi uvicorn torch torchvision open-clip-torch \
            mediapipe opencv-python-headless Pillow scikit-learn \
            transformers tqdm

# Start the server
uvicorn app:app --host 0.0.0.0 --port 8000 --reload
```

The API will be available at `http://localhost:8000`.  
Interactive docs: `http://localhost:8000/docs`

**GPU acceleration:** If a CUDA-capable GPU is present, both the CLIP model and MobileNetV2 classifier will automatically use it. No code changes required.

---

## Dependencies

| Package | Purpose |
|---|---|
| `fastapi` | Web framework |
| `uvicorn` | ASGI server |
| `torch` / `torchvision` | Deep learning runtime |
| `open-clip-torch` | CLIP ViT-B/32 embeddings |
| `mediapipe` | FaceMesh landmark detection |
| `opencv-python` | Image decoding, Laplacian, Haar cascade |
| `Pillow` | PIL image handling |
| `scikit-learn` | DBSCAN clustering |
| `transformers` | HuggingFace model loading (MobileNetV2) |
| `numpy` | Numerical operations |
| `tqdm` | Progress bars (imported, not actively used in API) |

---

## Known Issues

1. **`blur_detector.py` has unresolved merge conflicts.** The file cannot be imported until conflicts are resolved. The blur logic it contains is already duplicated and working inside `app.py`.

2. **`model.py` is unused by `app.py`.** The MobileNetV2 classifier is loaded but never called during the `/upload` pipeline. Eye state is determined via MediaPipe EAR instead.

3. **`utils.py` is unused by `app.py`.** File I/O is handled inline. `utils.py` exists as a utility module but is not wired in.

4. **In-memory processing.** All image bytes are held in RAM simultaneously. For very large batches (thousands of high-resolution images), memory pressure can be significant. Consider streaming or chunked processing for production use.
