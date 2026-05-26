"""
Proximity Rules Module
Vehicle-human proximity detection and alerting
"""
import logging
import numpy as np
from typing import List, Dict, Optional, Tuple, Set
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger(__name__)


class ProximityAlertLevel(str, Enum):
    """Proximity alert levels"""
    CRITICAL = 'critical'  # Immediate danger
    WARNING = 'warning'    # Close proximity
    CAUTION = 'caution'    # Approaching threshold


@dataclass
class ProximityThreshold:
    """Distance threshold configuration"""
    critical_meters: float = 1.5   # Immediate danger zone
    warning_meters: float = 3.0    # Warning zone
    caution_meters: float = 5.0    # Awareness zone


@dataclass
class ProximityEvent:
    """Proximity violation event"""
    person_track_id: int
    vehicle_track_id: int
    person_bbox: List[float]
    vehicle_bbox: List[float]
    distance_meters: float
    alert_level: ProximityAlertLevel
    vehicle_type: str
    zone_id: Optional[str] = None
    timestamp: Optional[float] = None


@dataclass
class ProximityZoneConfig:
    """Zone-specific proximity configuration"""
    zone_id: str
    enabled: bool = True
    thresholds: ProximityThreshold = field(default_factory=ProximityThreshold)
    vehicle_types: List[str] = field(default_factory=lambda: ['forklift', 'truck', 'loader', 'crane'])
    exempt_roles: List[str] = field(default_factory=list)  # Roles exempt from alerts (e.g., operators)


