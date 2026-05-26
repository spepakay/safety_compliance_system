"""
Hand Detection Module using MediaPipe and alternative models
Supports MediaPipe Hands, YOLOv8 hand detection, and custom models
"""
import logging
import numpy as np
import cv2
from typing import List, Dict, Optional, Tuple
from abc import ABC, abstractmethod
from pathlib import Path

logger = logging.getLogger(__name__)


class BaseHandDetector(ABC):
    """Abstract base class for hand detectors"""
    
    @abstractmethod
    def detect(self, frame: np.ndarray) -> List[Dict]:
        """Detect hands in frame"""
        pass


class MediaPipeHandDetector(BaseHandDetector):
    """MediaPipe Hands detector"""
    
    def __init__(self,
                 max_hands: int = 2,
                 min_detection_confidence: float = 0.5,
                 min_tracking_confidence: float = 0.5,
                 use_landmarks: bool = True):
        try:
            import mediapipe as mp
            self.mp_hands = mp.solutions.hands
            self.mp_drawing = mp.solutions.drawing_utils
            
            self.hands = self.mp_hands.Hands(
                static_image_mode=False,
                max_num_hands=max_hands,
                min_detection_confidence=min_detection_confidence,
                min_tracking_confidence=min_tracking_confidence
            )
            self.use_landmarks = use_landmarks
            logger.info("MediaPipe Hand Detector initialized")
        except ImportError:
            logger.error("MediaPipe not installed. Install with: pip install mediapipe")
            raise
    
    def detect(self, frame: np.ndarray) -> List[Dict]:
        """Detect hands using MediaPipe with pose/landmark information"""
        results = self.hands.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        
        detections = []
        if results.multi_hand_landmarks:
            for idx, hand_landmarks in enumerate(results.multi_hand_landmarks):
                # Get bounding box from landmarks
                h, w = frame.shape[:2]
                x_coords = [lm.x * w for lm in hand_landmarks.landmark]
                y_coords = [lm.y * h for lm in hand_landmarks.landmark]
                
                x_min, x_max = int(min(x_coords)), int(max(x_coords))
                y_min, y_max = int(min(y_coords)), int(max(y_coords))
                
                # Get handedness
                handedness = results.multi_handedness[idx].classification[0].label if results.multi_handedness else "Unknown"
                
                # Extract landmark coordinates for pose analysis
                landmark_coords = None
                hand_pose = None
                if self.use_landmarks:
                    # Convert landmarks to pixel coordinates
                    landmark_coords = []
                    for lm in hand_landmarks.landmark:
                        landmark_coords.append({
                            'x': lm.x * w,
                            'y': lm.y * h,
                            'z': lm.z * w  # z is relative depth
                        })
                    
                    # Analyze hand pose (open/closed, pointing, etc.)
                    hand_pose = self._analyze_hand_pose(landmark_coords)
                
                detection = {
                    'bbox': [x_min, y_min, x_max, y_max],
                    'class': 'hand',
                    'confidence': 1.0,  # MediaPipe doesn't provide confidence per hand
                    'handedness': handedness,  # 'Left' or 'Right'
                    'landmarks': hand_landmarks if self.use_landmarks else None,
                    'landmark_coords': landmark_coords,  # Pixel coordinates for easier use
                    'pose': hand_pose  # Hand pose analysis (open, closed, pointing, etc.)
                }
                detections.append(detection)
        
        return detections
    
    def _analyze_hand_pose(self, landmark_coords: List[Dict]) -> Dict:
        """
        Analyze hand pose from landmarks.
        Returns pose information: open/closed, finger states, etc.
        """
        if not landmark_coords or len(landmark_coords) < 21:
            return {'state': 'unknown'}
        
        # MediaPipe hand landmarks indices:
        # 0: wrist, 1-4: thumb, 5-8: index, 9-12: middle, 13-16: ring, 17-20: pinky
        wrist = landmark_coords[0]
        
        # Check if fingers are extended
        fingers_extended = {
            'thumb': self._is_finger_extended(landmark_coords, [1, 2, 3, 4], wrist),
            'index': self._is_finger_extended(landmark_coords, [5, 6, 7, 8], wrist),
            'middle': self._is_finger_extended(landmark_coords, [9, 10, 11, 12], wrist),
            'ring': self._is_finger_extended(landmark_coords, [13, 14, 15, 16], wrist),
            'pinky': self._is_finger_extended(landmark_coords, [17, 18, 19, 20], wrist)
        }
        
        extended_count = sum(fingers_extended.values())
        
        # Determine hand state
        if extended_count == 0:
            state = 'closed_fist'
        elif extended_count == 1 and fingers_extended['index']:
            state = 'pointing'
        elif extended_count == 2 and fingers_extended['index'] and fingers_extended['middle']:
            state = 'peace_sign'
        elif extended_count >= 4:
            state = 'open_hand'
        else:
            state = 'partial_open'
        
        return {
            'state': state,
            'fingers_extended': fingers_extended,
            'extended_count': extended_count,
            'wrist_position': {'x': wrist['x'], 'y': wrist['y']}
        }
    
    def _is_finger_extended(self, landmarks: List[Dict], finger_indices: List[int], wrist: Dict) -> bool:
        """Check if a finger is extended by comparing tip to wrist"""
        if len(finger_indices) < 2:
            return False
        
        tip = landmarks[finger_indices[-1]]
        # Finger is extended if tip is above the previous joint (for most fingers)
        # For thumb, check if it's away from the hand
        if finger_indices[0] == 1:  # Thumb
            # Thumb is extended if tip is far from index finger base
            index_base = landmarks[5]
            distance = ((tip['x'] - index_base['x'])**2 + (tip['y'] - index_base['y'])**2)**0.5
            return distance > 30  # Threshold in pixels
        else:
            # Other fingers: tip should be above the middle joint
            middle_joint = landmarks[finger_indices[-2]]
            return tip['y'] < middle_joint['y']  # Tip is above (lower y value)


