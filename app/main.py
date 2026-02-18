import threading
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from app.config import settings
from app.utils.logger import logger
from app.services.queue_service import queue_service
from app.services.s3_service import s3_service
from app.routers import health

def _run_worker(stop_event: threading.Event):
    from app.services.nodejs_service import nodejs_service
    from app.services.image_analyzer import analyze_image
    from app.services.s3_service import ImageNotFoundError, S3DownloadError
    from app.services.rekognition_service import RekognitionAPIError

    logger.info("🤖 Worker thread started")
    while not stop_event.is_set():
        job = None
        try:
            job = queue_service.get_job()
            if job is None:
                continue

            logger.info(f"📥 Job received: {job.raw_image_id}")
            try:
                image_bytes, _ = s3_service.download_image(job.s3_key)
                result = analyze_image(image_bytes)
                result["raw_image_id"] = job.raw_image_id
            except (ImageNotFoundError, S3DownloadError) as e:
                result = {"raw_image_id": job.raw_image_id, "status": "error", "reason": "s3_failed"}
                logger.error(f"S3 error for {job.raw_image_id}: {e}")
            except RekognitionAPIError as e:
                result = {"raw_image_id": job.raw_image_id, "status": "error", "reason": "rekognition_failed"}
                logger.error(f"Rekognition error for {job.raw_image_id}: {e}")
            except Exception as e:
                result = {"raw_image_id": job.raw_image_id, "status": "error", "reason": "processing_failed"}
                logger.error(f"Processing error for {job.raw_image_id}: {e}", exc_info=True)

            sent = nodejs_service.send_result(result)
            if sent:
                queue_service.ack_job(job)
            else:
                logger.warning(f"Result not sent for {job.raw_image_id} — job stays in :processing for recovery")
        except Exception as e:
            logger.error(f"Worker loop error: {e}", exc_info=True)

    logger.info("🛑 Worker thread stopped")

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("🚀 PixelValid AI Server starting...")
    logger.info(f"Environment: {settings.ENVIRONMENT}")
    logger.info(f"Node.js API: {settings.NODEJS_API_URL}")

    try:
        recovered = queue_service.recover_processing_jobs()
        if recovered:
            logger.info(f"♻️  Re-queued {recovered} jobs from previous crash")
        queue_len = queue_service.get_queue_length()
        logger.info(f"Redis connected. Queue length: {queue_len}")
        logger.info(f"S3 Service initialized for bucket: {s3_service.bucket_name}")
        logger.info("✅ All services initialized")

        stop_event = threading.Event()
        worker_thread = threading.Thread(target=_run_worker, args=(stop_event,), daemon=True, name="worker")
        worker_thread.start()

        yield

    except Exception as e:
        logger.error(f"❌ Startup failed: {e}")
        raise e
    finally:
        logger.info("👋 Shutting down...")
        stop_event.set()
        worker_thread.join(timeout=10)
        queue_service.close()
        logger.info("✅ Cleanup complete")

app = FastAPI(
    title="PixelValid AI Server",
    version="1.0.0",
    description="AI Image Processing Worker",
    lifespan=lifespan
)

# CORS Middleware
origins = [settings.NODEJS_API_URL]
# Add localhost for development testing
if settings.ENVIRONMENT == "development":
    origins.append("http://localhost:3000")
    origins.append("http://localhost:7000")

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include Routers
app.include_router(health.router)

@app.get("/")
def root():
    return {
        "service": "PixelValid AI",
        "status": "running",
        "version": "1.0.0"
    }
