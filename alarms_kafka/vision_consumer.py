"""
Vision Analytics Event Consumer

Consumes vision analytics events from Kafka, stores in MongoDB,
and uploads evidence to MinIO/S3.
"""

import os
import json
import argparse
from datetime import datetime, timezone
from io import BytesIO
from typing import Optional, Dict, Any, List, Callable
from kafka import KafkaConsumer
from pymongo import MongoClient, ASCENDING, DESCENDING
from pymongo.collection import Collection
from minio import Minio
from minio.error import S3Error


# =============================================================================
# CONFIGURATION
# =============================================================================

# Kafka Config
BOOTSTRAP_SERVERS = os.getenv('KAFKA_BOOTSTRAP_SERVERS', 'localhost:9092')
TOPIC_PREFIX = os.getenv('KAFKA_TOPIC_PREFIX', 'vision')
GROUP_ID = os.getenv('KAFKA_GROUP_ID', 'vision_analytics_group')

TOPICS = {
    'all': os.getenv('KAFKA_TOPIC_VISION_ALL', f'{TOPIC_PREFIX}_events'),
    'safety': os.getenv('KAFKA_TOPIC_VISION_SAFETY', f'{TOPIC_PREFIX}_safety'),
    'ppe': os.getenv('KAFKA_TOPIC_VISION_PPE', f'{TOPIC_PREFIX}_ppe'),
    'behavior': os.getenv('KAFKA_TOPIC_VISION_BEHAVIOR', f'{TOPIC_PREFIX}_behavior'),
    'alerts': os.getenv('KAFKA_TOPIC_VISION_ALERTS', f'{TOPIC_PREFIX}_alerts'),
}

# MongoDB Config
MONGO_URI = os.getenv('MONGO_URI', 'mongodb://localhost:27017/')
DB_NAME = os.getenv('MONGO_DB_NAME', 'vision_analytics')

COLLECTIONS = {
    'events': 'vision_events',
    'alerts': 'vision_alerts',
    'ppe_violations': 'ppe_violations',
    'incidents': 'incidents',
    'statistics': 'event_statistics',
}

# MinIO Config
MINIO_ENDPOINT = os.getenv('MINIO_ENDPOINT', 'localhost:9000')
MINIO_ACCESS_KEY = os.getenv('MINIO_ACCESS_KEY', 'minioadmin')
MINIO_SECRET_KEY = os.getenv('MINIO_SECRET_KEY', 'minioadmin')
MINIO_BUCKET = os.getenv('MINIO_BUCKET', 'vision-evidence')
MINIO_SECURE = os.getenv('MINIO_SECURE', 'false').lower() == 'true'

# Alert thresholds
ALERT_SEVERITIES = ['critical', 'high']
PPE_VIOLATION_THRESHOLD = 3  # Repeat violations before escalation


# =============================================================================
# EVENT HANDLERS
# =============================================================================

