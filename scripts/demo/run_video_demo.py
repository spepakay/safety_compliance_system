#!/usr/bin/env python3
"""
Video Demo Script
End-to-end demonstration of the safety compliance system using offline video files.

Usage:
    python scripts/demo/run_video_demo.py --video path/to/video.mp4
    python scripts/demo/run_video_demo.py --video path/to/video.mp4 --output output.mp4
    python scripts/demo/run_video_demo.py --video path/to/video.mp4 --config configs/demo_config.yaml
"""

import argparse
import logging
import sys
import time
import json
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Set, Any
from dataclasses import dataclass, field, asdict

import cv2
import numpy as np

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@dataclass
class DemoEvent:
    """Event record for demo"""
    id: str
    timestamp: float
    frame_number: int
    camera_id: str
    rule_id: str
    rule_name: str
    severity: str
    zone_id: Optional[str]
    track_ids: List[int]
    bboxes: List[List[float]]
    details: Dict = field(default_factory=dict)


class VideoDemo:
    """
    Video-based demo of the safety compliance system.
    Processes offline video through the full detection pipeline.
    """

    def __init__(self, config: Dict):
        """
        Initialize demo with configuration.

        Args:
            config: Demo configuration dictionary
        """
        self.config = config

        # Components
        self.object_detector = None
        self.ppe_detector = None
        self.vehicle_detector = None
        self.smoke_fire_detector = None
        self.tracker = None
        self.zone_manager = None
        self.rule_engine = None

        # State
        self.events: List[DemoEvent] = []
        self.frame_count = 0
        self.active_track_ids: Set[int] = set()

        # Visualization settings
        self.colors = {
            'person': (0, 255, 0),      # Green
            'vehicle': (255, 165, 0),    # Orange
            'forklift': (255, 165, 0),
            'truck': (0, 165, 255),
            'loader': (255, 100, 0),
            'crane': (200, 0, 200),
            'pallet_jack': (100, 200, 100),
            'violation': (0, 0, 255),    # Red
            'warning': (0, 255, 255),    # Yellow
            'zone': (255, 0, 255),       # Magenta
            'safe_zone': (0, 255, 0),
            'restricted': (0, 0, 255),
            'ppe_ok': (0, 255, 0),
            'ppe_missing': (0, 0, 255),
            'proximity': (0, 165, 255),
            'smoke': (128, 128, 128),
            'fire': (0, 0, 255),
        }

        logger.info("VideoDemo initialized")

    def initialize(self):
        """Initialize all detection components"""
        logger.info("Initializing detection components...")

        detection_config = self.config.get('detection', {})
        device = detection_config.get('device', 'cpu')

        # Object detector
        from edge.detectors.object_detector import ObjectDetector
        self.object_detector = ObjectDetector(
            model_path=detection_config.get('object_model', 'yolov8n.pt'),
            device=device,
            confidence_threshold=detection_config.get('confidence_threshold', 0.5)
        )
        logger.info("Object detector initialized")

        # PPE detector
        if detection_config.get('enable_ppe', True):
            from edge.detectors.ppe_detector import PPEDetector
            self.ppe_detector = PPEDetector(
                model_path=detection_config.get('ppe_model', 'models/ppe_detector.pt'),
                device=device,
                default_required_ppe=detection_config.get('default_ppe_required', ['hardhat', 'vest'])
            )
            logger.info("PPE detector initialized")

        # Vehicle detector
        if detection_config.get('enable_vehicle', True):
            from edge.detectors.vehicle_detector import VehicleDetector
            self.vehicle_detector = VehicleDetector(
                device=device,
                enabled_classes=detection_config.get('vehicle_classes',
                    ['forklift', 'truck', 'loader', 'crane', 'pallet_jack'])
            )
            logger.info("Vehicle detector initialized")

        # Smoke/fire detector
        if detection_config.get('enable_smoke_fire', True):
            from edge.detectors.smoke_fire_detector import SmokeFireDetector
            self.smoke_fire_detector = SmokeFireDetector(
                model_path=detection_config.get('smoke_fire_model', 'models/smoke_fire.pt'),
                device=device,
                temporal_window=detection_config.get('temporal_window', 10)
            )
            logger.info("Smoke/fire detector initialized")

        # Tracker
        from edge.tracking.bytetrack import MultiObjectTracker
        self.tracker = MultiObjectTracker(
            max_age=self.config.get('tracker_max_age', 30),
            min_hits=self.config.get('tracker_min_hits', 3)
        )
        logger.info("Tracker initialized")

        # Zone manager
        from edge.rules.zone_rules import ZoneManager, Zone, ZoneType
        self.zone_manager = ZoneManager()

        zones_config = self.config.get('zones', [])
        for zone_data in zones_config:
            zone = Zone(
                id=zone_data['id'],
                name=zone_data['name'],
                polygon=[tuple(p) for p in zone_data['polygon']],
                zone_type=ZoneType(zone_data.get('type', 'restricted')),
                ppe_required=zone_data.get('ppe_required', []),
                vehicles_allowed=zone_data.get('vehicles_allowed', [])
            )
            self.zone_manager.add_zone(zone)
        logger.info(f"Zone manager initialized with {len(zones_config)} zones")

        # Proximity detector
        from edge.rules.proximity_rules import ProximityDetector
        from edge.calibration.homography import DistanceEstimator

        distance_estimator = DistanceEstimator()
        self.proximity_detector = ProximityDetector(
            distance_estimator=distance_estimator,
            default_pixels_per_meter=self.config.get('pixels_per_meter', 50)
        )
        logger.info("Proximity detector initialized")

        # Schedule manager
        from edge.rules.schedule_rules import ScheduleManager
        self.schedule_manager = ScheduleManager()

        # Rule engine
        from edge.rules.rule_engine import RuleEngine, Rule, RuleCondition, ConditionType, RuleSeverity
        from edge.rules.cooldown_manager import CooldownManager

        cooldown_manager = CooldownManager(
            default_cooldown_seconds=self.config.get('cooldown_seconds', 10)
        )

        self.rule_engine = RuleEngine(
            zone_manager=self.zone_manager,
            schedule_manager=self.schedule_manager,
            proximity_detector=self.proximity_detector,
            cooldown_manager=cooldown_manager
        )

        # Add rules
        rules_config = self.config.get('rules', [])
        for rule_data in rules_config:
            conditions = [
                RuleCondition(
                    type=ConditionType(c['type']),
                    parameters=c.get('parameters', {})
                )
                for c in rule_data.get('conditions', [])
            ]
            rule = Rule(
                id=rule_data['id'],
                name=rule_data['name'],
                conditions=conditions,
                severity=RuleSeverity(rule_data.get('severity', 'medium')),
                zone_ids=rule_data.get('zone_ids', []),
                cooldown_seconds=rule_data.get('cooldown_seconds', 10),
                enabled=rule_data.get('enabled', True)
            )
            self.rule_engine.add_rule(rule)
        logger.info(f"Rule engine initialized with {len(rules_config)} rules")

        logger.info("All components initialized")

    def process_frame(self, frame: np.ndarray, frame_number: int, timestamp: float) -> Dict:
        """
        Process a single frame through the detection pipeline.

        Args:
            frame: Input frame (BGR)
            frame_number: Frame number
            timestamp: Frame timestamp

        Returns:
            Processing results dictionary
        """
        self.frame_count += 1
        frame_size = (frame.shape[1], frame.shape[0])

        results = {
            'frame_number': frame_number,
            'timestamp': timestamp,
            'detections': [],
            'persons': [],
            'vehicles': [],
            'ppe_results': {},
            'smoke_fire': [],
            'violations': [],
            'proximity_events': []
        }

        # Run object detection
        detections = self.object_detector.detect(frame)
        results['detections'] = detections

        # Update tracker
        if detections:
            tracked = self.tracker.update(detections)

            # Assign track IDs back to detections
            for track in tracked:
                track_id = track.get('track_id', -1)
                # Find matching detection by bbox
                for det in detections:
                    if det['bbox'] == track['bbox']:
                        det['track_id'] = track_id
                        break

        # Update active tracks
        self.active_track_ids = set(
            d.get('track_id', -1) for d in detections
            if d.get('track_id', -1) > 0
        )

        # Filter persons and vehicles
        persons = self.object_detector.filter_persons(detections)
        results['persons'] = persons

        vehicles = []
        if self.vehicle_detector:
            vehicles = self.vehicle_detector.detect_from_object_detections(detections)
            results['vehicles'] = vehicles

        # PPE detection
        detected_ppe = {}
        if self.ppe_detector and persons:
            for person in persons:
                track_id = person.get('track_id', -1)
                if track_id > 0:
                    zones = self.zone_manager.get_zones_for_bbox(person['bbox'], frame_size)
                    zone_ids = [z.id for z in zones]

                    compliance = self.ppe_detector.check_compliance(
                        frame=frame,
                        person_bbox=person['bbox'],
                        zone_ids=zone_ids,
                        track_id=track_id
                    )
                    detected_ppe[track_id] = compliance
                    results['ppe_results'][track_id] = compliance

        # Smoke/fire detection
        smoke_fire_alerts = []
        if self.smoke_fire_detector:
            smoke_fire_alerts = self.smoke_fire_detector.detect(frame)
            results['smoke_fire'] = smoke_fire_alerts

        # Proximity detection
        if vehicles and persons:
            proximity_events = self.proximity_detector.check_proximity(
                persons=persons,
                vehicles=vehicles
            )
            results['proximity_events'] = [
                {'person_id': e.person_id, 'vehicle_id': e.vehicle_id,
                 'distance': e.distance_meters, 'threshold': e.threshold_meters}
                for e in proximity_events
            ]

        # Rule evaluation
        ppe_set = {k: set(v.get('detected_ppe', [])) for k, v in detected_ppe.items()}
        violations = self.rule_engine.evaluate(
            detections=detections,
            frame_size=frame_size,
            detected_ppe=ppe_set,
            smoke_fire_alerts=smoke_fire_alerts
        )
        results['violations'] = violations

        # Create events for violations
        for violation in violations:
            event = DemoEvent(
                id=f"demo_{frame_number}_{violation.rule_id}",
                timestamp=timestamp,
                frame_number=frame_number,
                camera_id='demo_camera',
                rule_id=violation.rule_id,
                rule_name=violation.rule_name,
                severity=violation.severity.value,
                zone_id=violation.zone_id,
                track_ids=violation.track_ids,
                bboxes=violation.bboxes,
                details=violation.details
            )
            self.events.append(event)

        # Cleanup stale tracks periodically
        if self.frame_count % 50 == 0:
            self.rule_engine.cleanup_stale_tracks(self.active_track_ids)

        return results

    def draw_overlay(self, frame: np.ndarray, results: Dict, show_zones: bool = True) -> np.ndarray:
        """
        Draw detection overlays on frame.

        Args:
            frame: Input frame
            results: Processing results
            show_zones: Whether to show zone boundaries

        Returns:
            Frame with overlays
        """
        overlay = frame.copy()
        h, w = frame.shape[:2]

        # Draw zones
        if show_zones:
            for zone in self.zone_manager.zones.values():
                # Convert normalized polygon to pixel coordinates
                pts = np.array([[int(p[0] * w), int(p[1] * h)] for p in zone.polygon], np.int32)

                color = self.colors.get(zone.zone_type.value, self.colors['zone'])
                cv2.polylines(overlay, [pts], True, color, 2)

                # Zone label
                centroid = pts.mean(axis=0).astype(int)
                cv2.putText(overlay, zone.name, tuple(centroid),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

        # Draw persons
        for person in results.get('persons', []):
            bbox = person['bbox']
            x1, y1, x2, y2 = map(int, bbox)
            track_id = person.get('track_id', -1)

            # Check PPE status
            ppe_result = results.get('ppe_results', {}).get(track_id, {})
            is_compliant = ppe_result.get('compliant', True)

            color = self.colors['ppe_ok'] if is_compliant else self.colors['ppe_missing']
            cv2.rectangle(overlay, (x1, y1), (x2, y2), color, 2)

            # Label with track ID and PPE status
            label = f"P{track_id}"
            if ppe_result:
                detected = ppe_result.get('detected_ppe', [])
                missing = ppe_result.get('missing_ppe', [])
                if missing:
                    label += f" Missing: {', '.join(missing[:2])}"
                elif detected:
                    label += f" [{', '.join(detected[:2])}]"

            cv2.putText(overlay, label, (x1, y1 - 10),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)

        # Draw vehicles
        for vehicle in results.get('vehicles', []):
            bbox = vehicle['bbox']
            x1, y1, x2, y2 = map(int, bbox)
            vehicle_class = vehicle.get('class', 'vehicle')
            track_id = vehicle.get('track_id', -1)

            color = self.colors.get(vehicle_class, self.colors['vehicle'])
            cv2.rectangle(overlay, (x1, y1), (x2, y2), color, 3)

            label = f"{vehicle_class} #{track_id}"
            cv2.putText(overlay, label, (x1, y1 - 10),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

        # Draw proximity warnings
        for prox in results.get('proximity_events', []):
            # Find person and vehicle bboxes
            person_bbox = None
            vehicle_bbox = None
            for p in results['persons']:
                if p.get('track_id') == prox['person_id']:
                    person_bbox = p['bbox']
                    break
            for v in results['vehicles']:
                if v.get('track_id') == prox['vehicle_id']:
                    vehicle_bbox = v['bbox']
                    break

            if person_bbox and vehicle_bbox:
                # Draw line between centers
                p_center = (int((person_bbox[0] + person_bbox[2]) / 2),
                           int((person_bbox[1] + person_bbox[3]) / 2))
                v_center = (int((vehicle_bbox[0] + vehicle_bbox[2]) / 2),
                           int((vehicle_bbox[1] + vehicle_bbox[3]) / 2))

                cv2.line(overlay, p_center, v_center, self.colors['proximity'], 2)
                mid_point = ((p_center[0] + v_center[0]) // 2, (p_center[1] + v_center[1]) // 2)
                cv2.putText(overlay, f"{prox['distance']:.1f}m", mid_point,
                           cv2.FONT_HERSHEY_SIMPLEX, 0.6, self.colors['proximity'], 2)

        # Draw smoke/fire alerts
        for alert in results.get('smoke_fire', []):
            bbox = alert.get('bbox', [0, 0, w, h])
            x1, y1, x2, y2 = map(int, bbox)
            hazard_type = alert.get('type', 'smoke')

            color = self.colors['fire'] if 'fire' in hazard_type.lower() else self.colors['smoke']
            cv2.rectangle(overlay, (x1, y1), (x2, y2), color, 3)
            cv2.putText(overlay, hazard_type.upper(), (x1, y1 - 10),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)

        # Draw violations
        for violation in results.get('violations', []):
            for bbox in violation.bboxes:
                x1, y1, x2, y2 = map(int, bbox)
                cv2.rectangle(overlay, (x1, y1), (x2, y2), self.colors['violation'], 3)

            # Violation banner
            cv2.rectangle(overlay, (10, h - 80), (w - 10, h - 10), (0, 0, 0), -1)
            cv2.rectangle(overlay, (10, h - 80), (w - 10, h - 10), self.colors['violation'], 2)
            cv2.putText(overlay, f"VIOLATION: {violation.rule_name}", (20, h - 50),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.8, self.colors['violation'], 2)
            cv2.putText(overlay, f"Severity: {violation.severity.value.upper()}", (20, h - 25),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

        # Info overlay
        info_text = [
            f"Frame: {results['frame_number']}",
            f"Persons: {len(results.get('persons', []))}",
            f"Vehicles: {len(results.get('vehicles', []))}",
            f"Events: {len(self.events)}"
        ]

        for i, text in enumerate(info_text):
            cv2.putText(overlay, text, (10, 25 + i * 25),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

        return overlay

    def run(self, video_path: str, output_path: Optional[str] = None,
            show_display: bool = True, save_events: bool = True) -> Dict:
        """
        Run demo on video file.

        Args:
            video_path: Path to input video
            output_path: Optional path for output video
            show_display: Show live display window
            save_events: Save events to JSON file

        Returns:
            Summary statistics
        """
        # Open video
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            raise ValueError(f"Cannot open video: {video_path}")

        # Get video properties
        fps = cap.get(cv2.CAP_PROP_FPS)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

        logger.info(f"Video: {video_path}")
        logger.info(f"Resolution: {width}x{height}, FPS: {fps:.1f}, Frames: {total_frames}")

        # Setup output video writer
        writer = None
        if output_path:
            fourcc = cv2.VideoWriter_fourcc(*'mp4v')
            writer = cv2.VideoWriter(output_path, fourcc, fps, (width, height))
            logger.info(f"Output video: {output_path}")

        # Process frames
        start_time = time.time()
        frame_number = 0

        try:
            while True:
                ret, frame = cap.read()
                if not ret:
                    break

                frame_number += 1
                timestamp = frame_number / fps

                # Process frame
                results = self.process_frame(frame, frame_number, timestamp)

                # Draw overlay
                overlay = self.draw_overlay(frame, results)

                # Write to output
                if writer:
                    writer.write(overlay)

                # Display
                if show_display:
                    cv2.imshow('Safety Compliance Demo', overlay)
                    key = cv2.waitKey(1) & 0xFF
                    if key == ord('q'):
                        logger.info("Quit requested by user")
                        break
                    elif key == ord(' '):
                        # Pause
                        cv2.waitKey(0)

                # Progress
                if frame_number % 100 == 0:
                    progress = (frame_number / total_frames) * 100
                    elapsed = time.time() - start_time
                    fps_actual = frame_number / elapsed
                    logger.info(f"Progress: {progress:.1f}% ({frame_number}/{total_frames}), "
                               f"FPS: {fps_actual:.1f}, Events: {len(self.events)}")

        finally:
            cap.release()
            if writer:
                writer.release()
            if show_display:
                cv2.destroyAllWindows()

        # Calculate stats
        elapsed = time.time() - start_time
        stats = {
            'video_path': video_path,
            'total_frames': frame_number,
            'processing_time_seconds': elapsed,
            'average_fps': frame_number / elapsed if elapsed > 0 else 0,
            'total_events': len(self.events),
            'events_by_severity': {},
            'events_by_rule': {}
        }

        # Aggregate events
        for event in self.events:
            stats['events_by_severity'][event.severity] = \
                stats['events_by_severity'].get(event.severity, 0) + 1
            stats['events_by_rule'][event.rule_name] = \
                stats['events_by_rule'].get(event.rule_name, 0) + 1

        # Save events
        if save_events:
            events_path = Path(video_path).stem + '_events.json'
            with open(events_path, 'w') as f:
                json.dump({
                    'stats': stats,
                    'events': [asdict(e) for e in self.events]
                }, f, indent=2)
            logger.info(f"Events saved to: {events_path}")

        return stats


def get_default_config() -> Dict:
    """Get default demo configuration"""
    return {
        'detection': {
            'device': 'cpu',
            'object_model': 'yolov8n.pt',
            'confidence_threshold': 0.5,
            'enable_ppe': True,
            'enable_vehicle': True,
            'enable_smoke_fire': True,
            'default_ppe_required': ['hardhat', 'vest'],
            'vehicle_classes': ['forklift', 'truck', 'loader', 'crane', 'pallet_jack']
        },
        'tracker_max_age': 30,
        'tracker_min_hits': 3,
        'pixels_per_meter': 50,
        'cooldown_seconds': 5,  # Short for demo
        'zones': [
            {
                'id': 'loading_zone',
                'name': 'Loading Zone',
                'polygon': [[0.1, 0.3], [0.5, 0.3], [0.5, 0.9], [0.1, 0.9]],
                'type': 'restricted',
                'ppe_required': ['hardhat', 'vest'],
                'vehicles_allowed': ['forklift', 'pallet_jack']
            },
            {
                'id': 'warehouse_floor',
                'name': 'Warehouse Floor',
                'polygon': [[0.5, 0.2], [0.95, 0.2], [0.95, 0.95], [0.5, 0.95]],
                'type': 'loading',
                'ppe_required': ['hardhat'],
                'vehicles_allowed': ['forklift', 'truck', 'pallet_jack']
            }
        ],
        'rules': [
            {
                'id': 'ppe_hardhat',
                'name': 'Hardhat Required',
                'conditions': [{'type': 'ppe_missing', 'parameters': {'items': ['hardhat']}}],
                'severity': 'high',
                'cooldown_seconds': 10
            },
            {
                'id': 'ppe_vest',
                'name': 'Safety Vest Required',
                'conditions': [{'type': 'ppe_missing', 'parameters': {'items': ['vest']}}],
                'severity': 'medium',
                'cooldown_seconds': 10
            },
            {
                'id': 'forklift_proximity',
                'name': 'Forklift Proximity Alert',
                'conditions': [{'type': 'proximity', 'parameters': {'vehicle_classes': ['forklift'], 'distance_meters': 3.0}}],
                'severity': 'critical',
                'cooldown_seconds': 5
            },
            {
                'id': 'zone_unauthorized',
                'name': 'Unauthorized Zone Entry',
                'conditions': [{'type': 'zone_entry', 'parameters': {}}],
                'zone_ids': ['loading_zone'],
                'severity': 'high',
                'cooldown_seconds': 15
            }
        ]
    }


def main():
    parser = argparse.ArgumentParser(description='Safety Compliance Video Demo')
    parser.add_argument('--video', '-v', type=str, required=True,
                       help='Path to input video file')
    parser.add_argument('--output', '-o', type=str, default=None,
                       help='Path to output video file (optional)')
    parser.add_argument('--config', '-c', type=str, default=None,
                       help='Path to configuration YAML file (optional)')
    parser.add_argument('--no-display', action='store_true',
                       help='Disable live display window')
    parser.add_argument('--no-events', action='store_true',
                       help='Disable saving events to JSON')
    parser.add_argument('--debug', action='store_true',
                       help='Enable debug logging')

    args = parser.parse_args()

    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)

    # Check video exists
    if not Path(args.video).exists():
        logger.error(f"Video file not found: {args.video}")
        sys.exit(1)

    # Load config
    if args.config and Path(args.config).exists():
        import yaml
        with open(args.config, 'r') as f:
            config = yaml.safe_load(f)
        logger.info(f"Loaded config from: {args.config}")
    else:
        config = get_default_config()
        logger.info("Using default configuration")

    # Create and run demo
    demo = VideoDemo(config)
    demo.initialize()

    stats = demo.run(
        video_path=args.video,
        output_path=args.output,
        show_display=not args.no_display,
        save_events=not args.no_events
    )

    # Print summary
    print("\n" + "="*60)
    print("DEMO COMPLETE")
    print("="*60)
    print(f"Video: {stats['video_path']}")
    print(f"Frames processed: {stats['total_frames']}")
    print(f"Processing time: {stats['processing_time_seconds']:.1f}s")
    print(f"Average FPS: {stats['average_fps']:.1f}")
    print(f"Total events: {stats['total_events']}")
    print("\nEvents by severity:")
    for severity, count in stats.get('events_by_severity', {}).items():
        print(f"  {severity}: {count}")
    print("\nEvents by rule:")
    for rule, count in stats.get('events_by_rule', {}).items():
        print(f"  {rule}: {count}")
    print("="*60)


if __name__ == '__main__':
    main()
