"""
Unified Event Producer

Produces all event types to Kafka:
- Safety violations (PPE, behavior, hazards)
- Access control (entry, exit, denied)
- Environmental (temperature, humidity, air quality)
- Fire safety (smoke, heat, alarms)
- Equipment (predictive maintenance)
- Fleet/Vehicle (telematics)
- Security (authentication, intrusion)
- Vision Analytics (actions, poses, crowds, falls)

Supports multiple simulation modes and scenarios.
"""

import os
import json
import time
import random
import argparse
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any, Callable
from enum import Enum
from kafka import KafkaProducer

# General event models
from models import (
    EventCategory, Severity,
    SafetyViolationEvent, AccessControlEvent, EnvironmentalEvent,
    FireSafetyEvent, EquipmentEvent, FleetEvent, SecurityEvent,
)
from event_factory import EventFactory

# Vision analytics models
from vision_models import AnalyticsType
from vision_factory import VisionEventFactory


# =============================================================================
# CONFIGURATION
# =============================================================================

BOOTSTRAP_SERVERS = os.getenv('KAFKA_BOOTSTRAP_SERVERS', 'localhost:9092')

# Topic configuration
TOPICS = {
    # General events
    'safety': os.getenv('KAFKA_TOPIC_SAFETY', 'safety_violations'),
    'access': os.getenv('KAFKA_TOPIC_ACCESS', 'access_control'),
    'environmental': os.getenv('KAFKA_TOPIC_ENV', 'environmental'),
    'fire': os.getenv('KAFKA_TOPIC_FIRE', 'fire_safety'),
    'equipment': os.getenv('KAFKA_TOPIC_EQUIPMENT', 'equipment'),
    'fleet': os.getenv('KAFKA_TOPIC_FLEET', 'fleet'),
    'security': os.getenv('KAFKA_TOPIC_SECURITY', 'security'),
    # Vision analytics
    'vision': os.getenv('KAFKA_TOPIC_VISION', 'vision_events'),
    'vision_alerts': os.getenv('KAFKA_TOPIC_VISION_ALERTS', 'vision_alerts'),
    # Unified
    'all': os.getenv('KAFKA_TOPIC_ALL', 'all_events'),
    'alerts': os.getenv('KAFKA_TOPIC_ALERTS', 'alerts'),
}


class EventDomain(str, Enum):
    """Event domains for generation."""
    SAFETY = "safety"
    ACCESS = "access"
    ENVIRONMENTAL = "environmental"
    FIRE = "fire"
    EQUIPMENT = "equipment"
    FLEET = "fleet"
    SECURITY = "security"
    VISION = "vision"
    ALL = "all"


# Event generation weights by domain
DOMAIN_WEIGHTS = {
    EventDomain.SAFETY: 15,
    EventDomain.ACCESS: 10,
    EventDomain.ENVIRONMENTAL: 12,
    EventDomain.FIRE: 3,
    EventDomain.EQUIPMENT: 10,
    EventDomain.FLEET: 8,
    EventDomain.SECURITY: 7,
    EventDomain.VISION: 35,  # Vision analytics most common
}

# Vision event sub-weights
VISION_WEIGHTS = {
    'action_normal': 25,
    'action_unsafe': 4,
    'behavior_normal': 15,
    'behavior_anomaly': 3,
    'ppe_compliant': 20,
    'ppe_violation': 6,
    'pose_normal': 10,
    'pose_ergonomic_risk': 3,
    'zone_violation': 4,
    'interaction_normal': 8,
    'interaction_near_miss': 2,
    'crowd_normal': 8,
    'crowd_overcrowded': 2,
    'fatigue_normal': 6,
    'fatigue_detected': 2,
    'prohibited_item': 3,
    'fall_detected': 1,
}


# =============================================================================
# UNIFIED PRODUCER
# =============================================================================

