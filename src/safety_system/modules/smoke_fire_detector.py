"""
Smoke and Fire Detection Module
Multi-frame temporal analysis for frame-level event detection
"""
import logging
import numpy as np
import cv2
from typing import List, Dict, Optional
from collections import deque

logger = logging.getLogger(__name__)


class SmokeFireDetector:
    """
    Smoke and fire detector using temporal context
    """
    
    def __init__(self,
                 model_path: str,
                 device: str = 'cuda',
                 temporal_window: int = 10,
                 confidence_threshold: float = 0.6):
        """Initialize smoke/fire detector"""
        self.model_path = model_path
        self.device = device
        self.temporal_window = temporal_window
        self.confidence_threshold = confidence_threshold
        
        self.frame_buffer = deque(maxlen=temporal_window)
        self.detection_history = deque(maxlen=temporal_window)
        
        logger.info("Loading smoke/fire detector")
        self.model = self._load_model()
    
    def _load_model(self):
        """Load smoke/fire detection model"""
        try:
            from ultralytics import YOLO
            return YOLO(self.model_path).to(self.device)
        except:
            return None
    
    def detect(self,
               frames: List[np.ndarray],
               semantic_map: Optional[Dict] = None) -> List[Dict]:
        """
        Detect smoke/fire using temporal context
        
        Args:
            frames: List of recent frames
            semantic_map: Optional semantic annotations
            
        Returns:
            List of detected smoke/fire alerts
        """
        if not frames or self.model is None:
            return []
        
        alerts = []
        
        # Detect in current frame
        current_frame = frames[-1]
        detections = self._detect_single_frame(current_frame)
        
        # Apply temporal filtering
        if len(frames) >= 3:
            detections = self._temporal_filter(frames, detections)
        
        # Check severity
        for det in detections:
            if det['confidence'] > self.confidence_threshold:
                alert = {
                    'type': det['class_name'],
                    'confidence': det['confidence'],
                    'bbox': det['bbox'],
                    'severity': self._assess_severity(det, frames),
                    'temporal_consistency': det.get('temporal_score', 0)
                }
                alerts.append(alert)
        
        return alerts
    
    def _detect_single_frame(self, frame: np.ndarray) -> List[Dict]:
        """Detect smoke/fire in single frame"""
        if self.model is None:
            # Color-based heuristic for development
            return self._color_based_detection(frame)
        
        results = self.model(frame, verbose=False)
        detections = []
        
        if hasattr(results[0], 'boxes'):
            for box in results[0].boxes:
                detections.append({
                    'bbox': box.xyxy[0].cpu().numpy().tolist(),
                    'confidence': float(box.conf[0]),
                    'class_name': self.model.names[int(box.cls[0])]
                })
        
        return detections
    
    def _color_based_detection(self, frame: np.ndarray) -> List[Dict]:
        """Simple color-based detection (fallback)"""
        # Fire detection: red/orange/yellow
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        
        # Fire color range
        lower_fire = np.array([0, 100, 100])
        upper_fire = np.array([30, 255, 255])
        fire_mask = cv2.inRange(hsv, lower_fire, upper_fire)
        
        # Find contours
        contours, _ = cv2.findContours(fire_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        detections = []
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area > 500:  # Minimum area
                x, y, w, h = cv2.boundingRect(cnt)
                detections.append({
                    'bbox': [x, y, x+w, y+h],
                    'confidence': min(area / 10000, 1.0),
                    'class_name': 'fire'
                })
        
        return detections
    
    def _temporal_filter(self, frames: List[np.ndarray], detections: List[Dict]) -> List[Dict]:
        """Apply temporal filtering to reduce false positives"""
        # Check consistency across frames
        for det in detections:
            temporal_score = 0
            
            # Check previous frames
            for i in range(len(frames) - 1):
                prev_dets = self._detect_single_frame(frames[i])
                for prev_det in prev_dets:
                    if self._iou(det['bbox'], prev_det['bbox']) > 0.3:
                        temporal_score += 1
            
            det['temporal_score'] = temporal_score / max(len(frames) - 1, 1)
        
        # Filter by temporal consistency
        return [d for d in detections if d.get('temporal_score', 0) > 0.3]
    
    def _assess_severity(self, detection: Dict, frames: List[np.ndarray]) -> str:
        """Assess severity of smoke/fire"""
        confidence = detection['confidence']
        bbox = detection['bbox']
        
        # Calculate area
        area = (bbox[2] - bbox[0]) * (bbox[3] - bbox[1])
        frame_area = frames[-1].shape[0] * frames[-1].shape[1]
        area_ratio = area / frame_area
        
        if area_ratio > 0.3 or confidence > 0.9:
            return 'critical'
        elif area_ratio > 0.1 or confidence > 0.75:
            return 'high'
        else:
            return 'medium'
    
    def _iou(self, bbox1: List[float], bbox2: List[float]) -> float:
        """Calculate IoU"""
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
