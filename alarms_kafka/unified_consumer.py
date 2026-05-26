"""
Unified Event Consumer

Consumes all event types from Kafka and stores them in MongoDB:
- General events (safety, access, environmental, fire, equipment, fleet, security)
- Vision analytics (actions, behaviors, PPE, poses, crowds, falls)

Features:
- Multi-topic subscription
- Domain-specific handlers
- Alert generation
- Statistics tracking
- Optional Redis caching for real-time alerts
"""

import os
import json
import argparse
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List, Callable
from kafka import KafkaConsumer
from pymongo import MongoClient, ASCENDING, DESCENDING
from pymongo.database import Database

# Optional Redis support
try:
    import redis
    REDIS_AVAILABLE = True
except ImportError:
    REDIS_AVAILABLE = False


# =============================================================================
# CONFIGURATION
# =============================================================================

BOOTSTRAP_SERVERS = os.getenv('KAFKA_BOOTSTRAP_SERVERS', 'localhost:9092')
GROUP_ID = os.getenv('KAFKA_GROUP_ID', 'unified_consumer_group')

# Topics to subscribe to
TOPICS = {
    'all': os.getenv('KAFKA_TOPIC_ALL', 'all_events'),
    'safety': os.getenv('KAFKA_TOPIC_SAFETY', 'safety_violations'),
    'access': os.getenv('KAFKA_TOPIC_ACCESS', 'access_control'),
    'environmental': os.getenv('KAFKA_TOPIC_ENV', 'environmental'),
    'fire': os.getenv('KAFKA_TOPIC_FIRE', 'fire_safety'),
    'equipment': os.getenv('KAFKA_TOPIC_EQUIPMENT', 'equipment'),
    'fleet': os.getenv('KAFKA_TOPIC_FLEET', 'fleet'),
    'security': os.getenv('KAFKA_TOPIC_SECURITY', 'security'),
    'vision': os.getenv('KAFKA_TOPIC_VISION', 'vision_events'),
    'alerts': os.getenv('KAFKA_TOPIC_ALERTS', 'alerts'),
    'vision_alerts': os.getenv('KAFKA_TOPIC_VISION_ALERTS', 'vision_alerts'),
}

# MongoDB Config
MONGO_URI = os.getenv('MONGO_URI', 'mongodb://localhost:27017/')
DB_NAME = os.getenv('MONGO_DB_NAME', 'unified_events')

# Collections
COLLECTIONS = {
    'events': 'all_events',
    'alerts': 'alerts',
    'incidents': 'incidents',
    'safety_violations': 'safety_violations',
    'access_logs': 'access_logs',
    'environmental_readings': 'environmental_readings',
    'equipment_telemetry': 'equipment_telemetry',
    'fleet_telemetry': 'fleet_telemetry',
    'security_events': 'security_events',
    'vision_events': 'vision_events',
    'ppe_violations': 'ppe_violations',
    'statistics': 'event_statistics',
}

# Redis Config (optional)
REDIS_HOST = os.getenv('REDIS_HOST', 'localhost')
REDIS_PORT = int(os.getenv('REDIS_PORT', '6379'))
REDIS_DB = int(os.getenv('REDIS_DB', '0'))

# Alert thresholds
ALERT_SEVERITIES = ['critical', 'high']


# =============================================================================
# EVENT HANDLERS
# =============================================================================

