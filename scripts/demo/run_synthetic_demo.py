#!/usr/bin/env python3
"""
Synthetic Demo Script
Complete end-to-end demo using synthetic video with mock detections.
This allows testing the full pipeline without requiring trained models.

Usage:
    python scripts/demo/run_synthetic_demo.py
    python scripts/demo/run_synthetic_demo.py --duration 60 --scenario busy
    python scripts/demo/run_synthetic_demo.py --output demo_output.mp4
"""

import argparse
import logging
import sys
import time
import json
import random
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Set, Tuple, Any
from dataclasses import dataclass, field, asdict
from enum import Enum

import cv2
import numpy as np

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# ============================================================================
# Simulated Objects
# ============================================================================

class ObjectType(str, Enum):
    PERSON = 'person'
    PERSON_NO_PPE = 'person_no_ppe'
    FORKLIFT = 'forklift'
    TRUCK = 'truck'
    PALLET_JACK = 'pallet_jack'


@dataclass
class SimulatedObject:
    """A simulated moving object in the scene"""
    id: int
    obj_type: ObjectType
    x: float
    y: float
    width: int
    height: int
    vx: float = 0.0
    vy: float = 0.0
    has_ppe: bool = True
    detected_ppe: List[str] = field(default_factory=list)

    def update(self, frame_width: int, frame_height: int):
        """Update position with boundary bounce"""
        self.x += self.vx
        self.y += self.vy

        # Bounce off walls
        if self.x < 0 or self.x + self.width > frame_width:
            self.vx = -self.vx
            self.x = max(0, min(self.x, frame_width - self.width))
        if self.y < 0 or self.y + self.height > frame_height:
            self.vy = -self.vy
            self.y = max(0, min(self.y, frame_height - self.height))

    def get_bbox(self) -> List[float]:
        """Get bounding box [x1, y1, x2, y2]"""
        return [self.x, self.y, self.x + self.width, self.y + self.height]

    def get_center(self) -> Tuple[float, float]:
        """Get center point"""
        return (self.x + self.width / 2, self.y + self.height / 2)

    def to_detection(self) -> Dict:
        """Convert to detection format"""
        class_name = 'person' if 'person' in self.obj_type.value else self.obj_type.value
        return {
            'bbox': self.get_bbox(),
            'confidence': 0.85 + random.uniform(0, 0.1),
            'class_id': 0 if class_name == 'person' else 7,
            'class_name': class_name,
            'track_id': self.id
        }


# ============================================================================
# Demo Event
# ============================================================================

@dataclass
class DemoEvent:
    """Event record"""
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


# ============================================================================
# Synthetic Scene
# ============================================================================

