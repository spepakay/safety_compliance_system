"""
Zone Rules Module
Zone management with polygon ROIs and per-zone PPE requirements
"""
import logging
import numpy as np
from typing import List, Dict, Optional, Tuple, Set
from dataclasses import dataclass, field
from enum import Enum
import json

logger = logging.getLogger(__name__)


class ZoneType(str, Enum):
    """Zone types"""
    RESTRICTED = 'restricted'       # Requires specific PPE/authorization
    HAZARDOUS = 'hazardous'         # High-risk area
    SAFE = 'safe'                   # Safe zone (relaxed requirements)
    LOADING = 'loading'             # Loading/unloading area
    PEDESTRIAN = 'pedestrian'       # Pedestrian walkway
    VEHICLE_ONLY = 'vehicle_only'   # Vehicle-only zone


@dataclass
class Zone:
    """Zone definition with polygon boundary"""
    id: str
    name: str
    polygon: List[Tuple[float, float]]  # List of (x, y) points (normalized 0-1 or pixels)
    zone_type: ZoneType = ZoneType.RESTRICTED
    ppe_required: List[str] = field(default_factory=list)
    vehicles_allowed: List[str] = field(default_factory=list)
    persons_allowed: bool = True
    schedule_id: Optional[str] = None
    color: Tuple[int, int, int] = (255, 255, 0)
    enabled: bool = True
    description: Optional[str] = None


@dataclass
class ZoneViolation:
    """Zone violation event"""
    zone_id: str
    zone_name: str
    violation_type: str  # 'unauthorized_entry', 'ppe_missing', 'vehicle_not_allowed'
    track_id: int
    object_type: str  # 'person' or vehicle type
    bbox: List[float]
    missing_ppe: Optional[List[str]] = None
    timestamp: Optional[float] = None


