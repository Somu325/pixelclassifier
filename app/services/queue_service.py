import redis
import json
from typing import Optional
from app.config import settings
from app.utils.logger import logger
from app.models.schemas import ImageProcessJob

QUEUE_NAME = "image_processing_queue"
PROCESSING_QUEUE = "image_processing_queue:processing"

class QueueService:
    def __init__(self):
        try:
            # ssl_cert_reqs=None is needed for some environments (like macOS) to avoid SSL errors with Upstash
            self.client = redis.from_url(settings.REDIS_URL, decode_responses=True, ssl_cert_reqs=None)
            self.client.ping()
            logger.info("Redis Queue Service initialized")
        except Exception as e:
            logger.error(f"Failed to connect to Redis: {e}")
            raise e

    def get_job(self) -> Optional[ImageProcessJob]:
        """
        Atomically move a job from the main queue to the processing queue (BRPOPLPUSH).
        Job stays in :processing until ack_job() is called, so restarts can recover it.
        """
        try:
            raw_data = self.client.brpoplpush(QUEUE_NAME, PROCESSING_QUEUE, timeout=1)

            if not raw_data:
                return None

            try:
                job_dict = json.loads(raw_data)
                job = ImageProcessJob(**job_dict)
                logger.info(f"Job received: {job.raw_image_id}")
                return job
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse job JSON: {e}")
                self.client.lrem(PROCESSING_QUEUE, 1, raw_data)
                return None
            except Exception as e:
                logger.error(f"Validation error for job: {e}")
                self.client.lrem(PROCESSING_QUEUE, 1, raw_data)
                return None

        except redis.RedisError as e:
            logger.error(f"Redis error in get_job: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error in get_job: {e}")
            return None

    def ack_job(self, job: ImageProcessJob) -> None:
        """Remove a successfully processed job from the processing queue."""
        try:
            self.client.lrem(PROCESSING_QUEUE, 1, job.model_dump_json())
        except Exception as e:
            logger.error(f"Failed to ack job {job.raw_image_id}: {e}")

    def recover_processing_jobs(self) -> int:
        """On startup, re-queue any jobs stranded in :processing from a previous crash."""
        try:
            count = 0
            while True:
                raw_data = self.client.rpoplpush(PROCESSING_QUEUE, QUEUE_NAME)
                if raw_data is None:
                    break
                count += 1
            if count:
                logger.warning(f"Recovered {count} stranded jobs from processing queue")
            return count
        except Exception as e:
            logger.error(f"Failed to recover processing jobs: {e}")
            return 0

    def push_job(self, job: ImageProcessJob) -> bool:
        try:
            self.client.lpush(QUEUE_NAME, job.model_dump_json())
            logger.info(f"Job queued: {job.raw_image_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to push job: {e}")
            return False

    def get_queue_length(self) -> int:
        try:
            return self.client.llen(QUEUE_NAME)
        except Exception as e:
            logger.error(f"Error getting queue length: {e}")
            return 0

    def close(self):
        if self.client:
            self.client.close()
            logger.info("Redis connection closed")

queue_service = QueueService()