class SyntheticScene:
    """Manages the synthetic scene with moving objects and zones"""

    def __init__(self, width: int = 1280, height: int = 720):
        self.width = width
        self.height = height
        self.objects: List[SimulatedObject] = []
        self.zones: List[Dict] = []
        self.frame_count = 0

        # Colors for rendering
        self.colors = {
            'person': (0, 200, 0),
            'person_no_ppe': (0, 100, 255),
            'forklift': (200, 100, 0),
            'truck': (100, 50, 0),
            'pallet_jack': (150, 100, 50),
            'zone_restricted': (0, 0, 150),
            'zone_work_area': (0, 100, 100),
            'zone_safe_zone': (0, 150, 0),
            'violation': (0, 0, 255),
            'proximity': (0, 165, 255),
        }

    def add_zone(self, zone_id: str, name: str, polygon: List[Tuple[float, float]],
                 zone_type: str = 'restricted', ppe_required: List[str] = None,
                 vehicles_allowed: List[str] = None):
        """Add a zone to the scene"""
        self.zones.append({
            'id': zone_id,
            'name': name,
            'polygon': polygon,
            'type': zone_type,
            'ppe_required': ppe_required or [],
            'vehicles_allowed': vehicles_allowed or []
        })

    def add_person(self, x: float, y: float, has_ppe: bool = True,
                   velocity: Tuple[float, float] = None) -> SimulatedObject:
        """Add a person to the scene"""
        obj_id = len(self.objects) + 1
        if velocity is None:
            velocity = (random.uniform(-2, 2), random.uniform(-1, 1))

        detected_ppe = ['hardhat', 'vest'] if has_ppe else []

        person = SimulatedObject(
            id=obj_id,
            obj_type=ObjectType.PERSON if has_ppe else ObjectType.PERSON_NO_PPE,
            x=x, y=y,
            width=40, height=100,
            vx=velocity[0], vy=velocity[1],
            has_ppe=has_ppe,
            detected_ppe=detected_ppe
        )
        self.objects.append(person)
        return person

    def add_vehicle(self, x: float, y: float, vehicle_type: str = 'forklift',
                    velocity: Tuple[float, float] = None) -> SimulatedObject:
        """Add a vehicle to the scene"""
        obj_id = len(self.objects) + 1
        if velocity is None:
            velocity = (random.uniform(-3, 3), random.uniform(-1, 1))

        sizes = {
            'forklift': (120, 80),
            'truck': (200, 100),
            'pallet_jack': (80, 60),
        }
        width, height = sizes.get(vehicle_type, (120, 80))

        vehicle = SimulatedObject(
            id=obj_id,
            obj_type=ObjectType(vehicle_type),
            x=x, y=y,
            width=width, height=height,
            vx=velocity[0], vy=velocity[1]
        )
        self.objects.append(vehicle)
        return vehicle

    def update(self):
        """Update all objects"""
        self.frame_count += 1
        for obj in self.objects:
            obj.update(self.width, self.height)

    def get_persons(self) -> List[SimulatedObject]:
        """Get all persons"""
        return [o for o in self.objects if 'person' in o.obj_type.value]

    def get_vehicles(self) -> List[SimulatedObject]:
        """Get all vehicles"""
        return [o for o in self.objects if 'person' not in o.obj_type.value]

    def get_detections(self) -> List[Dict]:
        """Get all objects as detections"""
        return [obj.to_detection() for obj in self.objects]

    def point_in_zone(self, x: float, y: float, zone: Dict) -> bool:
        """Check if point is in zone (normalized coordinates)"""
        norm_x = x / self.width
        norm_y = y / self.height

        polygon = zone['polygon']
        n = len(polygon)
        inside = False

        p1x, p1y = polygon[0]
        for i in range(1, n + 1):
            p2x, p2y = polygon[i % n]
            if norm_y > min(p1y, p2y):
                if norm_y <= max(p1y, p2y):
                    if norm_x <= max(p1x, p2x):
                        if p1y != p2y:
                            xinters = (norm_y - p1y) * (p2x - p1x) / (p2y - p1y) + p1x
                        if p1x == p2x or norm_x <= xinters:
                            inside = not inside
            p1x, p1y = p2x, p2y

        return inside

    def get_zones_for_object(self, obj: SimulatedObject) -> List[Dict]:
        """Get zones containing an object"""
        cx, cy = obj.get_center()
        return [z for z in self.zones if self.point_in_zone(cx, cy, z)]

    def render(self, show_zones: bool = True) -> np.ndarray:
        """Render the scene to a frame"""
        frame = np.zeros((self.height, self.width, 3), dtype=np.uint8)

        # Background
        frame[:] = (50, 50, 50)

        # Grid
        for x in range(0, self.width, 100):
            cv2.line(frame, (x, 0), (x, self.height), (70, 70, 70), 1)
        for y in range(0, self.height, 100):
            cv2.line(frame, (0, y), (self.width, y), (70, 70, 70), 1)

        # Zones
        if show_zones:
            overlay = frame.copy()
            for zone in self.zones:
                pts = np.array([
                    [int(p[0] * self.width), int(p[1] * self.height)]
                    for p in zone['polygon']
                ], np.int32)

                color = self.colors.get(f"zone_{zone['type']}", (100, 100, 100))
                cv2.fillPoly(overlay, [pts], color)
                cv2.polylines(frame, [pts], True, color, 2)

                centroid = pts.mean(axis=0).astype(int)
                cv2.putText(frame, zone['name'], tuple(centroid),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

            cv2.addWeighted(overlay, 0.2, frame, 0.8, 0, frame)

        # Objects
        for obj in self.objects:
            self._draw_object(frame, obj)

        return frame

    def _draw_object(self, frame: np.ndarray, obj: SimulatedObject):
        """Draw an object on the frame"""
        x1, y1, x2, y2 = map(int, obj.get_bbox())
        color = self.colors.get(obj.obj_type.value, (128, 128, 128))

        if 'person' in obj.obj_type.value:
            # Stick figure
            center_x = (x1 + x2) // 2
            head_y = y1 + 15

            cv2.circle(frame, (center_x, head_y), 12, color, -1)
            cv2.line(frame, (center_x, head_y + 12), (center_x, y2 - 30), color, 3)
            cv2.line(frame, (center_x - 20, head_y + 30), (center_x + 20, head_y + 30), color, 3)
            cv2.line(frame, (center_x, y2 - 30), (center_x - 15, y2), color, 3)
            cv2.line(frame, (center_x, y2 - 30), (center_x + 15, y2), color, 3)

            # Hardhat if with PPE
            if obj.has_ppe:
                cv2.ellipse(frame, (center_x, head_y - 8), (15, 8), 0, 180, 360, (255, 255, 0), -1)

            label = f"P{obj.id}"
            if not obj.has_ppe:
                label += " [NO PPE]"
            cv2.putText(frame, label, (x1, y1 - 5),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.4, color, 1)
        else:
            # Vehicle
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, -1)
            cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 0, 0), 2)
            cv2.circle(frame, (x1 + 15, y2 - 5), 8, (30, 30, 30), -1)
            cv2.circle(frame, (x2 - 15, y2 - 5), 8, (30, 30, 30), -1)

            label = f"{obj.obj_type.value.upper()} #{obj.id}"
            cv2.putText(frame, label, (x1, y1 - 5),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)