class UnifiedEventProducer:
    """Produces all types of events to Kafka."""

    def __init__(
        self,
        bootstrap_servers: str = BOOTSTRAP_SERVERS,
        route_by_topic: bool = True,
        default_topic: str = TOPICS['all'],
    ):
        self.bootstrap_servers = bootstrap_servers
        self.route_by_topic = route_by_topic
        self.default_topic = default_topic

        # Factories
        self.general_factory = EventFactory()
        self.vision_factory = VisionEventFactory()

        # Kafka producer
        self.producer = None

        # Statistics
        self.stats = {
            'total_sent': 0,
            'by_domain': {},
            'by_severity': {},
            'by_topic': {},
            'errors': 0,
        }

    def connect(self) -> None:
        """Connect to Kafka."""
        print(f"Connecting to Kafka at {self.bootstrap_servers}...")
        self.producer = KafkaProducer(
            bootstrap_servers=self.bootstrap_servers,
            value_serializer=lambda v: json.dumps(v, default=str).encode('utf-8'),
            key_serializer=lambda k: k.encode('utf-8') if k else None,
        )
        print("Connected successfully.")

    def close(self) -> None:
        """Close Kafka connection."""
        if self.producer:
            self.producer.flush()
            self.producer.close()
            print("Producer closed.")

    def _get_topic(self, event: Dict[str, Any], domain: EventDomain) -> str:
        """Determine topic based on event and domain."""
        if not self.route_by_topic:
            return self.default_topic

        severity = event.get('severity', 'info')

        # High severity goes to alerts topic
        if severity in ['critical', 'high']:
            if domain == EventDomain.VISION:
                return TOPICS['vision_alerts']
            return TOPICS['alerts']

        # Route by domain
        topic_map = {
            EventDomain.SAFETY: TOPICS['safety'],
            EventDomain.ACCESS: TOPICS['access'],
            EventDomain.ENVIRONMENTAL: TOPICS['environmental'],
            EventDomain.FIRE: TOPICS['fire'],
            EventDomain.EQUIPMENT: TOPICS['equipment'],
            EventDomain.FLEET: TOPICS['fleet'],
            EventDomain.SECURITY: TOPICS['security'],
            EventDomain.VISION: TOPICS['vision'],
        }

        return topic_map.get(domain, self.default_topic)

    def _get_partition_key(self, event: Dict[str, Any], domain: EventDomain) -> Optional[str]:
        """Generate partition key for event ordering."""
        # Use location/camera for ordering
        if domain == EventDomain.VISION:
            frame = event.get('frame', {})
            camera = frame.get('camera', {})
            return camera.get('camera_id')
        else:
            location = event.get('location', {})
            return location.get('zone_id')

    def _update_stats(self, event: Dict[str, Any], domain: EventDomain, topic: str) -> None:
        """Update producer statistics."""
        self.stats['total_sent'] += 1

        domain_str = domain.value
        self.stats['by_domain'][domain_str] = self.stats['by_domain'].get(domain_str, 0) + 1

        severity = event.get('severity', 'unknown')
        self.stats['by_severity'][severity] = self.stats['by_severity'].get(severity, 0) + 1

        self.stats['by_topic'][topic] = self.stats['by_topic'].get(topic, 0) + 1

    def send_event(self, event: Any, domain: EventDomain, topic: Optional[str] = None) -> bool:
        """Send a single event to Kafka."""
        try:
            event_dict = event.model_dump(mode='json') if hasattr(event, 'model_dump') else event

            # Add domain metadata
            event_dict['_domain'] = domain.value
            event_dict['_produced_at'] = datetime.now(timezone.utc).isoformat()

            target_topic = topic or self._get_topic(event_dict, domain)
            key = self._get_partition_key(event_dict, domain)

            self.producer.send(
                target_topic,
                key=key,
                value=event_dict,
            )

            self._update_stats(event_dict, domain, target_topic)
            return True

        except Exception as e:
            print(f"Error sending event: {e}")
            self.stats['errors'] += 1
            return False

    # =========================================================================
    # GENERAL EVENT GENERATORS
    # =========================================================================

    def generate_safety_event(self, **kwargs) -> tuple:
        """Generate a safety violation event."""
        event = self.general_factory.create_safety_violation(**kwargs)
        return event, EventDomain.SAFETY

    def generate_access_event(self, **kwargs) -> tuple:
        """Generate an access control event."""
        event = self.general_factory.create_access_event(**kwargs)
        return event, EventDomain.ACCESS

    def generate_environmental_event(self, **kwargs) -> tuple:
        """Generate an environmental event."""
        event = self.general_factory.create_environmental_event(**kwargs)
        return event, EventDomain.ENVIRONMENTAL

    def generate_fire_event(self, **kwargs) -> tuple:
        """Generate a fire safety event."""
        event = self.general_factory.create_fire_event(**kwargs)
        return event, EventDomain.FIRE

    def generate_equipment_event(self, **kwargs) -> tuple:
        """Generate an equipment event."""
        event = self.general_factory.create_equipment_event(**kwargs)
        return event, EventDomain.EQUIPMENT

    def generate_fleet_event(self, **kwargs) -> tuple:
        """Generate a fleet/vehicle event."""
        event = self.general_factory.create_fleet_event(**kwargs)
        return event, EventDomain.FLEET

    def generate_security_event(self, **kwargs) -> tuple:
        """Generate a security event."""
        event = self.general_factory.create_security_event(**kwargs)
        return event, EventDomain.SECURITY

    # =========================================================================
    # VISION EVENT GENERATORS
    # =========================================================================

    def generate_vision_event(self, event_type: Optional[str] = None, **kwargs) -> tuple:
        """Generate a vision analytics event."""
        if event_type is None:
            # Random selection based on weights
            types = list(VISION_WEIGHTS.keys())
            weights = list(VISION_WEIGHTS.values())
            event_type = random.choices(types, weights=weights, k=1)[0]

        generators = {
            'action_normal': lambda: self.vision_factory.create_action_recognition_event(unsafe=False),
            'action_unsafe': lambda: self.vision_factory.create_action_recognition_event(unsafe=True),
            'behavior_normal': lambda: self.vision_factory.create_behavior_analysis_event(anomaly=False),
            'behavior_anomaly': lambda: self.vision_factory.create_behavior_analysis_event(anomaly=True),
            'ppe_compliant': lambda: self.vision_factory.create_ppe_compliance_event(compliant=True),
            'ppe_violation': lambda: self.vision_factory.create_ppe_compliance_event(compliant=False),
            'pose_normal': lambda: self.vision_factory.create_pose_estimation_event(ergonomic_risk=False),
            'pose_ergonomic_risk': lambda: self.vision_factory.create_pose_estimation_event(ergonomic_risk=True),
            'zone_violation': lambda: self.vision_factory.create_zone_violation_event(),
            'interaction_normal': lambda: self.vision_factory.create_interaction_event(dangerous=False),
            'interaction_near_miss': lambda: self.vision_factory.create_interaction_event(near_miss=True),
            'crowd_normal': lambda: self.vision_factory.create_crowd_analysis_event(overcrowded=False),
            'crowd_overcrowded': lambda: self.vision_factory.create_crowd_analysis_event(overcrowded=True),
            'fatigue_normal': lambda: self.vision_factory.create_fatigue_detection_event(fatigued=False),
            'fatigue_detected': lambda: self.vision_factory.create_fatigue_detection_event(fatigued=True),
            'prohibited_item': lambda: self.vision_factory.create_prohibited_item_event(),
            'fall_detected': lambda: self.vision_factory.create_fall_detection_event(),
        }

        generator = generators.get(event_type, generators['action_normal'])
        event = generator()
        return event, EventDomain.VISION

    # =========================================================================
    # RANDOM EVENT GENERATION
    # =========================================================================

    def generate_random_event(self, domains: Optional[List[EventDomain]] = None) -> tuple:
        """Generate a random event from specified domains."""
        if domains is None:
            domains = list(DOMAIN_WEIGHTS.keys())

        # Filter weights for specified domains
        weights = [DOMAIN_WEIGHTS.get(d, 1) for d in domains]
        domain = random.choices(domains, weights=weights, k=1)[0]

        generators = {
            EventDomain.SAFETY: self.generate_safety_event,
            EventDomain.ACCESS: self.generate_access_event,
            EventDomain.ENVIRONMENTAL: self.generate_environmental_event,
            EventDomain.FIRE: self.generate_fire_event,
            EventDomain.EQUIPMENT: self.generate_equipment_event,
            EventDomain.FLEET: self.generate_fleet_event,
            EventDomain.SECURITY: self.generate_security_event,
            EventDomain.VISION: self.generate_vision_event,
        }

        return generators[domain]()

    def print_stats(self) -> None:
        """Print producer statistics."""
        print("\n" + "=" * 60)
        print("UNIFIED PRODUCER STATISTICS")
        print("=" * 60)
        print(f"Total events sent: {self.stats['total_sent']}")
        print(f"Errors: {self.stats['errors']}")

        print("\nBy Domain:")
        for d, count in sorted(self.stats['by_domain'].items(), key=lambda x: -x[1]):
            pct = (count / self.stats['total_sent'] * 100) if self.stats['total_sent'] > 0 else 0
            print(f"  {d}: {count} ({pct:.1f}%)")

        print("\nBy Severity:")
        for s, count in sorted(self.stats['by_severity'].items()):
            print(f"  {s}: {count}")

        print("\nBy Topic:")
        for t, count in sorted(self.stats['by_topic'].items(), key=lambda x: -x[1]):
            print(f"  {t}: {count}")

        print("=" * 60)


