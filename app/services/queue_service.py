import redis
import json
from typing import Optional
from app.config import settings
from app.utils.logger import logger
from app.models.schemas import ImageProcessJob

QUEUE_NAME = "image_processing_queue"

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
        Pop item from right of queue (FIFO since pushed to left).
        Blocking with 1s timeout.
        """
        try:
            # brpop returns tuple (queue_name, value) or None
            result = self.client.brpop(QUEUE_NAME, timeout=1)
            
            if not result:
                return None
            
            _, raw_data = result
            
            try:
                job_dict = json.loads(raw_data)
                job = ImageProcessJob(**job_dict)
                logger.info(f"Job received: {job.raw_image_id}")
                return job
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse job JSON: {e}")
                return None
            except Exception as e:
                logger.error(f"Validation error for job: {e}")
                return None
                
        except redis.RedisError as e:
            logger.error(f"Redis error in get_job: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error in get_job: {e}")
            return None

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
