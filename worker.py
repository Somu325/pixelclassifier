import signal
import sys
from typing import Dict, Any
from app.services.queue_service import queue_service
from app.services.s3_service import s3_service, ImageNotFoundError, S3DownloadError
from app.services.nodejs_service import nodejs_service
from app.services.image_analyzer import analyze_image
from app.services.rekognition_service import RekognitionAPIError
from app.models.schemas import ImageProcessJob
from app.utils.logger import logger
from app.config import settings

shutdown_requested = False


def signal_handler(signum, frame):
    global shutdown_requested
    logger.info("⚠️ Shutdown signal received, finishing current job...")
    shutdown_requested = True


signal.signal(signal.SIGTERM, signal_handler)
signal.signal(signal.SIGINT, signal_handler)


def process_image_rekognition(job: ImageProcessJob) -> Dict[str, Any]:
    logger.info(f"📸 Processing image: {job.raw_image_id}")
    logger.info(f"   S3 Key: {job.s3_key}")
    try:
        image_bytes, content_type = s3_service.download_image(job.s3_key)
        size_mb = len(image_bytes) / (1024 * 1024)
        logger.info(f"✅ Downloaded {size_mb:.2f} MB from S3")

        logger.info("🔍 Analyzing with AWS Rekognition...")
        result = analyze_image(image_bytes)
        result["raw_image_id"] = job.raw_image_id

        if result["status"] == "good":
            logger.info(f"✅ GOOD image - Rating: {result['metadata']['rating']}")
        elif result["status"] == "bad":
            logger.info(f"❌ BAD image - Reason: {result['reason']}")
        else:
            logger.error(f"⚠️ ERROR - {result.get('error_message')}")

        return result

    except ImageNotFoundError as e:
        logger.error(f"Image not found in S3 for {job.raw_image_id}: {e}")
        return {"raw_image_id": job.raw_image_id, "status": "error", "reason": "image_not_found"}
    except S3DownloadError as e:
        logger.error(f"S3 download error for {job.raw_image_id}: {e}")
        return {"raw_image_id": job.raw_image_id, "status": "error", "reason": "s3_download_failed"}
    except RekognitionAPIError as e:
        logger.error(f"Rekognition API error for {job.raw_image_id}: {e}")
        return {"raw_image_id": job.raw_image_id, "status": "error", "reason": "rekognition_failed"}
    except Exception as e:
        logger.error(f"Unexpected error processing {job.raw_image_id}: {e}", exc_info=True)
        return {"raw_image_id": job.raw_image_id, "status": "error", "reason": "processing_failed"}


def main():
    logger.info("🤖 PixelValid Worker with AWS Rekognition starting...")
    logger.info(f"📊 Environment: {settings.ENVIRONMENT}")
    logger.info(f"🔗 Node.js API: {settings.NODEJS_API_URL}")
    logger.info(f"☁️  AWS Region: {settings.AWS_REGION}")
    logger.info(f"📦 S3 Bucket: {settings.AWS_S3_BUCKET}")
    logger.info(f"📮 Queue: image_processing_queue")
    logger.info("⏸️  Press Ctrl+C to stop")
    logger.info("=" * 60)

    while not shutdown_requested:
        job = queue_service.get_job()
        if job is None:
            continue

        logger.info(f"📥 Job received: {job.raw_image_id}")
        try:
            result = process_image_rekognition(job)
            logger.info(f"✅ Processing complete for {job.raw_image_id}")
            success = nodejs_service.send_result(result)
            if success:
                logger.info(f"📤 Result sent successfully for {job.raw_image_id}")
            else:
                logger.warning(f"⚠️ Failed to send result for {job.raw_image_id}")
        except Exception as e:
            logger.error(f"❌ Error handling job {job.raw_image_id}: {e}", exc_info=True)
            try:
                nodejs_service.send_result({
                    "raw_image_id": job.raw_image_id,
                    "status": "error",
                    "reason": "worker_exception",
                })
            except Exception as send_err:
                logger.error(f"Failed to send error result: {send_err}")
            continue

    queue_service.close()
    logger.info("🛑 Worker shutdown complete")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        logger.info("KeyboardInterrupt received")
        sys.exit(0)
    except Exception as e:
        logger.error(f"💥 Fatal error: {e}", exc_info=True)
        sys.exit(1)