# ============================================================================
# Rule Engine (Simplified for Demo)
# ============================================================================

class DemoRuleEngine:
    """Simplified rule engine for demo"""

    def __init__(self, scene: SyntheticScene, cooldown_seconds: float = 5.0):
        self.scene = scene
        self.cooldown_seconds = cooldown_seconds
        self.cooldowns: Dict[str, float] = {}  # rule_track_id -> last_trigger_time
        self.events: List[DemoEvent] = []

    def evaluate(self, timestamp: float, frame_number: int) -> List[DemoEvent]:
        """Evaluate rules and return new events"""
        new_events = []

        # PPE violations
        for person in self.scene.get_persons():
            if not person.has_ppe:
                zones = self.scene.get_zones_for_object(person)
                for zone in zones:
                    if zone.get('ppe_required'):
                        event = self._create_event_if_not_cooldown(
                            timestamp=timestamp,
                            frame_number=frame_number,
                            rule_id='ppe_missing',
                            rule_name='PPE Violation - Missing Required Equipment',
                            severity='high',
                            zone_id=zone['id'],
                            track_ids=[person.id],
                            bboxes=[person.get_bbox()],
                            details={'missing': zone['ppe_required']}
                        )
                        if event:
                            new_events.append(event)

        # Proximity violations
        persons = self.scene.get_persons()
        vehicles = self.scene.get_vehicles()

        for vehicle in vehicles:
            v_center = vehicle.get_center()
            threshold = {'forklift': 150, 'truck': 200, 'pallet_jack': 100}.get(
                vehicle.obj_type.value, 150)

            for person in persons:
                p_center = person.get_center()
                distance = np.sqrt((v_center[0] - p_center[0])**2 + (v_center[1] - p_center[1])**2)

                if distance < threshold:
                    event = self._create_event_if_not_cooldown(
                        timestamp=timestamp,
                        frame_number=frame_number,
                        rule_id='proximity_alert',
                        rule_name=f'{vehicle.obj_type.value.title()} Proximity Alert',
                        severity='critical',
                        zone_id=None,
                        track_ids=[person.id, vehicle.id],
                        bboxes=[person.get_bbox(), vehicle.get_bbox()],
                        details={'distance_pixels': distance, 'threshold_pixels': threshold}
                    )
                    if event:
                        new_events.append(event)

        self.events.extend(new_events)
        return new_events

    def _create_event_if_not_cooldown(self, timestamp: float, frame_number: int,
                                       rule_id: str, rule_name: str, severity: str,
                                       zone_id: Optional[str], track_ids: List[int],
                                       bboxes: List[List[float]], details: Dict) -> Optional[DemoEvent]:
        """Create event if not in cooldown"""
        cooldown_key = f"{rule_id}_{'-'.join(map(str, sorted(track_ids)))}"

        if cooldown_key in self.cooldowns:
            if timestamp - self.cooldowns[cooldown_key] < self.cooldown_seconds:
                return None

        self.cooldowns[cooldown_key] = timestamp

        return DemoEvent(
            id=f"demo_{frame_number}_{rule_id}_{track_ids[0]}",
            timestamp=timestamp,
            frame_number=frame_number,
            camera_id='synthetic_camera',
            rule_id=rule_id,
            rule_name=rule_name,
            severity=severity,
            zone_id=zone_id,
            track_ids=track_ids,
            bboxes=bboxes,
            details=details
        )


