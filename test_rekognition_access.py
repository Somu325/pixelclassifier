import boto3
from app.config import settings

def test_rekognition_access():
    try:
        # Create Rekognition client
        rekognition = boto3.client(
            'rekognition',
            region_name=settings.AWS_REGION,
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY
        )
        
        # Try a simple operation (list collections - won't create anything)
        response = rekognition.list_collections()
        
        print("✅ SUCCESS! Rekognition is accessible")
        print(f"Region: {settings.AWS_REGION}")
        print(f"Collections: {response.get('CollectionIds', [])}")
        return True
        
    except rekognition.exceptions.AccessDeniedException:
        print("❌ ACCESS DENIED - Your IAM user needs Rekognition permissions")
        return False
        
    except Exception as e:
        print(f"❌ ERROR: {e}")
        return False

if __name__ == "__main__":
    test_rekognition_access()