class UnifiedEventHandler:
    """Handles all event types with domain-specific processing."""

    def __init__(
        self,
        db: Database,
        redis_client: Optional[Any] = None,
    ):
        self.db = db
        self.redis = redis_client

        # Statistics
        self.stats = {
            'total_processed': 0,
            'by_domain': {},
            'by_severity': {},
            'alerts_raised': 0,
            'incidents_logged': 0,
            'errors': 0,
        }

        # Domain handlers
        self.handlers: Dict[str, Callable] = {
            'safety': self._handle_safety_event,
            'access': self._handle_access_event,
            'access_control': self._handle_access_event,
            'environmental': self._handle_environmental_event,
            'fire': self._handle_fire_event,
            'equipment': self._handle_equipment_event,
            'fleet': self._handle_fleet_event,
            'security': self._handle_security_event,
            'vision': self._handle_vision_event,
        }

    def process_event(self, event: Dict[str, Any], topic: str) -> bool:
        """Process an incoming event."""
        try:
            # Determine domain
            domain = event.get('_domain') or self._infer_domain(event, topic)
            severity = event.get('severity', 'info')

            # Update stats
            self.stats['total_processed'] += 1
            self.stats['by_domain'][domain] = self.stats['by_domain'].get(domain, 0) + 1
            self.stats['by_severity'][severity] = self.stats['by_severity'].get(severity, 0) + 1

            # Add processing metadata
            event['_processed_at'] = datetime.now(timezone.utc).isoformat()
            event['_topic'] = topic

            # Store in main events collection
            self._store_event(event)

            # Handle by domain
            handler = self.handlers.get(domain)
            if handler:
                handler(event)

            # Check for alerts
            if severity in ALERT_SEVERITIES:
                self._raise_alert(event, domain)

            # Publish to Redis for real-time updates
            if self.redis and severity in ALERT_SEVERITIES:
                self._publish_to_redis(event, domain)

            return True

        except Exception as e:
            print(f"Error processing event: {e}")
            self.stats['errors'] += 1
            return False

    def _infer_domain(self, event: Dict[str, Any], topic: str) -> str:
        """Infer event domain from event content or topic."""
        # Check for analytics_type (vision events)
        if 'analytics_type' in event:
            return 'vision'

        # Check for category field
        category = event.get('category', '')
        if category:
            return category

        # Infer from topic
        topic_domain_map = {
            'safety': 'safety',
            'access': 'access',
            'environmental': 'environmental',
            'fire': 'fire',
            'equipment': 'equipment',
            'fleet': 'fleet',
            'security': 'security',
            'vision': 'vision',
        }

        for key, domain in topic_domain_map.items():
            if key in topic:
                return domain

        return 'unknown'

    def _store_event(self, event: Dict[str, Any]) -> str:
        """Store event in MongoDB."""
        result = self.db[COLLECTIONS['events']].insert_one(event.copy())
        return str(result.inserted_id)

    def _raise_alert(self, event: Dict[str, Any], domain: str) -> None:
        """Create and store an alert."""
        alert = {
            'event_id': event.get('event_id'),
            'domain': domain,
            'severity': event.get('severity'),
            'timestamp': event.get('timestamp'),
            'summary': self._generate_alert_summary(event, domain),
            'acknowledged': False,
            'created_at': datetime.now(timezone.utc).isoformat(),
            'source_event': event,
        }

        self.db[COLLECTIONS['alerts']].insert_one(alert)
        self.stats['alerts_raised'] += 1

        print(f"  ALERT: {alert['summary']}")

    def _generate_alert_summary(self, event: Dict[str, Any], domain: str) -> str:
        """Generate human-readable alert summary."""
        severity = event.get('severity', 'unknown').upper()

        summaries = {
            'safety': lambda e: f"Safety: {e.get('violation_type', 'violation')}",
            'access': lambda e: f"Access: {e.get('type', 'event')} - {e.get('result', {}).get('denial_reason', '')}",
            'environmental': lambda e: f"Environmental: Threshold exceeded",
            'fire': lambda e: f"Fire: {e.get('type', 'alarm')} - {e.get('device', {}).get('type', '')}",
            'equipment': lambda e: f"Equipment: {e.get('maintenance', {}).get('predicted_failure', 'anomaly')}",
            'fleet': lambda e: f"Fleet: {e.get('alerts', {})}",
            'security': lambda e: f"Security: {e.get('type', 'event')} - {e.get('status', '')}",
            'vision': lambda e: self._vision_alert_summary(e),
        }

        generator = summaries.get(domain, lambda e: f"{domain} alert")
        return f"[{severity}] {generator(event)}"

    def _vision_alert_summary(self, event: Dict[str, Any]) -> str:
        """Generate vision-specific alert summary."""
        analytics_type = event.get('analytics_type', '')

        if analytics_type == 'ppe_compliance':
            return f"PPE Violation: {event.get('violation_items', [])}"
        elif analytics_type == 'action_recognition':
            action = event.get('action', 'unknown')
            if event.get('fall_type'):
                return f"Fall Detected: {event.get('fall_type')}"
            return f"Unsafe Action: {action}"
        elif analytics_type == 'behavior_analysis':
            return f"Anomalous Behavior: {event.get('behavior', 'unknown')}"
        elif analytics_type == 'zone_monitoring':
            return f"Zone Violation: {event.get('violation_type', 'unknown')}"
        elif analytics_type == 'face_analysis':
            return f"Fatigue Detected: PERCLOS {event.get('perclos', 0):.1f}%"
        elif analytics_type == 'anomaly_detection':
            if event.get('is_near_miss'):
                return "Near Miss Detected"
            return "Dangerous Interaction"
        elif analytics_type == 'crowd_analysis':
            return f"Overcrowding: {event.get('person_count', 0)} people"
        else:
            return f"Vision: {analytics_type}"

    def _publish_to_redis(self, event: Dict[str, Any], domain: str) -> None:
        """Publish alert to Redis for real-time subscribers."""
        if not self.redis:
            return

        try:
            channel = f"alerts:{domain}"
            message = json.dumps({
                'event_id': event.get('event_id'),
                'severity': event.get('severity'),
                'domain': domain,
                'summary': self._generate_alert_summary(event, domain),
                'timestamp': event.get('timestamp'),
            }, default=str)

            self.redis.publish(channel, message)

            # Also add to a list for recent alerts
            self.redis.lpush('recent_alerts', message)
            self.redis.ltrim('recent_alerts', 0, 99)  # Keep last 100

        except Exception as e:
            print(f"Redis publish error: {e}")

    # =========================================================================
    # DOMAIN-SPECIFIC HANDLERS
    # =========================================================================

    def _handle_safety_event(self, event: Dict[str, Any]) -> None:
        """Handle safety violation events."""
        self.db[COLLECTIONS['safety_violations']].insert_one({
            'event_id': event.get('event_id'),
            'timestamp': event.get('timestamp'),
            'violation_type': event.get('violation_type'),
            'severity': event.get('severity'),
            'location': event.get('location'),
            'subject': event.get('subject'),
            'evidence': event.get('evidence'),
        })

    def _handle_access_event(self, event: Dict[str, Any]) -> None:
        """Handle access control events."""
        self.db[COLLECTIONS['access_logs']].insert_one({
            'event_id': event.get('event_id'),
            'timestamp': event.get('timestamp'),
            'type': event.get('type'),
            'user': event.get('user'),
            'access_point': event.get('access_point'),
            'result': event.get('result'),
        })

    def _handle_environmental_event(self, event: Dict[str, Any]) -> None:
        """Handle environmental monitoring events."""
        reading = {
            'event_id': event.get('event_id'),
            'timestamp': event.get('timestamp'),
            'sensor': event.get('sensor'),
            'location': event.get('location'),
            'readings': event.get('readings'),
            'threshold_violation': event.get('threshold_violation'),
        }
        self.db[COLLECTIONS['environmental_readings']].insert_one(reading)

        # Log incident if threshold violated
        if event.get('threshold_violation', {}).get('violated'):
            self._log_incident('environmental_threshold', event)

    def _handle_fire_event(self, event: Dict[str, Any]) -> None:
        """Handle fire safety events."""
        if event.get('type') == 'alarm':
            self._log_incident('fire_alarm', event)

    def _handle_equipment_event(self, event: Dict[str, Any]) -> None:
        """Handle equipment monitoring events."""
        self.db[COLLECTIONS['equipment_telemetry']].insert_one({
            'event_id': event.get('event_id'),
            'timestamp': event.get('timestamp'),
            'asset': event.get('asset'),
            'telemetry': event.get('telemetry'),
            'maintenance': event.get('maintenance'),
        })

        # Log incident if anomaly
        if event.get('type') in ['anomaly', 'failure']:
            self._log_incident('equipment_anomaly', event)

    def _handle_fleet_event(self, event: Dict[str, Any]) -> None:
        """Handle fleet/vehicle events."""
        self.db[COLLECTIONS['fleet_telemetry']].insert_one({
            'event_id': event.get('event_id'),
            'timestamp': event.get('timestamp'),
            'vehicle': event.get('vehicle'),
            'gps': event.get('gps'),
            'engine': event.get('engine'),
            'alerts': event.get('alerts'),
        })

        # Check for driving alerts
        alerts = event.get('alerts', {})
        if any([alerts.get('overspeed'), alerts.get('harsh_braking'),
                alerts.get('geofence_violation')]):
            self._log_incident('driving_alert', event)

    def _handle_security_event(self, event: Dict[str, Any]) -> None:
        """Handle security events."""
        self.db[COLLECTIONS['security_events']].insert_one({
            'event_id': event.get('event_id'),
            'timestamp': event.get('timestamp'),
            'type': event.get('type'),
            'actor': event.get('actor'),
            'target': event.get('target'),
            'status': event.get('status'),
            'mitre_attack': event.get('mitre_attack'),
        })

        # Log failed authentication attempts
        if event.get('status') == 'failure':
            self._log_incident('security_failure', event)

    def _handle_vision_event(self, event: Dict[str, Any]) -> None:
        """Handle vision analytics events."""
        self.db[COLLECTIONS['vision_events']].insert_one(event.copy())

        analytics_type = event.get('analytics_type', '')

        # PPE violations
        if analytics_type == 'ppe_compliance' and event.get('is_violation'):
            self.db[COLLECTIONS['ppe_violations']].insert_one({
                'event_id': event.get('event_id'),
                'timestamp': event.get('timestamp'),
                'compliance': event.get('compliance'),
                'violation_items': event.get('violation_items'),
            })

        # Falls
        if event.get('fall_type'):
            self._log_incident('fall', event)

        # Near misses
        if event.get('is_near_miss'):
            self._log_incident('near_miss', event)

    def _log_incident(self, incident_type: str, event: Dict[str, Any]) -> None:
        """Log an incident to the incidents collection."""
        incident = {
            'type': incident_type,
            'event_id': event.get('event_id'),
            'timestamp': event.get('timestamp'),
            'severity': event.get('severity', 'medium'),
            'domain': event.get('_domain', 'unknown'),
            'created_at': datetime.now(timezone.utc).isoformat(),
            'source_event': event,
        }
        self.db[COLLECTIONS['incidents']].insert_one(incident)
        self.stats['incidents_logged'] += 1

    def print_stats(self) -> None:
        """Print processing statistics."""
        print("\n" + "=" * 60)
        print("UNIFIED CONSUMER STATISTICS")
        print("=" * 60)
        print(f"Total processed: {self.stats['total_processed']}")
        print(f"Alerts raised: {self.stats['alerts_raised']}")
        print(f"Incidents logged: {self.stats['incidents_logged']}")
        print(f"Errors: {self.stats['errors']}")

        print("\nBy Domain:")
        for d, count in sorted(self.stats['by_domain'].items(), key=lambda x: -x[1]):
            pct = (count / self.stats['total_processed'] * 100) if self.stats['total_processed'] > 0 else 0
            print(f"  {d}: {count} ({pct:.1f}%)")

        print("\nBy Severity:")
        for s, count in sorted(self.stats['by_severity'].items()):
            print(f"  {s}: {count}")

        print("=" * 60)