# =============================================================================
# SIMULATION MODES
# =============================================================================

def run_continuous_simulation(
    producer: UnifiedEventProducer,
    domains: Optional[List[EventDomain]] = None,
    interval_range: tuple = (0.5, 2.0),
    max_events: Optional[int] = None,
) -> None:
    """Run continuous random event simulation."""
    domain_str = ", ".join([d.value for d in domains]) if domains else "all"
    print(f"\nStarting continuous simulation...")
    print(f"Domains: {domain_str}")
    print(f"Interval: {interval_range[0]}-{interval_range[1]}s")
    print(f"Max events: {max_events or 'unlimited'}")
    print("Press Ctrl+C to stop.\n")

    count = 0
    try:
        while max_events is None or count < max_events:
            event, domain = producer.generate_random_event(domains)
            event_dict = event.model_dump(mode='json')

            producer.send_event(event, domain)
            count += 1

            # Log summary
            event_id = event_dict.get('event_id', 'unknown')
            severity = event_dict.get('severity', 'info')
            event_type = event_dict.get('type') or event_dict.get('analytics_type', 'unknown')

            print(f"[{count}] {domain.value.upper():12} | {event_type:20} | {severity:8} | {event_id}")

            time.sleep(random.uniform(*interval_range))

    except KeyboardInterrupt:
        print("\n\nSimulation stopped by user.")


