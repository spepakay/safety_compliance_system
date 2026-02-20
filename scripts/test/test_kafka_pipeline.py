#!/usr/bin/env python3
"""
Kafka Event Pipeline Test Script
Tests the Kafka-based event publishing and consumption pipeline

Usage:
    python scripts/test/test_kafka_pipeline.py
    python scripts/test/test_kafka_pipeline.py --kafka-server localhost:9092
    python scripts/test/test_kafka_pipeline.py --mongodb-uri mongodb://localhost:27017/
"""

import argparse
import logging
import sys
import time
from pathlib import Path
from typing import Dict

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def test_kafka_producer(kafka_servers: str, topic: str, num_events: int = 10):
    """Test Kafka producer"""
    logger.info("=" * 80)
    logger.info("Testing Kafka Producer")
    logger.info("=" * 80)
    
    try:
        from edge.device_agent.kafka_producer import KafkaEventProducer
        
        producer = KafkaEventProducer(
            bootstrap_servers=kafka_servers,
            topic=topic,
            client_id='test_producer',
            enable_kafka=True
        )
        
        if not producer.enable_kafka:
            logger.error("Kafka producer not available")
            return False
        
        # Check connection
        if not producer.check_connection():
            logger.error("Cannot connect to Kafka broker")
            return False
        
        logger.info(f"Connected to Kafka: {kafka_servers}")
        
        # Publish test events
        success_count = 0
        for i in range(num_events):
            test_event = {
                'id': f'test_event_{i:04d}',
                'camera_id': f'cam_{i % 4 + 1:02d}',
                'rule_id': 'test_rule_001',
                'timestamp': time.time(),
                'severity': 'high',
                'track_ids': [i],
                'bboxes': [[10, 10, 100, 100]],
                'zone_id': 'test_zone',
                'details': {'test': True, 'event_number': i},
                'confidence': 0.95
            }
            
            success = producer.publish_event(test_event, device_type='cpu')
            if success:
                success_count += 1
                logger.debug(f"Published event {i+1}/{num_events}: {test_event['id']}")
            else:
                logger.warning(f"Failed to publish event {i+1}/{num_events}")
            
            time.sleep(0.1)  # Small delay between publishes
        
        # Flush and close
        producer.flush()
        producer.close()
        
        stats = producer.get_stats()
        logger.info(f"Producer Stats: {stats}")
        logger.info(f"Successfully published {success_count}/{num_events} events")
        
        return success_count == num_events
        
    except ImportError:
        logger.error("kafka-python not installed. Install with: pip install kafka-python")
        return False
    except Exception as e:
        logger.error(f"Kafka producer test failed: {e}", exc_info=True)
        return False


def test_kafka_consumer(kafka_servers: str, topic: str, group_id: str, timeout: int = 30):
    """Test Kafka consumer"""
    logger.info("=" * 80)
    logger.info("Testing Kafka Consumer")
    logger.info("=" * 80)
    
    try:
        from kafka import KafkaConsumer
        import json
        
        consumer = KafkaConsumer(
            topic,
            bootstrap_servers=kafka_servers.split(','),
            group_id=group_id,
            value_deserializer=lambda m: json.loads(m.decode('utf-8')),
            auto_offset_reset='earliest',
            enable_auto_commit=True,
            consumer_timeout_ms=timeout * 1000
        )
        
        logger.info(f"Consuming from Kafka: topic={topic}, group={group_id}")
        
        events_consumed = 0
        start_time = time.time()
        
        try:
            for message in consumer:
                event_data = message.value
                events_consumed += 1
                logger.info(f"Consumed event {events_consumed}: {event_data.get('event_id')} "
                          f"(partition={message.partition}, offset={message.offset})")
                
                if time.time() - start_time > timeout:
                    logger.info(f"Timeout reached after {timeout}s")
                    break
        except Exception as e:
            if "ConsumerTimeout" in str(type(e)):
                logger.info("Consumer timeout (no more messages)")
            else:
                raise
        
        consumer.close()
        
        logger.info(f"Consumed {events_consumed} events")
        return events_consumed > 0
        
    except ImportError:
        logger.error("kafka-python not installed. Install with: pip install kafka-python")
        return False
    except Exception as e:
        logger.error(f"Kafka consumer test failed: {e}", exc_info=True)
        return False


def test_mongodb_storage(mongo_uri: str, db_name: str):
    """Test MongoDB storage"""
    logger.info("=" * 80)
    logger.info("Testing MongoDB Storage")
    logger.info("=" * 80)
    
    try:
        from backend.services.event_service.mongo_storage import MongoEventStorage
        
        storage = MongoEventStorage(
            mongo_uri=mongo_uri,
            db_name=db_name,
            collection_name='test_events'
        )
        
        # Store test event
        test_event = {
            'id': 'test_mongo_event_001',
            'camera_id': 'cam_001',
            'rule_id': 'test_rule',
            'timestamp': time.time(),
            'severity': 'high',
            'status': 'new',
            'track_ids': [1, 2],
            'bboxes': [[10, 10, 100, 100]],
            'zone_id': 'test_zone',
            'details': {'test': True},
            'confidence': 0.95
        }
        
        doc_id = storage.store_event(test_event)
        logger.info(f"Stored event in MongoDB: {doc_id}")
        
        # Retrieve event
        retrieved = storage.get_event('test_mongo_event_001')
        if retrieved:
            logger.info(f"Retrieved event from MongoDB: {retrieved.get('event_id')}")
        else:
            logger.error("Failed to retrieve event from MongoDB")
            return False
        
        # Get stats
        stats = storage.get_stats()
        logger.info(f"MongoDB Stats: {stats}")
        
        storage.close()
        
        return True
        
    except ImportError:
        logger.error("pymongo not installed. Install with: pip install pymongo")
        return False
    except Exception as e:
        logger.error(f"MongoDB storage test failed: {e}", exc_info=True)
        return False


