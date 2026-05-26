"""
Glove Detection Module
Detects whether hands are wearing gloves using MobileNet, EfficientNet, or YOLOv8
"""
import logging
import numpy as np
import cv2
from typing import List, Dict, Optional, Tuple
from pathlib import Path

logger = logging.getLogger(__name__)


class GloveDetector:
    """Glove detector with multiple model support"""
    
    def __init__(self, config: dict):
        self.config = config
        model_type = config.get('model_type', 'mobilenet')
        self.confidence_threshold = config.get('confidence_threshold', 0.6)
        self.input_size = config.get('input_size', 224)
        self.device = config.get('device', 'cpu')
        self.model_type = model_type
        
        if model_type == 'mobilenet':
            self._load_mobilenet()
        elif model_type == 'mobilenet_v3':
            self._load_mobilenet_v3()
        elif model_type == 'efficientnet_lite':
            self._load_efficientnet_lite()
        elif model_type == 'yolov8_glove':
            self._load_yolov8_glove()
        else:
            # Default to MobileNet
            logger.warning(f"Unknown model type {model_type}, defaulting to mobilenet")
            self._load_mobilenet()
    
    def _load_mobilenet(self):
        """Load MobileNet v2 for glove classification"""
        try:
            import torch
            import torchvision.models as models
            from torchvision import transforms
            
            self.model = models.mobilenet_v2(pretrained=False, num_classes=2)  # 2 classes: no_glove, glove
            
            # Load custom weights for glove detection if available
            model_path = self.config.get('model_path', 'models/glove_mobilenet.pt')
            if Path(model_path).exists():
                self.model.load_state_dict(torch.load(model_path, map_location=self.device))
                logger.info(f"Loaded custom MobileNet weights from {model_path}")
            else:
                logger.warning(f"Custom MobileNet weights not found at {model_path}")
                logger.info("Using randomly initialized model. Train a model for better accuracy.")
            
            self.model.to(self.device)
            self.model.eval()
            
            self.transform = transforms.Compose([
                transforms.ToPILImage(),
                transforms.Resize((self.input_size, self.input_size)),
                transforms.ToTensor(),
                transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
            ])
            
            logger.info(f"MobileNet Glove Detector initialized (device={self.device})")
        except ImportError:
            logger.error("PyTorch/torchvision not installed. Install with: pip install torch torchvision")
            raise
        except Exception as e:
            logger.error(f"Failed to load MobileNet: {e}")
            raise
    
    def _load_mobilenet_v3(self):
        """Load MobileNet v3 (better accuracy)"""
        try:
            import torch
            import torchvision.models as models
            from torchvision import transforms
            
            self.model = models.mobilenet_v3_small(pretrained=False, num_classes=2)
            model_path = self.config.get('model_path', 'models/glove_mobilenet_v3.pt')
            if Path(model_path).exists():
                self.model.load_state_dict(torch.load(model_path, map_location=self.device))
                logger.info(f"Loaded MobileNet v3 weights from {model_path}")
            else:
                logger.warning(f"MobileNet v3 weights not found at {model_path}, using random initialization")
            
            self.model.to(self.device)
            self.model.eval()
            
            self.transform = transforms.Compose([
                transforms.ToPILImage(),
                transforms.Resize((self.input_size, self.input_size)),
                transforms.ToTensor(),
                transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
            ])
            
            logger.info(f"MobileNet v3 Glove Detector initialized")
        except Exception as e:
            logger.error(f"Failed to load MobileNet v3: {e}")
            raise
    
    def _load_efficientnet_lite(self):
        """Load EfficientNet-Lite (best accuracy, still efficient)"""
        try:
            # EfficientNet-Lite requires timm library
            import timm
            import torch
            from torchvision import transforms
            
            self.model = timm.create_model('efficientnet_lite0', pretrained=False, num_classes=2)
            model_path = self.config.get('model_path', 'models/glove_efficientnet_lite.pt')
            if Path(model_path).exists():
                self.model.load_state_dict(torch.load(model_path, map_location=self.device))
                logger.info(f"Loaded EfficientNet-Lite weights from {model_path}")
            else:
                logger.warning(f"EfficientNet-Lite weights not found, using random initialization")
            
            self.model.to(self.device)
            self.model.eval()
            
            self.transform = transforms.Compose([
                transforms.ToPILImage(),
                transforms.Resize((self.input_size, self.input_size)),
                transforms.ToTensor(),
                transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
            ])
            
            logger.info(f"EfficientNet-Lite Glove Detector initialized")
        except ImportError:
            logger.warning("timm library not installed. Install with: pip install timm")
            logger.info("Falling back to MobileNet")
            self._load_mobilenet()
        except Exception as e:
            logger.error(f"Failed to load EfficientNet-Lite: {e}, falling back to MobileNet")
            self._load_mobilenet()
    
    def _load_yolov8_glove(self):
        """Load YOLOv8 for glove detection (object detection approach)"""
        try:
            from ultralytics import YOLO
            model_path = self.config.get('model_path', 'models/yolov8_glove.pt')
            
            if not Path(model_path).exists():
                logger.warning(f"YOLOv8 glove model not found at {model_path}")
                logger.info("Falling back to MobileNet classification approach")
                self._load_mobilenet()
                return
            
            self.model = YOLO(model_path)
            logger.info(f"YOLOv8 Glove Detector loaded: {model_path}")
        except Exception as e:
            logger.error(f"Failed to load YOLOv8 glove model: {e}, falling back to MobileNet")
            self._load_mobilenet()
    
    def detect_gloves(self, frame: np.ndarray, hand_bboxes: List[List[int]]) -> List[Dict]:
        """
        Detect gloves on hands
        
        Args:
            frame: Full frame
            hand_bboxes: List of hand bounding boxes [x1, y1, x2, y2]
        
        Returns:
            List of detection results with 'has_gloves' boolean
        """
        results = []
        
        for bbox in hand_bboxes:
            # Ensure bbox values are integers (handle numpy types, floats, etc.)
            x1, y1, x2, y2 = [int(float(v)) for v in bbox]
            
            # Extract hand region with padding
            padding = 10
            x1 = max(0, int(x1 - padding))
            y1 = max(0, int(y1 - padding))
            x2 = min(frame.shape[1], int(x2 + padding))
            y2 = min(frame.shape[0], int(y2 + padding))
            
            # Ensure valid slice indices
            if x2 <= x1 or y2 <= y1:
                results.append({
                    'bbox': bbox,
                    'has_gloves': False,
                    'confidence': 0.0
                })
                continue
            
            hand_roi = frame[y1:y2, x1:x2]
            
            if hand_roi.size == 0 or hand_roi.shape[0] < 10 or hand_roi.shape[1] < 10:
                results.append({
                    'bbox': bbox,
                    'has_gloves': False,
                    'confidence': 0.0
                })
                continue
            
            # Resize and preprocess
            if self.model_type == 'yolov8_glove':
                # YOLOv8 object detection approach
                detections = self.model(hand_roi, device=self.device, verbose=False)
                has_gloves = False
                confidence = 0.0
                
                for result in detections:
                    boxes = result.boxes
                    for box in boxes:
                        if box.conf[0] >= self.confidence_threshold:
                            cls_name = result.names[int(box.cls[0])]
                            if cls_name == 'glove':
                                has_gloves = True
                                confidence = float(box.conf[0])
                                break
            else:
                # Classification approach (MobileNet, EfficientNet)
                import torch
                hand_resized = cv2.resize(hand_roi, (self.input_size, self.input_size))
                input_tensor = self.transform(hand_resized).unsqueeze(0)
                
                if self.device == 'cuda':
                    input_tensor = input_tensor.cuda()
                
                with torch.no_grad():
                    output = self.model(input_tensor)
                    # Assuming binary classification: [no_glove, glove]
                    probs = torch.softmax(output, dim=1)
                    glove_prob = probs[0][1].item()  # Probability of glove
                    has_gloves = glove_prob >= self.confidence_threshold
                    confidence = glove_prob
            
            results.append({
                'bbox': bbox,
                'has_gloves': has_gloves,
                'confidence': confidence
            })
        
        return results

