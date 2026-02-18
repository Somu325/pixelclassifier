from fastapi import APIRouter
from app.services.queue_service import queue_service
from app.services.s3_service import s3_service
from app.services.nodejs_service import nodejs_service

router = APIRouter(prefix="/health", tags=["Health"])

@router.get("/")
def health_check():
    return {"status": "ok"}

@router.get("/ready")
def readiness_check():
    queue_len = queue_service.get_queue_length()
    return {
        "status": "ready",
        "services": {
            "queue": "connected",
            "s3": "initialized",
            "nodejs": "configured"
        },
        "queue_length": queue_len
    }
