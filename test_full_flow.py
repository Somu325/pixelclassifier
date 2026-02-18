import sys
import json
from datetime import datetime, timezone

from app.services.queue_service import queue_service
from app.models.schemas import ImageProcessJob


DUMMY_RAW_IMAGE_ID = "aabbccddeeff001122334455"
DUMMY_USER_ID      = "112233445566778899aabbcc"
DUMMY_SUB_EVENT_ID = "ffeeddccbbaa998877665544"


def push_test_job(s3_key: str) -> None:
    job = ImageProcessJob(
        raw_image_id=DUMMY_RAW_IMAGE_ID,
        s3_key=s3_key,
        user_id=DUMMY_USER_ID,
        sub_event_id=DUMMY_SUB_EVENT_ID,
        created_at=datetime.now(timezone.utc).isoformat(),
    )

    print("\n📋  Job to be queued:")
    print(json.dumps(job.model_dump(), indent=4))

    queue_len_before = queue_service.get_queue_length()
    ok = queue_service.push_job(job)

    if not ok:
        print("\n❌  Failed to push job to Redis queue.")
        sys.exit(1)

    queue_len_after = queue_service.get_queue_length()
    print(f"\n✅  Job queued successfully!")
    print(f"   Queue depth: {queue_len_before} → {queue_len_after}")

    print("\n" + "=" * 60)
    print("  NEXT STEPS")
    print("=" * 60)
    print("\n1. Start the worker in another terminal:")
    print("   python worker.py")
    print("\n2. The worker will:")
    print("   • Pop this job from Redis")
    print("   • Download the image from S3")
    print("   • Analyse it with AWS Rekognition")
    print("   • Send the result to Node.js")
    print("\n3. Watch the worker logs for:")
    print(f"   📥 Job received: {DUMMY_RAW_IMAGE_ID}")
    print(f"   ✅ GOOD image  OR  ❌ BAD image")
    print("\n4. Check Node.js logs to confirm the result arrived.")
    print("\n" + "=" * 60)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python test_full_flow.py <s3_key>")
        print("Example: python test_full_flow.py user123/event456/photo.jpg")
        sys.exit(1)

    push_test_job(sys.argv[1])
