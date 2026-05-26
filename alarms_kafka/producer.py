import os
import json
import time
import random
from datetime import datetime
from kafka import KafkaProducer

# Environment variables for cloud-ready setup
BOOTSTRAP_SERVERS = os.getenv('KAFKA_BOOTSTRAP_SERVERS', 'localhost:9092')
TOPIC = os.getenv('KAFKA_TOPIC', 'safety_violations')

VIOLATION_TYPES = ['No Helmet', 'Forklift Overspeed', 'Unauthorized Zone Entry', 'No Safety Vest']
LOCATION_IDS = ['Zone-A', 'Zone-B', 'Dock-1', 'Aisle-4']

def get_producer():
    return KafkaProducer(
        bootstrap_servers=BOOTSTRAP_SERVERS,
        value_serializer=lambda v: json.dumps(v).encode('utf-8')
    )

def simulate_violation():
    violation = {
        "event_id": f"evt-{random.randint(1000, 9999)}",
        "violation_type": random.choice(VIOLATION_TYPES),
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "location_id": random.choice(LOCATION_IDS),
        "mock_image_path": f"/tmp/mock_cameras/{random.randint(1,100)}.jpg"
    }
    return violation

def main():
    print(f"Connecting to Kafka at {BOOTSTRAP_SERVERS}...")
    producer = get_producer()
    print(f"Connected. Starting to generate events on topic '{TOPIC}'...")
    
    try:
        while True:
            event = simulate_violation()
            producer.send(TOPIC, value=event)
            print(f"Produced event: {event}")
            time.sleep(random.uniform(2.0, 5.0)) # Random delay between 2 and 5 seconds
    except KeyboardInterrupt:
        print("\nStopping producer...")
    finally:
        producer.close()

if __name__ == "__main__":
    main()
