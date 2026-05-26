"""
Ground Plane Calibration Module
Provides homography-based transformation for distance estimation and zone mapping
"""
import logging
import numpy as np
import cv2
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class CalibrationPoint:
    """A calibration reference point"""
    image_x: float
    image_y: float
    world_x: float  # meters
    world_y: float  # meters
    label: Optional[str] = None


@dataclass
class CalibrationConfig:
    """Camera calibration configuration"""
    camera_id: str
    points: List[CalibrationPoint] = field(default_factory=list)
    homography_matrix: Optional[np.ndarray] = None
    inverse_homography: Optional[np.ndarray] = None
    pixels_per_meter: float = 50.0
    confidence: float = 0.0
    ground_plane_normal: Optional[np.ndarray] = None


class GroundPlaneCalibrator:
    """
    Ground plane calibration using homography
    Maps image coordinates to real-world ground plane coordinates
    """

    def __init__(self,
                 camera_id: str,
                 calibration_points: Optional[List[CalibrationPoint]] = None,
                 min_points: int = 4):
        """
        Initialize calibrator

        Args:
            camera_id: Camera identifier
            calibration_points: List of calibration reference points
            min_points: Minimum points required for calibration
        """
        self.camera_id = camera_id
        self.min_points = min_points

        self.config = CalibrationConfig(camera_id=camera_id)

        if calibration_points:
            self.set_calibration_points(calibration_points)

    def set_calibration_points(self, points: List[CalibrationPoint]):
        """
        Set calibration points and compute homography

        Args:
            points: List of calibration points (image coords -> world coords)
        """
        self.config.points = points

        if len(points) >= self.min_points:
            self._compute_homography()
        else:
            logger.warning(f"Need at least {self.min_points} points for calibration, got {len(points)}")

    def add_calibration_point(self,
                             image_x: float, image_y: float,
                             world_x: float, world_y: float,
                             label: Optional[str] = None):
        """Add a single calibration point"""
        point = CalibrationPoint(image_x, image_y, world_x, world_y, label)
        self.config.points.append(point)

        if len(self.config.points) >= self.min_points:
            self._compute_homography()

    def _compute_homography(self):
        """Compute homography matrix from calibration points"""
        if len(self.config.points) < self.min_points:
            return

        # Extract image and world coordinates
        image_points = np.array([
            [p.image_x, p.image_y] for p in self.config.points
        ], dtype=np.float32)

        world_points = np.array([
            [p.world_x, p.world_y] for p in self.config.points
        ], dtype=np.float32)

        # Compute homography
        H, mask = cv2.findHomography(image_points, world_points, cv2.RANSAC, 5.0)

        if H is not None:
            self.config.homography_matrix = H
            self.config.inverse_homography = np.linalg.inv(H)

            # Calculate calibration confidence based on reprojection error
            self.config.confidence = self._calculate_confidence(
                image_points, world_points, H, mask
            )

            # Estimate pixels per meter
            self._estimate_scale(image_points, world_points)

            logger.info(f"Homography computed for camera {self.camera_id} "
                       f"(confidence={self.config.confidence:.2f})")
        else:
            logger.error(f"Failed to compute homography for camera {self.camera_id}")

    def _calculate_confidence(self,
                             image_points: np.ndarray,
                             world_points: np.ndarray,
                             H: np.ndarray,
                             mask: np.ndarray) -> float:
        """Calculate calibration confidence from reprojection error"""
        # Transform image points to world
        transformed = self._transform_points_batch(image_points, H)

        # Calculate mean error
        errors = np.linalg.norm(transformed - world_points, axis=1)
        mean_error = np.mean(errors)

        # Confidence is inverse of error (capped at 1.0)
        # 0.1m error = high confidence, >1m error = low confidence
        confidence = max(0.0, min(1.0, 1.0 - mean_error / 1.0))

        # Factor in inlier ratio
        if mask is not None:
            inlier_ratio = np.sum(mask) / len(mask)
            confidence *= inlier_ratio

        return confidence

    def _estimate_scale(self, image_points: np.ndarray, world_points: np.ndarray):
        """Estimate pixels per meter scale"""
        # Calculate average scale from known distances
        total_scale = 0
        count = 0

        for i in range(len(image_points)):
            for j in range(i + 1, len(image_points)):
                img_dist = np.linalg.norm(image_points[i] - image_points[j])
                world_dist = np.linalg.norm(world_points[i] - world_points[j])

                if world_dist > 0.1:  # Minimum 10cm distance
                    total_scale += img_dist / world_dist
                    count += 1

        if count > 0:
            self.config.pixels_per_meter = total_scale / count

    def _transform_points_batch(self, points: np.ndarray, H: np.ndarray) -> np.ndarray:
        """Transform batch of 2D points using homography"""
        # Add homogeneous coordinate
        ones = np.ones((points.shape[0], 1))
        homogeneous = np.hstack([points, ones])

        # Apply homography
        transformed = H @ homogeneous.T

        # Convert back from homogeneous
        result = transformed[:2, :] / transformed[2:3, :]
        return result.T

    def image_to_world(self, image_x: float, image_y: float) -> Optional[Tuple[float, float]]:
        """
        Transform image coordinates to world coordinates

        Args:
            image_x: X coordinate in image
            image_y: Y coordinate in image

        Returns:
            (world_x, world_y) in meters, or None if not calibrated
        """
        if self.config.homography_matrix is None:
            return None

        point = np.array([[image_x, image_y]], dtype=np.float32)
        transformed = self._transform_points_batch(point, self.config.homography_matrix)
        return (float(transformed[0, 0]), float(transformed[0, 1]))

    def world_to_image(self, world_x: float, world_y: float) -> Optional[Tuple[float, float]]:
        """
        Transform world coordinates to image coordinates

        Args:
            world_x: X coordinate in world (meters)
            world_y: Y coordinate in world (meters)

        Returns:
            (image_x, image_y) in pixels, or None if not calibrated
        """
        if self.config.inverse_homography is None:
            return None

        point = np.array([[world_x, world_y]], dtype=np.float32)
        transformed = self._transform_points_batch(point, self.config.inverse_homography)
        return (float(transformed[0, 0]), float(transformed[0, 1]))

    def estimate_distance(self,
                         point1: Tuple[float, float],
                         point2: Tuple[float, float]) -> Optional[float]:
        """
        Estimate real-world distance between two image points

        Args:
            point1: (image_x, image_y) first point
            point2: (image_x, image_y) second point

        Returns:
            Distance in meters, or None if not calibrated
        """
        world1 = self.image_to_world(point1[0], point1[1])
        world2 = self.image_to_world(point2[0], point2[1])

        if world1 is None or world2 is None:
            # Fallback: use pixels_per_meter estimate
            pixel_dist = np.sqrt((point2[0] - point1[0])**2 + (point2[1] - point1[1])**2)
            return pixel_dist / self.config.pixels_per_meter

        return np.sqrt((world2[0] - world1[0])**2 + (world2[1] - world1[1])**2)

    def estimate_distance_from_bboxes(self,
                                      bbox1: List[float],
                                      bbox2: List[float]) -> Optional[float]:
        """
        Estimate distance between two bounding boxes using ground contact points

        Args:
            bbox1: [x1, y1, x2, y2] first bbox
            bbox2: [x1, y1, x2, y2] second bbox

        Returns:
            Distance in meters
        """
        # Use bottom-center as ground contact point
        point1 = ((bbox1[0] + bbox1[2]) / 2, bbox1[3])
        point2 = ((bbox2[0] + bbox2[2]) / 2, bbox2[3])

        return self.estimate_distance(point1, point2)

    def get_ground_contact_point(self, bbox: List[float]) -> Tuple[float, float]:
        """Get ground contact point from bounding box"""
        cx = (bbox[0] + bbox[2]) / 2
        cy = bbox[3]  # Bottom of bbox
        return (cx, cy)

    def draw_calibration(self,
                        frame: np.ndarray,
                        draw_grid: bool = True,
                        grid_spacing_meters: float = 1.0) -> np.ndarray:
        """
        Draw calibration overlay on frame

        Args:
            frame: Input frame
            draw_grid: Whether to draw world-space grid
            grid_spacing_meters: Grid spacing in meters

        Returns:
            Frame with calibration overlay
        """
        result = frame.copy()
        h, w = frame.shape[:2]

        # Draw calibration points
        for point in self.config.points:
            cv2.circle(result, (int(point.image_x), int(point.image_y)), 8, (0, 255, 255), -1)
            cv2.circle(result, (int(point.image_x), int(point.image_y)), 10, (0, 0, 255), 2)

            label = f"({point.world_x:.1f}m, {point.world_y:.1f}m)"
            if point.label:
                label = f"{point.label}: {label}"
            cv2.putText(result, label, (int(point.image_x) + 12, int(point.image_y)),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 2)

        # Draw grid if calibrated
        if draw_grid and self.config.inverse_homography is not None:
            # Determine grid extent from calibration points
            world_xs = [p.world_x for p in self.config.points]
            world_ys = [p.world_y for p in self.config.points]

            min_x = int(min(world_xs) - grid_spacing_meters)
            max_x = int(max(world_xs) + grid_spacing_meters)
            min_y = int(min(world_ys) - grid_spacing_meters)
            max_y = int(max(world_ys) + grid_spacing_meters)

            # Draw grid lines
            for x in np.arange(min_x, max_x + grid_spacing_meters, grid_spacing_meters):
                pts = []
                for y in np.arange(min_y, max_y + grid_spacing_meters, grid_spacing_meters / 4):
                    img_pt = self.world_to_image(x, y)
                    if img_pt and 0 <= img_pt[0] < w and 0 <= img_pt[1] < h:
                        pts.append((int(img_pt[0]), int(img_pt[1])))

                if len(pts) >= 2:
                    for i in range(len(pts) - 1):
                        cv2.line(result, pts[i], pts[i+1], (100, 100, 255), 1)

            for y in np.arange(min_y, max_y + grid_spacing_meters, grid_spacing_meters):
                pts = []
                for x in np.arange(min_x, max_x + grid_spacing_meters, grid_spacing_meters / 4):
                    img_pt = self.world_to_image(x, y)
                    if img_pt and 0 <= img_pt[0] < w and 0 <= img_pt[1] < h:
                        pts.append((int(img_pt[0]), int(img_pt[1])))

                if len(pts) >= 2:
                    for i in range(len(pts) - 1):
                        cv2.line(result, pts[i], pts[i+1], (100, 100, 255), 1)

        # Draw confidence indicator
        conf_color = (0, 255, 0) if self.config.confidence > 0.7 else (0, 255, 255) if self.config.confidence > 0.5 else (0, 0, 255)
        cv2.putText(result, f"Calibration: {self.config.confidence:.0%}", (10, 30),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.7, conf_color, 2)

        return result

    def to_dict(self) -> Dict:
        """Export calibration to dictionary"""
        return {
            'camera_id': self.camera_id,
            'points': [
                {
                    'image_x': p.image_x,
                    'image_y': p.image_y,
                    'world_x': p.world_x,
                    'world_y': p.world_y,
                    'label': p.label
                }
                for p in self.config.points
            ],
            'homography_matrix': self.config.homography_matrix.tolist() if self.config.homography_matrix is not None else None,
            'pixels_per_meter': self.config.pixels_per_meter,
            'confidence': self.config.confidence
        }

    @classmethod
    def from_dict(cls, data: Dict) -> 'GroundPlaneCalibrator':
        """Create calibrator from dictionary"""
        calibrator = cls(camera_id=data['camera_id'])

        points = [
            CalibrationPoint(
                image_x=p['image_x'],
                image_y=p['image_y'],
                world_x=p['world_x'],
                world_y=p['world_y'],
                label=p.get('label')
            )
            for p in data.get('points', [])
        ]

        if points:
            calibrator.set_calibration_points(points)

        return calibrator


