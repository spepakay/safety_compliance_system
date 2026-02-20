# Food Inspection Pipeline Integration

## Overview

This document describes the integration of the food process inspection pipeline into the Safety Compliance System. The system now supports two pipeline types:

1. **Safety Compliance Pipeline** - Original pipeline for industrial safety monitoring
2. **Food Inspection Pipeline** - New pipeline for food process inspection with hand detection, food object detection, and glove detection

## Features

### Food Inspection Pipeline Components

1. **Hand Detection**
   - **MediaPipe Hands** (default, recommended)
     - Fast, built-in, real-time performance
     - Hand landmark detection with 21 key points per hand
     - Hand pose detection (open/closed fist, pointing, etc.)
     - Handedness detection (left/right hand)
     - Visual skeleton rendering in debug videos
   - YOLOv8 Hand Detection (custom trained, better accuracy)
   - Supports up to 2 hands per frame
   - Full hand landmark visualization with connections

2. **Food Object Detection**
   - **GroundingDINO** (default, open-vocabulary detection - **FULLY INTEGRATED**)
     - Uses prompts for fast-food items (burger, bun, french fries, sandwich, etc.)
     - Better accuracy for food-specific detection
     - Supports custom food prompts
   - YOLOv8 Food Detection (fallback, real-time)
   - YOLOv9 Food Detection (better accuracy)
   - RT-DETR (real-time DETR - placeholder)
   - Configurable food classes and prompts

3. **Glove Detection**
   - MobileNet v2 (efficient, default)
   - MobileNet v3 (better accuracy)
   - EfficientNet-Lite (best accuracy/efficiency)
   - YOLOv8 Glove Detection (object detection approach)
   - Binary classification: gloves vs no gloves

4. **Hand Tracking**
   - ByteTrack-based tracking for hands
   - Separate tracker from safety pipeline
   - Configurable max_age and min_hits

## Configuration

### Pipeline Type Selection

Set the pipeline type in the config file:

```yaml
pipeline:
  type: "food_inspection"  # or "safety"
```

### Food Inspection Settings

```yaml
food_inspection:
  enabled: true
  
  hand_detection:
    enabled: true
    model_type: "mediapipe"  # Options: "mediapipe" (recommended), "yolov8_hand"
    max_hands: 2
    min_detection_confidence: 0.5
    min_tracking_confidence: 0.5
    use_landmarks: true  # Enable hand landmark detection (21 key points per hand)
    # MediaPipe provides: landmarks, handedness, and pose (open/closed fist, pointing, etc.)
  
  food_detection:
    enabled: true
    model_type: "dino"  # Options: "dino" (GroundingDINO - recommended), "yolov8_food", "yolov9_food", "rt_detr_food"
    model_path: null  # Path to GroundingDINO checkpoint (optional, uses uninitialized model if not specified)
    dino_model_name: "facebook/detr-resnet-50"  # DINO model name from HuggingFace (for DINO model_type)
    food_prompts: "burger . bun . french fries . sandwich . packaging . drink . nuggets . patty . meat"  # Prompts for GroundingDINO
    box_threshold: 0.35  # Minimum confidence for box predictions (GroundingDINO)
    text_threshold: 0.25  # Minimum confidence for text similarity (GroundingDINO)
    confidence_threshold: 0.5  # General confidence threshold
    food_classes: []  # Fast-food specific classes (burgers, fries, sandwiches, etc.)
  
  glove_detection:
    enabled: true
    model_type: "mobilenet"  # or "mobilenet_v3", "efficientnet_lite", "yolov8_glove"
    model_path: "models/glove_mobilenet.pt"
    confidence_threshold: 0.6
    input_size: 224
  
  hand_tracking:
    enabled: true
    tracker_type: "bytetrack"
    max_age: 30
    min_hits: 3
```

## Food Inspection Rules

The RuleEngine now supports food inspection-specific conditions:

1. **GLOVES_MISSING** - Detects when gloves are required but missing
2. **FOOD_HANDLING** - Detects when hands are handling food objects
3. **HAND_WASHING** - Placeholder for hand washing detection
4. **FOOD_CONTAMINATION** - Detects bare hand contact with food

Example rule configuration:

```yaml
rules:
  rules:
    - id: "gloves_required_prep"
      name: "Gloves Required in Prep Area"
      conditions:
        - type: "gloves_missing"
          parameters:
            zones: ["prep_area"]
      severity: "high"
      enabled: true
    
    - id: "food_contamination"
      name: "Bare Hand Food Contact"
      conditions:
        - type: "food_contamination"
          parameters: {}
      severity: "critical"
      enabled: true
```

## Usage

### Command Line

```bash
# Run safety pipeline
python -m edge.app.main --config configs/edge/example_edge_config.yaml

# Run food inspection pipeline
python -m edge.app.main --config configs/edge/food_inspection_config.yaml
```

### Testing

```bash
# Test both pipelines
python tests/test_pipelines.py --pipeline both --duration 30

# Test only safety pipeline
python tests/test_pipelines.py --pipeline safety --duration 30

# Test only food inspection pipeline
python tests/test_pipelines.py --pipeline food --duration 30
```

### UI Selection

The Gradio UI includes a pipeline selector component that allows switching between pipelines:

1. Navigate to the Pipeline Configuration section
2. Select the config file path
3. Choose pipeline type: "safety" or "food_inspection"
4. Click "Update Pipeline Type"
5. Restart the pipeline with the new configuration

## Architecture

### Module Structure

```
edge/
├── detectors/
│   ├── hand_detector.py      # Hand detection (MediaPipe, YOLOv8)
│   ├── food_detector.py      # Food object detection (YOLOv8, YOLOv9, DINO)
│   └── glove_detector.py    # Glove detection (MobileNet, EfficientNet)
├── app/
│   └── main.py               # Main application with pipeline switching
└── rules/
    └── rule_engine.py        # Extended with food inspection rules
```