# ============================================================================
# Demo Runner
# ============================================================================

class SyntheticDemo:
    """Run the complete synthetic demo"""

    def __init__(self, width: int = 1280, height: int = 720, fps: float = 30.0):
        self.width = width
        self.height = height
        self.fps = fps

        self.scene = SyntheticScene(width, height)
        self.rule_engine = DemoRuleEngine(self.scene, cooldown_seconds=3.0)

    def setup_scenario(self, scenario: str = 'default'):
        """Setup a demo scenario"""
        # Add zones
        self.scene.add_zone(
            'loading_zone', 'Loading Zone',
            [(0.05, 0.3), (0.45, 0.3), (0.45, 0.95), (0.05, 0.95)],
            'restricted', ['hardhat', 'vest'], ['forklift', 'pallet_jack']
        )
        self.scene.add_zone(
            'warehouse', 'Warehouse',
            [(0.5, 0.2), (0.95, 0.2), (0.95, 0.95), (0.5, 0.95)],
            'work_area', ['hardhat'], ['forklift', 'truck', 'pallet_jack']
        )
        self.scene.add_zone(
            'pedestrian_path', 'Pedestrian Path',
            [(0.45, 0.05), (0.55, 0.05), (0.55, 0.3), (0.45, 0.3)],
            'safe_zone', [], []
        )

        if scenario == 'default':
            # Mix of compliant and non-compliant
            self.scene.add_person(100, 400, has_ppe=True, velocity=(2, 0.5))
            self.scene.add_person(800, 300, has_ppe=True, velocity=(-1, 1))
            self.scene.add_person(300, 500, has_ppe=False, velocity=(1.5, -0.5))
            self.scene.add_vehicle(200, 450, 'forklift', velocity=(3, 0))
            self.scene.add_vehicle(900, 400, 'truck', velocity=(-2, 0.5))

        elif scenario == 'ppe_violations':
            # Multiple PPE violations
            self.scene.add_person(150, 450, has_ppe=False, velocity=(1, 0.5))
            self.scene.add_person(300, 350, has_ppe=False, velocity=(1.5, -0.3))
            self.scene.add_person(700, 400, has_ppe=True, velocity=(-1, 0.5))
            self.scene.add_person(250, 550, has_ppe=False, velocity=(0.5, -0.5))

        elif scenario == 'proximity':
            # Proximity alert focus
            self.scene.add_person(350, 400, has_ppe=True, velocity=(0.5, 0))
            self.scene.add_vehicle(100, 380, 'forklift', velocity=(4, 0))
            self.scene.add_person(800, 450, has_ppe=True, velocity=(-0.5, 0))
            self.scene.add_vehicle(1100, 430, 'truck', velocity=(-3, 0))

        elif scenario == 'busy':
            # Lots of activity
            for i in range(6):
                x = random.randint(100, self.width - 100)
                y = random.randint(200, self.height - 150)
                has_ppe = random.random() > 0.4
                self.scene.add_person(x, y, has_ppe=has_ppe)

            for i in range(3):
                x = random.randint(100, self.width - 200)
                y = random.randint(200, self.height - 150)
                v_type = random.choice(['forklift', 'truck', 'pallet_jack'])
                self.scene.add_vehicle(x, y, v_type)

        logger.info(f"Scenario '{scenario}' loaded: {len(self.scene.get_persons())} persons, "
                   f"{len(self.scene.get_vehicles())} vehicles, {len(self.scene.zones)} zones")

    def run(self, duration_seconds: float = 30.0, output_path: Optional[str] = None,
            show_display: bool = True) -> Dict:
        """Run the demo"""
        total_frames = int(duration_seconds * self.fps)

        # Video writer
        writer = None
        if output_path:
            fourcc = cv2.VideoWriter_fourcc(*'mp4v')
            writer = cv2.VideoWriter(output_path, fourcc, self.fps, (self.width, self.height))
            logger.info(f"Output video: {output_path}")

        logger.info(f"Running demo: {duration_seconds}s ({total_frames} frames)")
        start_time = time.time()

        for frame_num in range(total_frames):
            timestamp = frame_num / self.fps

            # Update scene
            self.scene.update()

            # Evaluate rules
            new_events = self.rule_engine.evaluate(timestamp, frame_num)

            # Render frame
            frame = self.scene.render()

            # Draw events/violations
            frame = self._draw_events(frame, new_events)

            # Draw info
            frame = self._draw_info(frame, frame_num, total_frames, len(self.rule_engine.events))

            # Write/display
            if writer:
                writer.write(frame)

            if show_display:
                cv2.imshow('Safety Compliance Demo', frame)
                key = cv2.waitKey(1) & 0xFF
                if key == ord('q'):
                    logger.info("Quit requested")
                    break
                elif key == ord(' '):
                    cv2.waitKey(0)

            # Progress
            if (frame_num + 1) % 100 == 0:
                progress = ((frame_num + 1) / total_frames) * 100
                logger.info(f"Progress: {progress:.1f}%, Events: {len(self.rule_engine.events)}")

        if writer:
            writer.release()
        if show_display:
            cv2.destroyAllWindows()

        # Stats
        elapsed = time.time() - start_time
        stats = {
            'duration_seconds': duration_seconds,
            'total_frames': frame_num + 1,
            'processing_time': elapsed,
            'fps': (frame_num + 1) / elapsed,
            'total_events': len(self.rule_engine.events),
            'events_by_rule': {}
        }

        for event in self.rule_engine.events:
            stats['events_by_rule'][event.rule_name] = \
                stats['events_by_rule'].get(event.rule_name, 0) + 1

        # Save events
        events_path = (output_path.replace('.mp4', '_events.json') if output_path
                      else 'demo_events.json')
        with open(events_path, 'w') as f:
            json.dump({
                'stats': stats,
                'events': [asdict(e) for e in self.rule_engine.events]
            }, f, indent=2)
        logger.info(f"Events saved: {events_path}")

        return stats

    def _draw_events(self, frame: np.ndarray, events: List[DemoEvent]) -> np.ndarray:
        """Draw event indicators on frame"""
        for event in events:
            # Draw boxes around involved objects
            for bbox in event.bboxes:
                x1, y1, x2, y2 = map(int, bbox)
                cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 0, 255), 3)

            # Draw lines for proximity events
            if len(event.bboxes) == 2:
                c1 = ((int(event.bboxes[0][0] + event.bboxes[0][2]) // 2,
                       int(event.bboxes[0][1] + event.bboxes[0][3]) // 2))
                c2 = ((int(event.bboxes[1][0] + event.bboxes[1][2]) // 2,
                       int(event.bboxes[1][1] + event.bboxes[1][3]) // 2))
                cv2.line(frame, c1, c2, (0, 165, 255), 2)

            # Event banner
            cv2.rectangle(frame, (10, self.height - 80),
                         (self.width - 10, self.height - 10), (0, 0, 0), -1)
            cv2.rectangle(frame, (10, self.height - 80),
                         (self.width - 10, self.height - 10), (0, 0, 255), 2)
            cv2.putText(frame, f"ALERT: {event.rule_name}", (20, self.height - 50),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
            cv2.putText(frame, f"Severity: {event.severity.upper()}", (20, self.height - 25),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

        return frame

    def _draw_info(self, frame: np.ndarray, frame_num: int, total: int, events: int) -> np.ndarray:
        """Draw info overlay"""
        # Background for info
        cv2.rectangle(frame, (5, 5), (300, 100), (0, 0, 0), -1)
        cv2.rectangle(frame, (5, 5), (300, 100), (100, 100, 100), 1)

        info = [
            f"Frame: {frame_num + 1}/{total}",
            f"Persons: {len(self.scene.get_persons())} | Vehicles: {len(self.scene.get_vehicles())}",
            f"Total Events: {events}",
            "Press 'q' to quit, SPACE to pause"
        ]

        for i, text in enumerate(info):
            cv2.putText(frame, text, (15, 25 + i * 20),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

        # Title
        cv2.putText(frame, "SAFETY COMPLIANCE DEMO",
                   (self.width // 2 - 150, 25),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.7, (200, 200, 200), 2)

        return frame


def main():
    parser = argparse.ArgumentParser(description='Synthetic Safety Compliance Demo')
    parser.add_argument('--duration', '-d', type=float, default=30.0,
                       help='Duration in seconds')
    parser.add_argument('--scenario', '-s', type=str, default='default',
                       choices=['default', 'ppe_violations', 'proximity', 'busy'],
                       help='Scenario preset')
    parser.add_argument('--output', '-o', type=str, default=None,
                       help='Output video path')
    parser.add_argument('--no-display', action='store_true',
                       help='Disable display window')
    parser.add_argument('--width', type=int, default=1280)
    parser.add_argument('--height', type=int, default=720)
    parser.add_argument('--fps', type=float, default=30.0)

    args = parser.parse_args()

    demo = SyntheticDemo(width=args.width, height=args.height, fps=args.fps)
    demo.setup_scenario(args.scenario)

    stats = demo.run(
        duration_seconds=args.duration,
        output_path=args.output,
        show_display=not args.no_display
    )

    # Print summary
    print("\n" + "=" * 60)
    print("DEMO COMPLETE")
    print("=" * 60)
    print(f"Duration: {stats['duration_seconds']}s")
    print(f"Frames: {stats['total_frames']}")
    print(f"Processing FPS: {stats['fps']:.1f}")
    print(f"Total Events: {stats['total_events']}")
    print("\nEvents by type:")
    for rule, count in stats.get('events_by_rule', {}).items():
        print(f"  {rule}: {count}")
    print("=" * 60)


if __name__ == '__main__':
    main()
