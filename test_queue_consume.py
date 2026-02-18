from app.services.queue_service import queue_service
import time
import signal
import sys

def signal_handler(sig, frame):
    print("\nTests stopped.")
    sys.exit(0)

signal.signal(signal.SIGINT, signal_handler)

print("Waiting for jobs (5 seconds)...")
# We will wait for a short time only to verify connection
try:
    # Check if we can ping first
    queue_service.client.ping()
    print("✅ Redis connection successful")
    
    # Try to get a job (non-blocking for test or short timeout)
    # The actual code uses timeout=1
    job = queue_service.get_job()
    if job:
        print(f"✅ Got job: {job.raw_image_id}")
        print(f"   S3 Key: {job.s3_key}")
        # Build a fake job to push back if needed, but for now just consume
    else:
        print("⚠️ No jobs received (Queue empty or timeout)")

except Exception as e:
    print(f"❌ Redis error: {e}")
