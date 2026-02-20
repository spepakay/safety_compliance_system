"""
Kafka Producer for Event Publishing
Publishes safety events to Kafka topic for worker consumption
"""
import logging
import json
import time
from typing import Dict, Optional

logger = logging.getLogger(__name__)


class KafkaEventProducer:
    """
    Kafka producer for safety compliance events
    Publishes events to Kafka topic with error handling and fallback support
    """
    
    def __init__(self,
                 bootstrap_servers: str = 'localhost:9092',
                 topic: str = 'safety-events',
                 client_id: Optional[str] = None,
                 enable_kafka: bool = True,
                 acks: str = 'all',
                 retries: int = 3):
        """
        Initialize Kafka producer
        
        Args:
            bootstrap_servers: Kafka broker addresses (comma-separated)
            topic: Kafka topic name
            client_id: Client identifier (optional)
            enable_kafka: Enable/disable Kafka (for testing)
            acks: Number of acknowledgments required ('all', '0', '1')
            retries: Number of retry attempts
        """
        self.bootstrap_servers = bootstrap_servers
        self.topic = topic
        self.client_id = client_id
        self.enable_kafka = enable_kafka
        self.acks = acks
        self.retries = retries
        self.producer = None
        
        # Statistics
        self._stats = {
            'events_published': 0,
            'events_failed': 0,
            'connection_errors': 0,
            'last_publish_time': None
        }
        
        if self.enable_kafka:
            try:
                from kafka import KafkaProducer
                from kafka.errors import KafkaError
                
                self.producer = KafkaProducer(
                    bootstrap_servers=bootstrap_servers.split(','),
                    value_serializer=lambda v: json.dumps(v).encode('utf-8'),
                    acks=acks,
                    retries=retries,
                    max_in_flight_requests_per_connection=1,
                    client_id=client_id,
                    request_timeout_ms=10000,
                    delivery_timeout_ms=30000
                )
                logger.info(f"Kafka producer initialized: topic={topic}, servers={bootstrap_servers}")
            except ImportError:
                logger.error("kafka-python not installed. Install with: pip install kafka-python")
                self.enable_kafka = False
            except Exception as e:
                logger.error(f"Failed to initialize Kafka producer: {e}", exc_info=True)
                self.enable_kafka = False
    
    def publish_event(self, event: Dict, device_type: str = 'cpu') -> bool:
        """
        Publish event to Kafka topic
        
        Args:
            event: Event dictionary (from event.to_dict() or event.payload)
            device_type: Device type ('cpu' or 'cuda')
            
        Returns:
            True if published successfully, False otherwise
        """
        if not self.enable_kafka or not self.producer:
            logger.debug("Kafka disabled or producer not available")
            return False
        
        try:
            # Add metadata to event
            kafka_event = {
                'event_id': event.get('id'),
                'camera_id': event.get('camera_id'),
                'rule_id': event.get('rule_id'),
                'timestamp': event.get('timestamp'),
                'severity': event.get('severity'),
                'payload': event,  # Full event payload
                'source': 'edge_device',
                'device_type': device_type,
                'published_at': time.time()
            }
            
            # Publish to Kafka (async, but we wait for result)
            future = self.producer.send(self.topic, kafka_event)
            
            # Wait for confirmation (with timeout)
            try:
                record_metadata = future.get(timeout=10)
                self._stats['events_published'] += 1
                self._stats['last_publish_time'] = time.time()
                
                logger.debug(f"Event published to Kafka: {event.get('id')} "
                           f"(topic={record_metadata.topic}, "
                           f"partition={record_metadata.partition}, "
                           f"offset={record_metadata.offset})")
                return True
                
            except Exception as e:
                self._stats['events_failed'] += 1
                logger.error(f"Failed to publish event to Kafka (timeout/error): {e}")
                return False
            
        except Exception as e:
            self._stats['events_failed'] += 1
            self._stats['connection_errors'] += 1
            logger.error(f"Failed to publish event to Kafka: {e}", exc_info=True)
            return False
    
    def check_connection(self) -> bool:
        """
        Check if Kafka producer is connected and healthy
        
        Returns:
            True if connected, False otherwise
        """
        if not self.enable_kafka or not self.producer:
            return False
        
        try:
            # Try to get metadata (this will fail if not connected)
            metadata = self.producer.list_topics(timeout=5)
            return True
        except Exception as e:
            logger.debug(f"Kafka connection check failed: {e}")
            return False
    
    def flush(self):
        """Flush all pending messages"""
        if self.producer:
            try:
                self.producer.flush(timeout=10)
                logger.debug("Kafka producer flushed")
            except Exception as e:
                logger.warning(f"Failed to flush Kafka producer: {e}")
    
    def close(self):
        """Close Kafka producer"""
        if self.producer:
            try:
                self.flush()
                self.producer.close()
                logger.info("Kafka producer closed")
            except Exception as e:
                logger.error(f"Error closing Kafka producer: {e}")
    
    def get_stats(self) -> Dict:
        """Get producer statistics"""
        return {
            **self._stats,
            'enabled': self.enable_kafka,
            'connected': self.check_connection() if self.enable_kafka else False,
            'topic': self.topic,
            'bootstrap_servers': self.bootstrap_servers
        }