class YOLOv8HandDetector(BaseHandDetector):
    """YOLOv8-based hand detector (better accuracy, configurable)"""
    
    def __init__(self,
                 model_path: str = "models/yolov8_hand.pt",
                 device: str = 'cpu',
                 confidence_threshold: float = 0.5):
        try:
            from ultralytics import YOLO
            self.model = YOLO(model_path)
            self.device = device
            self.confidence_threshold = confidence_threshold
            logger.info(f"YOLOv8 Hand Detector initialized: {model_path}")
        except ImportError:
            logger.error("Ultralytics YOLO not installed")
            raise
        except Exception as e:
            logger.warning(f"Failed to load YOLOv8 hand model from {model_path}: {e}")
            logger.info("Falling back to MediaPipe")
            raise
    
    def detect(self, frame: np.ndarray) -> List[Dict]:
        """Detect hands using YOLOv8"""
        results = self.model(frame, device=self.device, verbose=False)
        detections = []
        
        for result in results:
            boxes = result.boxes
            for box in boxes:
                if box.conf[0] >= self.confidence_threshold:
                    x1, y1, x2, y2 = box.xyxy[0].cpu().numpy()
                    detections.append({
                        'bbox': [int(x1), int(y1), int(x2), int(y2)],
                        'class': 'hand',
                        'confidence': float(box.conf[0]),
                        'handedness': 'Unknown'  # YOLOv8 doesn't provide handedness
                    })
        
        return detections


class HandDetector:
    """Unified hand detector with multiple backend support"""
    
    def __init__(self, config: dict):
        self.config = config
        model_type = config.get('model_type', 'mediapipe')
        
        if model_type == 'mediapipe':
            self.detector = MediaPipeHandDetector(
                max_hands=config.get('max_hands', 2),
                min_detection_confidence=config.get('min_detection_confidence', 0.5),
                min_tracking_confidence=config.get('min_tracking_confidence', 0.5),
                use_landmarks=config.get('use_landmarks', True)
            )
        elif model_type == 'yolov8_hand':
            # Use general YOLOv8 model if custom hand model not available
            model_path = config.get('model_path', 'yolov8n.pt')
            self.detector = YOLOv8HandDetector(
                model_path=model_path,
                device=config.get('device', 'cpu'),
                confidence_threshold=config.get('confidence_threshold', 0.5)
            )
        else:
            raise ValueError(f"Unknown hand detector type: {model_type}")
    
    def detect(self, frame: np.ndarray) -> List[Dict]:
        """Detect hands in frame"""
        return self.detector.detect(frame)

