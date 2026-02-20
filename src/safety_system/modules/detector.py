"""
Object Detection Module
Supports YOLOv8, YOLOv9, and other modern detectors
"""
import logging
import numpy as np
import cv2
from typing import List, Dict, Optional
import torch
from pathlib import Path

logger = logging.getLogger(__name__)


class ObjectDetector:
    """
    Multi-purpose object detector for humans, objects, and industrial elements
    """
    
    def __init__(self,
                 model_path: str,
                 device: str = 'cuda',
                 confidence_threshold: float = 0.5,
                 iou_threshold: float = 0.45):
        """
        Initialize object detector
        
        Args:
            model_path: Path to model weights
            device: Device to run on ('cuda' or 'cpu')
            confidence_threshold: Confidence threshold for detections
            iou_threshold: IOU threshold for NMS
        """
        self.model_path = model_path
        self.device = device
        self.confidence_threshold = confidence_threshold
        self.iou_threshold = iou_threshold
        
        logger.info(f"Loading object detector from {model_path}")
        self.model = self._load_model()
        logger.info("Object detector loaded successfully")
    
    def _load_model(self):
        """Load detection model"""
        try:
            # Try YOLOv8 from ultralytics
            from ultralytics import YOLO
            model = YOLO(self.model_path)
            model.to(self.device)
            return model
        except ImportError:
            logger.warning("Ultralytics not available, using torch hub")
            # Fallback to torch hub
            model = torch.hub.load('ultralytics/yolov5', 'custom', path=self.model_path)
            model.to(self.device)
            return model
    
    def detect(self, frame: np.ndarray) -> List[Dict]:
        """
        Detect objects in frame
        
        Args:
            frame: Input frame (BGR)
            
        Returns:
            List of detections with bbox, class, confidence
        """
        # Run inference
        results = self.model(frame, verbose=False)
        
        detections = []
        
        # Parse results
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
    
    def detect_batch(self, frames: List[np.ndarray]) -> List[List[Dict]]:
        """
        Detect objects in batch of frames
        
        Args:
            frames: List of input frames
            
        Returns:
            List of detection lists
        """
        results = self.model(frames, verbose=False)
        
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
    
    def draw_detections(self, 
                       frame: np.ndarray, 
                       detections: List[Dict],
                       thickness: int = 2) -> np.ndarray:
        """
        Draw detections on frame
        
        Args:
            frame: Input frame
            detections: List of detections
            thickness: Box thickness
            
        Returns:
            Frame with drawn detections
        """
        result = frame.copy()
        
        for det in detections:
            bbox = det['bbox']
            x1, y1, x2, y2 = map(int, bbox)
            
            # Draw box
            cv2.rectangle(result, (x1, y1), (x2, y2), (0, 255, 0), thickness)
            
            # Draw label
            label = f"{det['class_name']}: {det['confidence']:.2f}"
            (w, h), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
            cv2.rectangle(result, (x1, y1 - h - 5), (x1 + w, y1), (0, 255, 0), -1)
            cv2.putText(result, label, (x1, y1 - 5), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1)
        
        return result


class SemanticObjectDetector(ObjectDetector):
    """
    Object detector with semantic map awareness for static cameras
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
            semantic_map: Semantic annotations of the scene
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
            Enhanced detections with context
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
    
    def _point_in_polygon(self, point: tuple, polygon: List[List[float]]) -> bool:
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
    
    def _estimate_ground_position(self, bbox: List[float]) -> Optional[Dict]:
        """Estimate 3D ground position from bbox"""
        # Simplified ground position estimation
        # In production, use camera calibration matrix
        
        if not self.ground_plane:
            return None
        
        # Use bottom center of bbox as ground contact
        cx = (bbox[0] + bbox[2]) / 2
        cy = bbox[3]  # Bottom of bbox
        
        return {
            'image_x': cx,
            'image_y': cy,
            'world_x': None,  # Would need calibration
            'world_y': None,
            'world_z': 0  # Ground plane
        }
    
    def _apply_temporal_consistency(self,
                                   current_dets: List[Dict],
                                   previous_dets: List[Dict]) -> List[Dict]:
        """Apply temporal consistency to reduce false positives"""
        # Simple approach: boost confidence for detections near previous ones
        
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