def run_warehouse_day_scenario(producer: UnifiedEventProducer) -> None:
    """Simulate a full warehouse day with realistic event patterns."""
    print("\n" + "=" * 60)
    print("WAREHOUSE DAY SIMULATION")
    print("=" * 60)

    # Morning shift start (6:00 AM)
    print("\n[06:00] SHIFT START")
    print("-" * 40)
    for i in range(10):
        # Workers entering
        event, domain = producer.generate_access_event()
        producer.send_event(event, domain)
        print(f"  Worker entry: {event.user.name}")
        time.sleep(0.2)

    # PPE checks
    print("\n[06:15] PPE COMPLIANCE CHECK")
    print("-" * 40)
    violations = 0
    for i in range(8):
        compliant = random.random() > 0.2
        event, domain = producer.generate_vision_event(
            'ppe_compliant' if compliant else 'ppe_violation'
        )
        producer.send_event(event, domain)
        if not compliant:
            violations += 1
            print(f"  VIOLATION: Missing PPE")
        else:
            print(f"  OK: PPE compliant")
        time.sleep(0.3)
    print(f"  Summary: {violations} violations found")

    # Normal operations (morning)
    print("\n[08:00] MORNING OPERATIONS")
    print("-" * 40)
    for i in range(15):
        event, domain = producer.generate_random_event([
            EventDomain.VISION,
            EventDomain.EQUIPMENT,
            EventDomain.ENVIRONMENTAL,
        ])
        producer.send_event(event, domain)
        event_dict = event.model_dump(mode='json')
        print(f"  {domain.value}: {event_dict.get('type') or event_dict.get('analytics_type')}")
        time.sleep(0.2)

    # Near miss incident
    print("\n[10:30] NEAR MISS INCIDENT")
    print("-" * 40)
    event, domain = producer.generate_vision_event('interaction_near_miss')
    producer.send_event(event, domain)
    print(f"  ALERT: Near miss detected!")
    print(f"  Distance: {event.distance_meters:.2f}m")
    time.sleep(0.5)

    # Environmental alert
    print("\n[11:00] ENVIRONMENTAL ALERT")
    print("-" * 40)
    event, domain = producer.generate_environmental_event(alert=True)
    producer.send_event(event, domain)
    print(f"  ALERT: Temperature threshold exceeded!")
    time.sleep(0.5)

    # Lunch break - reduced activity
    print("\n[12:00] LUNCH BREAK")
    print("-" * 40)
    for i in range(5):
        event, domain = producer.generate_vision_event('crowd_normal')
        producer.send_event(event, domain)
        print(f"  Crowd count: {event.person_count}")
        time.sleep(0.3)

    # Afternoon - equipment anomaly
    print("\n[14:00] EQUIPMENT ANOMALY DETECTED")
    print("-" * 40)
    event, domain = producer.generate_equipment_event(anomaly=True)
    producer.send_event(event, domain)
    print(f"  ALERT: {event.maintenance.predicted_failure}")
    print(f"  Health score: {event.maintenance.health_score:.2f}")
    print(f"  Recommended: {event.maintenance.recommended_action.value}")
    time.sleep(0.5)

    # Fatigue detection (late afternoon)
    print("\n[16:00] FATIGUE MONITORING")
    print("-" * 40)
    for i in range(4):
        fatigued = random.random() < 0.3
        event, domain = producer.generate_vision_event(
            'fatigue_detected' if fatigued else 'fatigue_normal'
        )
        producer.send_event(event, domain)
        if fatigued:
            print(f"  ALERT: Fatigue detected! PERCLOS: {event.perclos:.1f}%")
        else:
            print(f"  OK: Operator alert")
        time.sleep(0.3)

    # End of shift
    print("\n[18:00] SHIFT END")
    print("-" * 40)
    for i in range(8):
        event, domain = producer.generate_access_event()
        producer.send_event(event, domain)
        print(f"  Worker exit: {event.user.name}")
        time.sleep(0.2)

    print("\n" + "=" * 60)
    print("SIMULATION COMPLETE")
    producer.print_stats()


