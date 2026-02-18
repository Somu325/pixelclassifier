from pydantic_settings import BaseSettings
from pydantic import field_validator

class Config(BaseSettings):
    AWS_REGION: str
    AWS_S3_BUCKET: str
    AWS_ACCESS_KEY_ID: str
    AWS_SECRET_ACCESS_KEY: str
    REDIS_URL: str
    NODEJS_API_URL: str
    INTERNAL_API_KEY: str
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    LOG_LEVEL: str = "INFO"
    ENVIRONMENT: str = "development"

    @field_validator('INTERNAL_API_KEY')
    @classmethod
    def validate_api_key(cls, v: str) -> str:
        if len(v) < 32:
            raise ValueError('INTERNAL_API_KEY must be at least 32 characters')
        return v

    @field_validator('AWS_S3_BUCKET')
    @classmethod
    def validate_bucket(cls, v: str) -> str:
        if not v:
            raise ValueError('AWS_S3_BUCKET must not be empty')
        return v

    @field_validator('REDIS_URL')
    @classmethod
    def validate_redis_url(cls, v: str) -> str:
        if not (v.startswith('redis://') or v.startswith('rediss://')):
            raise ValueError("REDIS_URL must start with 'redis://' or 'rediss://'")
        return v

    class Config:
        env_file = ".env"
        case_sensitive = True

settings = Config()
