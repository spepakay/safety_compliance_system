import os
import json
from io import BytesIO
from kafka import KafkaConsumer
from pymongo import MongoClient
from minio import Minio
from minio.error import S3Error

# Kafka Config
BOOTSTRAP_SERVERS = os.getenv('KAFKA_BOOTSTRAP_SERVERS', 'localhost:9092')
TOPIC = os.getenv('KAFKA_TOPIC', 'safety_violations')
GROUP_ID = os.getenv('KAFKA_GROUP_ID', 'safety_group')

# MongoDB Config
MONGO_URI = os.getenv('MONGO_URI', 'mongodb://localhost:27017/')
DB_NAME = os.getenv('MONGO_DB_NAME', 'warehouse_safety')
COLLECTION_NAME = os.getenv('MONGO_COLLECTION_NAME', 'violations')

# MinIO Config
MINIO_ENDPOINT = os.getenv('MINIO_ENDPOINT', 'localhost:9000')
MINIO_ACCESS_KEY = os.getenv('MINIO_ACCESS_KEY', 'minioadmin')
MINIO_SECRET_KEY = os.getenv('MINIO_SECRET_KEY', 'minioadmin')
MINIO_BUCKET = os.getenv('MINIO_BUCKET', 'violations')

# Initialize DB
mongo_client = MongoClient(MONGO_URI)
db = mongo_client[DB_NAME]
collection = db[COLLECTION_NAME]

# Initialize MinIO
minio_client = Minio(
    MINIO_ENDPOINT,
    access_key=MINIO_ACCESS_KEY,
    secret_key=MINIO_SECRET_KEY,
    secure=False # Set to True if using https (e.g., actual S3)
)

def ensure_bucket_exists():
    found = minio_client.bucket_exists(MINIO_BUCKET)
    if not found:
        minio_client.make_bucket(MINIO_BUCKET)
        print(f"Created bucket '{MINIO_BUCKET}'")
    else:
        print(f"Bucket '{MINIO_BUCKET}' already exists")

def get_consumer():
    return KafkaConsumer(
        TOPIC,
        bootstrap_servers=BOOTSTRAP_SERVERS,
        group_id=GROUP_ID,
        api_version=(3, 8, 0), 
        reconnect_backoff_ms=5000,
        value_deserializer=lambda x: json.loads(x.decode('utf-8'))
    )

def upload_placeholder_image(event_id):
    # Create a dummy image payload (e.g., simple bytes pretending to be an image)
    dummy_data = b"This is a placeholder for the violation image."
    data_stream = BytesIO(dummy_data)
    object_name = f"images/{event_id}.jpg"
    
    try:
        minio_client.put_object(
            MINIO_BUCKET,
            object_name,
            data_stream,
            length=len(dummy_data),
            content_type="image/jpeg"
        )
        return f"{MINIO_ENDPOINT}/{MINIO_BUCKET}/{object_name}"
    except S3Error as e:
        print(f"Failed to upload image: {e}")
        return None

def main():
    print(f"Connecting to MinIO at {MINIO_ENDPOINT}...")
    ensure_bucket_exists()
    
    print(f"Connecting to Kafka at {BOOTSTRAP_SERVERS}...")
    consumer = get_consumer()
    print(f"Listening for events on topic '{TOPIC}'...")

    for message in consumer:
        event = message.value
        print(f"Received event: {event}")
        
        # 1. Upload mock image to MinIO
        image_url = upload_placeholder_image(event['event_id'])
        if image_url:
            event['uploaded_image_url'] = image_url
            
        # 2. Save metadata to MongoDB
        result = collection.insert_one(event)
        print(f"Saved to MongoDB with _id: {result.inserted_id}\n")

if __name__ == "__main__":
    main()