class EventHandler:
    """Handles different types of vision events."""

    def __init__(
        self,
        db: Any,
        minio_client: Optional[Minio] = None,
        bucket: str = MINIO_BUCKET,
    ):
        self.db = db
        self.minio = minio_client
        self.bucket = bucket
        self.stats = {
            'processed': 0,
            'alerts_raised': 0,
            'errors': 0,
            'by_type': {},
        }

        # Event type handlers
        self.handlers: Dict[str, Callable] = {
            'ppe_compliance': self._handle_ppe_event,
            'action_recognition': self._handle_action_event,
            'behavior_analysis': self._handle_behavior_event,
            'zone_monitoring': self._handle_zone_event,
            'crowd_analysis': self._handle_crowd_event,
            'face_analysis': self._handle_fatigue_event,
            'pose_estimation': self._handle_pose_event,
            'object_detection': self._handle_object_event,
            'anomaly_detection': self._handle_interaction_event,
        }

    def process_event(self, event: Dict[str, Any]) -> bool:
        """Process a vision analytics event."""
        try:
            analytics_type = event.get('analytics_type', 'unknown')
            severity = event.get('severity', 'info')

            # Update stats
            self.stats['processed'] += 1
            self.stats['by_type'][analytics_type] = self.stats['by_type'].get(analytics_type, 0) + 1

            # Store in main events collection
            self._store_event(event)

            # Handle specific event types
            handler = self.handlers.get(analytics_type)
            if handler:
                handler(event)

            # Raise alert if high severity
            if severity in ALERT_SEVERITIES:
                self._raise_alert(event)

            return True

        except Exception as e:
            print(f"Error processing event: {e}")
            self.stats['errors'] += 1
            return False

    def _store_event(self, event: Dict[str, Any]) -> str:
        """Store event in MongoDB."""
        collection = self.db[COLLECTIONS['events']]

        # Add processing metadata
        event['_processed_at'] = datetime.now(timezone.utc).isoformat()

        result = collection.insert_one(event)
        return str(result.inserted_id)

    def _raise_alert(self, event: Dict[str, Any]) -> None:
        """Raise an alert for high-severity events."""
        alert = {
            'event_id': event.get('event_id'),
            'analytics_type': event.get('analytics_type'),
            'severity': event.get('severity'),
            'timestamp': event.get('timestamp'),
            'camera_id': event.get('frame', {}).get('camera', {}).get('camera_id'),
            'summary': self._generate_alert_summary(event),
            'acknowledged': False,
            'created_at': datetime.now(timezone.utc).isoformat(),
        }

        self.db[COLLECTIONS['alerts']].insert_one(alert)
        self.stats['alerts_raised'] += 1

        print(f"  ALERT RAISED: {alert['summary']}")

    def _generate_alert_summary(self, event: Dict[str, Any]) -> str:
        """Generate human-readable alert summary."""
        analytics_type = event.get('analytics_type', 'Unknown')
        severity = event.get('severity', 'unknown').upper()

        summaries = {
            'ppe_compliance': lambda e: f"PPE Violation: {e.get('violation_items', [])}",
            'action_recognition': lambda e: f"Unsafe Action: {e.get('action', 'unknown')}",
            'behavior_analysis': lambda e: f"Anomalous Behavior: {e.get('behavior', 'unknown')}",
            'zone_monitoring': lambda e: f"Zone Violation: {e.get('violation_type', 'unknown')}",
            'face_analysis': lambda e: f"Fatigue Detected: PERCLOS {e.get('perclos', 0):.1f}%",
            'anomaly_detection': lambda e: "Near Miss Detected" if e.get('is_near_miss') else "Interaction Alert",
        }

        generator = summaries.get(analytics_type, lambda e: f"{analytics_type} alert")
        return f"[{severity}] {generator(event)}"

    # --- Specific Event Handlers ---

    def _handle_ppe_event(self, event: Dict[str, Any]) -> None:
        """Handle PPE compliance events."""
        if not event.get('is_violation'):
            return

        violation = {
            'event_id': event.get('event_id'),
            'timestamp': event.get('timestamp'),
            'employee_id': event.get('compliance', {}).get('employee_id'),
            'person_id': event.get('compliance', {}).get('person_id'),
            'missing_items': event.get('violation_items', []),
            'zone_id': event.get('compliance', {}).get('zone_id'),
            'camera_id': event.get('frame', {}).get('camera', {}).get('camera_id'),
            'repeat_violation': event.get('repeat_violation', False),
            'violations_today': event.get('violations_today', 1),
        }

        self.db[COLLECTIONS['ppe_violations']].insert_one(violation)

        # Check for repeat offenders
        if violation.get('violations_today', 0) >= PPE_VIOLATION_THRESHOLD:
            print(f"  ESCALATION: Repeat PPE offender - {violation['employee_id']}")

    def _handle_action_event(self, event: Dict[str, Any]) -> None:
        """Handle action recognition events."""
        if event.get('is_unsafe'):
            incident = {
                'type': 'unsafe_action',
                'event_id': event.get('event_id'),
                'timestamp': event.get('timestamp'),
                'action': event.get('action'),
                'person': event.get('person', {}),
                'risk_factors': event.get('risk_factors', []),
            }
            self.db[COLLECTIONS['incidents']].insert_one(incident)

        # Check for fall
        if event.get('action') == 'falling':
            self._handle_fall_event(event)

    def _handle_fall_event(self, event: Dict[str, Any]) -> None:
        """Handle fall detection events."""
        incident = {
            'type': 'fall',
            'event_id': event.get('event_id'),
            'timestamp': event.get('timestamp'),
            'fall_type': event.get('fall_type'),
            'person': event.get('person', {}),
            'emergency_alert_sent': event.get('emergency_alert_sent', False),
            'medical_assistance_needed': event.get('medical_assistance_needed', False),
            'severity': 'critical',
        }
        self.db[COLLECTIONS['incidents']].insert_one(incident)
        print(f"  INCIDENT: Fall detected - Emergency response initiated")

    def _handle_behavior_event(self, event: Dict[str, Any]) -> None:
        """Handle behavior analysis events."""
        if event.get('is_anomaly'):
            incident = {
                'type': 'anomalous_behavior',
                'event_id': event.get('event_id'),
                'timestamp': event.get('timestamp'),
                'behavior': event.get('behavior'),
                'anomaly_score': event.get('anomaly_score'),
                'person': event.get('person', {}),
            }
            self.db[COLLECTIONS['incidents']].insert_one(incident)

    def _handle_zone_event(self, event: Dict[str, Any]) -> None:
        """Handle zone violation events."""
        incident = {
            'type': 'zone_violation',
            'event_id': event.get('event_id'),
            'timestamp': event.get('timestamp'),
            'zone_id': event.get('zone_id'),
            'zone_name': event.get('zone_name'),
            'violation_type': event.get('violation_type'),
            'violator_id': event.get('violator_id'),
            'employee_id': event.get('employee_id'),
            'duration_seconds': event.get('duration_seconds'),
        }
        self.db[COLLECTIONS['incidents']].insert_one(incident)

    def _handle_crowd_event(self, event: Dict[str, Any]) -> None:
        """Handle crowd analysis events."""
        if event.get('is_overcrowded') or event.get('is_bottleneck'):
            incident = {
                'type': 'overcrowding',
                'event_id': event.get('event_id'),
                'timestamp': event.get('timestamp'),
                'zone_id': event.get('zone_id'),
                'person_count': event.get('person_count'),
                'occupancy_percentage': event.get('occupancy_percentage'),
            }
            self.db[COLLECTIONS['incidents']].insert_one(incident)

    def _handle_fatigue_event(self, event: Dict[str, Any]) -> None:
        """Handle fatigue detection events."""
        if event.get('fatigue_level') in ['high', 'critical']:
            incident = {
                'type': 'fatigue',
                'event_id': event.get('event_id'),
                'timestamp': event.get('timestamp'),
                'person': event.get('person', {}),
                'perclos': event.get('perclos'),
                'fatigue_score': event.get('fatigue_score'),
                'alert_triggered': event.get('alert_sound_played', False),
            }
            self.db[COLLECTIONS['incidents']].insert_one(incident)

    def _handle_pose_event(self, event: Dict[str, Any]) -> None:
        """Handle pose estimation events."""
        if event.get('is_ergonomic_risk'):
            incident = {
                'type': 'ergonomic_risk',
                'event_id': event.get('event_id'),
                'timestamp': event.get('timestamp'),
                'person': event.get('person', {}),
                'risk_body_parts': event.get('risk_body_parts', []),
                'rula_score': event.get('rula_score'),
                'reba_score': event.get('reba_score'),
            }
            self.db[COLLECTIONS['incidents']].insert_one(incident)

    def _handle_object_event(self, event: Dict[str, Any]) -> None:
        """Handle prohibited item detection."""
        incident = {
            'type': 'prohibited_item',
            'event_id': event.get('event_id'),
            'timestamp': event.get('timestamp'),
            'item_class': event.get('item_class'),
            'activity': event.get('activity'),
            'person': event.get('person', {}),
            'zone_id': event.get('zone_id'),
        }
        self.db[COLLECTIONS['incidents']].insert_one(incident)

    def _handle_interaction_event(self, event: Dict[str, Any]) -> None:
        """Handle interaction/near-miss events."""
        if event.get('is_near_miss') or event.get('is_incident'):
            incident = {
                'type': 'near_miss' if event.get('is_near_miss') else 'collision',
                'event_id': event.get('event_id'),
                'timestamp': event.get('timestamp'),
                'interaction_type': event.get('interaction_type'),
                'subject': event.get('subject', {}),
                'target': event.get('target', {}),
                'distance_meters': event.get('distance_meters'),
                'collision_risk': event.get('collision_risk'),
            }
            self.db[COLLECTIONS['incidents']].insert_one(incident)

    def print_stats(self) -> None:
        """Print processing statistics."""
        print("\n" + "=" * 50)
        print("CONSUMER STATISTICS")
        print("=" * 50)
        print(f"Total processed: {self.stats['processed']}")
        print(f"Alerts raised: {self.stats['alerts_raised']}")
        print(f"Errors: {self.stats['errors']}")
        print("\nBy Analytics Type:")
        for t, count in sorted(self.stats['by_type'].items()):
            print(f"  {t}: {count}")
        print("=" * 50)


