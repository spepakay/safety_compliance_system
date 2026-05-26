"""
Object Detection Module for Edge Processing
Supports YOLOv8, YOLOv9, and ONNX Runtime for CPU/GPU inference
Detects persons, vehicles, and industrial objects
"""
import logging
import threading
import numpy as np
import cv2
from typing import List, Dict, Optional, Tuple
from abc import ABC, abstractmethod
from pathlib import Path

from profiling_utils import profile

logger = logging.getLogger(__name__)


# Detection classes
PERSON_CLASSES = ['person']
VEHICLE_CLASSES = ['forklift', 'truck', 'loader', 'crane', 'pallet_jack', 'car', 'bus', 'motorcycle']
INDUSTRIAL_CLASSES = ['hardhat', 'vest', 'gloves', 'safety_glasses', 'mask', 'boots', 'fire_extinguisher', 'ladder']


class BaseDetector(ABC):
    """Abstract base class for object detectors"""

    @abstractmethod
    def detect(self, frame: np.ndarray) -> List[Dict]:
        """Detect objects in frame"""
        pass

    @abstractmethod
    def detect_batch(self, frames: List[np.ndarray]) -> List[List[Dict]]:
        """Detect objects in batch of frames"""
        pass


class ObjectDetector(BaseDetector):
    """
    Multi-purpose object detector for humans, vehicles, and industrial elements
    Supports YOLO (via ultralytics) and ONNX Runtime inference
    """

    def __init__(self,
                 model_path: str,
                 device: str = 'cpu',
                 confidence_threshold: float = 0.5,
                 iou_threshold: float = 0.45,
                 use_onnx: bool = False):
        """
        Initialize object detector

        Args:
            model_path: Path to model weights (.pt or .onnx)
            device: Device to run on ('cuda' or 'cpu')
            confidence_threshold: Confidence threshold for detections
            iou_threshold: IOU threshold for NMS
            use_onnx: Force ONNX Runtime inference
        """
        self.model_path = model_path
        self.device = device
        self.confidence_threshold = confidence_threshold
        self.iou_threshold = iou_threshold
        self.use_onnx = use_onnx or str(model_path).endswith('.onnx')

        self.model = None
        self.onnx_session = None
        self.class_names = {}
        
        # Lock for thread-safe detection (YOLO models may not be thread-safe)
        self._detect_lock = threading.Lock()

        logger.info(f"Loading object detector from {model_path}")
        self._load_model()
        logger.info(f"Object detector loaded successfully (device={device}, onnx={self.use_onnx})")

    # @profile
    def _load_model(self):
        """Load detection model"""
        if self.use_onnx:
            self._load_onnx_model()
        else:
            self._load_yolo_model()

    def _load_yolo_model(self):
        """Load YOLO model via ultralytics"""
        try:
            from ultralytics import YOLO
            import torch
            
            # Check CUDA availability first
            if self.device == 'cuda':
                if torch.cuda.is_available():
                    gpu_name = torch.cuda.get_device_name(0)
                    gpu_memory = torch.cuda.get_device_properties(0).total_memory / 1024**3
                    cuda_version = torch.version.cuda
                    logger.info(f"CUDA available: {gpu_name} ({gpu_memory:.1f} GB), CUDA version: {cuda_version}")
                else:
                    logger.warning("CUDA requested but not available, falling back to CPU")
                    self.device = 'cpu'
            
            self.model = YOLO(self.model_path)
            
            if self.device == 'cuda' and torch.cuda.is_available():
                self.model.to(self.device)
                # Verify model is on GPU
                if hasattr(self.model.model, 'device'):
                    actual_device = str(self.model.model.device)
                    logger.info(f"Model loaded on device: {actual_device}")
                else:
                    # Try to check via model parameters
                    try:
                        first_param = next(self.model.model.parameters())
                        actual_device = str(first_param.device)
                        logger.info(f"Model loaded on device: {actual_device} (verified via parameters)")
                    except:
                        logger.warning("Could not verify model device placement, but model.to('cuda') was called")
            else:
                logger.info(f"Model loaded on device: CPU")
                
            self.class_names = self.model.names
        except ImportError:
            logger.warning("Ultralytics not available, trying torch hub")
            import torch
            self.model = torch.hub.load('ultralytics/yolov5', 'custom', path=self.model_path)
            if self.device == 'cuda' and torch.cuda.is_available():
                self.model.to(self.device)
            self.class_names = self.model.names

    def _load_onnx_model(self):
        """Load ONNX model for CPU/GPU inference"""
        try:
            import onnxruntime as ort

            providers = ['CPUExecutionProvider']
            if self.device == 'cuda':
                providers = ['CUDAExecutionProvider', 'CPUExecutionProvider']

            self.onnx_session = ort.InferenceSession(
                self.model_path,
                providers=providers
            )

            # Load class names from accompanying yaml or use defaults
            self._load_onnx_class_names()

            logger.info(f"ONNX model loaded with providers: {self.onnx_session.get_providers()}")
        except Exception as e:
            logger.error(f"Failed to load ONNX model: {e}")
            raise

    def _load_onnx_class_names(self):
        """Load class names for ONNX model"""
        # Try to load from yaml file
        yaml_path = Path(self.model_path).with_suffix('.yaml')
        if yaml_path.exists():
            import yaml
            with open(yaml_path, 'r') as f:
                data = yaml.safe_load(f)
                if 'names' in data:
                    self.class_names = data['names']
                    return

        # Default COCO classes with industrial additions
        self.class_names = {
            0: 'person', 1: 'bicycle', 2: 'car', 3: 'motorcycle', 4: 'airplane',
            5: 'bus', 6: 'train', 7: 'truck', 8: 'boat', 9: 'traffic light',
            # Add custom industrial classes (mapped starting at 80)
            80: 'forklift', 81: 'loader', 82: 'crane', 83: 'pallet_jack',
            84: 'hardhat', 85: 'vest', 86: 'gloves', 87: 'safety_glasses'
        }
    # @profile
    def detect(self, frame: np.ndarray) -> List[Dict]:
        """
        Detect objects in frame (thread-safe)

        Args:
            frame: Input frame (BGR)

        Returns:
            List of detections with bbox, class, confidence
        """
        # Use lock to ensure thread safety (YOLO models may not handle concurrent inference well)
        import threading
        thread_name = threading.current_thread().name
        logger.debug(f"[OBJECT_DETECTOR] Thread {thread_name}: Waiting for detect lock...")
        with self._detect_lock:
            logger.debug(f"[OBJECT_DETECTOR] Thread {thread_name}: Lock acquired, starting detection...")
            try:
                if self.use_onnx and self.onnx_session:
                    result = self._detect_onnx(frame)
                else:
                    result = self._detect_yolo(frame)
                logger.debug(f"[OBJECT_DETECTOR] Thread {thread_name}: Detection completed, got {len(result)} detections")
                return result
            finally:
                logger.debug(f"[OBJECT_DETECTOR] Thread {thread_name}: Releasing detect lock...")

    def _detect_yolo(self, frame: np.ndarray) -> List[Dict]:
        """Detect using YOLO model"""
        if self.model is None:
            return []

        results = self.model(frame, verbose=False, conf=self.confidence_threshold)

        detections = []

        if hasattr(results[0], 'boxes'):
            # YOLOv8 format
            boxes = results[0].boxes
            for i in range(len(boxes)):
                box = boxes.xyxy[i].cpu().numpy()
                conf = float(boxes.conf[i])
                cls = int(boxes.cls[i])

                if conf >= self.confidence_threshold:
                    detections.append({
                        'bbox': box.tolist(),  # [x1, y1, x2, y2]
                        'confidence': conf,
                        'class_id': cls,
                        'class_name': self.model.names[cls]
                    })
        else:
            # YOLOv5 format
            results_df = results.pandas().xyxy[0]
            for _, row in results_df.iterrows():
                if row['confidence'] >= self.confidence_threshold:
                    detections.append({
                        'bbox': [row['xmin'], row['ymin'], row['xmax'], row['ymax']],
                        'confidence': row['confidence'],
                        'class_id': int(row['class']),
                        'class_name': row['name']
                    })

        return detections

    def _detect_onnx(self, frame: np.ndarray) -> List[Dict]:
        """Detect using ONNX Runtime"""
        if self.onnx_session is None:
            return []

        # Preprocess
        input_tensor = self._preprocess_onnx(frame)

        # Run inference
        input_name = self.onnx_session.get_inputs()[0].name
        outputs = self.onnx_session.run(None, {input_name: input_tensor})

        # Postprocess
        detections = self._postprocess_onnx(outputs, frame.shape)

        return detections

    def _preprocess_onnx(self, frame: np.ndarray, input_size: Tuple[int, int] = (640, 640)) -> np.ndarray:
        """Preprocess frame for ONNX inference"""
        # Resize
        resized = cv2.resize(frame, input_size)

        # Convert BGR to RGB
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)

        # Normalize to 0-1
        normalized = rgb.astype(np.float32) / 255.0

        # Transpose to NCHW format
        transposed = normalized.transpose(2, 0, 1)

        # Add batch dimension
        batched = np.expand_dims(transposed, axis=0)

        return batched

    def _postprocess_onnx(self, outputs: List[np.ndarray], original_shape: Tuple[int, ...]) -> List[Dict]:
        """Postprocess ONNX model outputs"""
        detections = []

        # YOLO output format: [batch, num_detections, 5 + num_classes]
        # or [batch, num_detections, 4] + [batch, num_detections] + [batch, num_detections]

        if len(outputs) == 1:
            output = outputs[0]
            if len(output.shape) == 3:
                # Standard YOLO format
                for det in output[0]:
                    if len(det) > 5:
                        x_center, y_center, w, h = det[:4]
                        obj_conf = det[4]
                        class_scores = det[5:]
                        class_id = int(np.argmax(class_scores))
                        conf = obj_conf * class_scores[class_id]

                        if conf >= self.confidence_threshold:
                            # Convert to xyxy format
                            x1 = (x_center - w/2) * original_shape[1] / 640
                            y1 = (y_center - h/2) * original_shape[0] / 640
                            x2 = (x_center + w/2) * original_shape[1] / 640
                            y2 = (y_center + h/2) * original_shape[0] / 640

                            detections.append({
                                'bbox': [x1, y1, x2, y2],
                                'confidence': float(conf),
                                'class_id': class_id,
                                'class_name': self.class_names.get(class_id, f'class_{class_id}')
                            })

        # Apply NMS
        detections = self._apply_nms(detections)

        return detections
    # @profile
    def _apply_nms(self, detections: List[Dict]) -> List[Dict]:
        """Apply Non-Maximum Suppression"""
        if not detections:
            return []

        boxes = np.array([d['bbox'] for d in detections])
        scores = np.array([d['confidence'] for d in detections])

        # Sort by confidence
        indices = np.argsort(scores)[::-1]

        keep = []
        while len(indices) > 0:
            idx = indices[0]
            keep.append(idx)

            if len(indices) == 1:
                break

            # Calculate IoU with remaining boxes
            ious = self._calculate_iou_batch(boxes[idx:idx+1], boxes[indices[1:]])

            # Keep boxes with low IoU
            mask = ious[0] < self.iou_threshold
            indices = indices[1:][mask]

        return [detections[i] for i in keep]

    def _calculate_iou_batch(self, box: np.ndarray, boxes: np.ndarray) -> np.ndarray:
        """Calculate IoU between one box and multiple boxes"""
        x1 = np.maximum(box[0, 0], boxes[:, 0])
        y1 = np.maximum(box[0, 1], boxes[:, 1])
        x2 = np.minimum(box[0, 2], boxes[:, 2])
        y2 = np.minimum(box[0, 3], boxes[:, 3])

        intersection = np.maximum(0, x2 - x1) * np.maximum(0, y2 - y1)

        box_area = (box[0, 2] - box[0, 0]) * (box[0, 3] - box[0, 1])
        boxes_area = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1])

        union = box_area + boxes_area - intersection

        return intersection / np.maximum(union, 1e-6)

    def detect_batch(self, frames: List[np.ndarray]) -> List[List[Dict]]:
        """
        Detect objects in batch of frames

        Args:
            frames: List of input frames

        Returns:
            List of detection lists
        """
        if self.use_onnx:
            return [self._detect_onnx(frame) for frame in frames]

        if self.model is None:
            return [[] for _ in frames]

        results = self.model(frames, verbose=False, conf=self.confidence_threshold)

        all_detections = []
        for result in results:
            frame_detections = []

            if hasattr(result, 'boxes'):
                boxes = result.boxes
                for i in range(len(boxes)):
                    box = boxes.xyxy[i].cpu().numpy()
                    conf = float(boxes.conf[i])
                    cls = int(boxes.cls[i])

                    if conf >= self.confidence_threshold:
                        frame_detections.append({
                            'bbox': box.tolist(),
                            'confidence': conf,
                            'class_id': cls,
                            'class_name': self.model.names[cls]
                        })

            all_detections.append(frame_detections)

        return all_detections

    def filter_by_class(self,
                       detections: List[Dict],
                       class_names: List[str]) -> List[Dict]:
        """
        Filter detections by class names

        Args:
            detections: List of detections
            class_names: List of class names to keep

        Returns:
            Filtered detections
        """
        return [d for d in detections if d['class_name'] in class_names]

    def filter_persons(self, detections: List[Dict]) -> List[Dict]:
        """Filter only person detections"""
        return self.filter_by_class(detections, PERSON_CLASSES)

    def filter_vehicles(self, detections: List[Dict]) -> List[Dict]:
        """Filter only vehicle detections"""
        return self.filter_by_class(detections, VEHICLE_CLASSES)

    def draw_detections(self,
                       frame: np.ndarray,
                       detections: List[Dict],
                       thickness: int = 2,
                       show_confidence: bool = True) -> np.ndarray:
        """
        Draw detections on frame

        Args:
            frame: Input frame
            detections: List of detections
            thickness: Box thickness
            show_confidence: Whether to show confidence scores

        Returns:
            Frame with drawn detections
        """
        result = frame.copy()

        # Color mapping for different classes
        colors = {
            'person': (0, 255, 0),       # Green
            'forklift': (255, 165, 0),   # Orange
            'truck': (255, 0, 0),        # Blue
            'loader': (255, 100, 100),   # Light blue
            'crane': (100, 255, 100),    # Light green
            'pallet_jack': (100, 100, 255),  # Light red
            'default': (128, 128, 128)   # Gray
        }

        for det in detections:
            bbox = det['bbox']
            x1, y1, x2, y2 = map(int, bbox)

            # Get color for class
            color = colors.get(det['class_name'], colors['default'])

            # Draw box
            cv2.rectangle(result, (x1, y1), (x2, y2), color, thickness)

            # Draw label
            label = det['class_name']
            if show_confidence:
                label = f"{label}: {det['confidence']:.2f}"

            (w, h), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
            cv2.rectangle(result, (x1, y1 - h - 5), (x1 + w, y1), color, -1)
            cv2.putText(result, label, (x1, y1 - 5),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

        return result


class SemanticObjectDetector(ObjectDetector):
    """
    Object detector with semantic map awareness for static cameras
    Supports zone-based filtering and ground plane estimation
    """

    def __init__(self,
                 model_path: str,
                 semantic_map: Optional[Dict] = None,
                 calibration_info: Optional[Dict] = None,
                 **kwargs):
        """
        Initialize semantic-aware detector

        Args:
            model_path: Path to model weights
            semantic_map: Semantic annotations of the scene (zones, ROIs)
            calibration_info: Camera calibration information
        """
        super().__init__(model_path, **kwargs)
        self.semantic_map = semantic_map or {}
        self.calibration_info = calibration_info or {}

        # Define ROIs and zones from semantic map
        self.restricted_zones = self.semantic_map.get('restricted_zones', [])
        self.safe_zones = self.semantic_map.get('safe_zones', [])
        self.ground_plane = self.semantic_map.get('ground_plane', None)

    def detect_with_context(self,
                           frame: np.ndarray,
                           previous_detections: Optional[List[Dict]] = None) -> List[Dict]:
        """
        Detect with temporal and semantic context

        Args:
            frame: Current frame
            previous_detections: Detections from previous frames

        Returns:
            Enhanced detections with zone and context information
        """
        # Standard detection
        detections = self.detect(frame)

        # Add semantic information
        for det in detections:
            # Check if in restricted zone
            det['in_restricted_zone'] = self._check_zone(
                det['bbox'],
                self.restricted_zones
            )

            # Check if in safe zone
            det['in_safe_zone'] = self._check_zone(
                det['bbox'],
                self.safe_zones
            )

            # Get zone IDs
            det['zone_ids'] = self._get_zone_ids(det['bbox'])

            # Estimate ground position using calibration
            if self.calibration_info:
                det['ground_position'] = self._estimate_ground_position(
                    det['bbox']
                )

        # Use previous detections for temporal consistency
        if previous_detections:
            detections = self._apply_temporal_consistency(
                detections,
                previous_detections
            )

        return detections

    def _check_zone(self, bbox: List[float], zones: List[Dict]) -> bool:
        """Check if bbox center is in any zone"""
        cx = (bbox[0] + bbox[2]) / 2
        cy = (bbox[1] + bbox[3]) / 2

        for zone in zones:
            if 'polygon' in zone:
                if self._point_in_polygon((cx, cy), zone['polygon']):
                    return True

        return False

    def _get_zone_ids(self, bbox: List[float]) -> List[str]:
        """Get IDs of all zones containing the detection"""
        cx = (bbox[0] + bbox[2]) / 2
        cy = (bbox[1] + bbox[3]) / 2

        zone_ids = []
        all_zones = self.restricted_zones + self.safe_zones

        for zone in all_zones:
            if 'polygon' in zone and 'id' in zone:
                if self._point_in_polygon((cx, cy), zone['polygon']):
                    zone_ids.append(zone['id'])

        return zone_ids

    def _point_in_polygon(self, point: Tuple[float, float], polygon: List[List[float]]) -> bool:
        """Check if point is inside polygon using ray casting"""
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

    def _estimate_ground_position(self, bbox: List[float]) -> Optional[Dict]:
        """Estimate ground position from bbox using calibration"""
        if not self.ground_plane:
            return None

        # Use bottom center of bbox as ground contact point
        cx = (bbox[0] + bbox[2]) / 2
        cy = bbox[3]  # Bottom of bbox

        return {
            'image_x': cx,
            'image_y': cy,
            'world_x': None,  # Requires homography transform
            'world_y': None,
            'world_z': 0  # Ground plane
        }

    def _apply_temporal_consistency(self,
                                   current_dets: List[Dict],
                                   previous_dets: List[Dict]) -> List[Dict]:
        """Apply temporal consistency to boost confidence for stable detections"""
        for curr_det in current_dets:
            curr_bbox = curr_det['bbox']

            for prev_det in previous_dets:
                if prev_det['class_name'] == curr_det['class_name']:
                    # Calculate IoU
                    iou = self._calculate_iou(curr_bbox, prev_det['bbox'])
                    if iou > 0.5:
                        # Boost confidence slightly
                        curr_det['confidence'] = min(
                            curr_det['confidence'] * 1.1,
                            1.0
                        )
                        curr_det['temporal_match'] = True
                        break

        return current_dets

    def _calculate_iou(self, bbox1: List[float], bbox2: List[float]) -> float:
        """Calculate IoU between two bboxes"""
        x1_min, y1_min, x1_max, y1_max = bbox1
        x2_min, y2_min, x2_max, y2_max = bbox2

        # Intersection
        x_left = max(x1_min, x2_min)
        y_top = max(y1_min, y2_min)
        x_right = min(x1_max, x2_max)
        y_bottom = min(y1_max, y2_max)

        if x_right < x_left or y_bottom < y_top:
            return 0.0

        intersection = (x_right - x_left) * (y_bottom - y_top)

        # Union
        area1 = (x1_max - x1_min) * (y1_max - y1_min)
        area2 = (x2_max - x2_min) * (y2_max - y2_min)
        union = area1 + area2 - intersection

        return intersection / union if union > 0 else 0.0