class DistanceEstimator:
    """
    Distance estimation utility using calibration
    Provides various distance measurement methods
    """

    def __init__(self, calibrator: Optional[GroundPlaneCalibrator] = None):
        """
        Initialize distance estimator

        Args:
            calibrator: Ground plane calibrator (optional)
        """
        self.calibrator = calibrator
        self.default_pixels_per_meter = 50.0

    def set_calibrator(self, calibrator: GroundPlaneCalibrator):
        """Set the calibrator"""
        self.calibrator = calibrator

    def estimate_distance(self,
                         point1: Tuple[float, float],
                         point2: Tuple[float, float]) -> float:
        """
        Estimate distance between two image points

        Args:
            point1: (x, y) first point
            point2: (x, y) second point

        Returns:
            Estimated distance in meters
        """
        if self.calibrator is not None:
            result = self.calibrator.estimate_distance(point1, point2)
            if result is not None:
                return result

        # Fallback: pixel distance divided by default scale
        pixel_dist = np.sqrt((point2[0] - point1[0])**2 + (point2[1] - point1[1])**2)
        return pixel_dist / self.default_pixels_per_meter

    def estimate_bbox_distance(self,
                              bbox1: List[float],
                              bbox2: List[float]) -> float:
        """
        Estimate distance between two bounding boxes

        Args:
            bbox1: [x1, y1, x2, y2] first bbox
            bbox2: [x1, y1, x2, y2] second bbox

        Returns:
            Estimated distance in meters
        """
        if self.calibrator is not None:
            result = self.calibrator.estimate_distance_from_bboxes(bbox1, bbox2)
            if result is not None:
                return result

        # Use bottom-center points
        p1 = ((bbox1[0] + bbox1[2]) / 2, bbox1[3])
        p2 = ((bbox2[0] + bbox2[2]) / 2, bbox2[3])

        return self.estimate_distance(p1, p2)

    def is_within_threshold(self,
                           bbox1: List[float],
                           bbox2: List[float],
                           threshold_meters: float) -> bool:
        """
        Check if two bboxes are within distance threshold

        Args:
            bbox1: First bounding box
            bbox2: Second bounding box
            threshold_meters: Distance threshold in meters

        Returns:
            True if within threshold
        """
        distance = self.estimate_bbox_distance(bbox1, bbox2)
        return distance <= threshold_meters
