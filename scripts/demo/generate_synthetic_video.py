#!/usr/bin/env python3
"""
Synthetic Video Generator for Demo Testing
Generates a test video with simulated moving objects for testing the pipeline.

Usage:
    python scripts/demo/generate_synthetic_video.py --output test_video.mp4
    python scripts/demo/generate_synthetic_video.py --output test_video.mp4 --duration 60 --fps 30
"""

import argparse
import logging
import math
import random
from pathlib import Path
from typing import List, Tuple, Dict

import cv2
import numpy as np

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class MovingObject:
    """Simulated moving object in the scene"""

    def __init__(self, obj_id: int, obj_type: str, start_pos: Tuple[float, float],
                 size: Tuple[int, int], color: Tuple[int, int, int],
                 velocity: Tuple[float, float] = (0, 0)):
        self.id = obj_id
        self.type = obj_type
        self.x, self.y = start_pos
        self.width, self.height = size
        self.color = color
        self.vx, self.vy = velocity
        self.visible = True

    def update(self, frame_width: int, frame_height: int):
        """Update position"""
        self.x += self.vx
        self.y += self.vy

        # Bounce off walls
        if self.x < 0 or self.x + self.width > frame_width:
            self.vx = -self.vx
            self.x = max(0, min(self.x, frame_width - self.width))
        if self.y < 0 or self.y + self.height > frame_height:
            self.vy = -self.vy
            self.y = max(0, min(self.y, frame_height - self.height))

    def get_bbox(self) -> Tuple[int, int, int, int]:
        """Get bounding box"""
        return (int(self.x), int(self.y), int(self.x + self.width), int(self.y + self.height))