# =============================================================================
# CONSUMER CLASS
# =============================================================================

class UnifiedEventConsumer:
    """Unified consumer for all event types."""

    def __init__(
        self,
        bootstrap_servers: str = BOOTSTRAP_SERVERS,
        topics: Optional[List[str]] = None,
        group_id: str = GROUP_ID,
        mongo_uri: str = MONGO_URI,
        db_name: str = DB_NAME,
        use_redis: bool = False,
    ):
        self.bootstrap_servers = bootstrap_servers
        self.topics = topics or list(TOPICS.values())
        self.group_id = group_id
        self.mongo_uri = mongo_uri
        self.db_name = db_name
        self.use_redis = use_redis

        self.consumer = None
        self.mongo_client = None
        self.db = None
        self.redis_client = None
        self.handler = None

    def connect(self) -> None:
        """Connect to all services."""
        # MongoDB
        print(f"Connecting to MongoDB at {self.mongo_uri}...")
        self.mongo_client = MongoClient(self.mongo_uri)
        self.db = self.mongo_client[self.db_name]
        self._setup_indexes()
        print("MongoDB connected.")

        # Redis (optional)
        if self.use_redis and REDIS_AVAILABLE:
            print(f"Connecting to Redis at {REDIS_HOST}:{REDIS_PORT}...")
            try:
                self.redis_client = redis.Redis(
                    host=REDIS_HOST,
                    port=REDIS_PORT,
                    db=REDIS_DB,
                    decode_responses=True,
                )
                self.redis_client.ping()
                print("Redis connected.")
            except Exception as e:
                print(f"Redis connection failed (continuing without): {e}")
                self.redis_client = None

        # Kafka
        print(f"Connecting to Kafka at {self.bootstrap_servers}...")
        self.consumer = KafkaConsumer(
            *self.topics,
            bootstrap_servers=self.bootstrap_servers,
            group_id=self.group_id,
            api_version=(3, 8, 0),
            reconnect_backoff_ms=5000,
            value_deserializer=lambda x: json.loads(x.decode('utf-8')),
            auto_offset_reset='earliest',
        )
        print(f"Kafka connected. Subscribed to {len(self.topics)} topics.")

        # Handler
        self.handler = UnifiedEventHandler(self.db, self.redis_client)

    def _setup_indexes(self) -> None:
        """Create MongoDB indexes."""
        # All events
        self.db[COLLECTIONS['events']].create_index([('event_id', ASCENDING)], unique=True)
        self.db[COLLECTIONS['events']].create_index([('timestamp', DESCENDING)])
        self.db[COLLECTIONS['events']].create_index([('_domain', ASCENDING)])
        self.db[COLLECTIONS['events']].create_index([('severity', ASCENDING)])

        # Alerts
        self.db[COLLECTIONS['alerts']].create_index([('acknowledged', ASCENDING)])
        self.db[COLLECTIONS['alerts']].create_index([('created_at', DESCENDING)])
        self.db[COLLECTIONS['alerts']].create_index([('domain', ASCENDING)])

        # Incidents
        self.db[COLLECTIONS['incidents']].create_index([('type', ASCENDING)])
        self.db[COLLECTIONS['incidents']].create_index([('created_at', DESCENDING)])

        # Domain-specific indexes
        self.db[COLLECTIONS['safety_violations']].create_index([('timestamp', DESCENDING)])
        self.db[COLLECTIONS['access_logs']].create_index([('timestamp', DESCENDING)])
        self.db[COLLECTIONS['environmental_readings']].create_index([('timestamp', DESCENDING)])
        self.db[COLLECTIONS['equipment_telemetry']].create_index([('timestamp', DESCENDING)])
        self.db[COLLECTIONS['fleet_telemetry']].create_index([('timestamp', DESCENDING)])
        self.db[COLLECTIONS['security_events']].create_index([('timestamp', DESCENDING)])
        self.db[COLLECTIONS['vision_events']].create_index([('timestamp', DESCENDING)])
        self.db[COLLECTIONS['ppe_violations']].create_index([('timestamp', DESCENDING)])

        print("MongoDB indexes created.")

    def close(self) -> None:
        """Close all connections."""
        if self.consumer:
            self.consumer.close()
        if self.mongo_client:
            self.mongo_client.close()
        if self.redis_client:
            self.redis_client.close()
        print("Connections closed.")

    def run(self) -> None:
        """Run the consumer loop."""
        print(f"\nListening on {len(self.topics)} topics...")
        print("Press Ctrl+C to stop.\n")

        try:
            for message in self.consumer:
                event = message.value
                topic = message.topic

                # Log receipt
                event_id = event.get('event_id', 'unknown')
                domain = event.get('_domain') or event.get('category', 'unknown')
                severity = event.get('severity', 'info')

                severity_icon = {
                    'critical': '🔴',
                    'high': '🟠',
                    'medium': '🟡',
                    'low': '🟢',
                    'info': '⚪',
                }.get(severity, '⚪')

                print(f"{severity_icon} [{topic}] {domain:12} | {severity:8} | {event_id}")

                # Process
                self.handler.process_event(event, topic)

        except KeyboardInterrupt:
            print("\n\nConsumer stopped by user.")
        finally:
            self.handler.print_stats()


