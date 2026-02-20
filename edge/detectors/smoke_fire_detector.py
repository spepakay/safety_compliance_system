"""
Smoke and Fire Detection Module
Multi-frame temporal analysis for robust smoke/fire detection with reduced false positives
"""
import logging
import numpy as np
import cv2
from typing import List, Dict, Optional, Tuple
from collections import deque
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)


class HazardType(str, Enum):
    """Hazard types"""
    FIRE = 'fire'
    SMOKE = 'smoke'
    SPARK = 'spark'


class SeverityLevel(str, Enum):
    """Severity levels"""
    CRITICAL = 'critical'
    HIGH = 'high'
    MEDIUM = 'medium'
    LOW = 'low'


@dataclass
class SmokeFireDetection:
    """Single smoke/fire detection"""
    hazard_type: HazardType
    bbox: List[float]
    confidence: float
    severity: SeverityLevel
    temporal_consistency: float
    area_ratio: float
    frame_id: int


class SmokeFireDetector:
    """
    Smoke and fire detector using temporal context
    Features multi-frame analysis to reduce false positives from steam, reflections, etc.
    """

    def __init__(self,
                 model_path: str,
                 device: str = 'cpu',
                 temporal_window: int = 10,
                 confidence_threshold: float = 0.6,
                 temporal_threshold: float = 0.3,
                 use_onnx: bool = False):
        """
        Initialize smoke/fire detector

        Args:
            model_path: Path to detection model
            device: Device to run on ('cuda' or 'cpu')
            temporal_window: Number of frames for temporal analysis
            confidence_threshold: Confidence threshold for detections
            temporal_threshold: Required temporal consistency (0-1)
            use_onnx: Force ONNX Runtime inference
        """
        self.model_path = model_path
        self.device = device
        self.temporal_window = temporal_window
        self.confidence_threshold = confidence_threshold
        self.temporal_threshold = temporal_threshold
        self.use_onnx = use_onnx or str(model_path).endswith('.onnx')

        # Frame and detection buffers
        self.frame_buffer: deque = deque(maxlen=temporal_window)
        self.detection_history: deque = deque(maxlen=temporal_window)

        self.frame_id = 0

        logger.info(f"Loading smoke/fire detector from {model_path}")
        self.model = self._load_model()
        logger.info(f"Smoke/fire detector loaded (temporal_window={temporal_window})")

    def _load_model(self):
        """Load smoke/fire detection model"""
        if self.use_onnx:
            return self._load_onnx_model()

        try:
            from ultralytics import YOLO
            model = YOLO(self.model_path)
            if self.device == 'cuda':
                import torch
                if torch.cuda.is_available():
                    model.to(self.device)
            return model
        except Exception as e:
            logger.warning(f"Failed to load model: {e}. Using fallback detection.")
            return None

    def _load_onnx_model(self):
        """Load ONNX model"""
        try:
            import onnxruntime as ort
            providers = ['CPUExecutionProvider']
            if self.device == 'cuda':
                providers = ['CUDAExecutionProvider', 'CPUExecutionProvider']
            return ort.InferenceSession(self.model_path, providers=providers)
        except Exception as e:
            logger.warning(f"Failed to load ONNX model: {e}")
            return None

    def detect(self,
               frame: np.ndarray,
               semantic_map: Optional[Dict] = None) -> List[Dict]:
        """
        Detect smoke/fire in frame using temporal context

        Args:
            frame: Current frame (BGR)
            semantic_map: Optional semantic annotations

        Returns:
            List of smoke/fire alerts
        """
        self.frame_id += 1

        # Add frame to buffer
        self.frame_buffer.append(frame)

        # Detect in current frame
        current_detections = self._detect_single_frame(frame)
        self.detection_history.append(current_detections)

        # Apply temporal filtering
        if len(self.detection_history) >= 3:
            current_detections = self._temporal_filter(current_detections)

        # Build alerts from validated detections
        alerts = []
        for det in current_detections:
            if det['confidence'] >= self.confidence_threshold:
                severity = self._assess_severity(det, frame)
                temporal_score = det.get('temporal_score', 0)

                # Only include if passes temporal threshold
                if temporal_score >= self.temporal_threshold:
                    alert = {
                        'type': det['class_name'],
                        'hazard_type': det['class_name'],
                        'confidence': det['confidence'],
                        'bbox': det['bbox'],
                        'severity': severity,
                        'temporal_consistency': temporal_score,
                        'area_ratio': det.get('area_ratio', 0),
                        'frame_id': self.frame_id
                    }

                    # Check against semantic map if available
                    if semantic_map:
                        alert['in_restricted_zone'] = self._check_zone(
                            det['bbox'], semantic_map.get('restricted_zones', [])
                        )

                    alerts.append(alert)

        return alerts

    def detect_batch(self, frames: List[np.ndarray]) -> List[Dict]:
        """
        Detect smoke/fire using batch of frames

        Args:
            frames: List of recent frames (temporal context)

        Returns:
            List of smoke/fire alerts
        """
        if not frames:
            return []

        # Process each frame
        for frame in frames[:-1]:
            self._detect_single_frame(frame)
            self.frame_buffer.append(frame)

        # Full detection on last frame
        return self.detect(frames[-1])

    def _detect_single_frame(self, frame: np.ndarray) -> List[Dict]:
        """Detect smoke/fire in single frame"""
        if self.model is None:
            return self._color_based_detection(frame)

        if self.use_onnx:
            return self._detect_onnx(frame)

        return self._detect_yolo(frame)

    def _detect_yolo(self, frame: np.ndarray) -> List[Dict]:
        """Detect using YOLO model"""
        results = self.model(frame, verbose=False, conf=self.confidence_threshold * 0.5)

        detections = []
        if hasattr(results[0], 'boxes'):
            for box in results[0].boxes:
                bbox = box.xyxy[0].cpu().numpy().tolist()
                conf = float(box.conf[0])
                class_name = self.model.names[int(box.cls[0])]

                if class_name.lower() in ['fire', 'smoke', 'flame', 'spark']:
                    # Calculate area ratio
                    area = (bbox[2] - bbox[0]) * (bbox[3] - bbox[1])
                    frame_area = frame.shape[0] * frame.shape[1]
                    area_ratio = area / frame_area

                    detections.append({
                        'bbox': bbox,
                        'confidence': conf,
                        'class_name': class_name.lower(),
                        'class_id': int(box.cls[0]),
                        'area_ratio': area_ratio
                    })

        return detections

    def _detect_onnx(self, frame: np.ndarray) -> List[Dict]:
        """Detect using ONNX model"""
        # Preprocess
        input_size = (640, 640)
        resized = cv2.resize(frame, input_size)
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        normalized = rgb.astype(np.float32) / 255.0
        transposed = normalized.transpose(2, 0, 1)
        batched = np.expand_dims(transposed, axis=0)

        # Run inference
        input_name = self.model.get_inputs()[0].name
        outputs = self.model.run(None, {input_name: batched})

        # Parse outputs (implementation depends on model)
        detections = []
        return detections

    def _color_based_detection(self, frame: np.ndarray) -> List[Dict]:
        """
        Fallback color-based detection for development
        Detects fire-like colors (red/orange/yellow) and smoke-like (gray)
        """
        detections = []
        h, w = frame.shape[:2]
        frame_area = h * w

        # Convert to HSV
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

        # Fire detection: red/orange/yellow colors
        # Lower red range
        lower_fire1 = np.array([0, 100, 100])
        upper_fire1 = np.array([15, 255, 255])
        # Upper red range
        lower_fire2 = np.array([160, 100, 100])
        upper_fire2 = np.array([180, 255, 255])
        # Orange/yellow
        lower_fire3 = np.array([15, 100, 150])
        upper_fire3 = np.array([35, 255, 255])

        fire_mask = cv2.inRange(hsv, lower_fire1, upper_fire1) | \
                    cv2.inRange(hsv, lower_fire2, upper_fire2) | \
                    cv2.inRange(hsv, lower_fire3, upper_fire3)

        # Apply morphology to clean up
        kernel = np.ones((5, 5), np.uint8)
        fire_mask = cv2.morphologyEx(fire_mask, cv2.MORPH_OPEN, kernel)
        fire_mask = cv2.morphologyEx(fire_mask, cv2.MORPH_CLOSE, kernel)

        # Find fire contours
        contours, _ = cv2.findContours(fire_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area > 500:  # Minimum area threshold
                x, y, cw, ch = cv2.boundingRect(cnt)
                bbox = [x, y, x + cw, y + ch]
                area_ratio = area / frame_area

                # Higher confidence for larger, more intense regions
                confidence = min(0.9, 0.5 + area_ratio * 2)

                detections.append({
                    'bbox': bbox,
                    'confidence': confidence,
                    'class_name': 'fire',
                    'class_id': 0,
                    'area_ratio': area_ratio
                })

        # Smoke detection: gray colors with low saturation
        lower_smoke = np.array([0, 0, 100])
        upper_smoke = np.array([180, 50, 200])
        smoke_mask = cv2.inRange(hsv, lower_smoke, upper_smoke)

        smoke_mask = cv2.morphologyEx(smoke_mask, cv2.MORPH_OPEN, kernel)
        smoke_mask = cv2.morphologyEx(smoke_mask, cv2.MORPH_CLOSE, kernel)

        contours, _ = cv2.findContours(smoke_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area > 2000:  # Smoke typically covers larger area
                x, y, cw, ch = cv2.boundingRect(cnt)
                bbox = [x, y, x + cw, y + ch]
                area_ratio = area / frame_area

                # Smoke usually has lower confidence due to similar appearance to steam
                confidence = min(0.7, 0.4 + area_ratio)

                detections.append({
                    'bbox': bbox,
                    'confidence': confidence,
                    'class_name': 'smoke',
                    'class_id': 1,
                    'area_ratio': area_ratio
                })

        return detections

    def _temporal_filter(self, current_dets: List[Dict]) -> List[Dict]:
        """
        Apply temporal filtering to reduce false positives
        Check if detections are consistent across multiple frames
        """
        for det in current_dets:
            temporal_score = 0
            total_frames = len(self.detection_history) - 1

            if total_frames == 0:
                det['temporal_score'] = 0
                continue

            # Check consistency with previous frames
            for prev_dets in list(self.detection_history)[:-1]:
                for prev_det in prev_dets:
                    if prev_det['class_name'] == det['class_name']:
                        iou = self._calculate_iou(det['bbox'], prev_det['bbox'])
                        if iou > 0.3:
                            temporal_score += 1
                            break

            det['temporal_score'] = temporal_score / total_frames

        # Filter by temporal consistency
        return [d for d in current_dets if d.get('temporal_score', 0) >= self.temporal_threshold or len(self.detection_history) < 3]

    def _assess_severity(self, detection: Dict, frame: np.ndarray) -> str:
        """
        Assess severity of smoke/fire detection

        Args:
            detection: Detection dict with bbox and confidence
            frame: Current frame

        Returns:
            Severity level string
        """
        confidence = detection['confidence']
        area_ratio = detection.get('area_ratio', 0)

        # Critical: large area or very high confidence
        if area_ratio > 0.3 or confidence > 0.9:
            return SeverityLevel.CRITICAL.value

        # High: medium area or high confidence
        if area_ratio > 0.1 or confidence > 0.75:
            return SeverityLevel.HIGH.value

        # Medium: small area with moderate confidence
        if area_ratio > 0.05 or confidence > 0.6:
            return SeverityLevel.MEDIUM.value

        return SeverityLevel.LOW.value

    def _calculate_iou(self, bbox1: List[float], bbox2: List[float]) -> float:
        """Calculate Intersection over Union between two bboxes"""
        x1 = max(bbox1[0], bbox2[0])
        y1 = max(bbox1[1], bbox2[1])
        x2 = min(bbox1[2], bbox2[2])
        y2 = min(bbox1[3], bbox2[3])

        if x2 < x1 or y2 < y1:
            return 0.0

        intersection = (x2 - x1) * (y2 - y1)
        area1 = (bbox1[2] - bbox1[0]) * (bbox1[3] - bbox1[1])
        area2 = (bbox2[2] - bbox2[0]) * (bbox2[3] - bbox2[1])
        union = area1 + area2 - intersection

        return intersection / union if union > 0 else 0.0

    def _check_zone(self, bbox: List[float], zones: List[Dict]) -> bool:
        """Check if detection is in any restricted zone"""
        cx = (bbox[0] + bbox[2]) / 2
        cy = (bbox[1] + bbox[3]) / 2

        for zone in zones:
            if 'polygon' in zone:
                if self._point_in_polygon((cx, cy), zone['polygon']):
                    return True
        return False

    def _point_in_polygon(self, point: Tuple[float, float], polygon: List[List[float]]) -> bool:
        """Check if point is inside polygon"""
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

    def draw_detections(self,
                       frame: np.ndarray,
                       detections: List[Dict],
                       thickness: int = 2) -> np.ndarray:
        """
        Draw smoke/fire detections on frame

        Args:
            frame: Input frame
            detections: List of detections
            thickness: Line thickness

        Returns:
            Frame with drawn detections
        """
        result = frame.copy()

        colors = {
            'fire': (0, 0, 255),      # Red
            'smoke': (128, 128, 128), # Gray
            'spark': (0, 165, 255)    # Orange
        }

        for det in detections:
            bbox = det['bbox']
            x1, y1, x2, y2 = map(int, bbox)

            hazard_type = det.get('hazard_type', det.get('type', 'fire'))
            color = colors.get(hazard_type, (0, 0, 255))

            # Draw bbox
            cv2.rectangle(result, (x1, y1), (x2, y2), color, thickness)

            # Draw severity indicator
            severity = det.get('severity', 'medium')
            if severity == 'critical':
                cv2.rectangle(result, (x1-2, y1-2), (x2+2, y2+2), (0, 0, 255), thickness+2)

            # Draw label
            label = f"{hazard_type.upper()}: {det['confidence']:.2f}"
            if det.get('temporal_consistency'):
                label += f" (T:{det['temporal_consistency']:.1f})"

            (w, h), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
            cv2.rectangle(result, (x1, y1 - h - 10), (x1 + w, y1), color, -1)
            cv2.putText(result, label, (x1, y1 - 5),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

        return result

    def reset(self):
        """Reset detector state"""
        self.frame_buffer.clear()
        self.detection_history.clear()
        self.frame_id = 0
