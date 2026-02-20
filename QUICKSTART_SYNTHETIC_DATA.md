# Quick Start: Synthetic PPE Data Generation

Get started generating synthetic training data for PPE detection in 15 minutes.

---

## 🚀 Fastest Path: Stable Diffusion

### Step 1: Install Requirements (2 minutes)

```bash
# Activate environment
conda activate safety_system

# Install Stable Diffusion tools
pip install diffusers transformers accelerate

# Verify CUDA (required for reasonable speed)
python -c "import torch; print(f'CUDA: {torch.cuda.is_available()}')"
```

### Step 2: Run Generation Script (10 minutes setup + overnight generation)

```bash
cd /home/pc/Data/product/security/safety_compliance_system

# Run the generator
python scripts/synthetic_data/generate_with_stable_diffusion.py
```

**Expected output:**
```
Loading Stable Diffusion model...
Generating prompts...
Created 85 unique prompts

Sample prompts:
  1. industrial worker wearing yellow PVC chemical suit, hard hat, and breathing...
  2. worker in blue IFR flame retardant suit, safety goggles, and gloves in...
  3. electrical worker in gray arc flash suit with face shield, viewed from...

Generating 100 images per prompt...
Total images to generate: 8500

Progress: 100/8500
Progress: 200/8500
...
```

**Time:** ~6-12 hours on RTX 4090 for 8,500 images

**Output:**
```
datasets/synthetic_ppe_sd/
├── images/
│   ├── img_000000.png  (1920x1080)
│   ├── img_000001.png
│   └── ... (8,500 images)
└── metadata.json
```

### Step 3: Review and Filter (30 minutes)

```bash
# View sample images
cd datasets/synthetic_ppe_sd/images
ls -lh | head -20

# Quick review
python -m http.server 8000
# Open browser: http://localhost:8000
# Review images, delete poor quality ones
```

**Keep images that have:**
- ✅ Clear PPE visibility
- ✅ Realistic industrial setting
- ✅ Good lighting (not too dark/bright)
- ✅ Recognizable workers

**Delete images with:**
- ❌ Distorted faces or bodies
- ❌ Unrealistic PPE colors
- ❌ No clear industrial context
- ❌ Blurry or low quality

**Expected:** Keep 60-80% of generated images (~5,000-7,000)

---

## 📝 Step 4: Annotate Images

### Option A: Use Roboflow (Easiest, Cloud-based)

1. **Sign up:** https://roboflow.com (free tier: 10,000 images)

2. **Create project:**
   - New Project → Object Detection
   - Name: "Industrial PPE Detection"
   - Add classes:
     ```
     hardhat, safety_vest, safety_goggles, gloves, safety_boots,
     ba_set, airline_mask, pvc_suit, ifr_suit, arc_suit,
     face_shield, person
     ```

3. **Upload images:**
   - Drag & drop `datasets/synthetic_ppe_sd/images/` folder
   - Wait for upload (~30 min for 5,000 images)

4. **Annotate:**
   - Use Smart Polygon or Auto-label features
   - Draw bounding boxes around each PPE item
   - **Tip:** Start with 500 images manually, then use auto-label for rest

5. **Export:**
   - Format: YOLOv8
   - Download dataset
   - Extract to `datasets/ppe_annotated/`

**Time:** 2-3 hours for 500 manual annotations + auto-labeling

### Option B: Use LabelImg (Free, Local)

```bash
# Install LabelImg
pip install labelImg

# Create class list
cat > ppe_classes.txt << EOF
hardhat
safety_vest
safety_goggles
gloves
safety_boots
ba_set
airline_mask
pvc_suit
ifr_suit
arc_suit
face_shield
person
EOF

# Run LabelImg
labelImg datasets/synthetic_ppe_sd/images ppe_classes.txt
```

**Instructions:**
1. Press `W` to create box
2. Draw around PPE item
3. Select class
4. Press `D` to next image
5. Repeat...

**Time:** ~30 seconds per image = 40+ hours for 5,000 images
**Recommendation:** Annotate 1,000 images, use for training, iterate

### Option C: Use CVAT (Free, Web-based, Local)

```bash
# Run CVAT with Docker
docker run -d -p 8080:8080 cvat/server

# Open browser: http://localhost:8080
# Create account and project
# Upload images
# Annotate
```

---

