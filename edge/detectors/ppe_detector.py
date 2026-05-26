"""
PPE (Personal Protective Equipment) Detection Module
Zone-aware PPE compliance detection with configurable requirements per zone/role
"""
import logging
import numpy as np
import cv2
from typing import Dict, List, Optional, Set
from dataclasses import dataclass, field
from pathlib import Path

from profiling_utils import profile 

logger = logging.getLogger(__name__)


@dataclass
class PPERequirement:
    """PPE requirement configuration"""
    item: str
    required: bool = True
    min_confidence: float = 0.5


@dataclass
class ZonePPEConfig:
    """Zone-specific PPE configuration"""
    zone_id: str
    zone_name: str
    required_ppe: List[str] = field(default_factory=list)
    optional_ppe: List[str] = field(default_factory=list)
    role_overrides: Dict[str, List[str]] = field(default_factory=dict)


class PPEDetector:
    """
    PPE compliance detector for industrial safety
    Supports zone-aware requirements and role-based overrides
    """

    # Default PPE classes with metadata
    PPE_CLASSES = {
        'Hardhat': {'color': (0, 255, 0), 'region': 'head'},
        'Mask': {'color': (0, 165, 255), 'region': 'torso'},
        'NO-Hardhat': {'color': (255, 0, 255), 'region': 'hands'},
        'NO-Mask': {'color': (255, 255, 0), 'region': 'head'},
        'NO-Safety Vest': {'color': (255, 255, 0), 'region': 'head'},
        'Person': {'color': (200, 200, 0), 'region': 'head'},
        'Safety Cone': {'color': (255, 128, 0), 'region': 'head'},
        'Safety Vest': {'color': (255, 100, 0), 'region': 'head'},
        'machinery': {'color': (128, 128, 128), 'region': 'feet'},
        'vehicle': {'color': (100, 100, 200), 'region': 'torso'},
    }

    def __init__(self,
                 model_path: str,
                 device: str = 'cpu',
                 confidence_threshold: float = 0.5,
                 default_required_ppe: Optional[List[str]] = None,
                 zone_configs: Optional[List[ZonePPEConfig]] = None,
                 use_onnx: bool = False):
        """
        Initialize PPE detector

        Args:
            model_path: Path to PPE detection model
            device: Device to run on ('cuda' or 'cpu')
            confidence_threshold: Confidence threshold
            default_required_ppe: Default required PPE items
            zone_configs: Zone-specific PPE configurations
            use_onnx: Force ONNX Runtime inference
        """
        self.model_path = model_path
        self.device = device
        self.confidence_threshold = confidence_threshold
        self.use_onnx = use_onnx or str(model_path).endswith('.onnx')

        # Default required PPE
        self.default_required_ppe = default_required_ppe or ['hardhat', 'vest', 'gloves', 'safety_glasses', 'boots']

        # Zone configurations
        self.zone_configs: Dict[str, ZonePPEConfig] = {}
        if zone_configs:
            for config in zone_configs:
                self.zone_configs[config.zone_id] = config

        logger.info(f"Loading PPE detector from {model_path}")
        self.model = self._load_model()
        logger.info(f"PPE detector loaded (default_required={self.default_required_ppe})")
    # @profile
    def _load_model(self):
        """Load PPE detection model"""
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
            logger.warning(f"Failed to load PPE model: {e}. Using fallback detection.")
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
    # @profile
    def get_required_ppe(self,
                        zone_ids: Optional[List[str]] = None,
                        role: Optional[str] = None) -> Set[str]:
        """
        Get required PPE items based on zones and role

        Args:
            zone_ids: List of zone IDs the person is in
            role: Person's role (optional)

        Returns:
            Set of required PPE items
        """
        required = set(self.default_required_ppe)

        if zone_ids:
            for zone_id in zone_ids:
                if zone_id in self.zone_configs:
                    config = self.zone_configs[zone_id]
                    # Zone requirements override defaults
                    if config.required_ppe:
                        required.update(config.required_ppe)
                    # Role-specific overrides
                    if role and role in config.role_overrides:
                        required.update(config.role_overrides[role])

        return required
    # @profile
    def check_compliance(self,
                        frame: np.ndarray,
                        detections: List[Dict],
                        person_bbox: List[float],
                        zone_ids: Optional[List[str]] = None,
                        role: Optional[str] = None,
                        track_id: Optional[int] = None) -> Dict:
        """
        Check PPE compliance for a person

        Args:
            frame: Full frame image
            person_bbox: Bounding box of person [x1, y1, x2, y2]
            zone_ids: List of zone IDs the person is in
            role: Person's role (optional)
            track_id: Track ID for the person

        Returns:
            Compliance status dict
        """
        # Get zone-aware required PPE
        required_ppe = self.get_required_ppe(zone_ids, role)

        # Crop person region with padding
        x1, y1, x2, y2 = map(int, person_bbox)
        h, w = frame.shape[:2]

        # Add padding for better detection
        pad = 10
        x1 = max(0, x1 - pad)
        y1 = max(0, y1 - pad)
        x2 = min(w, x2 + pad)
        y2 = min(h, y2 + pad)

        person_crop = frame[y1:y2, x1:x2]

        if person_crop.size == 0:
            return {
                'compliant': False,
                'detected_ppe': [],
                'violations': list(required_ppe),
                'confidence': 0.0,
                'zone_ids': zone_ids or [],
                'role': role,
                'track_id': track_id
            }

        # Detect PPE items
        detected_ppe = self._get_person_based_ppe_items(detections, person_bbox)
        # detected_ppe = self._detect_ppe_items(person_crop)

        # Check compliance against required items
        detected_items = set(detected_ppe.keys())
        violations = list(required_ppe - detected_items)
        compliant = len(violations) == 0

        # Calculate average confidence
        avg_confidence = 0.0
        if detected_ppe:
            avg_confidence = np.mean([v['confidence'] for v in detected_ppe.values()])

        return {
            'compliant': compliant,
            'detected_ppe': list(detected_items),
            'violations': violations,
            'confidence': float(avg_confidence),
            'ppe_details': detected_ppe,
            'required_ppe': list(required_ppe),
            'zone_ids': zone_ids or [],
            'role': role,
            'track_id': track_id,
            'bbox': person_bbox
        }

    def _get_person_based_ppe_items(self, detections: List[Dict], person_bbox: List[float]) -> Dict:
        """
        Get PPE items for a person based on detections

        Args:
            detections: List of object detections
            person_bbox: Bounding box of person [x1, y1, x2, y2]

        Returns:
            Dict of detected PPE items with confidence and bbox
        """
        detected_ppe = {}

        for det in detections:
            if det['class_name'] == "person":
                continue

            # for each of the bounding box from the detections, check if it is inside the person bbox
            # chandana
            x1, y1, x2, y2 = det['bbox']

            dist_x1 = abs(x1 - person_bbox[0])
            dist_x2 = abs(x2 - person_bbox[2])

            dist_y1 = abs(y1 - person_bbox[1])
            dist_y2 = abs(y2 - person_bbox[3])

            x1_min, y1_min, x1_max, y1_max = det["bbox"]
            x2_min, y2_min, x2_max, y2_max = person_bbox

            intersection_check = True

            # Check if there is no overlap
            if x1_max < x2_min or x2_max < x1_min:
                intersection_check = False
            if y1_max < y2_min or y2_max < y1_min:
                intersection_check = False
            if intersection_check == False :
                continue


            # if x1 < person_bbox[0] or x2 > person_bbox[2] or y1 < person_bbox[1] or y2 > person_bbox[3]:
            #     continue

            detected_ppe[det['class_name']] = det

        return detected_ppe



    # @profile
    def _detect_ppe_items(self, person_crop: np.ndarray) -> Dict:
        """
        Detect PPE items in person crop

        Args:
            person_crop: Cropped person image

        Returns:
            Dict of detected PPE items with confidence and bbox
        """
        if self.model is None:
            return self._fallback_ppe_detection(person_crop)

        if self.use_onnx:
            return self._detect_ppe_onnx(person_crop)

        return self._detect_ppe_yolo(person_crop)

    def _detect_ppe_yolo(self, person_crop: np.ndarray) -> Dict:
        """Detect PPE using YOLO model"""
        results = self.model(person_crop, imgsz=1280, verbose=False, conf=self.confidence_threshold)


        detected_ppe = []

        if hasattr(results[0], 'boxes'):
            # YOLOv8 format
            boxes = results[0].boxes
            for i in range(len(boxes)):
                box = boxes.xyxy[i].cpu().numpy()
                conf = float(boxes.conf[i])
                cls = int(boxes.cls[i])

                if conf >= self.confidence_threshold:
                    detected_ppe.append({
                        'bbox': box.tolist(),  # [x1, y1, x2, y2]
                        'confidence': conf,
                        'class_id': cls,
                        'class_name': self.model.names[cls]
                    })

        # detected_ppe = {}

        # if hasattr(results[0], 'boxes'):
        #     print(results, "if condition passed")
        #     boxes = results[0].boxes
        #     for i in range(len(boxes)):
        #         conf = float(boxes.conf[i])
        #         cls = int(boxes.cls[i])
        #         class_name = self.model.names.get(cls, f'class_{cls}')
        #         if conf >= self.confidence_threshold and class_name in self.PPE_CLASSES:
        #             # Keep highest confidence detection per class
        #             if class_name not in detected_ppe or detected_ppe[class_name]['confidence'] < conf:
        #                 detected_ppe[class_name] = {
        #                     'confidence': conf,
        #                     'bbox': boxes.xyxy[i].cpu().numpy().tolist(),
        #                     'class_id': cls
        #                 }

        return detected_ppe

    def _detect_ppe_onnx(self, person_crop: np.ndarray) -> Dict:
        """Detect PPE using ONNX model"""
        # Preprocess
        input_size = (640, 640)
        resized = cv2.resize(person_crop, input_size)
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        normalized = rgb.astype(np.float32) / 255.0
        transposed = normalized.transpose(2, 0, 1)
        batched = np.expand_dims(transposed, axis=0)

        # Run inference
        input_name = self.model.get_inputs()[0].name
        outputs = self.model.run(None, {input_name: batched})

        # Parse outputs (simplified)
        detected_ppe = {}
        # Implementation would depend on specific model output format

        return detected_ppe

    def _fallback_ppe_detection(self, person_crop: np.ndarray) -> Dict:
        """Fallback color-based PPE detection for development"""
        detected = {}
        h, w = person_crop.shape[:2]

        # Convert to HSV for color detection
        hsv = cv2.cvtColor(person_crop, cv2.COLOR_BGR2HSV)

        # Check for hardhat (yellow/white on top 30%)
        top_region = hsv[:h//3, :]
        if self._check_color_presence(top_region, 'yellow') or self._check_color_presence(top_region, 'white'):
            detected['hardhat'] = {'confidence': 0.7, 'bbox': [0, 0, w, h//3], 'class_id': 0}

        # Check for vest (orange/yellow in middle 40%)
        middle_region = hsv[h//3:2*h//3, :]
        if self._check_color_presence(middle_region, 'orange') or self._check_color_presence(middle_region, 'yellow_green'):
            detected['vest'] = {'confidence': 0.6, 'bbox': [0, h//3, w, 2*h//3], 'class_id': 1}

        return detected

    def _check_color_presence(self, region: np.ndarray, color: str) -> bool:
        """Check if a specific color is present in region"""
        if region.size == 0:
            return False

        color_ranges = {
            'yellow': ([20, 100, 100], [35, 255, 255]),
            'orange': ([5, 100, 100], [20, 255, 255]),
            'white': ([0, 0, 200], [180, 30, 255]),
            'yellow_green': ([35, 100, 100], [85, 255, 255]),
            'blue': ([100, 100, 100], [130, 255, 255])
        }

        if color not in color_ranges:
            return False

        lower = np.array(color_ranges[color][0])
        upper = np.array(color_ranges[color][1])

        mask = cv2.inRange(region, lower, upper)
        return np.sum(mask > 0) > (mask.size * 0.05)

    def set_zone_config(self, zone_config: ZonePPEConfig):
        """Add or update zone configuration"""
        self.zone_configs[zone_config.zone_id] = zone_config
        logger.info(f"Zone config updated: {zone_config.zone_id}")

    def draw_ppe_status(self,
                       frame: np.ndarray,
                       person_bbox: List[float],
                       compliance_status: Dict,
                       thickness: int = 2) -> np.ndarray:
        """
        Draw PPE compliance status on frame

        Args:
            frame: Input frame
            person_bbox: Person bounding box
            compliance_status: Compliance status from check_compliance()
            thickness: Line thickness

        Returns:
            Frame with drawn status
        """
        result = frame.copy()
        x1, y1, x2, y2 = map(int, person_bbox)

        # Draw person box - green if compliant, red if violation
        color = (0, 255, 0) if compliance_status['compliant'] else (0, 0, 255)
        cv2.rectangle(result, (x1, y1), (x2, y2), color, thickness)

        # Draw status text
        status_text = "COMPLIANT" if compliance_status['compliant'] else "VIOLATION"
        cv2.putText(result, status_text, (x1, y1 - 10),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

        # Draw track ID if available
        if compliance_status.get('track_id') is not None:
            cv2.putText(result, f"ID: {compliance_status['track_id']}", (x1, y2 + 15),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

        # Draw violations
        if compliance_status['violations']:
            violation_text = "Missing: " + ", ".join(compliance_status['violations'][:3])
            if len(compliance_status['violations']) > 3:
                violation_text += f" +{len(compliance_status['violations'])-3}"
            cv2.putText(result, violation_text, (x1, y2 + 35),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 1)

        # Draw detected PPE items
        y_offset = y2 + 55
        for ppe_item in compliance_status.get('detected_ppe', [])[:4]:
            ppe_color = self.PPE_CLASSES.get(ppe_item, {}).get('color', (128, 128, 128))
            cv2.putText(result, f"+ {ppe_item}", (x1, y_offset),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.4, ppe_color, 1)
            y_offset += 15

        return result

    def generate_compliance_report(self,
                                  compliance_results: List[Dict],
                                  time_window_seconds: float = 60.0) -> Dict:
        """
        Generate PPE compliance report for multiple detections

        Args:
            compliance_results: List of compliance results
            time_window_seconds: Time window for the report

        Returns:
            Aggregated compliance report
        """
        total_checks = len(compliance_results)
        if total_checks == 0:
            return {
                'total_checks': 0,
                'compliance_rate': 1.0,
                'violation_counts': {},
                'zone_statistics': {},
                'time_window_seconds': time_window_seconds
            }

        compliant_count = sum(1 for r in compliance_results if r['compliant'])

        # Count violations by type
        violation_counts = {}
        for result in compliance_results:
            for violation in result.get('violations', []):
                violation_counts[violation] = violation_counts.get(violation, 0) + 1

        # Zone statistics
        zone_stats = {}
        for result in compliance_results:
            for zone_id in result.get('zone_ids', []):
                if zone_id not in zone_stats:
                    zone_stats[zone_id] = {'total': 0, 'compliant': 0}
                zone_stats[zone_id]['total'] += 1
                if result['compliant']:
                    zone_stats[zone_id]['compliant'] += 1

        # Calculate zone compliance rates
        for zone_id in zone_stats:
            total = zone_stats[zone_id]['total']
            compliant = zone_stats[zone_id]['compliant']
            zone_stats[zone_id]['compliance_rate'] = compliant / total if total > 0 else 1.0

        return {
            'total_checks': total_checks,
            'compliant_count': compliant_count,
            'compliance_rate': compliant_count / total_checks,
            'violation_counts': violation_counts,
            'most_common_violation': max(violation_counts.items(), key=lambda x: x[1])[0] if violation_counts else None,
            'zone_statistics': zone_stats,
            'unique_tracks': len(set(r.get('track_id') for r in compliance_results if r.get('track_id'))),
            'time_window_seconds': time_window_seconds
        }
