"""
Vehicle Detection Module for Industrial Environments
Detects forklifts, trucks, loaders, cranes, pallet jacks and other industrial vehicles
"""
import logging
import numpy as np
import cv2
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class VehicleClass:
    """Vehicle class configuration"""
    name: str
    class_id: int
    color: Tuple[int, int, int]
    default_size_meters: Tuple[float, float, float]  # length, width, height
    proximity_threshold_meters: float = 3.0


class VehicleDetector:
    """
    Industrial vehicle detector for safety compliance
    Supports detection of various industrial vehicles with configurable classes
    """

    # Default industrial vehicle classes
    VEHICLE_CLASSES = {
        'forklift': VehicleClass('forklift', 80, (255, 165, 0), (3.0, 1.5, 2.0), 3.0),
        'truck': VehicleClass('truck', 7, (255, 0, 0), (8.0, 2.5, 3.0), 5.0),
        'loader': VehicleClass('loader', 81, (255, 100, 100), (5.0, 2.0, 2.5), 4.0),
        'crane': VehicleClass('crane', 82, (100, 255, 100), (10.0, 3.0, 5.0), 8.0),
        'pallet_jack': VehicleClass('pallet_jack', 83, (100, 100, 255), (1.5, 0.7, 1.2), 2.0),
        'car': VehicleClass('car', 2, (0, 255, 0), (4.5, 1.8, 1.5), 3.0),
        'bus': VehicleClass('bus', 5, (255, 200, 0), (12.0, 2.5, 3.5), 5.0),
        'motorcycle': VehicleClass('motorcycle', 3, (200, 0, 255), (2.0, 0.8, 1.2), 2.0),
    }

    # COCO class IDs that map to vehicles
    COCO_VEHICLE_MAP = {
        2: 'car',
        3: 'motorcycle',
        5: 'bus',
        7: 'truck',
    }

    def __init__(self,
                 model_path: Optional[str] = None,
                 device: str = 'cpu',
                 confidence_threshold: float = 0.5,
                 iou_threshold: float = 0.45,
                 enabled_classes: Optional[List[str]] = None,
                 use_onnx: bool = False):
        """
        Initialize vehicle detector

        Args:
            model_path: Path to detection model (if None, uses shared object detector)
            device: Device to run on ('cuda' or 'cpu')
            confidence_threshold: Confidence threshold for detections
            iou_threshold: IOU threshold for NMS
            enabled_classes: List of enabled vehicle classes (None for all)
            use_onnx: Force ONNX Runtime inference
        """
        self.model_path = model_path
        self.device = device
        self.confidence_threshold = confidence_threshold
        self.iou_threshold = iou_threshold
        self.use_onnx = use_onnx

        # Filter enabled classes
        if enabled_classes:
            self.enabled_classes = set(enabled_classes)
        else:
            self.enabled_classes = set(self.VEHICLE_CLASSES.keys())

        self.model = None
        if model_path:
            self._load_model()
            logger.info(f"Vehicle detector loaded from {model_path}")
        else:
            logger.info("Vehicle detector initialized (will use shared object detector)")

    def _load_model(self):
        """Load vehicle detection model"""
        if self.use_onnx or str(self.model_path).endswith('.onnx'):
            self._load_onnx_model()
        else:
            self._load_yolo_model()

    def _load_yolo_model(self):
        """Load YOLO model"""
        try:
            from ultralytics import YOLO
            self.model = YOLO(self.model_path)
            if self.device == 'cuda':
                import torch
                if torch.cuda.is_available():
                    self.model.to(self.device)
        except Exception as e:
            logger.warning(f"Failed to load vehicle model: {e}")
            self.model = None

    def _load_onnx_model(self):
        """Load ONNX model"""
        try:
            import onnxruntime as ort
            providers = ['CPUExecutionProvider']
            if self.device == 'cuda':
                providers = ['CUDAExecutionProvider', 'CPUExecutionProvider']
            self.model = ort.InferenceSession(self.model_path, providers=providers)
        except Exception as e:
            logger.warning(f"Failed to load ONNX model: {e}")
            self.model = None

    def detect(self, frame: np.ndarray) -> List[Dict]:
        """
        Detect vehicles in frame

        Args:
            frame: Input frame (BGR)

        Returns:
            List of vehicle detections
        """
        if self.model is None:
            return []

        if self.use_onnx:
            return self._detect_onnx(frame)
        return self._detect_yolo(frame)

    def _detect_yolo(self, frame: np.ndarray) -> List[Dict]:
        """Detect vehicles using YOLO"""
        results = self.model(frame, verbose=False, conf=self.confidence_threshold)

        detections = []
        if hasattr(results[0], 'boxes'):
            boxes = results[0].boxes
            for i in range(len(boxes)):
                conf = float(boxes.conf[i])
                cls = int(boxes.cls[i])
                class_name = self.model.names.get(cls, '')

                # Map COCO classes to vehicle classes
                if class_name in self.COCO_VEHICLE_MAP.values():
                    vehicle_class = class_name
                elif cls in self.COCO_VEHICLE_MAP:
                    vehicle_class = self.COCO_VEHICLE_MAP[cls]
                elif class_name in self.VEHICLE_CLASSES:
                    vehicle_class = class_name
                else:
                    continue

                if vehicle_class not in self.enabled_classes:
                    continue

                if conf >= self.confidence_threshold:
                    bbox = boxes.xyxy[i].cpu().numpy().tolist()
                    vehicle_info = self.VEHICLE_CLASSES.get(vehicle_class)

                    detections.append({
                        'bbox': bbox,
                        'confidence': conf,
                        'class_id': cls,
                        'class_name': vehicle_class,
                        'vehicle_type': vehicle_class,
                        'proximity_threshold': vehicle_info.proximity_threshold_meters if vehicle_info else 3.0,
                        'estimated_size': vehicle_info.default_size_meters if vehicle_info else (3.0, 1.5, 2.0)
                    })

        return detections

    def _detect_onnx(self, frame: np.ndarray) -> List[Dict]:
        """Detect vehicles using ONNX Runtime"""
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

        # Parse outputs (implementation depends on model format)
        detections = []
        # Would need to parse based on specific model output

        return detections

    def detect_from_object_detections(self, object_detections: List[Dict]) -> List[Dict]:
        """
        Filter vehicle detections from general object detections

        Args:
            object_detections: List of detections from ObjectDetector

        Returns:
            List of vehicle detections with enhanced metadata
        """
        vehicle_detections = []

        for det in object_detections:
            class_name = det.get('class_name', '')
            class_id = det.get('class_id', -1)

            # Map to vehicle class
            vehicle_class = None
            if class_name in self.VEHICLE_CLASSES:
                vehicle_class = class_name
            elif class_id in self.COCO_VEHICLE_MAP:
                vehicle_class = self.COCO_VEHICLE_MAP[class_id]
            elif class_name in self.COCO_VEHICLE_MAP.values():
                vehicle_class = class_name

            if vehicle_class and vehicle_class in self.enabled_classes:
                vehicle_info = self.VEHICLE_CLASSES.get(vehicle_class)

                vehicle_det = det.copy()
                vehicle_det.update({
                    'vehicle_type': vehicle_class,
                    'proximity_threshold': vehicle_info.proximity_threshold_meters if vehicle_info else 3.0,
                    'estimated_size': vehicle_info.default_size_meters if vehicle_info else (3.0, 1.5, 2.0),
                    'color': vehicle_info.color if vehicle_info else (128, 128, 128)
                })
                vehicle_detections.append(vehicle_det)

        return vehicle_detections

    def get_ground_contact_point(self, bbox: List[float]) -> Tuple[float, float]:
        """
        Get estimated ground contact point for a vehicle

        Args:
            bbox: Bounding box [x1, y1, x2, y2]

        Returns:
            (x, y) center bottom point
        """
        x1, y1, x2, y2 = bbox
        cx = (x1 + x2) / 2
        cy = y2  # Bottom of bbox
        return (cx, cy)

    def estimate_heading(self,
                        current_bbox: List[float],
                        previous_bbox: Optional[List[float]] = None) -> Optional[float]:
        """
        Estimate vehicle heading direction based on movement

        Args:
            current_bbox: Current bounding box
            previous_bbox: Previous bounding box (for motion estimation)

        Returns:
            Heading angle in degrees (0=right, 90=up, etc.) or None
        """
        if previous_bbox is None:
            return None

        # Get center points
        curr_cx = (current_bbox[0] + current_bbox[2]) / 2
        curr_cy = (current_bbox[1] + current_bbox[3]) / 2
        prev_cx = (previous_bbox[0] + previous_bbox[2]) / 2
        prev_cy = (previous_bbox[1] + previous_bbox[3]) / 2

        dx = curr_cx - prev_cx
        dy = curr_cy - prev_cy

        # Minimum movement threshold
        if abs(dx) < 5 and abs(dy) < 5:
            return None

        # Calculate angle
        angle = np.degrees(np.arctan2(-dy, dx))  # -dy because y increases downward
        return angle

    def draw_detections(self,
                       frame: np.ndarray,
                       detections: List[Dict],
                       show_proximity_zone: bool = False,
                       pixels_per_meter: float = 50.0) -> np.ndarray:
        """
        Draw vehicle detections on frame

        Args:
            frame: Input frame
            detections: List of vehicle detections
            show_proximity_zone: Whether to draw proximity warning zone
            pixels_per_meter: Scale factor for proximity zone

        Returns:
            Frame with drawn detections
        """
        result = frame.copy()

        for det in detections:
            bbox = det['bbox']
            x1, y1, x2, y2 = map(int, bbox)

            # Get color for vehicle type
            color = det.get('color', (255, 165, 0))
            if isinstance(color, tuple) and len(color) == 3:
                color = tuple(map(int, color))

            # Draw bounding box
            cv2.rectangle(result, (x1, y1), (x2, y2), color, 2)

            # Draw label
            label = f"{det.get('vehicle_type', 'vehicle')}: {det['confidence']:.2f}"
            (w, h), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
            cv2.rectangle(result, (x1, y1 - h - 5), (x1 + w, y1), color, -1)
            cv2.putText(result, label, (x1, y1 - 5),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

            # Draw proximity zone if enabled
            if show_proximity_zone:
                threshold = det.get('proximity_threshold', 3.0)
                radius = int(threshold * pixels_per_meter)

                # Draw circle around ground contact point
                cx, cy = self.get_ground_contact_point(bbox)
                cv2.circle(result, (int(cx), int(cy)), radius, (0, 255, 255), 1)

        return result

    def set_enabled_classes(self, classes: List[str]):
        """Update enabled vehicle classes"""
        self.enabled_classes = set(classes)
        logger.info(f"Enabled vehicle classes: {self.enabled_classes}")

    def get_proximity_threshold(self, vehicle_type: str) -> float:
        """Get proximity threshold for a vehicle type"""
        if vehicle_type in self.VEHICLE_CLASSES:
            return self.VEHICLE_CLASSES[vehicle_type].proximity_threshold_meters
        return 3.0  # Default

    def set_proximity_threshold(self, vehicle_type: str, threshold_meters: float):
        """Set custom proximity threshold for a vehicle type"""
        if vehicle_type in self.VEHICLE_CLASSES:
            self.VEHICLE_CLASSES[vehicle_type].proximity_threshold_meters = threshold_meters
            logger.info(f"Proximity threshold for {vehicle_type} set to {threshold_meters}m")
