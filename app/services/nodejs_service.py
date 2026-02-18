import requests
import time
import json
from app.config import settings
from app.utils.logger import logger

class NodeJSService:
    def __init__(self):
        self.api_url = settings.NODEJS_API_URL
        self.api_key = settings.INTERNAL_API_KEY
        # Ensure URL doesn't end with slash to avoid double slashes
        if self.api_url.endswith('/'):
            self.api_url = self.api_url[:-1]
            
    def send_result(self, result_data: dict) -> bool:
        """
        Send processing result back to Node.js backend.
        Retries 3 times with exponential backoff on failure.
        """
        url = f"{self.api_url}/api/internal/process-result"
        headers = {
            "Content-Type": "application/json",
            "X-API-Key": self.api_key
        }
        
        max_retries = 3
        
        for attempt in range(1, max_retries + 1):
            try:
                logger.info(f"Sending result to Node.js (attempt {attempt}/{max_retries})")
                
                # Log usage of redacted API key for debugging
                # key_preview = f"{self.api_key[:4]}...{self.api_key[-4:]}" if len(self.api_key) > 8 else "***"
                # logger.debug(f"Target: {url}, Key: {key_preview}")
                
                response = requests.post(
                    url,
                    json=result_data,
                    headers=headers,
                    timeout=10
                )
                
                if response.status_code >= 200 and response.status_code < 300:
                    logger.info(f"Successfully sent result for {result_data.get('raw_image_id', 'unknown')}")
                    return True
                else:
                    logger.error(f"Failed to send result. Status: {response.status_code}, Response: {response.text}")
                    
            except requests.exceptions.Timeout:
                logger.error(f"Request timed out (attempt {attempt}/{max_retries})")
            except requests.exceptions.ConnectionError:
                logger.error(f"Connection error (attempt {attempt}/{max_retries}) - Is Node.js running at {self.api_url}?")
            except requests.exceptions.RequestException as e:
                logger.error(f"Request exception: {e}")
            except Exception as e:
                logger.error(f"Unexpected error sending result: {e}")
            
            # If not the last attempt, backoff and retry
            if attempt < max_retries:
                sleep_time = 2 ** (attempt - 1)  # 1s, 2s, 4s...
                logger.info(f"Retrying in {sleep_time} seconds...")
                time.sleep(sleep_time)
        
        logger.error("All attempts to send result failed")
        return False

nodejs_service = NodeJSService()