# =============================================================================
# MAIN
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description='Unified Event Consumer')

    parser.add_argument('--topics', type=str, nargs='+',
                        default=None,
                        help='Kafka topics to subscribe to (default: all)')
    parser.add_argument('--group-id', type=str, default=GROUP_ID,
                        help='Kafka consumer group ID')
    parser.add_argument('--bootstrap-servers', type=str, default=BOOTSTRAP_SERVERS,
                        help='Kafka bootstrap servers')
    parser.add_argument('--mongo-uri', type=str, default=MONGO_URI,
                        help='MongoDB connection URI')
    parser.add_argument('--db-name', type=str, default=DB_NAME,
                        help='MongoDB database name')
    parser.add_argument('--use-redis', action='store_true',
                        help='Enable Redis for real-time alerts')

    args = parser.parse_args()

    # Resolve topics
    topics = args.topics
    if topics is None:
        topics = list(TOPICS.values())

    consumer = UnifiedEventConsumer(
        bootstrap_servers=args.bootstrap_servers,
        topics=topics,
        group_id=args.group_id,
        mongo_uri=args.mongo_uri,
        db_name=args.db_name,
        use_redis=args.use_redis,
    )

    try:
        consumer.connect()
        consumer.run()
    except KeyboardInterrupt:
        print("\nShutting down...")
    finally:
        consumer.close()


if __name__ == "__main__":
    main()