### Data Flow

```
Camera Stream
    ↓
_on_frame() callback
    ↓
Pipeline Type Check
    ├─→ Safety Pipeline
    │   ├─→ Object Detection
    │   ├─→ PPE Detection
    │   ├─→ Vehicle Detection
    │   └─→ Rule Evaluation
    │
    └─→ Food Inspection Pipeline
        ├─→ Hand Detection
        ├─→ Hand Tracking
        ├─→ Food Detection
        ├─→ Glove Detection
        └─→ Food Inspection Rule Evaluation
```

## Model Recommendations

### Hand Detection
- **MediaPipe Hands**: Fast, built-in, good for real-time (default)
- **YOLOv8 Hand**: Better accuracy, requires custom training

### Food Detection
- **GroundingDINO** (recommended): Open-vocabulary detection, excellent for fast-food items, uses prompts
- **YOLOv8 Food**: Real-time, good balance (fallback)
- **YOLOv9 Food**: Higher accuracy, slightly slower
- **RT-DETR**: Good accuracy, real-time DETR variant

### Glove Detection
- **MobileNet v2**: Efficient, good for edge devices (default)
- **MobileNet v3**: Better accuracy, still efficient
- **EfficientNet-Lite**: Best accuracy/efficiency trade-off
- **YOLOv8 Glove**: Object detection approach, requires custom training

## Dependencies

New dependencies added:

```txt
mediapipe==0.10.7  # For hand detection with landmarks
timm==0.9.12       # For GroundingDINO compatibility (if using source installation)
groundingdino-py    # Alternative: pip package for GroundingDINO (recommended)
```

### PyTorch 2.6+ Compatibility

The system automatically handles PyTorch 2.6+ security changes:
- GroundingDINO checkpoint loading uses `weights_only=False`
- YOLOv8 fallback uses safe globals for ultralytics models
- No manual configuration needed

## GroundingDINO Integration

The food inspection pipeline uses **GroundingDINO** (not DINO) for open-vocabulary food detection. This is based on the better working project at `~/Data/product/machine_vision/mc_donalds_dino`.

### Installation

See [INSTALL_GROUNDINGDINO.md](INSTALL_GROUNDINGDINO.md) for detailed installation instructions.

**Quick install:**
```bash
# Option 1: Use pip package (recommended)
pip install groundingdino-py

# Option 2: Install from source
cd /tmp
git clone https://github.com/IDEA-Research/GroundingDINO.git
cd GroundingDINO
# Fix setup.py (see INSTALL_GROUNDINGDINO.md)
pip install -e .
pip install "timm==0.9.12"  # Fix compatibility
```

### Model Download

Download the pretrained GroundingDINO checkpoint:
```bash
mkdir -p models/pretrained
cd models/pretrained
wget https://github.com/IDEA-Research/GroundingDINO/releases/download/v0.1.0-alpha/groundingdino_swint_ogc.pth
```

Then update your config:
```yaml
food_detection:
  model_path: "models/pretrained/groundingdino_swint_ogc.pth"
```

## Debug Visualization

The food inspection pipeline supports full debug video output with:
- **Hand landmarks**: Visual skeleton with 21 key points and connections
- **Hand pose**: Display of hand state (open/closed fist, pointing, etc.)
- **Handedness**: Left/right hand labels
- **Glove status**: Color-coded bounding boxes (green=gloves, red=no gloves, gray=unknown)
- **Food detections**: Labeled bounding boxes with confidence scores
- **Tracked objects**: Hand IDs and tracking information

Enable in config:
```yaml
debug_visualization:
  enabled: true
  output_dir: "output/videos/food_debug"
  draw_detections: true
  draw_tracks: true
  draw_violations: true
```

## Future Enhancements

1. ✅ **GroundingDINO Integration**: Complete integration of GroundingDINO model (DONE)
2. **RT-DETR Integration**: Add RT-DETR model support
3. **Hand Washing Detection**: Implement temporal hand washing detection
4. **Custom Model Training**: Add scripts for training custom food/glove models
5. **Multi-camera Hand Tracking**: Track hands across multiple camera views
6. **Advanced Contamination Detection**: Detect cross-contamination scenarios

## Troubleshooting

### MediaPipe Not Found
```bash
pip install mediapipe==0.10.7
```

### Glove Model Not Found
The glove detector will use randomly initialized weights if the model file is not found. Train a custom model for better accuracy.

### Food Model Not Found
The food detector will fall back to general YOLOv8 if a custom food model is not found. Train a custom model on food dataset for better results.

## Testing Checklist

- [x] Safety pipeline initialization
- [x] Food inspection pipeline initialization
- [x] Pipeline type switching
- [x] Hand detection (MediaPipe with landmarks)
- [x] Hand landmark visualization (21 key points with connections)
- [x] Hand pose detection (open/closed fist, pointing)
- [x] Handedness detection (left/right hand)
- [x] Food detection (GroundingDINO - fully integrated)
- [x] Food detection (YOLOv8 fallback)
- [x] Glove detection (MobileNet)
- [x] Glove status matching to tracked hands
- [x] Rule evaluation for food inspection
- [x] Event generation
- [x] Debug video visualization
- [x] UI pipeline selector
- [x] PyTorch 2.6+ compatibility
- [ ] Custom model training scripts

## Notes

- The food inspection pipeline uses the same event buffer, upload queue, and alarm scheduler as the safety pipeline
- Hand tracking is separate from person tracking in the safety pipeline
- Glove detection requires training a custom model for best results
- Food detection can use general YOLOv8 but custom food-trained models are recommended

