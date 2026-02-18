import sys
import time
import json

from app.services.s3_service import s3_service, ImageNotFoundError, S3DownloadError
from app.services.rekognition_service import rekognition_service, RekognitionAPIError
from app.services.image_analyzer import analyze_image


def _sep(title: str) -> None:
    print(f"\n{'=' * 60}")
    print(f"  {title}")
    print("=" * 60)


def _timed(label: str, fn, *args, **kwargs):
    """Run fn(*args, **kwargs), print elapsed time, return result."""
    print(f"\n▶  {label}...")
    t0 = time.perf_counter()
    result = fn(*args, **kwargs)
    elapsed = time.perf_counter() - t0
    print(f"   ⏱  {elapsed:.3f}s")
    return result


def test_image_analysis(s3_key: str) -> None:
    # ── Step 1: Download from S3 ──────────────────────────────────────────────
    _sep("STEP 1 — Download from S3")
    print(f"   Key: {s3_key}")
    try:
        image_bytes, content_type = _timed(
            "Downloading image", s3_service.download_image, s3_key
        )
    except ImageNotFoundError:
        print(f"❌  Image not found in S3: {s3_key}")
        sys.exit(1)
    except S3DownloadError as e:
        print(f"❌  S3 download failed: {e}")
        sys.exit(1)

    size_kb = len(image_bytes) / 1024
    print(f"   ✅ Downloaded {size_kb:.1f} KB  |  content-type: {content_type}")

    # ── Step 2: detect_labels ─────────────────────────────────────────────────
    _sep("STEP 2 — Rekognition: detect_labels")
    try:
        labels_resp = _timed("detect_labels", rekognition_service.detect_labels, image_bytes)
        labels = labels_resp.get("Labels", [])
        print(f"   Labels found: {len(labels)}\n")
        for lbl in labels:
            print(f"   • {lbl['Name']:<30} confidence: {lbl['Confidence']:.1f}%")
    except RekognitionAPIError as e:
        print(f"❌  detect_labels failed: {e}")

    # ── Step 3: detect_faces ──────────────────────────────────────────────────
    _sep("STEP 3 — Rekognition: detect_faces")
    try:
        faces_resp = _timed("detect_faces", rekognition_service.detect_faces, image_bytes)
        faces = faces_resp.get("FaceDetails", [])
        print(f"   Faces found: {len(faces)}\n")
        for i, face in enumerate(faces, 1):
            bb = face.get("BoundingBox", {})
            age = face.get("AgeRange", {})
            smile = face.get("Smile", {})
            eyes_open = face.get("EyesOpen", {})
            emotions = sorted(
                face.get("Emotions", []), key=lambda e: e["Confidence"], reverse=True
            )
            print(f"   Face {i}:")
            print(f"     BoundingBox : left={bb.get('Left', 0):.3f}  top={bb.get('Top', 0):.3f}  "
                  f"w={bb.get('Width', 0):.3f}  h={bb.get('Height', 0):.3f}")
            print(f"     Age range   : {age.get('Low', '?')}–{age.get('High', '?')}")
            print(f"     Smile       : {smile.get('Value')}  ({smile.get('Confidence', 0):.1f}%)")
            print(f"     Eyes open   : {eyes_open.get('Value')}  ({eyes_open.get('Confidence', 0):.1f}%)")
            if emotions:
                top = emotions[0]
                print(f"     Top emotion : {top['Type']}  ({top['Confidence']:.1f}%)")
    except RekognitionAPIError as e:
        print(f"❌  detect_faces failed: {e}")

    # ── Step 4: Full image_analyzer pipeline ──────────────────────────────────
    _sep("STEP 4 — Full analyze_image pipeline")
    try:
        result = _timed("analyze_image", analyze_image, image_bytes)
        print(f"\n   Result:\n")
        print(json.dumps(result, indent=4))

        status = result.get("status")
        if status == "good":
            print(f"\n   ✅  VERDICT: GOOD  "
                  f"(rating={result['metadata']['rating']}, "
                  f"confidence={result['metadata']['confidence']:.4f})")
        elif status == "bad":
            print(f"\n   ❌  VERDICT: BAD  (reason={result.get('reason')})")
        else:
            print(f"\n   ⚠️   VERDICT: ERROR  ({result.get('error_message')})")
    except Exception as e:
        print(f"❌  analyze_image raised unexpectedly: {e}")

    _sep("DONE")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python test_rekognition.py <s3_key>")
        print("Example: python test_rekognition.py user123/event456/test.jpg")
        sys.exit(1)

    test_image_analysis(sys.argv[1])
