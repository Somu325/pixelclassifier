from typing import Dict, List, Tuple
from app.services.rekognition_service import rekognition_service, RekognitionAPIError
from app.utils.logger import logger


def get_primary_face(faces_response: Dict) -> Dict:
    """Return the largest face by bounding box area, or empty dict if none detected."""
    best, best_area = {}, 0.0
    for face in faces_response.get("FaceDetails", []):
        bb = face.get("BoundingBox", {})
        area = bb.get("Width", 0) * bb.get("Height", 0)
        if area > best_area:
            best, best_area = face, area
    return best


def has_closed_eyes(faces_response: Dict) -> bool:
    """Return True if the primary face has eyes that appear closed (EyesOpen confidence < 60%)."""
    face = get_primary_face(faces_response)
    if not face:
        return False
    eyes_open = face.get("EyesOpen", {})
    return not eyes_open.get("Value", True) or eyes_open.get("Confidence", 100) < 60


def calculate_sharpness_score(labels_response: Dict, faces_response: Dict = None) -> float:
    """
    Derive a sharpness score (0–100).

    For portraits, uses face-level Quality.Sharpness from detect_faces as the
    primary signal. Falls back to inverting the confidence of 'Blurred' / 'Out
    of Focus' labels when no face quality data is available.
    Returns 100.0 when no blur signal is found.
    """
    if faces_response is not None:
        face = get_primary_face(faces_response)
        face_sharpness = face.get("Quality", {}).get("Sharpness")
        if face_sharpness is not None:
            return float(face_sharpness)

    blur_labels = {"blurred", "out of focus"}
    for label in labels_response.get("Labels", []):
        if label.get("Name", "").lower() in blur_labels:
            return max(0.0, 100.0 - label.get("Confidence", 0))
    return 100.0


def calculate_brightness_score(labels_response: Dict, faces_response: Dict = None) -> float:
    """
    Derive a brightness score (0–100).

    For portraits, uses face-level Quality.Brightness from detect_faces as the
    primary signal. Falls back to ImageProperties.Quality.Brightness, then to
    inverting the confidence of 'Dark' / 'Underexposed' labels.
    Returns 70.0 as a neutral default when no signal is found.
    """
    if faces_response is not None:
        face = get_primary_face(faces_response)
        face_brightness = face.get("Quality", {}).get("Brightness")
        if face_brightness is not None:
            return float(face_brightness)

    image_props = labels_response.get("ImageProperties", {})
    quality = image_props.get("Quality", {})
    if "Brightness" in quality:
        return float(quality["Brightness"])

    dark_labels = {"dark", "underexposed", "low light"}
    for label in labels_response.get("Labels", []):
        if label.get("Name", "").lower() in dark_labels:
            return max(0.0, 100.0 - label.get("Confidence", 0))

    return 70.0


def extract_tags(labels_response: Dict) -> List[str]:
    """
    Return up to 10 lowercase label names whose Rekognition confidence exceeds 80%.
    """
    tags = []
    for label in labels_response.get("Labels", []):
        if label.get("Confidence", 0) > 80:
            tags.append(label["Name"].lower())
        if len(tags) >= 10:
            break
    return tags


def calculate_overall_quality(faces: Dict, labels: Dict) -> Tuple[int, float]:
    """
    Compute a composite quality rating (0–100) and confidence (0.0–1.0).

    Weights:
      - Sharpness  40%
      - Brightness 30%
      - Face quality (Sharpness + Brightness from Rekognition face quality) 30%
        Falls back to sharpness score when no faces are present.
    """
    sharpness = calculate_sharpness_score(labels, faces)
    brightness = calculate_brightness_score(labels, faces)

    primary_face = get_primary_face(faces)
    if primary_face:
        face_quality = primary_face.get("Quality", {})
        face_sharpness = face_quality.get("Sharpness", sharpness)
        face_brightness = face_quality.get("Brightness", brightness)
        face_score = (face_sharpness + face_brightness) / 2
    else:
        face_score = sharpness

    rating = int(sharpness * 0.4 + brightness * 0.3 + face_score * 0.3)
    rating = max(0, min(100, rating))

    label_confidences = [l.get("Confidence", 0) for l in labels.get("Labels", [])]
    confidence = round(sum(label_confidences) / len(label_confidences) / 100, 4) if label_confidences else 0.5

    return rating, confidence


def analyze_image(image_bytes: bytes) -> Dict:
    """
    Run a multi-stage Rekognition analysis and classify the image as good, bad, or error.

    Filtering rules applied in order:
      1. Closed eyes  → bad / closed_eyes
      2. Blur         → bad / blur        (sharpness < 50)
      3. Too dark     → bad / dark        (brightness < 30)
      4. Low quality  → bad / quality     (rating < 60)
      5. All pass     → good
    """
    logger.info("Analyzing image with Rekognition...")

    try:
        logger.info("Detecting labels...")
        labels = rekognition_service.detect_labels(image_bytes)
        logger.info(f"Labels detected: {len(labels.get('Labels', []))}")

        logger.info("Detecting faces...")
        faces = rekognition_service.detect_faces(image_bytes)
        face_count = len(faces.get("FaceDetails", []))
        logger.info(f"Faces detected: {face_count}")

        # Rule 1: blur
        sharpness = calculate_sharpness_score(labels, faces)
        logger.info(f"Sharpness score: {sharpness}")
        if sharpness < 40:
            logger.info("Rule triggered: blur")
            return {
                "status": "bad",
                "reason": "blur",
                "metadata": {"rating": 25, "sharpness": sharpness},
            }

        # Rule 2: darkness
        brightness = calculate_brightness_score(labels, faces)
        logger.info(f"Brightness score: {brightness}")
        if brightness < 25:
            logger.info("Rule triggered: dark")
            return {
                "status": "bad",
                "reason": "dark",
                "metadata": {"rating": 20, "brightness": brightness},
            }

        # Rule 3: closed eyes (portrait-only)
        if face_count > 0 and has_closed_eyes(faces):
            logger.info("Rule triggered: closed_eyes")
            return {
                "status": "bad",
                "reason": "closed_eyes",
                "metadata": {"rating": 30, "faces_detected": face_count},
            }

        # Rule 4: overall quality
        rating, confidence = calculate_overall_quality(faces, labels)
        logger.info(f"Overall quality — rating: {rating}, confidence: {confidence}")
        if rating < 55:
            logger.info("Rule triggered: quality")
            return {
                "status": "bad",
                "reason": "quality",
                "metadata": {"rating": rating, "confidence": confidence},
            }

        # All checks passed
        tags = extract_tags(labels)
        logger.info(f"Image passed all checks — tags: {tags}")
        return {
            "status": "good",
            "metadata": {
                "confidence": confidence,
                "rating": rating,
                "tags": tags,
                "faces_detected": face_count,
            },
        }

    except RekognitionAPIError as e:
        logger.error(f"Rekognition API error during analysis: {e}")
        return {"status": "error", "error_message": f"Rekognition API error: {str(e)}"}
    except Exception as e:
        logger.error(f"Unexpected error during image analysis: {e}", exc_info=True)
        return {"status": "error", "error_message": f"Analysis error: {str(e)}"}