class SyntheticVideoGenerator:
    """Generates synthetic test videos with simulated objects"""

    def __init__(self, width: int = 1280, height: int = 720, fps: float = 30.0):
        self.width = width
        self.height = height
        self.fps = fps

        self.objects: List[MovingObject] = []
        self.zones: List[Dict] = []

        # Colors
        self.colors = {
            'person': (0, 200, 0),        # Green
            'person_no_ppe': (0, 100, 255),  # Orange (missing PPE)
            'forklift': (200, 100, 0),     # Dark blue
            'truck': (100, 50, 0),         # Darker blue
            'zone_restricted': (0, 0, 150),  # Dark red
            'zone_safe': (0, 150, 0),        # Dark green
            'background': (50, 50, 50),     # Dark gray
        }

    def add_zone(self, zone_id: str, name: str, polygon: List[Tuple[float, float]],
                 zone_type: str = 'restricted'):
        """Add a zone to the scene"""
        self.zones.append({
            'id': zone_id,
            'name': name,
            'polygon': polygon,
            'type': zone_type
        })

    def add_person(self, start_x: float, start_y: float, with_ppe: bool = True,
                   velocity: Tuple[float, float] = None) -> MovingObject:
        """Add a person to the scene"""
        obj_id = len(self.objects)
        color = self.colors['person'] if with_ppe else self.colors['person_no_ppe']

        if velocity is None:
            velocity = (random.uniform(-2, 2), random.uniform(-1, 1))

        person = MovingObject(
            obj_id=obj_id,
            obj_type='person' if with_ppe else 'person_no_ppe',
            start_pos=(start_x, start_y),
            size=(40, 100),  # Person size
            color=color,
            velocity=velocity
        )
        self.objects.append(person)
        return person

    def add_vehicle(self, start_x: float, start_y: float, vehicle_type: str = 'forklift',
                    velocity: Tuple[float, float] = None) -> MovingObject:
        """Add a vehicle to the scene"""
        obj_id = len(self.objects)
        color = self.colors.get(vehicle_type, (200, 100, 0))

        sizes = {
            'forklift': (120, 80),
            'truck': (200, 100),
            'pallet_jack': (80, 60),
        }
        size = sizes.get(vehicle_type, (120, 80))

        if velocity is None:
            velocity = (random.uniform(-3, 3), random.uniform(-1, 1))

        vehicle = MovingObject(
            obj_id=obj_id,
            obj_type=vehicle_type,
            start_pos=(start_x, start_y),
            size=size,
            color=color,
            velocity=velocity
        )
        self.objects.append(vehicle)
        return vehicle

    def _draw_background(self, frame: np.ndarray):
        """Draw warehouse-like background"""
        # Floor
        frame[:] = self.colors['background']

        # Grid lines
        grid_color = (70, 70, 70)
        for x in range(0, self.width, 100):
            cv2.line(frame, (x, 0), (x, self.height), grid_color, 1)
        for y in range(0, self.height, 100):
            cv2.line(frame, (0, y), (self.width, y), grid_color, 1)

    def _draw_zones(self, frame: np.ndarray):
        """Draw zone overlays"""
        overlay = frame.copy()

        for zone in self.zones:
            # Convert normalized polygon to pixel coordinates
            pts = np.array([
                [int(p[0] * self.width), int(p[1] * self.height)]
                for p in zone['polygon']
            ], np.int32)

            color = self.colors.get(f"zone_{zone['type']}", self.colors['zone_restricted'])

            # Fill with transparency
            cv2.fillPoly(overlay, [pts], color)

            # Border
            cv2.polylines(frame, [pts], True, color, 2)

            # Label
            centroid = pts.mean(axis=0).astype(int)
            cv2.putText(frame, zone['name'], tuple(centroid),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

        # Blend overlay
        cv2.addWeighted(overlay, 0.2, frame, 0.8, 0, frame)

    def _draw_object(self, frame: np.ndarray, obj: MovingObject):
        """Draw object on frame"""
        x1, y1, x2, y2 = obj.get_bbox()

        if obj.type in ['person', 'person_no_ppe']:
            # Draw person as stick figure
            center_x = (x1 + x2) // 2
            head_y = y1 + 15

            # Head
            cv2.circle(frame, (center_x, head_y), 12, obj.color, -1)

            # Body
            cv2.line(frame, (center_x, head_y + 12), (center_x, y2 - 30), obj.color, 3)

            # Arms
            cv2.line(frame, (center_x - 20, head_y + 30), (center_x + 20, head_y + 30), obj.color, 3)

            # Legs
            cv2.line(frame, (center_x, y2 - 30), (center_x - 15, y2), obj.color, 3)
            cv2.line(frame, (center_x, y2 - 30), (center_x + 15, y2), obj.color, 3)

            # Hardhat if with PPE
            if obj.type == 'person':
                cv2.ellipse(frame, (center_x, head_y - 8), (15, 8), 0, 180, 360, (255, 255, 0), -1)

            # Label
            label = f"P{obj.id}" + ("" if obj.type == 'person' else " [NO PPE]")
            cv2.putText(frame, label, (x1, y1 - 5),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.4, obj.color, 1)

        else:
            # Draw vehicle as rectangle
            cv2.rectangle(frame, (x1, y1), (x2, y2), obj.color, -1)
            cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 0, 0), 2)

            # Wheels
            wheel_radius = 8
            cv2.circle(frame, (x1 + 15, y2 - 5), wheel_radius, (30, 30, 30), -1)
            cv2.circle(frame, (x2 - 15, y2 - 5), wheel_radius, (30, 30, 30), -1)

            # Label
            label = f"{obj.type.upper()} #{obj.id}"
            cv2.putText(frame, label, (x1, y1 - 5),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)

    def _draw_info(self, frame: np.ndarray, frame_number: int, total_frames: int):
        """Draw info overlay"""
        # Frame counter
        cv2.putText(frame, f"Frame: {frame_number}/{total_frames}",
                   (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

        # Object count
        persons = sum(1 for o in self.objects if 'person' in o.type)
        vehicles = sum(1 for o in self.objects if o.type not in ['person', 'person_no_ppe'])
        cv2.putText(frame, f"Persons: {persons} | Vehicles: {vehicles}",
                   (10, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

        # Demo label
        cv2.putText(frame, "SYNTHETIC TEST VIDEO - Safety Compliance Demo",
                   (self.width // 2 - 250, self.height - 20),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 2)

    def generate(self, output_path: str, duration_seconds: float = 30.0,
                 scenario: str = 'default') -> str:
        """
        Generate synthetic video.

        Args:
            output_path: Output video path
            duration_seconds: Video duration in seconds
            scenario: Scenario preset ('default', 'ppe_violation', 'proximity')

        Returns:
            Path to generated video
        """
        total_frames = int(duration_seconds * self.fps)

        # Setup scenario
        self._setup_scenario(scenario)

        # Create video writer
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        writer = cv2.VideoWriter(output_path, fourcc, self.fps, (self.width, self.height))

        if not writer.isOpened():
            raise RuntimeError(f"Failed to create video writer: {output_path}")

        logger.info(f"Generating {duration_seconds}s video ({total_frames} frames) at {self.fps} FPS")
        logger.info(f"Scenario: {scenario}")
        logger.info(f"Objects: {len(self.objects)} | Zones: {len(self.zones)}")

        for frame_num in range(total_frames):
            # Create frame
            frame = np.zeros((self.height, self.width, 3), dtype=np.uint8)

            # Draw background
            self._draw_background(frame)

            # Draw zones
            self._draw_zones(frame)

            # Update and draw objects
            for obj in self.objects:
                if obj.visible:
                    obj.update(self.width, self.height)
                    self._draw_object(frame, obj)

            # Draw info
            self._draw_info(frame, frame_num + 1, total_frames)

            # Write frame
            writer.write(frame)

            # Progress
            if (frame_num + 1) % 100 == 0:
                progress = ((frame_num + 1) / total_frames) * 100
                logger.info(f"Progress: {progress:.1f}%")

        writer.release()
        logger.info(f"Video saved: {output_path}")

        return output_path

    def _setup_scenario(self, scenario: str):
        """Setup objects for a specific scenario"""
        self.objects.clear()
        self.zones.clear()

        # Add standard zones
        self.add_zone('loading_zone', 'Loading Zone',
                     [(0.05, 0.3), (0.45, 0.3), (0.45, 0.95), (0.05, 0.95)],
                     'restricted')
        self.add_zone('warehouse_floor', 'Warehouse',
                     [(0.5, 0.2), (0.95, 0.2), (0.95, 0.95), (0.5, 0.95)],
                     'safe')

        if scenario == 'default':
            # Mixed scenario with everything
            # Persons with PPE
            self.add_person(100, 400, with_ppe=True, velocity=(2, 0.5))
            self.add_person(800, 300, with_ppe=True, velocity=(-1, 1))

            # Person without PPE
            self.add_person(600, 500, with_ppe=False, velocity=(1.5, -0.5))

            # Vehicles
            self.add_vehicle(200, 500, 'forklift', velocity=(3, 0))
            self.add_vehicle(900, 400, 'truck', velocity=(-2, 0.5))

        elif scenario == 'ppe_violation':
            # Focus on PPE violations
            self.add_person(150, 450, with_ppe=False, velocity=(1, 0.5))
            self.add_person(300, 350, with_ppe=False, velocity=(1.5, -0.3))
            self.add_person(700, 400, with_ppe=True, velocity=(-1, 0.5))
            self.add_person(850, 500, with_ppe=False, velocity=(-0.5, -0.5))

        elif scenario == 'proximity':
            # Focus on proximity alerts
            # Person near forklift path
            self.add_person(400, 400, with_ppe=True, velocity=(0.5, 0))

            # Forklift moving towards person
            self.add_vehicle(100, 380, 'forklift', velocity=(4, 0))

            # Another person and truck
            self.add_person(800, 450, with_ppe=True, velocity=(-0.5, 0))
            self.add_vehicle(1100, 430, 'truck', velocity=(-3, 0))

        elif scenario == 'busy':
            # Lots of activity
            for i in range(5):
                x = random.randint(100, self.width - 100)
                y = random.randint(200, self.height - 150)
                with_ppe = random.random() > 0.3
                self.add_person(x, y, with_ppe=with_ppe)

            for i in range(3):
                x = random.randint(100, self.width - 200)
                y = random.randint(200, self.height - 150)
                v_type = random.choice(['forklift', 'truck', 'pallet_jack'])
                self.add_vehicle(x, y, v_type)

        else:
            # Same as default
            self._setup_scenario('default')


def main():
    parser = argparse.ArgumentParser(description='Generate synthetic test video')
    parser.add_argument('--output', '-o', type=str, default='test_video.mp4',
                       help='Output video path')
    parser.add_argument('--duration', '-d', type=float, default=30.0,
                       help='Duration in seconds')
    parser.add_argument('--fps', type=float, default=30.0,
                       help='Frames per second')
    parser.add_argument('--width', type=int, default=1280,
                       help='Video width')
    parser.add_argument('--height', type=int, default=720,
                       help='Video height')
    parser.add_argument('--scenario', '-s', type=str, default='default',
                       choices=['default', 'ppe_violation', 'proximity', 'busy'],
                       help='Scenario preset')

    args = parser.parse_args()

    generator = SyntheticVideoGenerator(
        width=args.width,
        height=args.height,
        fps=args.fps
    )

    output_path = generator.generate(
        output_path=args.output,
        duration_seconds=args.duration,
        scenario=args.scenario
    )

    print(f"\nSynthetic video generated: {output_path}")
    print(f"  Resolution: {args.width}x{args.height}")
    print(f"  Duration: {args.duration}s")
    print(f"  FPS: {args.fps}")
    print(f"  Scenario: {args.scenario}")
    print(f"\nTo run demo:")
    print(f"  python scripts/demo/run_video_demo.py --video {output_path}")


if __name__ == '__main__':
    main()
