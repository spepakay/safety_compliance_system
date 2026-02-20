"""
Kafka Client for Event Monitoring
Monitors Kafka topics for real-time event stream
"""
import logging
import json
import threading
import time
from typing import Dict, List, Optional, Callable
from collections import deque

logger = logging.getLogger(__name__)


class KafkaEventMonitor:
    """
    Monitors Kafka topic for safety events
    """
    
    def __init__(self, 
                 bootstrap_servers: str = 'localhost:9092',
                 topic: str = 'safety-events',
                 enabled: bool = True):
        """
        Initialize Kafka monitor
        
        Args:
            bootstrap_servers: Kafka bootstrap servers
            topic: Topic name to monitor
            enabled: Whether monitoring is enabled
        """
        self.bootstrap_servers = bootstrap_servers
        self.topic = topic
        self.enabled = enabled
        self.consumer = None
        self._monitoring = False
        self._monitor_thread: Optional[threading.Thread] = None
        self.recent_events = deque(maxlen=1000)  # Keep last 1000 events
        self._event_lock = threading.Lock()
        self._stats = {
            'total_events': 0,
            'events_per_minute': 0,
            'last_event_time': None,
            'start_time': None
        }
        self._stats_lock = threading.Lock()
    
    def start(self):
        """Start monitoring"""
        if not self.enabled:
            logger.info("Kafka monitoring disabled - using HTTP fallback only")
            return
        
        if self._monitoring:
            logger.warning("Kafka monitor already running")
            return
        
        # If we reach here, Kafka is enabled - attempt connection
        try:
            from kafka import KafkaConsumer
            from kafka.errors import KafkaError, NoBrokersAvailable
            
            # Try to create consumer with timeout
            try:
                self.consumer = KafkaConsumer(
                    self.topic,
                    bootstrap_servers=self.bootstrap_servers.split(','),
                    group_id='gradio-monitor',
                    value_deserializer=lambda m: json.loads(m.decode('utf-8')),
                    auto_offset_reset='latest',  # Only new messages
                    enable_auto_commit=True,
                    consumer_timeout_ms=1000,
                    session_timeout_ms=10000,      # 10 seconds (default)
                    request_timeout_ms=30000,       # 30 seconds (must be > session_timeout)
                    heartbeat_interval_ms=3000,     # 3 seconds (should be < session_timeout/3)
                    api_version=(0, 10, 1)  # Specify API version
                )
            except NoBrokersAvailable:
                logger.warning(f"Kafka brokers not available at {self.bootstrap_servers}. "
                             f"Kafka monitoring disabled. Pipeline will use HTTP fallback.")
                self.enabled = False
                return
            except Exception as e:
                logger.warning(f"Failed to connect to Kafka: {e}. "
                             f"Kafka monitoring disabled. Pipeline will use HTTP fallback.")
                self.enabled = False
                return
            
            self._monitoring = True
            self._stats['start_time'] = time.time()
            
            self._monitor_thread = threading.Thread(
                target=self._monitor_loop,
                daemon=True,
                name="kafka-monitor"
            )
            self._monitor_thread.start()
            
            logger.info(f"Kafka monitor started: topic={self.topic}")
            
        except ImportError:
            logger.warning("kafka-python not installed. Kafka monitoring disabled. "
                         "Install with: pip install kafka-python")
            self.enabled = False
        except Exception as e:
            logger.warning(f"Failed to start Kafka monitor: {e}. "
                         f"Kafka monitoring disabled. Pipeline will use HTTP fallback.")
            self.enabled = False
    
    def stop(self):
        """Stop monitoring"""
        self._monitoring = False
        
        if self.consumer:
            try:
                self.consumer.close()
            except:
                pass
            self.consumer = None
        
        if self._monitor_thread:
            self._monitor_thread.join(timeout=2)
        
        logger.info("Kafka monitor stopped")
    
    def _monitor_loop(self):
        """Main monitoring loop"""
        if not self.consumer:
            return
        
        events_this_minute = 0
        minute_start = time.time()
        
        while self._monitoring:
            try:
                # Poll for messages
                message_batch = self.consumer.poll(timeout_ms=1000)
                
                for topic_partition, messages in message_batch.items():
                    for message in messages:
                        try:
                            event_data = message.value
                            
                            # Extract event payload
                            if isinstance(event_data, dict):
                                payload = event_data.get('payload', event_data)
                            else:
                                payload = event_data
                            
                            # Add to recent events
                            with self._event_lock:
                                self.recent_events.append({
                                    'event': payload,
                                    'timestamp': time.time(),
                                    'kafka_offset': message.offset,
                                    'partition': topic_partition.partition
                                })
                            
                            # Update stats
                            with self._stats_lock:
                                self._stats['total_events'] += 1
                                self._stats['last_event_time'] = time.time()
                                events_this_minute += 1
                                
                                # Calculate events per minute
                                elapsed = time.time() - minute_start
                                if elapsed >= 60:
                                    self._stats['events_per_minute'] = events_this_minute
                                    events_this_minute = 0
                                    minute_start = time.time()
                            
                        except Exception as e:
                            logger.error(f"Error processing Kafka message: {e}")
                
            except Exception as e:
                if self._monitoring:  # Only log if still monitoring
                    logger.error(f"Error in Kafka monitor loop: {e}")
                time.sleep(1)
    
    def get_recent_events(self, count: int = 50) -> List[Dict]:
        """
        Get recent events
        
        Args:
            count: Number of events to return
        
        Returns:
            List of recent events
        """
        with self._event_lock:
            events = list(self.recent_events)
            return events[-count:]
    
    def get_stats(self) -> Dict:
        """
        Get monitoring statistics
        
        Returns:
            Statistics dictionary
        """
        with self._stats_lock:
            stats = self._stats.copy()
            
            # Calculate average rate
            if stats['start_time']:
                elapsed = time.time() - stats['start_time']
                if elapsed > 0:
                    stats['average_events_per_second'] = stats['total_events'] / elapsed
                else:
                    stats['average_events_per_second'] = 0
            else:
                stats['average_events_per_second'] = 0
            
            stats['recent_event_count'] = len(self.recent_events)
            stats['is_monitoring'] = self._monitoring
            
            return stats
    
    def clear_events(self):
        """Clear recent events buffer"""
        with self._event_lock:
            self.recent_events.clear()