## 🎯 Step 5: Train Your First Model (30 minutes)

### Prepare Dataset

```bash
# Create dataset structure
mkdir -p datasets/ppe_train/{train,val,test}/{images,labels}

# Split annotated data (70% train, 20% val, 10% test)
python << EOF
import shutil
from pathlib import Path
import random

# Get all annotated images
images = list(Path("datasets/ppe_annotated/images").glob("*.jpg"))
random.shuffle(images)

n = len(images)
train_n = int(n * 0.7)
val_n = int(n * 0.2)

splits = {
    "train": images[:train_n],
    "val": images[train_n:train_n + val_n],
    "test": images[train_n + val_n:]
}

for split, img_list in splits.items():
    for img in img_list:
        # Copy image
        shutil.copy(img, f"datasets/ppe_train/{split}/images/{img.name}")
        # Copy label
        label = img.with_suffix(".txt")
        if label.exists():
            shutil.copy(label, f"datasets/ppe_train/{split}/labels/{label.name}")

print(f"Train: {len(splits['train'])}, Val: {len(splits['val'])}, Test: {len(splits['test'])}")
EOF
```

### Create Dataset Config

```bash
cat > configs/ppe_dataset.yaml << EOF
path: datasets/ppe_train
train: train/images
val: val/images
test: test/images

nc: 12
names:
  0: hardhat
  1: safety_vest
  2: safety_goggles
  3: gloves
  4: safety_boots
  5: ba_set
  6: airline_mask
  7: pvc_suit
  8: ifr_suit
  9: arc_suit
  10: face_shield
  11: person
EOF
```

### Train Model

```bash
# Train YOLOv8 nano (fastest)
python << EOF
from ultralytics import YOLO

# Load pre-trained model
model = YOLO('yolov8n.pt')

# Train
results = model.train(
    data='configs/ppe_dataset.yaml',
    epochs=50,
    imgsz=1280,
    batch=16,
    device='cuda',
    project='ppe_training',
    name='synthetic_v1'
)

print(f"Training complete!")
print(f"Best model: {results.save_dir}/weights/best.pt")
EOF
```

**Expected results (after 50 epochs on 5,000 images):**
- Training time: ~2-3 hours on RTX 4090
- mAP@0.5: 70-85%
- mAP@0.5:0.95: 55-70%

### Test Model

```bash
# Test on validation set
python << EOF
from ultralytics import YOLO

model = YOLO('ppe_training/synthetic_v1/weights/best.pt')
results = model.val(data='configs/ppe_dataset.yaml')

print(f"mAP@0.5: {results.box.map50:.3f}")
print(f"mAP@0.5:0.95: {results.box.map:.3f}")
EOF

# Test on a single image
python << EOF
from ultralytics import YOLO
import cv2

model = YOLO('ppe_training/synthetic_v1/weights/best.pt')

# Load test image
img = cv2.imread('datasets/ppe_train/test/images/img_000001.jpg')

# Predict
results = model.predict(img, conf=0.5)

# Save result
results[0].save('test_result.jpg')
print("Result saved to test_result.jpg")
EOF
```

---

## 🔄 Iterative Improvement

### 1. Identify Failure Cases

```bash
# Run validation and save predictions
python << EOF
from ultralytics import YOLO

model = YOLO('ppe_training/synthetic_v1/weights/best.pt')
results = model.val(
    data='configs/ppe_dataset.yaml',
    save_json=True,
    save_hybrid=True
)
EOF

# Review saved predictions
# Look for:
# - Missed detections (false negatives)
# - Wrong detections (false positives)
# - Confused classes
```

### 2. Generate More Targeted Data

```python
# Add prompts for failure cases
# Example: if missing PVC suits, add more prompts:

additional_prompts = [
    "close-up of worker in yellow PVC chemical suit from overhead camera at 3 meters, chemical plant, low lighting",
    "multiple workers in PVC suits handling chemicals, viewed from ceiling camera at 5 meters, industrial setting",
    # ... add 20+ targeted prompts
]

# Re-run generator with these prompts
```

### 3. Fine-tune on Real Data

