from app.models.schemas import ImageProcessJob
from pydantic import ValidationError

print("--- Schema Validation Test ---")

# Test with snake_case (correct)
try:
    job1 = ImageProcessJob(
        raw_image_id="507f1f77bcf86cd799439011123",
        s3_key="test/img.jpg",
        user_id="507f1f77bcf86cd799439012345",
        sub_event_id="507f1f77bcf86cd799439013456",
        created_at="2025-02-18T10:00:00Z"
    )
    print("✅ snake_case input valid")
except ValidationError as e:
    print(f"❌ snake_case failed: {e}")

# Test with camelCase (should fail)
try:
    job2 = ImageProcessJob(
        rawImageId="507f1f77bcf86cd799439011123",
        s3Key="test/img.jpg",
        userId="507f1f77bcf86cd799439012345",
        subEventId="507f1f77bcf86cd799439013456",
        createdAt="2025-02-18T10:00:00Z"
    )
    print("❌ camelCase input ALLOWED (Unexpected!)")
except ValidationError:
    print("✅ camelCase input rejected (Correct)")
