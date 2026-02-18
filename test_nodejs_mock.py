from app.services.nodejs_service import nodejs_service
import requests
from unittest.mock import patch, MagicMock

test_result = {
    "raw_image_id": "507f1f77bcf86cd799439011",
    "status": "good",
    "metadata": {
        "confidence": 0.95,
        "rating": 85,
        "tags": ["test"]
    }
}

print("--- Node.js API Send Test ---")

# Mock the requests.post to avoid actual network call if Node is down
# But we also want to see what happens if we TRY to connect.
# Let's try real connection first, if it fails, we assume Node is down (expected)
# but verify the logic.

print(f"Target URL: {nodejs_service.api_url}/api/internal/process-result")
print(f"API Key start: {nodejs_service.api_key[:5]}...")

# 1. Test logic with Mock
with patch('requests.post') as mock_post:
    mock_post.return_value.status_code = 200
    mock_post.return_value.text = "OK"
    
    success = nodejs_service.send_result(test_result)
    
    print(f"Mocked Send Result: {success}")
    
    # Verify call args
    args, kwargs = mock_post.call_args
    print(f"Called URL: {args[0]}")
    print(f"Headers keys: {list(kwargs['headers'].keys())}")
    print(f"Headers X-API-Key present: {'X-API-Key' in kwargs['headers']}")
    
    if success and 'X-API-Key' in kwargs['headers']:
        print("✅ Service logic matches requirements")
    else:
        print("❌ Service logic mismatch")

# 2. Test Real Connection (Optional, just to see)
try:
    print("\nAttempting real connection to localhost:7000...")
    success = nodejs_service.send_result(test_result)
    print(f"Real connection result: {success}")
except Exception as e:
    print(f"Real connection failed (expected if Node not running): {e}")