def test_end_to_end(kafka_servers: str, topic: str, mongo_uri: str, db_name: str):
    """Test end-to-end pipeline: Producer -> Kafka -> Consumer -> MongoDB"""
    logger.info("=" * 80)
    logger.info("Testing End-to-End Pipeline")
    logger.info("=" * 80)
    
    # Step 1: Produce events
    logger.info("Step 1: Producing events to Kafka...")
    if not test_kafka_producer(kafka_servers, topic, num_events=5):
        logger.error("Failed to produce events")
        return False
    
    time.sleep(2)  # Wait for events to be available
    
    # Step 2: Consume events and store in MongoDB
    logger.info("Step 2: Consuming events from Kafka and storing in MongoDB...")
    try:
        from kafka import KafkaConsumer
        from backend.services.event_service.mongo_storage import MongoEventStorage
        import json
        
        # Initialize MongoDB storage
        storage = MongoEventStorage(
            mongo_uri=mongo_uri,
            db_name=db_name,
            collection_name='test_events'
        )
        
        # Initialize consumer
        consumer = KafkaConsumer(
            topic,
            bootstrap_servers=kafka_servers.split(','),
            group_id='test_e2e_consumer',
            value_deserializer=lambda m: json.loads(m.decode('utf-8')),
            auto_offset_reset='earliest',
            enable_auto_commit=True,
            consumer_timeout_ms=10000
        )
        
        events_stored = 0
        for message in consumer:
            event_data = message.value
            event_payload = event_data.get('payload', event_data)
            
            kafka_metadata = {
                'topic': message.topic,
                'partition': message.partition,
                'offset': message.offset
            }
            
            doc_id = storage.store_event(event_payload, kafka_metadata)
            events_stored += 1
            logger.info(f"Stored event {events_stored} in MongoDB: {event_payload.get('id')} "
                       f"(MongoDB ID: {doc_id})")
        
        consumer.close()
        storage.close()
        
        logger.info(f"End-to-end test: Stored {events_stored} events in MongoDB")
        return events_stored > 0
        
    except Exception as e:
        logger.error(f"End-to-end test failed: {e}", exc_info=True)
        return False


def main():
    parser = argparse.ArgumentParser(description='Test Kafka Event Pipeline')
    parser.add_argument('--kafka-server', type=str, default='localhost:9092',
                       help='Kafka bootstrap servers (comma-separated)')
    parser.add_argument('--kafka-topic', type=str, default='safety-events',
                       help='Kafka topic name')
    parser.add_argument('--mongodb-uri', type=str, default='mongodb://localhost:27017/',
                       help='MongoDB connection URI')
    parser.add_argument('--mongodb-db', type=str, default='safety_compliance',
                       help='MongoDB database name')
    parser.add_argument('--test', type=str, choices=['producer', 'consumer', 'mongodb', 'e2e', 'all'],
                       default='all', help='Which test to run')
    parser.add_argument('--num-events', type=int, default=10,
                       help='Number of test events to produce')
    parser.add_argument('--debug', action='store_true',
                       help='Enable debug logging')
    
    args = parser.parse_args()
    
    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)
    
    results = {}
    
    if args.test in ['producer', 'all']:
        results['producer'] = test_kafka_producer(
            args.kafka_server,
            args.kafka_topic,
            num_events=args.num_events
        )
    
    if args.test in ['consumer', 'all']:
        results['consumer'] = test_kafka_consumer(
            args.kafka_server,
            args.kafka_topic,
            group_id='test_consumer_group',
            timeout=30
        )
    
    if args.test in ['mongodb', 'all']:
        results['mongodb'] = test_mongodb_storage(
            args.mongodb_uri,
            args.mongodb_db
        )
    
    if args.test in ['e2e', 'all']:
        results['e2e'] = test_end_to_end(
            args.kafka_server,
            args.kafka_topic,
            args.mongodb_uri,
            args.mongodb_db
        )
    
    # Print summary
    logger.info("")
    logger.info("=" * 80)
    logger.info("Test Summary")
    logger.info("=" * 80)
    for test_name, result in results.items():
        status = "PASS" if result else "FAIL"
        logger.info(f"  {test_name}: {status}")
    
    all_passed = all(results.values())
    logger.info("=" * 80)
    logger.info(f"Overall: {'PASS' if all_passed else 'FAIL'}")
    logger.info("=" * 80)
    
    return 0 if all_passed else 1


if __name__ == '__main__':
    sys.exit(main())