def run_emergency_scenario(producer: UnifiedEventProducer) -> None:
    """Simulate an emergency scenario with escalating events."""
    print("\n" + "=" * 60)
    print("EMERGENCY SCENARIO SIMULATION")
    print("=" * 60)

    # Normal activity
    print("\n[Phase 1] NORMAL OPERATIONS")
    print("-" * 40)
    for i in range(5):
        event, domain = producer.generate_vision_event('action_normal')
        producer.send_event(event, domain)
        print(f"  Normal activity: {event.action.value}")
        time.sleep(0.3)

    # Fire alarm
    print("\n[Phase 2] FIRE ALARM TRIGGERED")
    print("-" * 40)
    event, domain = producer.generate_fire_event()
    producer.send_event(event, domain)
    print(f"  CRITICAL: {event.device.type.value} activated!")
    print(f"  Zone: {event.device.zone}")
    time.sleep(0.5)

    # Crowd evacuation
    print("\n[Phase 3] EVACUATION IN PROGRESS")
    print("-" * 40)
    for i in range(5):
        event, domain = producer.generate_vision_event('crowd_overcrowded')
        producer.send_event(event, domain)
        print(f"  Evacuation flow: {event.person_count} people, {event.flow_rate_ppm:.1f} ppm")
        time.sleep(0.3)

    # Fall during evacuation
    print("\n[Phase 4] INCIDENT - FALL DETECTED")
    print("-" * 40)
    event, domain = producer.generate_vision_event('fall_detected')
    producer.send_event(event, domain)
    print(f"  CRITICAL: Fall detected during evacuation!")
    print(f"  Type: {event.fall_type}")
    print(f"  Medical assistance: {event.medical_assistance_needed}")
    time.sleep(0.5)

    # Zone violations (emergency exits)
    print("\n[Phase 5] EXIT MONITORING")
    print("-" * 40)
    for i in range(3):
        event, domain = producer.generate_vision_event('zone_violation')
        producer.send_event(event, domain)
        print(f"  Zone activity: {event.violation_type.value}")
        time.sleep(0.3)

    print("\n" + "=" * 60)
    print("EMERGENCY SCENARIO COMPLETE")
    producer.print_stats()


