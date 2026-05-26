"""
Vision Analytics Event Producer

Simulates AI/ML vision analytics events and publishes them to Kafka.
Supports multiple event types: PPE violations, actions, behaviors, falls, etc.
"""

import os
import json
import time
import random
import argparse
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
from kafka import KafkaProducer

from vision_models import (
    Severity, AnalyticsType, HumanAction, HumanBehavior,
    PPEItem, ZoneViolationType, ObjectClass,
)
from vision_factory import VisionEventFactory


# =============================================================================
# CONFIGURATION
# =============================================================================

# Kafka Config
BOOTSTRAP_SERVERS = os.getenv('KAFKA_BOOTSTRAP_SERVERS', 'localhost:9092')
TOPIC_PREFIX = os.getenv('KAFKA_TOPIC_PREFIX', 'vision')

# Topics for different event types
TOPICS = {
    'all': os.getenv('KAFKA_TOPIC_VISION_ALL', f'{TOPIC_PREFIX}_events'),
    'safety': os.getenv('KAFKA_TOPIC_VISION_SAFETY', f'{TOPIC_PREFIX}_safety'),
    'ppe': os.getenv('KAFKA_TOPIC_VISION_PPE', f'{TOPIC_PREFIX}_ppe'),
    'behavior': os.getenv('KAFKA_TOPIC_VISION_BEHAVIOR', f'{TOPIC_PREFIX}_behavior'),
    'alerts': os.getenv('KAFKA_TOPIC_VISION_ALERTS', f'{TOPIC_PREFIX}_alerts'),
}

# Event generation weights (probability distribution)
EVENT_WEIGHTS = {
    'action_normal': 30,
    'action_unsafe': 5,
    'behavior_normal': 20,
    'behavior_anomaly': 3,
    'ppe_compliant': 25,
    'ppe_violation': 8,
    'pose_normal': 15,
    'pose_ergonomic_risk': 4,
    'zone_violation': 5,
    'interaction_normal': 10,
    'interaction_near_miss': 2,
    'crowd_normal': 10,
    'crowd_overcrowded': 2,
    'fatigue_normal': 8,
    'fatigue_detected': 3,
    'prohibited_item': 4,
    'fall_detected': 1,
}


# =============================================================================
# PRODUCER CLASS
# =============================================================================