class ZoneManager:
    """
    Manages zone definitions and checks for zone violations
    """

    def __init__(self,
                 zones: Optional[List[Zone]] = None,
                 coordinate_mode: str = 'normalized'):
        """
        Initialize zone manager

        Args:
            zones: List of zone definitions
            coordinate_mode: 'normalized' (0-1) or 'pixels'
        """
        self.zones: Dict[str, Zone] = {}
        self.coordinate_mode = coordinate_mode

        if zones:
            for zone in zones:
                self.zones[zone.id] = zone

        logger.info(f"Zone manager initialized with {len(self.zones)} zones")

    def add_zone(self, zone: Zone):
        """Add or update a zone"""
        self.zones[zone.id] = zone
        logger.info(f"Zone added/updated: {zone.id} ({zone.name})")

    def remove_zone(self, zone_id: str):
        """Remove a zone"""
        if zone_id in self.zones:
            del self.zones[zone_id]
            logger.info(f"Zone removed: {zone_id}")

    def get_zone(self, zone_id: str) -> Optional[Zone]:
        """Get zone by ID"""
        return self.zones.get(zone_id)

    def get_zones_for_point(self,
                           point: Tuple[float, float],
                           frame_size: Optional[Tuple[int, int]] = None) -> List[Zone]:
        """
        Get all zones containing a point

        Args:
            point: (x, y) point to check
            frame_size: (width, height) if using normalized coordinates

        Returns:
            List of zones containing the point
        """
        containing_zones = []

        for zone in self.zones.values():
            if not zone.enabled:
                continue

            polygon = self._normalize_polygon(zone.polygon, frame_size)
            point_norm = self._normalize_point(point, frame_size)

            if self._point_in_polygon(point_norm, polygon):
                containing_zones.append(zone)

        return containing_zones

    def get_zones_for_bbox(self,
                          bbox: List[float],
                          frame_size: Optional[Tuple[int, int]] = None,
                          use_center: bool = True) -> List[Zone]:
        """
        Get zones containing a bounding box

        Args:
            bbox: [x1, y1, x2, y2] bounding box
            frame_size: (width, height) if using normalized coordinates
            use_center: If True, use center bottom point; if False, check any overlap

        Returns:
            List of zones containing the bbox
        """
        if use_center:
            # Use bottom-center as ground contact point
            cx = (bbox[0] + bbox[2]) / 2
            cy = bbox[3]  # Bottom of bbox
            return self.get_zones_for_point((cx, cy), frame_size)
        else:
            # Check all corners and center
            points = [
                ((bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2),  # Center
                (bbox[0], bbox[1]),  # Top-left
                (bbox[2], bbox[1]),  # Top-right
                (bbox[0], bbox[3]),  # Bottom-left
                (bbox[2], bbox[3]),  # Bottom-right
            ]

            zones_set = set()
            for point in points:
                for zone in self.get_zones_for_point(point, frame_size):
                    zones_set.add(zone.id)

            return [self.zones[z_id] for z_id in zones_set]

    def check_zone_compliance(self,
                             detection: Dict,
                             frame_size: Optional[Tuple[int, int]] = None,
                             detected_ppe: Optional[Set[str]] = None,
                             person_role: Optional[str] = None) -> List[ZoneViolation]:
        """
        Check if a detection complies with zone rules

        Args:
            detection: Detection dict with bbox, track_id, class_name
            frame_size: Frame dimensions
            detected_ppe: Set of detected PPE items for persons
            person_role: Role of the person (for access control)

        Returns:
            List of zone violations
        """
        violations = []
        bbox = detection.get('bbox', [])
        track_id = detection.get('track_id', -1)
        class_name = detection.get('class_name', '')
        is_person = class_name.lower() == 'person'
        vehicle_type = detection.get('vehicle_type', class_name)

        if not bbox or len(bbox) != 4:
            return violations

        zones = self.get_zones_for_bbox(bbox, frame_size)

        for zone in zones:
            # Check person access
            if is_person:
                if not zone.persons_allowed:
                    violations.append(ZoneViolation(
                        zone_id=zone.id,
                        zone_name=zone.name,
                        violation_type='unauthorized_entry',
                        track_id=track_id,
                        object_type='person',
                        bbox=bbox
                    ))
                    continue

                # Check PPE requirements
                if zone.ppe_required and detected_ppe is not None:
                    missing = set(zone.ppe_required) - detected_ppe
                    if missing:
                        violations.append(ZoneViolation(
                            zone_id=zone.id,
                            zone_name=zone.name,
                            violation_type='ppe_missing',
                            track_id=track_id,
                            object_type='person',
                            bbox=bbox,
                            missing_ppe=list(missing)
                        ))

            # Check vehicle access
            else:
                if zone.vehicles_allowed and vehicle_type not in zone.vehicles_allowed:
                    violations.append(ZoneViolation(
                        zone_id=zone.id,
                        zone_name=zone.name,
                        violation_type='vehicle_not_allowed',
                        track_id=track_id,
                        object_type=vehicle_type,
                        bbox=bbox
                    ))

        return violations

    def get_required_ppe_for_zones(self, zone_ids: List[str]) -> Set[str]:
        """Get combined required PPE for multiple zones"""
        required = set()
        for zone_id in zone_ids:
            zone = self.zones.get(zone_id)
            if zone:
                required.update(zone.ppe_required)
        return required

    def _normalize_polygon(self,
                          polygon: List[Tuple[float, float]],
                          frame_size: Optional[Tuple[int, int]]) -> List[Tuple[float, float]]:
        """Normalize polygon coordinates"""
        if self.coordinate_mode == 'normalized' or frame_size is None:
            return polygon

        # Convert pixels to normalized
        w, h = frame_size
        return [(x / w, y / h) for x, y in polygon]

    def _normalize_point(self,
                        point: Tuple[float, float],
                        frame_size: Optional[Tuple[int, int]]) -> Tuple[float, float]:
        """Normalize point coordinates"""
        if self.coordinate_mode == 'normalized' or frame_size is None:
            return point

        w, h = frame_size
        return (point[0] / w, point[1] / h)

    def _point_in_polygon(self,
                         point: Tuple[float, float],
                         polygon: List[Tuple[float, float]]) -> bool:
        """
        Check if point is inside polygon using ray casting algorithm
        """
        x, y = point
        n = len(polygon)
        inside = False

        p1x, p1y = polygon[0]
        for i in range(1, n + 1):
            p2x, p2y = polygon[i % n]
            if y > min(p1y, p2y):
                if y <= max(p1y, p2y):
                    if x <= max(p1x, p2x):
                        if p1y != p2y:
                            xinters = (y - p1y) * (p2x - p1x) / (p2y - p1y) + p1x
                        if p1x == p2x or x <= xinters:
                            inside = not inside
            p1x, p1y = p2x, p2y

        return inside

    def draw_zones(self,
                   frame: np.ndarray,
                   alpha: float = 0.3,
                   show_labels: bool = True) -> np.ndarray:
        """
        Draw zones on frame

        Args:
            frame: Input frame
            alpha: Transparency for zone fill
            show_labels: Whether to show zone names

        Returns:
            Frame with zones drawn
        """
        result = frame.copy()
        h, w = frame.shape[:2]

        for zone in self.zones.values():
            if not zone.enabled:
                continue

            # Convert polygon to pixel coordinates
            if self.coordinate_mode == 'normalized':
                polygon_px = [(int(x * w), int(y * h)) for x, y in zone.polygon]
            else:
                polygon_px = [(int(x), int(y)) for x, y in zone.polygon]

            polygon_np = np.array(polygon_px, dtype=np.int32)

            # Draw filled polygon with transparency
            overlay = result.copy()
            cv2.fillPoly(overlay, [polygon_np], zone.color)
            result = cv2.addWeighted(overlay, alpha, result, 1 - alpha, 0)

            # Draw polygon outline
            cv2.polylines(result, [polygon_np], True, zone.color, 2)

            # Draw label
            if show_labels and polygon_px:
                # Find top-left corner for label
                min_x = min(p[0] for p in polygon_px)
                min_y = min(p[1] for p in polygon_px)

                label = f"{zone.name}"
                if zone.ppe_required:
                    label += f" (PPE: {', '.join(zone.ppe_required[:2])})"
                    if len(zone.ppe_required) > 2:
                        label += f"+{len(zone.ppe_required)-2}"

                cv2.putText(result, label, (min_x + 5, min_y + 20),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
                cv2.putText(result, label, (min_x + 5, min_y + 20),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.6, zone.color, 1)

        return result

    def to_dict(self) -> Dict:
        """Export zones to dictionary"""
        return {
            'coordinate_mode': self.coordinate_mode,
            'zones': {
                zone_id: {
                    'id': zone.id,
                    'name': zone.name,
                    'polygon': zone.polygon,
                    'zone_type': zone.zone_type.value,
                    'ppe_required': zone.ppe_required,
                    'vehicles_allowed': zone.vehicles_allowed,
                    'persons_allowed': zone.persons_allowed,
                    'schedule_id': zone.schedule_id,
                    'color': zone.color,
                    'enabled': zone.enabled,
                    'description': zone.description
                }
                for zone_id, zone in self.zones.items()
            }
        }

    @classmethod
    def from_dict(cls, data: Dict) -> 'ZoneManager':
        """Create zone manager from dictionary"""
        zones = []
        for zone_id, zone_data in data.get('zones', {}).items():
            zones.append(Zone(
                id=zone_data['id'],
                name=zone_data['name'],
                polygon=[tuple(p) for p in zone_data['polygon']],
                zone_type=ZoneType(zone_data.get('zone_type', 'restricted')),
                ppe_required=zone_data.get('ppe_required', []),
                vehicles_allowed=zone_data.get('vehicles_allowed', []),
                persons_allowed=zone_data.get('persons_allowed', True),
                schedule_id=zone_data.get('schedule_id'),
                color=tuple(zone_data.get('color', (255, 255, 0))),
                enabled=zone_data.get('enabled', True),
                description=zone_data.get('description')
            ))

        return cls(
            zones=zones,
            coordinate_mode=data.get('coordinate_mode', 'normalized')
        )

    @classmethod
    def from_yaml(cls, yaml_path: str) -> 'ZoneManager':
        """Load zones from YAML file"""
        import yaml
        with open(yaml_path, 'r') as f:
            data = yaml.safe_load(f)
        return cls.from_dict(data)

    def save_yaml(self, yaml_path: str):
        """Save zones to YAML file"""
        import yaml
        with open(yaml_path, 'w') as f:
            yaml.dump(self.to_dict(), f, default_flow_style=False)
        logger.info(f"Zones saved to {yaml_path}")


# Import cv2 for drawing (optional, only needed for visualization)
try:
    import cv2
except ImportError:
    cv2 = None
    logger.warning("OpenCV not available - zone drawing disabled")