def run_security_audit_scenario(producer: UnifiedEventProducer) -> None:
    """Simulate a security audit scenario."""
    print("\n" + "=" * 60)
    print("SECURITY AUDIT SIMULATION")
    print("=" * 60)

    # Access control checks
    print("\n[Phase 1] ACCESS CONTROL AUDIT")
    print("-" * 40)
    denied = 0
    for i in range(10):
        granted = random.random() > 0.15
        event, domain = producer.generate_access_event(granted=granted)
        producer.send_event(event, domain)
        if not event.result.granted:
            denied += 1
            print(f"  DENIED: {event.user.name} - {event.result.denial_reason}")
        else:
            print(f"  OK: {event.user.name} - Access granted")
        time.sleep(0.2)
    print(f"  Summary: {denied} access denials")

    # Cyber security events
    print("\n[Phase 2] SECURITY MONITORING")
    print("-" * 40)
    for i in range(8):
        event, domain = producer.generate_security_event()
        producer.send_event(event, domain)
        print(f"  {event.type.value}: {event.status.value} - {event.target.resource_name}")
        time.sleep(0.3)

    # Prohibited items
    print("\n[Phase 3] PROHIBITED ITEM DETECTION")
    print("-" * 40)
    for i in range(5):
        event, domain = producer.generate_vision_event('prohibited_item')
        producer.send_event(event, domain)
        print(f"  Detected: {event.item_class.value} - {event.activity.value if event.activity else 'N/A'}")
        time.sleep(0.3)

    # Zone violations
    print("\n[Phase 4] RESTRICTED ZONE MONITORING")
    print("-" * 40)
    for i in range(5):
        event, domain = producer.generate_vision_event('zone_violation')
        producer.send_event(event, domain)
        print(f"  Violation: {event.violation_type.value} in {event.zone_name}")
        time.sleep(0.3)

    print("\n" + "=" * 60)
    print("SECURITY AUDIT COMPLETE")
    producer.print_stats()


# =============================================================================
# MAIN
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description='Unified Event Producer')

    # Mode selection
    parser.add_argument('--mode', choices=['random', 'scenario'],
                        default='random', help='Simulation mode')
    parser.add_argument('--scenario', type=str, default='warehouse_day',
                        choices=['warehouse_day', 'emergency', 'security_audit'],
                        help='Scenario name for scenario mode')

    # Domain filtering
    parser.add_argument('--domains', type=str, nargs='+',
                        choices=[d.value for d in EventDomain],
                        help='Event domains to include')

    # Random mode options
    parser.add_argument('--count', type=int, default=None,
                        help='Max events to generate')
    parser.add_argument('--interval-min', type=float, default=0.5,
                        help='Min interval between events')
    parser.add_argument('--interval-max', type=float, default=2.0,
                        help='Max interval between events')

    # Kafka options
    parser.add_argument('--bootstrap-servers', type=str, default=BOOTSTRAP_SERVERS,
                        help='Kafka bootstrap servers')
    parser.add_argument('--no-routing', action='store_true',
                        help='Send all events to single topic')
    parser.add_argument('--topic', type=str, default=TOPICS['all'],
                        help='Default topic (when --no-routing)')

    args = parser.parse_args()

    # Parse domains
    domains = None
    if args.domains:
        domains = [EventDomain(d) for d in args.domains]

    # Create producer
    producer = UnifiedEventProducer(
        bootstrap_servers=args.bootstrap_servers,
        route_by_topic=not args.no_routing,
        default_topic=args.topic,
    )

    try:
        producer.connect()

        if args.mode == 'random':
            run_continuous_simulation(
                producer,
                domains=domains,
                interval_range=(args.interval_min, args.interval_max),
                max_events=args.count,
            )
        elif args.mode == 'scenario':
            scenarios = {
                'warehouse_day': run_warehouse_day_scenario,
                'emergency': run_emergency_scenario,
                'security_audit': run_security_audit_scenario,
            }
            scenarios[args.scenario](producer)

        producer.print_stats()

    except KeyboardInterrupt:
        print("\nShutting down...")
    finally:
        producer.close()


if __name__ == "__main__":
    main()
