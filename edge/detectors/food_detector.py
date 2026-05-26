"""
Food Object Detection Module
Supports DINO, YOLOv8, YOLOv9, RT-DETR for food object detection
"""
import logging
import numpy as np
import cv2
from typing import List, Dict, Optional
from pathlib import Path
import os

# Fix for PyTorch 2.6+ weights_only security change
# Allow loading YOLO models (they're from trusted source - ultralytics)
os.environ.setdefault('TORCH_LOAD_WEIGHTS_ONLY', 'False')

logger = logging.getLogger(__name__)


class FoodDetector:
    """Food object detector with multiple model support"""
    
    def __init__(self, config: dict):
        self.config = config
        model_type = config.get('model_type', 'yolov8_food')
        
        # Fast food items specific to McDonald's, Burger King, Subway, and similar chains
        default_food_classes = [
            # Burgers and sandwiches
            'burger', 'hamburger', 'cheeseburger', 'big_mac', 'whopper', 'sandwich', 'sub',
            # Chicken items
            'chicken', 'chicken_nuggets', 'chicken_tenders', 'chicken_sandwich', 'chicken_wings',
            # Sides
            'fries', 'french_fries', 'onion_rings', 'hash_browns',
            # Wraps and salads
            'wrap', 'burrito', 'salad', 'caesar_salad',
            # Breakfast items
            'mcmuffin', 'pancakes', 'sausage', 'bacon', 'egg',
            # Drinks and desserts
            'drink', 'soda', 'coffee', 'milkshake', 'ice_cream', 'apple_pie', 'donut',
            # Pizza items (for some chains)
            'pizza', 'pizza_slice',
            # Other fast food items
            'taco', 'quesadilla', 'nachos', 'hot_dog'
        ]
        
        self.food_classes = config.get('food_classes', default_food_classes)
        self.confidence_threshold = config.get('confidence_threshold', 0.5)
        self.device = config.get('device', 'cpu')
        self.model_type = model_type
        
        if model_type == 'dino':
            self._load_dino_model()
        elif model_type == 'yolov8_food':
            self._load_yolov8_model()
        elif model_type == 'yolov9_food':
            self._load_yolov9_model()
        elif model_type == 'rt_detr_food':
            self._load_rt_detr_model()
        else:
            # Default to YOLOv8 if model type not recognized
            logger.warning(f"Unknown model type {model_type}, defaulting to yolov8_food")
            self._load_yolov8_model()
    
    def _load_dino_model(self):
        """Load GroundingDINO model (like the better working project)"""
        try:
            try:
                # Try to add GroundingDINO path if installed from source
                import sys
                from pathlib import Path
                grounding_dino_paths = [
                    Path("/home/pc/Data/tmp/GroundingDINO"),
                    Path.home() / "Data" / "tmp" / "GroundingDINO",
                ]
                for gd_path in grounding_dino_paths:
                    if gd_path.exists() and str(gd_path) not in sys.path:
                        sys.path.insert(0, str(gd_path))
                        logger.info(f"Added GroundingDINO path: {gd_path}")
                
                from groundingdino.models import build_model
                from groundingdino.util.slconfig import SLConfig
                from groundingdino.util.utils import clean_state_dict
                import groundingdino
                import torch
            except ImportError as e:
                logger.error(f"groundingdino library not found: {e}")
                logger.info("Install GroundingDINO from source or use: pip install groundingdino-py")
                logger.info("Falling back to YOLOv8")
                self._load_yolov8_model()
                return
            
            # Get model path from config
            model_path = self.config.get('model_path')
            
            # Get GroundingDINO config file path
            grounding_dino_path = Path(groundingdino.__file__).parent
            config_file = grounding_dino_path / 'config' / 'GroundingDINO_SwinT_OGC.py'
            
            if not config_file.exists():
                logger.warning(f"GroundingDINO config not found at {config_file}, trying alternative")
                # Try alternative config path
                config_file = grounding_dino_path / 'config' / 'GroundingDINO_SwinB_cfg.py'
            
            logger.info(f"Loading GroundingDINO config from {config_file}")
            
            args = SLConfig.fromfile(str(config_file))
            args.device = self.device if self.device != 'cpu' else 'cpu'
            
            # Build model
            self.grounding_dino_model = build_model(args)
            
            # Load checkpoint if provided
            if model_path and Path(model_path).exists():
                logger.info(f"Loading GroundingDINO weights from {model_path}")
                # PyTorch 2.6+ requires weights_only=False for model checkpoints
                try:
                    checkpoint = torch.load(model_path, map_location=args.device, weights_only=False)
                except TypeError:
                    # Fallback for older PyTorch versions
                    checkpoint = torch.load(model_path, map_location=args.device)
                
                # Handle different checkpoint formats
                if 'model_state_dict' in checkpoint:
                    state_dict = checkpoint['model_state_dict']
                elif 'model' in checkpoint:
                    state_dict = checkpoint['model']
                else:
                    state_dict = checkpoint
                
                state_dict = clean_state_dict(state_dict)
                self.grounding_dino_model.load_state_dict(state_dict, strict=False)
            else:
                logger.warning("No GroundingDINO model path provided, using uninitialized model")
                logger.info("You may need to download pretrained weights")
            
            self.grounding_dino_model.eval()
            device = self.device if self.device != 'cpu' else 'cpu'
            if device == 'cuda' and torch.cuda.is_available():
                self.grounding_dino_model = self.grounding_dino_model.to(device)
                logger.info("GroundingDINO model loaded on CUDA")
            else:
                logger.info("GroundingDINO model loaded on CPU")
            
            # Food detection prompts (like the better working project)
            self.food_prompts = self.config.get('food_prompts', 
                "burger . bun . french fries . sandwich . packaging . drink . nuggets . patty . meat")
            
            # Detection thresholds
            self.box_threshold = self.config.get('box_threshold', 0.35)
            self.text_threshold = self.config.get('text_threshold', 0.25)
            
            logger.info(f"GroundingDINO model loaded successfully")
            logger.info(f"Food prompts: {self.food_prompts}")
                
        except Exception as e:
            logger.error(f"Failed to load GroundingDINO model: {e}", exc_info=True)
            logger.info("Falling back to YOLOv8")
            self._load_yolov8_model()
    
    def _load_yolov8_model(self):
        """Load YOLOv8 food detection model (recommended alternative)"""
        try:
            import torch
            from ultralytics import YOLO
            
            # PyTorch 2.6+ fix: Allow loading YOLO models (trusted source)
            # Set safe globals for ultralytics models
            try:
                from ultralytics.nn.tasks import DetectionModel
                torch.serialization.add_safe_globals([DetectionModel])
            except (ImportError, AttributeError):
                # Fallback: monkey-patch torch.load if needed
                original_load = torch.load
                def patched_load(*args, **kwargs):
                    if 'weights_only' not in kwargs:
                        kwargs['weights_only'] = False
                    return original_load(*args, **kwargs)
                torch.load = patched_load
            
            # Get model_path from config, handle None case
            model_path = self.config.get('model_path')
            if not model_path or model_path == 'None' or str(model_path).lower() == 'null':
                model_path = None
            
            # Check if custom food model exists
            custom_path = Path('models/food_detector.pt')
            if custom_path.exists():
                model_path = str(custom_path)
                logger.info(f"Using custom food model: {model_path}")
            elif model_path and Path(model_path).exists():
                logger.info(f"Using specified YOLOv8 model: {model_path}")
            else:
                # Use default YOLOv8 nano model (will be downloaded automatically)
                model_path = 'yolov8n.pt'
                logger.info(f"Using general YOLOv8 model: {model_path}")
                logger.info("Note: For better food detection, train a custom YOLOv8 model on food dataset")
            
            self.model = YOLO(model_path)
            logger.info(f"YOLOv8 Food Detector loaded: {model_path}")
        except Exception as e:
            logger.error(f"Failed to load YOLOv8 model: {e}")
            raise
    
    def _load_yolov9_model(self):
        """Load YOLOv9 food detection model (better accuracy)"""
        try:
            from ultralytics import YOLO
            model_path = self.config.get('model_path', 'models/yolov9_food.pt')
            
            # Check if model exists
            if not Path(model_path).exists():
                logger.warning(f"YOLOv9 model not found at {model_path}, falling back to YOLOv8")
                self._load_yolov8_model()
                return
            
            self.model = YOLO(model_path)
            logger.info(f"YOLOv9 Food Detector loaded: {model_path}")
        except Exception as e:
            logger.error(f"Failed to load YOLOv9 model: {e}, falling back to YOLOv8")
            self._load_yolov8_model()
    
    def _load_rt_detr_model(self):
        """Load RT-DETR food detection model (real-time DETR)"""
        try:
            # RT-DETR implementation - placeholder
            logger.info("RT-DETR model loading not yet implemented, using YOLOv8 fallback")
            logger.info("RT-DETR provides better accuracy but requires additional dependencies")
            self._load_yolov8_model()
        except Exception as e:
            logger.error(f"Failed to load RT-DETR model: {e}")
            raise
    
    def detect(self, frame: np.ndarray) -> List[Dict]:
        """Detect food objects in frame"""
        if self.model_type in ['yolov8_food', 'yolov9_food']:
            return self._detect_yolo(frame)
        elif self.model_type == 'dino':
            return self._detect_dino(frame)
        elif self.model_type == 'rt_detr_food':
            return self._detect_rt_detr(frame)
        else:
            return self._detect_yolo(frame)
    
    def _detect_yolo(self, frame: np.ndarray) -> List[Dict]:
        """Detect using YOLO models with fast food item filtering"""
        results = self.model(frame, device=self.device, verbose=False)
        detections = []
        
        # Map common COCO/YOLO classes to fast food items
        # Expanded mapping for better food detection
        class_mapping = {
            # Person-related (to filter out)
            'person': None,
            # Food items that might be detected in COCO
            'pizza': 'pizza',
            'sandwich': 'sandwich',
            'hot dog': 'hot_dog',
            'donut': 'donut',
            'cake': 'apple_pie',  # Map cake to apple pie for fast food context
            # Common objects that might be food containers
            'cup': 'drink',
            'bottle': 'drink',
            'bowl': 'salad',
            'banana': None,  # Filter out non-fast-food items
            'apple': None,
            'orange': None,
            # Additional mappings for common food-related objects
            'fork': None,
            'knife': None,
            'spoon': None,
        }
        
        # If food_classes list is empty, accept all non-person detections
        # Otherwise, be more permissive - accept anything that could be food
        accept_all_food = len(self.food_classes) == 0
        
        for result in results:
            boxes = result.boxes
            for box in boxes:
                if box.conf[0] >= self.confidence_threshold:
                    cls_id = int(box.cls[0])
                    cls_name = result.names[cls_id].lower()
                    
                    # Skip person detections
                    if cls_name == 'person':
                        continue
                    
                    # Map class name if needed
                    mapped_class = class_mapping.get(cls_name, cls_name)
                    
                    # If mapped to None, skip it
                    if mapped_class is None:
                        continue
                    
                    # Check if it's a food item we care about
                    is_food_item = False
                    
                    if accept_all_food:
                        # Accept all non-person detections when food_classes is empty
                        is_food_item = True
                    else:
                        # Check if class name matches any food class (case-insensitive, partial match)
                        for food_class in self.food_classes:
                            food_lower = food_class.lower()
                            cls_lower = cls_name.lower()
                            # More flexible matching
                            if (food_lower in cls_lower or 
                                cls_lower in food_lower or
                                food_lower.replace('_', ' ') in cls_lower or
                                cls_lower.replace('_', ' ') in food_lower):
                                is_food_item = True
                                mapped_class = food_class  # Use the configured class name
                                break
                        # Also check mapped class
                        if not is_food_item and mapped_class and mapped_class in self.food_classes:
                            is_food_item = True
                        # If still not matched but it's a food-like object, accept it with generic name
                        if not is_food_item and mapped_class in ['pizza', 'sandwich', 'donut', 'cup', 'bottle', 'bowl']:
                            is_food_item = True
                            mapped_class = 'food_item'  # Generic name
                    
                    if is_food_item:
                        x1, y1, x2, y2 = box.xyxy[0].cpu().numpy()
                        detections.append({
                            'bbox': [int(x1), int(y1), int(x2), int(y2)],
                            'class': mapped_class or cls_name,
                            'confidence': float(box.conf[0]),
                            'original_class': cls_name  # Keep original for debugging
                        })
        
        return detections
    
    def _detect_dino(self, frame: np.ndarray) -> List[Dict]:
        """Detect using GroundingDINO model (like the better working project)"""
        if not hasattr(self, 'grounding_dino_model'):
            logger.warning("GroundingDINO model not loaded, falling back to YOLOv8")
            return self._detect_yolo(frame)
        
        try:
            import torch
            from groundingdino.util import box_ops
            from groundingdino.util.misc import NestedTensor
            
            h, w = frame.shape[:2]
            
            # Preprocess image (like the better working project)
            image_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            image_resized = cv2.resize(image_rgb, (800, 800))
            image_tensor = torch.from_numpy(image_resized).permute(2, 0, 1).float() / 255.0
            image_tensor = image_tensor.unsqueeze(0).to(self.device)
            
            # Normalize
            mean = torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1).to(self.device)
            std = torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1).to(self.device)
            image_tensor = (image_tensor - mean) / std
            
            # Create NestedTensor
            mask = torch.zeros(1, 800, 800, dtype=torch.bool, device=self.device)
            samples = NestedTensor(image_tensor, mask)
            
            # Run inference
            with torch.no_grad():
                outputs = self.grounding_dino_model(samples, captions=[self.food_prompts])
            
            # Post-process outputs
            pred_logits = outputs['pred_logits'].sigmoid()[0]  # (num_queries, num_classes)
            pred_boxes = outputs['pred_boxes'][0]  # (num_queries, 4)
            
            # Filter by thresholds
            max_logits = pred_logits.max(dim=1)
            mask = max_logits.values > self.box_threshold
            
            logits = pred_logits[mask]
            boxes = pred_boxes[mask]
            
            # Convert boxes from [0, 1] to pixel coordinates
            boxes_scaled = boxes * torch.tensor([w, h, w, h], device=self.device)
            
            # Convert from center format to corner format
            boxes_xyxy = box_ops.box_cxcywh_to_xyxy(boxes_scaled)
            
            # Parse food class names from prompts
            food_classes = [c.strip() for c in self.food_prompts.split('.')]
            
            detections = []
            for box, logit in zip(boxes_xyxy.cpu().numpy(), logits.cpu().numpy()):
                max_score_idx = logit.argmax()
                score = logit[max_score_idx]
                
                if score > self.box_threshold:
                    # Get the class name from the prompt
                    class_name = food_classes[max_score_idx] if max_score_idx < len(food_classes) else 'food'
                    
                    # Convert to integer coordinates
                    x1, y1, x2, y2 = box.astype(int)
                    
                    # Clamp to image bounds
                    x1 = max(0, min(x1, w))
                    y1 = max(0, min(y1, h))
                    x2 = max(0, min(x2, w))
                    y2 = max(0, min(y2, h))
                    
                    detections.append({
                        'bbox': [x1, y1, x2, y2],
                        'confidence': float(score),
                        'class': class_name,
                        'original_class': class_name
                    })
            
            return detections
            
        except ImportError as e:
            logger.error(f"GroundingDINO detection requires groundingdino library: {e}")
            logger.info("Falling back to YOLOv8")
            return self._detect_yolo(frame)
        except Exception as e:
            logger.error(f"GroundingDINO detection error: {e}", exc_info=True)
            logger.info("Falling back to YOLOv8")
            return self._detect_yolo(frame)
    
    def _detect_rt_detr(self, frame: np.ndarray) -> List[Dict]:
        """Detect using RT-DETR model (placeholder)"""
        logger.debug("RT-DETR detection not yet implemented")
        return []

