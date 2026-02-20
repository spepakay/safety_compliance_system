"""
PPE (Personal Protective Equipment) Detection Module
Detects safety equipment: hard hats, safety vests, gloves, safety glasses, etc.
"""
import logging
import numpy as np
import cv2
from typing import Dict, List, Optional
import torch
from pathlib import Path

logger = logging.getLogger(__name__)


class PPEDetector:
    """
    PPE compliance detector for industrial safety
    """
    
    # PPE classes
    PPE_CLASSES = {
        'hardhat': {'required': True, 'color': (0, 255, 0)},
        'vest': {'required': True, 'color': (0, 165, 255)},
        'gloves': {'required': True, 'color': (255, 0, 255)},
        'safety_glasses': {'required': True, 'color': (255, 255, 0)},
        'mask': {'required': False, 'color': (255, 128, 0)},
        'boots': {'required': True, 'color': (128, 128, 128)}
    }
    
    def __init__(self,
                 model_path: str,
                 device: str = 'cuda',
                 confidence_threshold: float = 0.5):
        """
        Initialize PPE detector
        
        Args:
            model_path: Path to PPE detection model
            device: Device to run on
            confidence_threshold: Confidence threshold
        """
        self.model_path = model_path
        self.device = device
        self.confidence_threshold = confidence_threshold
        
        logger.info(f"Loading PPE detector from {model_path}")
        self.model = self._load_model()
        logger.info("PPE detector loaded successfully")
        
        # Required PPE items
        self.required_ppe = [k for k, v in self.PPE_CLASSES.items() if v['required']]
    
    def _load_model(self):
        """Load PPE detection model"""
        try:
            from ultralytics import YOLO
            model = YOLO(self.model_path)
            model.to(self.device)
            return model
        except Exception as e:
            logger.error(f"Failed to load PPE model: {e}")
            # Return dummy model for development
            return None
    
    def check_compliance(self,
                        frame: np.ndarray,
                        person_bbox: List[float]) -> Dict:
        """
        Check PPE compliance for a person
        
        Args:
            frame: Full frame image
            person_bbox: Bounding box of person [x1, y1, x2, y2]
            
        Returns:
            Compliance status dict
        """
        # Crop person region
        x1, y1, x2, y2 = map(int, person_bbox)
        person_crop = frame[y1:y2, x1:x2]
        
        if person_crop.size == 0:
            return {
                'compliant': False,
                'detected_ppe': [],
                'violations': self.required_ppe.copy(),
                'confidence': 0.0
            }
        
        # Detect PPE items
        detected_ppe = self._detect_ppe_items(person_crop)
        
        # Check compliance
        violations = []
        for required_item in self.required_ppe:
            if required_item not in detected_ppe:
                violations.append(required_item)
        
        compliant = len(violations) == 0
        
        return {
            'compliant': compliant,
            'detected_ppe': list(detected_ppe.keys()),
            'violations': violations,
            'confidence': np.mean([v['confidence'] for v in detected_ppe.values()]) if detected_ppe else 0.0,
            'ppe_details': detected_ppe
        }
    
    def _detect_ppe_items(self, person_crop: np.ndarray) -> Dict:
        """
        Detect PPE items in person crop
        
        Args:
            person_crop: Cropped person image
            
        Returns:
            Dict of detected PPE items
        """
        if self.model is None:
            # Return dummy results for development
            return self._dummy_ppe_detection(person_crop)
        
        # Run inference
        results = self.model(person_crop, verbose=False)
        
        detected_ppe = {}
        
        if hasattr(results[0], 'boxes'):
            boxes = results[0].boxes
            for i in range(len(boxes)):
                conf = float(boxes.conf[i])
                cls = int(boxes.cls[i])
                class_name = self.model.names[cls]
                
                if conf >= self.confidence_threshold and class_name in self.PPE_CLASSES:
                    detected_ppe[class_name] = {
                        'confidence': conf,
                        'bbox': boxes.xyxy[i].cpu().numpy().tolist()
                    }
        
        return detected_ppe
    
    def _dummy_ppe_detection(self, person_crop: np.ndarray) -> Dict:
        """Dummy PPE detection for development"""
        # Randomly detect some PPE items
        detected = {}
        
        # Simple heuristic: check for colors
        hsv = cv2.cvtColor(person_crop, cv2.COLOR_BGR2HSV)
        
        # Check for hardhat (yellow/orange on top)
        top_region = person_crop[:person_crop.shape[0]//3, :]
        if self._check_color_presence(top_region, 'yellow'):
            detected['hardhat'] = {'confidence': 0.8, 'bbox': [0, 0, 10, 10]}
        
        # Check for vest (orange/yellow in middle)
        middle_region = person_crop[person_crop.shape[0]//3:2*person_crop.shape[0]//3, :]
        if self._check_color_presence(middle_region, 'orange'):
            detected['vest'] = {'confidence': 0.7, 'bbox': [0, 0, 10, 10]}
        
        return detected
    
    def _check_color_presence(self, region: np.ndarray, color: str) -> bool:
        """Simple color presence check"""
        if region.size == 0:
            return False
        
        hsv = cv2.cvtColor(region, cv2.COLOR_BGR2HSV)
        
        if color == 'yellow':
            lower = np.array([20, 100, 100])
            upper = np.array([30, 255, 255])
        elif color == 'orange':
            lower = np.array([5, 100, 100])
            upper = np.array([15, 255, 255])
        else:
            return False
        
        mask = cv2.inRange(hsv, lower, upper)
        return np.sum(mask > 0) > (mask.size * 0.05)
    
    def draw_ppe_status(self,
                       frame: np.ndarray,
                       person_bbox: List[float],
                       compliance_status: Dict) -> np.ndarray:
        """
        Draw PPE compliance status on frame
        
        Args:
            frame: Input frame
            person_bbox: Person bounding box
            compliance_status: Compliance status from check_compliance()
            
        Returns:
            Frame with drawn status
        """
        result = frame.copy()
        x1, y1, x2, y2 = map(int, person_bbox)
        
        # Draw person box
        color = (0, 255, 0) if compliance_status['compliant'] else (0, 0, 255)
        cv2.rectangle(result, (x1, y1), (x2, y2), color, 2)
        
        # Draw status text
        status_text = "COMPLIANT" if compliance_status['compliant'] else "VIOLATION"
        cv2.putText(result, status_text, (x1, y1 - 10),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
        
        # Draw violations
        if compliance_status['violations']:
            violation_text = "Missing: " + ", ".join(compliance_status['violations'])
            cv2.putText(result, violation_text, (x1, y2 + 20),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 1)
        
        return result
    
    def generate_ppe_report(self,
                           frame_results: List[Dict]) -> Dict:
        """
        Generate PPE compliance report for multiple frames
        
        Args:
            frame_results: List of compliance results per frame
            
        Returns:
            Aggregated report
        """
        total_checks = len(frame_results)
        compliant_count = sum(1 for r in frame_results if r['compliant'])
        
        violation_counts = {}
        for result in frame_results:
            for violation in result.get('violations', []):
                violation_counts[violation] = violation_counts.get(violation, 0) + 1
        
        return {
            'total_checks': total_checks,
            'compliant_count': compliant_count,
            'compliance_rate': compliant_count / total_checks if total_checks > 0 else 0,
            'violation_counts': violation_counts,
            'most_common_violation': max(violation_counts.items(), key=lambda x: x[1])[0] if violation_counts else None
        }


class PPEDatasetCreator:
    """
    Helper class for creating PPE datasets
    """
    
    def __init__(self, output_dir: str):
        """
        Initialize dataset creator
        
        Args:
            output_dir: Directory to save dataset
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        self.images_dir = self.output_dir / 'images'
        self.labels_dir = self.output_dir / 'labels'
        self.images_dir.mkdir(exist_ok=True)
        self.labels_dir.mkdir(exist_ok=True)
        
        self.sample_count = 0
        
        logger.info(f"PPE dataset creator initialized: {output_dir}")
    
    def add_sample(self,
                   image: np.ndarray,
                   annotations: List[Dict],
                   image_name: Optional[str] = None):
        """
        Add annotated sample to dataset
        
        Args:
            image: Image array
            annotations: List of annotations with bbox and class
            image_name: Optional image name
        """
        if image_name is None:
            image_name = f"sample_{self.sample_count:06d}.jpg"
        
        # Save image
        image_path = self.images_dir / image_name
        cv2.imwrite(str(image_path), image)
        
        # Save annotations in YOLO format
        label_name = image_name.replace('.jpg', '.txt')
        label_path = self.labels_dir / label_name
        
        h, w = image.shape[:2]
        with open(label_path, 'w') as f:
            for ann in annotations:
                # Convert to YOLO format: class_id, x_center, y_center, width, height (normalized)
                bbox = ann['bbox']
                x_center = ((bbox[0] + bbox[2]) / 2) / w
                y_center = ((bbox[1] + bbox[3]) / 2) / h
                width = (bbox[2] - bbox[0]) / w
                height = (bbox[3] - bbox[1]) / h
                
                class_id = ann['class_id']
                f.write(f"{class_id} {x_center} {y_center} {width} {height}\n")
        
        self.sample_count += 1
        
        if self.sample_count % 100 == 0:
            logger.info(f"Added {self.sample_count} samples to dataset")
    
    def generate_yaml(self, class_names: List[str]):
        """
        Generate YAML configuration for dataset
        
        Args:
            class_names: List of class names
        """
        yaml_content = f"""
# PPE Detection Dataset
path: {self.output_dir.absolute()}
train: images
val: images

# Classes
nc: {len(class_names)}
names: {class_names}
"""
        
        yaml_path = self.output_dir / 'data.yaml'
        with open(yaml_path, 'w') as f:
            f.write(yaml_content)
        
        logger.info(f"Dataset YAML generated: {yaml_path}")
