import time
import boto3
from typing import Dict, Any
from botocore.exceptions import ClientError
from app.config import settings
from app.utils.logger import logger


class RekognitionError(Exception):
    """Base exception for Rekognition errors"""
    pass


class RekognitionAPIError(RekognitionError):
    """API call failed"""
    pass


class RekognitionService:
    def __init__(self):
        self.client = boto3.client(
            "rekognition",
            region_name=settings.AWS_REGION,
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        )
        logger.info("Rekognition Service initialized")

    def detect_labels(self, image_bytes: bytes) -> Dict[str, Any]:
        for attempt in range(3):
            try:
                return self.client.detect_labels(
                    Image={"Bytes": image_bytes},
                    MaxLabels=25,
                    MinConfidence=70,
                    Features=["GENERAL_LABELS", "IMAGE_PROPERTIES"],
                )
            except ClientError as e:
                if e.response["Error"]["Code"] == "ThrottlingException" and attempt < 2:
                    wait = 2 ** attempt
                    logger.warning(f"Rekognition throttled (detect_labels), retrying in {wait}s")
                    time.sleep(wait)
                else:
                    logger.error(f"Rekognition detect_labels error: {e}")
                    raise RekognitionAPIError(str(e)) from e

    def detect_faces(self, image_bytes: bytes) -> Dict[str, Any]:
        for attempt in range(3):
            try:
                return self.client.detect_faces(
                    Image={"Bytes": image_bytes},
                    Attributes=["ALL"],
                )
            except ClientError as e:
                if e.response["Error"]["Code"] == "ThrottlingException" and attempt < 2:
                    wait = 2 ** attempt
                    logger.warning(f"Rekognition throttled (detect_faces), retrying in {wait}s")
                    time.sleep(wait)
                else:
                    logger.error(f"Rekognition detect_faces error: {e}")
                    raise RekognitionAPIError(str(e)) from e

    def detect_moderation_labels(self, image_bytes: bytes) -> Dict[str, Any]:
        """
        Detect unsafe or inappropriate content in an image.

        Returns a dict with 'ModerationLabels' (list of dicts with Name, Confidence,
        ParentName) and 'ModerationModelVersion'.
        """
        try:
            return self.client.detect_moderation_labels(
                Image={"Bytes": image_bytes},
                MinConfidence=60,
            )
        except ClientError as e:
            logger.error(f"Rekognition detect_moderation_labels error: {e}")
            raise RekognitionAPIError(str(e)) from e


rekognition_service = RekognitionService()