class ProximityDetector:
    """
    Vehicle-human proximity detection
    Uses calibration data for accurate distance estimation
    """

    # Default thresholds per vehicle type
    DEFAULT_THRESHOLDS = {
        'forklift': ProximityThreshold(1.5, 3.0, 5.0),
        'truck': ProximityThreshold(2.0, 4.0, 6.0),
        'loader': ProximityThreshold(2.0, 4.0, 6.0),
        'crane': ProximityThreshold(3.0, 6.0, 10.0),
        'pallet_jack': ProximityThreshold(1.0, 2.0, 3.0),
        'default': ProximityThreshold(1.5, 3.0, 5.0)
    }

    def __init__(self,
                 distance_estimator=None,
                 default_pixels_per_meter: float = 50.0,
                 zone_configs: Optional[List[ProximityZoneConfig]] = None,
                 enable_temporal_smoothing: bool = True,
                 smoothing_frames: int = 3):
        """
        Initialize proximity detector

        Args:
            distance_estimator: Calibrated distance estimator (from homography module)
            default_pixels_per_meter: Fallback scale when no calibration
            zone_configs: Zone-specific proximity configurations
            enable_temporal_smoothing: Whether to smooth detections over frames
            smoothing_frames: Number of frames for smoothing
        """
        self.distance_estimator = distance_estimator
        self.default_pixels_per_meter = default_pixels_per_meter
        self.enable_temporal_smoothing = enable_temporal_smoothing
        self.smoothing_frames = smoothing_frames

        # Zone configurations
        self.zone_configs: Dict[str, ProximityZoneConfig] = {}
        if zone_configs:
            for config in zone_configs:
                self.zone_configs[config.zone_id] = config

        # Tracking history for smoothing
        self.proximity_history: Dict[Tuple[int, int], List[float]] = {}  # (person_id, vehicle_id) -> distances

        logger.info(f"Proximity detector initialized (smoothing={enable_temporal_smoothing})")

    def set_distance_estimator(self, estimator):
        """Set the distance estimator from calibration"""
        self.distance_estimator = estimator
        logger.info("Distance estimator updated")

    def check_proximity(self,
                       persons: List[Dict],
                       vehicles: List[Dict],
                       zone_id: Optional[str] = None,
                       person_roles: Optional[Dict[int, str]] = None) -> List[ProximityEvent]:
        """
        Check proximity between persons and vehicles

        Args:
            persons: List of person detections with track_id and bbox
            vehicles: List of vehicle detections with track_id, bbox, and vehicle_type
            zone_id: Optional zone ID for zone-specific thresholds
            person_roles: Optional mapping of track_id to role (for exemptions)

        Returns:
            List of proximity events/alerts
        """
        events = []

        # Get zone config if available
        zone_config = self.zone_configs.get(zone_id) if zone_id else None

        # Check if proximity detection is enabled for this zone
        if zone_config and not zone_config.enabled:
            return events

        for person in persons:
            person_id = person.get('track_id')
            person_bbox = person.get('bbox', [])

            if not person_bbox or len(person_bbox) != 4:
                continue

            # Check if person role is exempt
            if person_roles and person_id in person_roles:
                role = person_roles[person_id]
                if zone_config and role in zone_config.exempt_roles:
                    continue

            for vehicle in vehicles:
                vehicle_id = vehicle.get('track_id')
                vehicle_bbox = vehicle.get('bbox', [])
                vehicle_type = vehicle.get('vehicle_type', 'default')

                if not vehicle_bbox or len(vehicle_bbox) != 4:
                    continue

                # Skip if vehicle type not monitored in this zone
                if zone_config and vehicle_type not in zone_config.vehicle_types:
                    continue

                # Skip if person is inside the vehicle (e.g. operator seated in forklift cab)
                if self._is_person_inside_vehicle(person_bbox, vehicle_bbox):
                    continue

                # Estimate distance
                distance = self._estimate_distance(person_bbox, vehicle_bbox)

                # Apply temporal smoothing if enabled
                if self.enable_temporal_smoothing and person_id is not None and vehicle_id is not None:
                    distance = self._smooth_distance(person_id, vehicle_id, distance)

                # Get thresholds
                thresholds = self._get_thresholds(vehicle_type, zone_config)

                # Check against thresholds
                alert_level = self._check_threshold(distance, thresholds)

                if alert_level is not None:
                    event = ProximityEvent(
                        person_track_id=person_id or -1,
                        vehicle_track_id=vehicle_id or -1,
                        person_bbox=person_bbox,
                        vehicle_bbox=vehicle_bbox,
                        distance_meters=distance,
                        alert_level=alert_level,
                        vehicle_type=vehicle_type,
                        zone_id=zone_id
                    )
                    events.append(event)

        return events

    def _is_person_inside_vehicle(self, person_bbox: List[float], vehicle_bbox: List[float],
                                   overlap_threshold: float = 0.5) -> bool:
        """Return True if the person bbox is significantly contained within the vehicle bbox.

        Computes intersection area / person area. If more than overlap_threshold (default 50%)
        of the person's bbox is inside the vehicle's bbox, the person is treated as being
        inside the vehicle (e.g. operator in forklift cab) and no proximity alert is raised.
        """
        px1, py1, px2, py2 = person_bbox
        vx1, vy1, vx2, vy2 = vehicle_bbox

        ix1, iy1 = max(px1, vx1), max(py1, vy1)
        ix2, iy2 = min(px2, vx2), min(py2, vy2)

        if ix2 <= ix1 or iy2 <= iy1:
            return False

        intersection = (ix2 - ix1) * (iy2 - iy1)
        person_area = (px2 - px1) * (py2 - py1)

        if person_area <= 0:
            return False

        return (intersection / person_area) >= overlap_threshold

    def _estimate_distance(self, bbox1: List[float], bbox2: List[float]) -> float:
        """Estimate distance between two bounding boxes"""
        if self.distance_estimator is not None:
            result = self.distance_estimator.estimate_bbox_distance(bbox1, bbox2)
            if result is not None:
                return result

        # Fallback: pixel distance divided by scale
        p1 = self._get_ground_point(bbox1)
        p2 = self._get_ground_point(bbox2)
        pixel_dist = np.sqrt((p2[0] - p1[0])**2 + (p2[1] - p1[1])**2)
        return pixel_dist / self.default_pixels_per_meter

    def _get_ground_point(self, bbox: List[float]) -> Tuple[float, float]:
        """Get ground contact point (bottom center) of bbox"""
        cx = (bbox[0] + bbox[2]) / 2
        cy = bbox[3]  # Bottom of bbox
        return (cx, cy)

    def _smooth_distance(self, person_id: int, vehicle_id: int, distance: float) -> float:
        """Apply temporal smoothing to distance measurements"""
        key = (person_id, vehicle_id)

        if key not in self.proximity_history:
            self.proximity_history[key] = []

        self.proximity_history[key].append(distance)

        # Keep only recent measurements
        if len(self.proximity_history[key]) > self.smoothing_frames:
            self.proximity_history[key] = self.proximity_history[key][-self.smoothing_frames:]

        # Return median for robustness
        return float(np.median(self.proximity_history[key]))

    def _get_thresholds(self,
                       vehicle_type: str,
                       zone_config: Optional[ProximityZoneConfig]) -> ProximityThreshold:
        """Get thresholds for vehicle type, considering zone overrides"""
        if zone_config and zone_config.thresholds:
            return zone_config.thresholds

        return self.DEFAULT_THRESHOLDS.get(vehicle_type, self.DEFAULT_THRESHOLDS['default'])

    def _check_threshold(self,
                        distance: float,
                        thresholds: ProximityThreshold) -> Optional[ProximityAlertLevel]:
        """Check distance against thresholds"""
        if distance <= thresholds.critical_meters:
            return ProximityAlertLevel.CRITICAL
        elif distance <= thresholds.warning_meters:
            return ProximityAlertLevel.WARNING
        elif distance <= thresholds.caution_meters:
            return ProximityAlertLevel.CAUTION
        return None

    def set_zone_config(self, config: ProximityZoneConfig):
        """Add or update zone configuration"""
        self.zone_configs[config.zone_id] = config
        logger.info(f"Proximity config updated for zone: {config.zone_id}")

    def set_vehicle_threshold(self, vehicle_type: str, thresholds: ProximityThreshold):
        """Set custom thresholds for a vehicle type"""
        self.DEFAULT_THRESHOLDS[vehicle_type] = thresholds
        logger.info(f"Thresholds updated for {vehicle_type}: critical={thresholds.critical_meters}m")

    def cleanup_history(self, active_person_ids: Set[int], active_vehicle_ids: Set[int]):
        """Remove history for tracks that no longer exist"""
        keys_to_remove = []
        for key in self.proximity_history:
            person_id, vehicle_id = key
            if person_id not in active_person_ids or vehicle_id not in active_vehicle_ids:
                keys_to_remove.append(key)

        for key in keys_to_remove:
            del self.proximity_history[key]

    def get_proximity_matrix(self,
                            persons: List[Dict],
                            vehicles: List[Dict]) -> np.ndarray:
        """
        Get full proximity matrix between all persons and vehicles

        Args:
            persons: List of person detections
            vehicles: List of vehicle detections

        Returns:
            Distance matrix (persons x vehicles)
        """
        n_persons = len(persons)
        n_vehicles = len(vehicles)

        if n_persons == 0 or n_vehicles == 0:
            return np.array([])

        matrix = np.zeros((n_persons, n_vehicles))

        for i, person in enumerate(persons):
            person_bbox = person.get('bbox', [])
            if not person_bbox or len(person_bbox) != 4:
                continue

            for j, vehicle in enumerate(vehicles):
                vehicle_bbox = vehicle.get('bbox', [])
                if not vehicle_bbox or len(vehicle_bbox) != 4:
                    continue

                matrix[i, j] = self._estimate_distance(person_bbox, vehicle_bbox)

        return matrix

    def to_dict(self) -> Dict:
        """Export configuration to dictionary"""
        return {
            'default_pixels_per_meter': self.default_pixels_per_meter,
            'enable_temporal_smoothing': self.enable_temporal_smoothing,
            'smoothing_frames': self.smoothing_frames,
            'zone_configs': {
                zone_id: {
                    'enabled': config.enabled,
                    'thresholds': {
                        'critical_meters': config.thresholds.critical_meters,
                        'warning_meters': config.thresholds.warning_meters,
                        'caution_meters': config.thresholds.caution_meters
                    },
                    'vehicle_types': config.vehicle_types,
                    'exempt_roles': config.exempt_roles
                }
                for zone_id, config in self.zone_configs.items()
            },
            'vehicle_thresholds': {
                vtype: {
                    'critical_meters': t.critical_meters,
                    'warning_meters': t.warning_meters,
                    'caution_meters': t.caution_meters
                }
                for vtype, t in self.DEFAULT_THRESHOLDS.items()
            }
        }

    @classmethod
    def from_dict(cls, data: Dict, distance_estimator=None) -> 'ProximityDetector':
        """Create detector from dictionary"""
        zone_configs = []
        for zone_id, zone_data in data.get('zone_configs', {}).items():
            thresholds = ProximityThreshold(
                critical_meters=zone_data['thresholds']['critical_meters'],
                warning_meters=zone_data['thresholds']['warning_meters'],
                caution_meters=zone_data['thresholds']['caution_meters']
            ) if 'thresholds' in zone_data else ProximityThreshold()

            zone_configs.append(ProximityZoneConfig(
                zone_id=zone_id,
                enabled=zone_data.get('enabled', True),
                thresholds=thresholds,
                vehicle_types=zone_data.get('vehicle_types', []),
                exempt_roles=zone_data.get('exempt_roles', [])
            ))

        detector = cls(
            distance_estimator=distance_estimator,
            default_pixels_per_meter=data.get('default_pixels_per_meter', 50.0),
            zone_configs=zone_configs,
            enable_temporal_smoothing=data.get('enable_temporal_smoothing', True),
            smoothing_frames=data.get('smoothing_frames', 3)
        )

        # Load custom vehicle thresholds
        for vtype, thresholds in data.get('vehicle_thresholds', {}).items():
            detector.DEFAULT_THRESHOLDS[vtype] = ProximityThreshold(
                critical_meters=thresholds['critical_meters'],
                warning_meters=thresholds['warning_meters'],
                caution_meters=thresholds['caution_meters']
            )

        return detector