```bash
# Collect 100-500 real images from your cameras
# Annotate them
# Fine-tune the model:

python << EOF
from ultralytics import YOLO

# Load your trained model
model = YOLO('ppe_training/synthetic_v1/weights/best.pt')

# Fine-tune on real data
results = model.train(
    data='configs/ppe_dataset_real.yaml',
    epochs=20,
    imgsz=1280,
    batch=8,
    freeze=10,  # Freeze first 10 layers
    lr0=0.0001,  # Lower learning rate
    project='ppe_training',
    name='finetuned_real'
)
EOF
```

---

## 📊 Expected Timeline

| Task | Time | Output |
|------|------|--------|
| Setup environment | 10 min | Ready to generate |
| Generate images (SD) | 6-12 hours | 8,500 images |
| Review & filter | 30 min | ~5,000 quality images |
| Annotate (manual) | 2-3 hours | 500-1,000 labeled |
| OR Annotate (Roboflow) | 4-6 hours | 5,000 labeled |
| Train first model | 2-3 hours | Working detector |
| **Total (manual)** | **12-20 hours** | **Baseline model** |
| **Total (Roboflow)** | **14-24 hours** | **Better model** |

---

## 💡 Pro Tips

### 1. Start Small
- Generate 1,000 images first
- Annotate 200-500
- Train baseline
- Evaluate
- Then scale up

### 2. Quality Over Quantity
- 1,000 well-annotated images > 10,000 poor annotations
- Focus on tight bounding boxes
- Include difficult cases (occlusions, low light)

### 3. Use Pre-labeling
- Train on 500 manual annotations
- Use model to pre-label next 5,000
- Manually review/correct
- Saves 70% of annotation time

### 4. Augmentation
```python
# YOLOv8 has built-in augmentation
# Adjust in training:
model.train(
    data='...',
    augment=True,
    hsv_h=0.015,  # Hue
    hsv_s=0.7,    # Saturation
    hsv_v=0.4,    # Brightness
    degrees=10,   # Rotation
    translate=0.1,
    scale=0.5,
    flipr=0.5,    # Horizontal flip
    mosaic=1.0,   # Mosaic augmentation
    mixup=0.1     # Mixup
)
```

### 5. Monitor Training
```bash
# View TensorBoard logs
tensorboard --logdir ppe_training/

# Open browser: http://localhost:6006
```

---

## 🎯 Success Criteria

### After First Training Round

**Minimum Acceptable:**
- mAP@0.5: > 60%
- False positives: < 15%
- False negatives: < 20%

**Good Performance:**
- mAP@0.5: > 75%
- False positives: < 10%
- False negatives: < 15%

**Production Ready (after fine-tuning):**
- mAP@0.5: > 85%
- False positives: < 5%
- False negatives: < 10%

### Real-World Testing

Test model on:
1. ✅ Clear, well-lit images → Should detect 95%+
2. ✅ Low-light conditions → Should detect 80%+
3. ✅ Partial occlusions → Should detect 70%+
4. ✅ Multiple workers (5+) → Should detect 85%+

---

## 🆘 Common Issues

### Issue: Stable Diffusion OOM (Out of Memory)

```python
# Reduce image size
pipe(..., height=720, width=1280)  # Instead of 1080p

# Enable optimizations
pipe.enable_attention_slicing()
pipe.enable_vae_slicing()
```

### Issue: Training OOM

```python
# Reduce batch size
model.train(..., batch=8)  # Instead of 16

# Reduce image size
model.train(..., imgsz=960)  # Instead of 1280
```

### Issue: Poor Detection Results

**Solutions:**
1. More training data (especially failure cases)
2. Longer training (100+ epochs)
3. Better annotations (review and fix)
4. Add real images for fine-tuning
5. Adjust confidence threshold

---

## 📚 Next Steps

1. ✅ **Generate synthetic data** (this guide)
2. ⏭️ **Deploy model** (see USAGE_GUIDE.md)
3. ⏭️ **Set up cameras** (see QUICKSTART.md)
4. ⏭️ **Configure alerts** (see configs/system_config.yaml)
5. ⏭️ **Monitor system** (see logs/system_*.log)

---

## Summary

**You can have a working PPE detector in 12-24 hours:**

1. Run `generate_with_stable_diffusion.py` → 8,500 images overnight
2. Annotate 500-1,000 images → 2-4 hours
3. Train YOLOv8 model → 2-3 hours
4. Test and iterate → ongoing

**Your next command:**
```bash
conda activate safety_system
python scripts/synthetic_data/generate_with_stable_diffusion.py
```

Good luck! 🚀🏭🦺
