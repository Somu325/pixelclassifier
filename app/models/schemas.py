from pydantic import BaseModel, field_validator
from typing import Literal, List, Optional

class ImageProcessJob(BaseModel):
    raw_image_id: str
    s3_key: str
    user_id: str
    sub_event_id: str
    created_at: str  # ISO timestamp string
    
    @field_validator('raw_image_id', 's3_key', 'user_id', 'sub_event_id')
    @classmethod
    def validate_not_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError('Field cannot be empty')
        return v.strip()
    
    @field_validator('raw_image_id', 'user_id', 'sub_event_id')
    @classmethod
    def validate_object_id(cls, v: str) -> str:
        if len(v) != 24:
            raise ValueError('Must be 24 character MongoDB ObjectId')
        return v

class ProcessResultGood(BaseModel):
    raw_image_id: str
    status: Literal["good"]
    metadata: dict
    
    @field_validator('metadata')
    @classmethod
    def validate_metadata(cls, v: dict) -> dict:
        # Ensure required fields with defaults
        return {
            'confidence': v.get('confidence', 0.5),
            'rating': v.get('rating', 50),
            'tags': v.get('tags', [])
        }

class ProcessResultBad(BaseModel):
    raw_image_id: str
    status: Literal["bad"]
    reason: str
    metadata: dict = {'rating': 0}

class ProcessResultError(BaseModel):
    raw_image_id: str
    status: Literal["error"]
    error_message: str