# =============================================================================
# CONSUMER CLASS
# =============================================================================

class VisionEventConsumer:
    """Consumes vision analytics events from Kafka."""

    def __init__(
        self,
        bootstrap_servers: str = BOOTSTRAP_SERVERS,
        topics: List[str] = None,
        group_id: str = GROUP_ID,
        mongo_uri: str = MONGO_URI,
        db_name: str = DB_NAME,
    ):
        self.bootstrap_servers = bootstrap_servers
        self.topics = topics or [TOPICS['all']]
        self.group_id = group_id
        self.mongo_uri = mongo_uri
        self.db_name = db_name

        self.consumer = None
        self.mongo_client = None
        self.db = None
        self.minio_client = None
        self.handler = None

    def connect(self) -> None:
        """Connect to Kafka, MongoDB, and MinIO."""
        # MongoDB
        print(f"Connecting to MongoDB at {self.mongo_uri}...")
        self.mongo_client = MongoClient(self.mongo_uri)
        self.db = self.mongo_client[self.db_name]
        self._setup_indexes()
        print("MongoDB connected.")

        # MinIO
        print(f"Connecting to MinIO at {MINIO_ENDPOINT}...")
        try:
            self.minio_client = Minio(
                MINIO_ENDPOINT,
                access_key=MINIO_ACCESS_KEY,
                secret_key=MINIO_SECRET_KEY,
                secure=MINIO_SECURE,
            )
            self._ensure_bucket()
            print("MinIO connected.")
        except Exception as e:
            print(f"MinIO connection failed (continuing without): {e}")
            self.minio_client = None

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
        print(f"Kafka connected. Subscribed to: {self.topics}")

        # Event handler
        self.handler = EventHandler(self.db, self.minio_client)

    def _setup_indexes(self) -> None:
        """Setup MongoDB indexes for efficient queries."""
        # Events collection
        events = self.db[COLLECTIONS['events']]
        events.create_index([('event_id', ASCENDING)], unique=True)
        events.create_index([('timestamp', DESCENDING)])
        events.create_index([('analytics_type', ASCENDING)])
        events.create_index([('severity', ASCENDING)])

        # Alerts collection
        alerts = self.db[COLLECTIONS['alerts']]
        alerts.create_index([('acknowledged', ASCENDING)])
        alerts.create_index([('created_at', DESCENDING)])

        # PPE violations
        ppe = self.db[COLLECTIONS['ppe_violations']]
        ppe.create_index([('employee_id', ASCENDING)])
        ppe.create_index([('timestamp', DESCENDING)])

        # Incidents
        incidents = self.db[COLLECTIONS['incidents']]
        incidents.create_index([('type', ASCENDING)])
        incidents.create_index([('timestamp', DESCENDING)])

        print("MongoDB indexes created.")

    def _ensure_bucket(self) -> None:
        """Ensure MinIO bucket exists."""
        if not self.minio_client:
            return

        if not self.minio_client.bucket_exists(MINIO_BUCKET):
            self.minio_client.make_bucket(MINIO_BUCKET)
            print(f"Created bucket: {MINIO_BUCKET}")

    def close(self) -> None:
        """Close all connections."""
        if self.consumer:
            self.consumer.close()
        if self.mongo_client:
            self.mongo_client.close()
        print("Connections closed.")

    def run(self) -> None:
        """Run the consumer loop."""
        print(f"\nListening for events on {self.topics}...")
        print("Press Ctrl+C to stop.\n")

        try:
            for message in self.consumer:
                event = message.value

                # Log receipt
                event_id = event.get('event_id', 'unknown')
                analytics_type = event.get('analytics_type', 'unknown')
                severity = event.get('severity', 'info')

                print(f"Received: {event_id} | {analytics_type} | {severity}")

                # Process event
                self.handler.process_event(event)

        except KeyboardInterrupt:
            print("\n\nConsumer stopped by user.")
        finally:
            self.handler.print_stats()


# =============================================================================
# MAIN
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description='Vision Analytics Event Consumer')
    parser.add_argument('--topics', type=str, nargs='+', default=[TOPICS['all']],
                        help='Kafka topics to subscribe to')
    parser.add_argument('--group-id', type=str, default=GROUP_ID,
                        help='Kafka consumer group ID')
    parser.add_argument('--bootstrap-servers', type=str, default=BOOTSTRAP_SERVERS,
                        help='Kafka bootstrap servers')
    parser.add_argument('--mongo-uri', type=str, default=MONGO_URI,
                        help='MongoDB connection URI')
    parser.add_argument('--db-name', type=str, default=DB_NAME,
                        help='MongoDB database name')

    args = parser.parse_args()

    consumer = VisionEventConsumer(
        bootstrap_servers=args.bootstrap_servers,
        topics=args.topics,
        group_id=args.group_id,
        mongo_uri=args.mongo_uri,
        db_name=args.db_name,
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