class VisionEventProducer:
    """Produces vision analytics events to Kafka."""

    def __init__(
        self,
        bootstrap_servers: str = BOOTSTRAP_SERVERS,
        topic: str = TOPICS['all'],
        route_by_type: bool = False,
    ):
        self.bootstrap_servers = bootstrap_servers
        self.default_topic = topic
        self.route_by_type = route_by_type
        self.factory = VisionEventFactory()
        self.producer = None
        self.stats = {
            'total_sent': 0,
            'by_type': {},
            'by_severity': {},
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

    def _get_topic(self, event: Dict[str, Any]) -> str:
        """Determine topic based on event type and severity."""
        if not self.route_by_type:
            return self.default_topic

        severity = event.get('severity', 'info')
        analytics_type = event.get('analytics_type', '')

        # Route critical/high severity to alerts topic
        if severity in ['critical', 'high']:
            return TOPICS['alerts']

        # Route by analytics type
        if analytics_type == 'ppe_compliance':
            return TOPICS['ppe']
        elif analytics_type == 'behavior_analysis':
            return TOPICS['behavior']
        elif analytics_type in ['action_recognition', 'zone_monitoring']:
            return TOPICS['safety']

        return self.default_topic

    def _get_partition_key(self, event: Dict[str, Any]) -> Optional[str]:
        """Generate partition key for event ordering."""
        # Use camera_id for ordering events from same camera
        frame = event.get('frame', {})
        camera = frame.get('camera', {})
        return camera.get('camera_id')

    def _update_stats(self, event: Dict[str, Any]) -> None:
        """Update producer statistics."""
        self.stats['total_sent'] += 1

        event_type = event.get('analytics_type', 'unknown')
        self.stats['by_type'][event_type] = self.stats['by_type'].get(event_type, 0) + 1

        severity = event.get('severity', 'unknown')
        self.stats['by_severity'][severity] = self.stats['by_severity'].get(severity, 0) + 1

    def send_event(self, event: Any, topic: Optional[str] = None) -> bool:
        """Send a single event to Kafka."""
        try:
            event_dict = event.model_dump(mode='json') if hasattr(event, 'model_dump') else event
            target_topic = topic or self._get_topic(event_dict)
            key = self._get_partition_key(event_dict)

            self.producer.send(
                target_topic,
                key=key,
                value=event_dict,
            )

            self._update_stats(event_dict)
            return True

        except Exception as e:
            print(f"Error sending event: {e}")
            self.stats['errors'] += 1
            return False

    def generate_random_event(self) -> Any:
        """Generate a random event based on configured weights."""
        event_types = list(EVENT_WEIGHTS.keys())
        weights = list(EVENT_WEIGHTS.values())

        selected = random.choices(event_types, weights=weights, k=1)[0]

        # Generate event based on selection
        if selected == 'action_normal':
            return self.factory.create_action_recognition_event(unsafe=False)
        elif selected == 'action_unsafe':
            return self.factory.create_action_recognition_event(unsafe=True)
        elif selected == 'behavior_normal':
            return self.factory.create_behavior_analysis_event(anomaly=False)
        elif selected == 'behavior_anomaly':
            return self.factory.create_behavior_analysis_event(anomaly=True)
        elif selected == 'ppe_compliant':
            return self.factory.create_ppe_compliance_event(compliant=True)
        elif selected == 'ppe_violation':
            return self.factory.create_ppe_compliance_event(compliant=False)
        elif selected == 'pose_normal':
            return self.factory.create_pose_estimation_event(ergonomic_risk=False)
        elif selected == 'pose_ergonomic_risk':
            return self.factory.create_pose_estimation_event(ergonomic_risk=True)
        elif selected == 'zone_violation':
            return self.factory.create_zone_violation_event()
        elif selected == 'interaction_normal':
            return self.factory.create_interaction_event(dangerous=False, near_miss=False)
        elif selected == 'interaction_near_miss':
            return self.factory.create_interaction_event(near_miss=True)
        elif selected == 'crowd_normal':
            return self.factory.create_crowd_analysis_event(overcrowded=False)
        elif selected == 'crowd_overcrowded':
            return self.factory.create_crowd_analysis_event(overcrowded=True)
        elif selected == 'fatigue_normal':
            return self.factory.create_fatigue_detection_event(fatigued=False)
        elif selected == 'fatigue_detected':
            return self.factory.create_fatigue_detection_event(fatigued=True)
        elif selected == 'prohibited_item':
            return self.factory.create_prohibited_item_event()
        elif selected == 'fall_detected':
            return self.factory.create_fall_detection_event()
        else:
            return self.factory.create_action_recognition_event()

    def generate_specific_event(self, event_type: str, **kwargs) -> Any:
        """Generate a specific type of event."""
        generators = {
            'action': lambda: self.factory.create_action_recognition_event(**kwargs),
            'behavior': lambda: self.factory.create_behavior_analysis_event(**kwargs),
            'ppe': lambda: self.factory.create_ppe_compliance_event(**kwargs),
            'pose': lambda: self.factory.create_pose_estimation_event(**kwargs),
            'zone': lambda: self.factory.create_zone_violation_event(**kwargs),
            'interaction': lambda: self.factory.create_interaction_event(**kwargs),
            'crowd': lambda: self.factory.create_crowd_analysis_event(**kwargs),
            'fatigue': lambda: self.factory.create_fatigue_detection_event(**kwargs),
            'prohibited': lambda: self.factory.create_prohibited_item_event(**kwargs),
            'fall': lambda: self.factory.create_fall_detection_event(),
        }

        generator = generators.get(event_type)
        if generator:
            return generator()
        else:
            raise ValueError(f"Unknown event type: {event_type}")

    def print_stats(self) -> None:
        """Print producer statistics."""
        print("\n" + "=" * 50)
        print("PRODUCER STATISTICS")
        print("=" * 50)
        print(f"Total events sent: {self.stats['total_sent']}")
        print(f"Errors: {self.stats['errors']}")
        print("\nBy Analytics Type:")
        for t, count in sorted(self.stats['by_type'].items()):
            print(f"  {t}: {count}")
        print("\nBy Severity:")
        for s, count in sorted(self.stats['by_severity'].items()):
            print(f"  {s}: {count}")
        print("=" * 50)


# =============================================================================
# SIMULATION MODES
# =============================================================================

def run_random_simulation(
    producer: VisionEventProducer,
    interval_range: tuple = (0.5, 2.0),
    max_events: Optional[int] = None,
) -> None:
    """Run continuous random event simulation."""
    print(f"\nStarting random event simulation...")
    print(f"Interval: {interval_range[0]}-{interval_range[1]} seconds")
    print(f"Max events: {max_events or 'unlimited'}")
    print("Press Ctrl+C to stop.\n")

    count = 0
    try:
        while max_events is None or count < max_events:
            event = producer.generate_random_event()
            event_dict = event.model_dump(mode='json')

            producer.send_event(event)
            count += 1

            # Log event summary
            print(f"[{count}] {event_dict['analytics_type']} | "
                  f"Severity: {event_dict['severity']} | "
                  f"ID: {event_dict['event_id']}")

            time.sleep(random.uniform(*interval_range))

    except KeyboardInterrupt:
        print("\n\nSimulation stopped by user.")


def run_scenario_simulation(
    producer: VisionEventProducer,
    scenario: str,
) -> None:
    """Run a predefined scenario simulation."""
    scenarios = {
        'ppe_audit': run_ppe_audit_scenario,
        'safety_incident': run_safety_incident_scenario,
        'crowding': run_crowding_scenario,
        'shift_start': run_shift_start_scenario,
        'fatigue_monitoring': run_fatigue_monitoring_scenario,
    }

    if scenario not in scenarios:
        print(f"Unknown scenario: {scenario}")
        print(f"Available scenarios: {list(scenarios.keys())}")
        return

    print(f"\nRunning scenario: {scenario}")
    scenarios[scenario](producer)


def run_ppe_audit_scenario(producer: VisionEventProducer) -> None:
    """Simulate a PPE compliance audit."""
    print("Simulating PPE compliance audit across zones...")

    for i in range(20):
        # 70% compliant, 30% violations
        compliant = random.random() > 0.3
        event = producer.factory.create_ppe_compliance_event(compliant=compliant)

        producer.send_event(event)
        status = "COMPLIANT" if compliant else "VIOLATION"
        print(f"[{i+1}] PPE Check: {status} | ID: {event.event_id}")
        time.sleep(0.5)

    producer.print_stats()


def run_safety_incident_scenario(producer: VisionEventProducer) -> None:
    """Simulate a safety incident sequence."""
    print("Simulating safety incident sequence...")

    # Normal activity
    print("\n-- Normal Activity --")
    for i in range(5):
        event = producer.factory.create_action_recognition_event(unsafe=False)
        producer.send_event(event)
        print(f"Normal action: {event.action.value}")
        time.sleep(0.3)

    # Unsafe behavior detected
    print("\n-- Unsafe Behavior Detected --")
    event = producer.factory.create_behavior_analysis_event(
        behavior=HumanBehavior.UNSAFE_BEHAVIOR,
        anomaly=True,
    )
    producer.send_event(event)
    print(f"WARNING: {event.behavior.value} detected!")
    time.sleep(0.5)

    # Near miss
    print("\n-- Near Miss Incident --")
    event = producer.factory.create_interaction_event(near_miss=True)
    producer.send_event(event)
    print(f"ALERT: Near miss! Distance: {event.distance_meters:.2f}m")
    time.sleep(0.5)

    # Fall detected
    print("\n-- Fall Detected --")
    event = producer.factory.create_fall_detection_event()
    producer.send_event(event)
    print(f"CRITICAL: Fall detected! Type: {event.fall_type}")
    time.sleep(0.5)

    # Emergency response
    print("\n-- Emergency Response Triggered --")
    print(f"Emergency alert sent: {event.emergency_alert_sent}")
    print(f"Medical assistance needed: {event.medical_assistance_needed}")

    producer.print_stats()


def run_crowding_scenario(producer: VisionEventProducer) -> None:
    """Simulate gradual crowd buildup."""
    print("Simulating crowd buildup scenario...")

    for i in range(10):
        overcrowded = i > 6
        event = producer.factory.create_crowd_analysis_event(overcrowded=overcrowded)

        producer.send_event(event)
        status = "OVERCROWDED" if event.is_overcrowded else "Normal"
        print(f"[{i+1}] Crowd: {event.person_count} people | "
              f"Occupancy: {event.occupancy_percentage:.1f}% | "
              f"Status: {status}")
        time.sleep(1)

    producer.print_stats()


def run_shift_start_scenario(producer: VisionEventProducer) -> None:
    """Simulate shift start with workers entering and PPE checks."""
    print("Simulating shift start scenario...")

    # Workers entering
    print("\n-- Workers Entering --")
    for i in range(8):
        event = producer.factory.create_zone_violation_event(
            violation_type=ZoneViolationType.UNAUTHORIZED_ENTRY
        ) if random.random() < 0.1 else producer.factory.create_action_recognition_event(
            action=HumanAction.WALKING
        )
        producer.send_event(event)
        time.sleep(0.3)

    # PPE checks at entrance
    print("\n-- PPE Compliance Checks --")
    violations = 0
    for i in range(10):
        compliant = random.random() > 0.2
        event = producer.factory.create_ppe_compliance_event(compliant=compliant)
        producer.send_event(event)
        if not compliant:
            violations += 1
            print(f"  PPE Violation: Missing {event.violation_items}")
        time.sleep(0.3)

    print(f"\nShift start complete. PPE violations: {violations}/10")
    producer.print_stats()


def run_fatigue_monitoring_scenario(producer: VisionEventProducer) -> None:
    """Simulate fatigue monitoring during long shift."""
    print("Simulating end-of-shift fatigue monitoring...")

    print("\n-- Monitoring Forklift Operators --")
    for hour in range(1, 5):
        print(f"\nHour {hour} of overtime:")

        # Fatigue increases with time
        fatigue_probability = 0.1 * hour

        for i in range(3):
            fatigued = random.random() < fatigue_probability
            event = producer.factory.create_fatigue_detection_event(fatigued=fatigued)
            producer.send_event(event)

            if fatigued:
                print(f"  ALERT: Fatigue detected! PERCLOS: {event.perclos:.1f}%")
            else:
                print(f"  OK: Operator alert. Attention: {event.attention_score:.1%}")

            time.sleep(0.5)

    producer.print_stats()


# =============================================================================
# MAIN
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description='Vision Analytics Event Producer')
    parser.add_argument('--mode', choices=['random', 'scenario', 'single'],
                        default='random', help='Simulation mode')
    parser.add_argument('--scenario', type=str, default='safety_incident',
                        help='Scenario name for scenario mode')
    parser.add_argument('--event-type', type=str, default='ppe',
                        help='Event type for single mode')
    parser.add_argument('--count', type=int, default=None,
                        help='Max events to generate (random mode)')
    parser.add_argument('--interval-min', type=float, default=0.5,
                        help='Min interval between events (seconds)')
    parser.add_argument('--interval-max', type=float, default=2.0,
                        help='Max interval between events (seconds)')
    parser.add_argument('--topic', type=str, default=TOPICS['all'],
                        help='Kafka topic')
    parser.add_argument('--route-by-type', action='store_true',
                        help='Route events to different topics by type')
    parser.add_argument('--bootstrap-servers', type=str, default=BOOTSTRAP_SERVERS,
                        help='Kafka bootstrap servers')

    args = parser.parse_args()

    # Create producer
    producer = VisionEventProducer(
        bootstrap_servers=args.bootstrap_servers,
        topic=args.topic,
        route_by_type=args.route_by_type,
    )

    try:
        producer.connect()

        if args.mode == 'random':
            run_random_simulation(
                producer,
                interval_range=(args.interval_min, args.interval_max),
                max_events=args.count,
            )
        elif args.mode == 'scenario':
            run_scenario_simulation(producer, args.scenario)
        elif args.mode == 'single':
            event = producer.generate_specific_event(args.event_type)
            producer.send_event(event)
            print(f"Sent single event: {event.event_id}")
            print(json.dumps(event.model_dump(mode='json'), indent=2, default=str))

        producer.print_stats()

    except KeyboardInterrupt:
        print("\nShutting down...")
    finally:
        producer.close()


if __name__ == "__main__":
    main()
