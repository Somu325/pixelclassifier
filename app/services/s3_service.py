import boto3
import botocore
from io import BytesIO
from app.config import settings
from app.utils.logger import logger

class ImageNotFoundError(Exception):
    pass

class S3DownloadError(Exception):
    pass

class S3Service:
    def __init__(self):
        self.bucket_name = settings.AWS_S3_BUCKET
        self.region = settings.AWS_REGION
        self.client = boto3.client(
            's3',
            region_name=self.region,
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY
        )
        logger.info(f"S3 Service initialized for bucket: {self.bucket_name}")

    def download_image(self, s3_key: str) -> tuple[bytes, str]:
        """
        Download image from S3 into memory.
        Returns tuple of (image_bytes, content_type)
        """
        try:
            logger.info(f"Downloading image: {s3_key}")
            
            # Use 'ResponseContentType' to get metadata if needed, but get_object returns ContentType in response
            response = self.client.get_object(
                Bucket=self.bucket_name,
                Key=s3_key
            )
            
            content_type = response.get('ContentType', 'application/octet-stream')
            file_stream = BytesIO(response['Body'].read())
            image_bytes = file_stream.getvalue()
            
            logger.info(f"Downloaded {len(image_bytes)} bytes from {s3_key}")
            return image_bytes, content_type
            
        except botocore.exceptions.ClientError as e:
            error_code = e.response['Error']['Code']
            if error_code == "NoSuchKey" or error_code == "404":
                logger.error(f"Image not found in S3: {s3_key}")
                raise ImageNotFoundError(f"Image not found: {s3_key}")
            else:
                logger.error(f"S3 ClientError downloading {s3_key}: {str(e)}")
                raise S3DownloadError(f"S3 error: {str(e)}")
                
        except Exception as e:
            logger.error(f"Unexpected error downloading {s3_key}: {str(e)}")
            raise S3DownloadError(f"Unexpected error: {str(e)}")

s3_service = S3Service()

if __name__ == "__main__":
    from app.config import settings
    print(f"S3 Service ready for bucket: {settings.AWS_S3_BUCKET}")
