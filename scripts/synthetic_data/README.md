# Synthetic Data Generation Scripts

This directory contains scripts for generating synthetic training data for PPE detection in industrial environments.

---

## Available Scripts

### 1. `generate_with_openai.py` ⭐ RECOMMENDED

Generate synthetic PPE images using OpenAI DALL-E 3 - **Easiest and most reliable!**

**Why choose this:**
- ✅ Simple setup (just need API key)
- ✅ No GPU required
- ✅ Excellent quality and consistency
- ✅ No OOM errors or crashes
- ✅ Works on any machine
- 💰 Cost: $0.04 per image (~$40 for 1,000 images)

**Quick start:**
```bash
# 1. Get API key from https://platform.openai.com/api-keys
# 2. Set environment variable
export OPENAI_API_KEY='sk-your-key-here'

# 3. Generate images
python generate_with_openai.py

# Generates 240+ high-quality images (~$10)
```

**See:** [OPENAI_GUIDE.md](OPENAI_GUIDE.md) for complete documentation

---

### 2. `generate_with_stable_diffusion_multigpu.py`

Generate synthetic PPE images using Stable Diffusion with **Multi-GPU support** - For users with 2+ GPUs.

**Why choose this:**
- ✅ Free (no API costs)
- ✅ 2x faster with 2 GPUs
- ✅ Optimized memory management
- ✅ No OOM errors (fixed)
- ⚠️ Requires 2x RTX 4090 or similar GPUs
- ⚠️ More complex setup

**Quick start:**
```bash
# Just run - automatically uses both GPUs
python generate_with_stable_diffusion_multigpu.py

# Generates 8,500 images in 4-5 hours (free!)
```

**See:** [MULTI_GPU_GUIDE.md](MULTI_GPU_GUIDE.md) for complete documentation

---

### 3. `generate_with_stable_diffusion.py`

Generate synthetic PPE images using Stable Diffusion AI model (single GPU).

**Features:**
- Generates diverse industrial scenes with workers in PPE
- Supports all PPE types (PVC suit, IFR suit, Arc suit, generic PPE)
- Simulates low-light industrial environments
- Camera angles from 2-5 meters height
- Clutter and realistic industrial backgrounds

**Requirements:**
```bash
pip install diffusers transformers accelerate torch torchvision pillow
```

**Usage:**
```bash
# Basic usage
python generate_with_stable_diffusion.py

# The script will:
# 1. Generate 85+ diverse prompts
# 2. Create 100 images per prompt (8,500+ total images)
# 3. Save to ./datasets/synthetic_ppe_sd/
# 4. Create metadata.json with all prompts
```

**Output:**
```
datasets/synthetic_ppe_sd/
├── images/
│   ├── img_000000.png
│   ├── img_000001.png
│   └── ...
└── metadata.json
```

**Configuration:**
- Edit `NUM_IMAGES_PER_PROMPT` to change images per prompt
- Edit `OUTPUT_DIR` to change output directory
- Requires GPU with 8GB+ VRAM (or use CPU - much slower)

**Next Steps After Generation:**
1. Review generated images for quality
2. Annotate images using LabelImg, CVAT, or Roboflow
3. Export annotations in YOLO or COCO format
4. Train PPE detector model

---

### 2. `copy_paste_augmentation.py`

Copy-paste augmentation: paste segmented workers into industrial backgrounds.

**Features:**
- Pastes 3-10 workers per scene
- Realistic blending with color matching
- Automatic PPE bounding box generation
- YOLO and COCO format annotations
- Post-processing augmentations (lighting, noise, blur)

**Requirements:**
```bash
pip install opencv-python numpy pillow albumentations
```

**Data Preparation:**

1. **Collect background images:**
   ```
   datasets/industrial_backgrounds/
   ├── chemical_plant_01.jpg
   ├── manufacturing_floor_02.jpg
   ├── warehouse_03.jpg
   └── ...
   ```
   - Industrial environments without people
   - 1920x1080 or higher resolution
   - Various lighting conditions

2. **Prepare foreground workers:**
   ```
   datasets/ppe_workers_segmented/
   ├── worker_pvc_suit.png
   ├── worker_pvc_suit_mask.png  # Binary mask
   ├── worker_ifr_suit.png
   ├── worker_ifr_suit_mask.png
   └── ...
   ```
   - Workers in various PPE
   - PNG format with transparency or separate mask
   - Use tools like Photoshop, GIMP, or Remove.bg for segmentation

**Usage:**
```bash
python copy_paste_augmentation.py

# Generates 1000 images with 3-10 workers each
```

**Output:**
```
datasets/synthetic_ppe_copypaste/
├── images/
│   ├── img_000000.jpg
│   └── ...
├── labels/  # YOLO format
│   ├── img_000000.txt
│   └── ...
└── annotations.json  # COCO format
```

**Customization:**
```python
# In the script, modify:
num_images = 1000  # Number of images to generate
workers_per_image = (3, 10)  # Min and max workers per scene
```

---

## Comparison: Stable Diffusion vs Copy-Paste

| Feature | Stable Diffusion | Copy-Paste |
|---------|-----------------|------------|
| **Quality** | High realism | Depends on source images |
| **Diversity** | Unlimited variations | Limited by foreground images |
| **Speed** | Slow (GPU required) | Fast |
| **Annotations** | Manual required | Auto-generated |
| **Setup** | Easy (just prompts) | Requires segmented images |
| **Control** | Prompt-based | Direct control |
| **Best For** | Initial large dataset | Adding variations with specific PPE |

**Recommendation:** Use both!
1. Generate base dataset with Stable Diffusion (50%)
2. Augment with copy-paste for specific PPE types (30%)
3. Collect real images if possible (20%)

---

## Workflow for Complete Dataset

### Step 1: Generate with Stable Diffusion

```bash
# Generate 5,000-10,000 initial images
python generate_with_stable_diffusion.py
```

**Review and filter:**
- Keep images with clear PPE visibility
- Remove low-quality or unrealistic images
- Aim for 70-80% retention rate

### Step 2: Annotate Images

**Option A: Manual Annotation (Most Accurate)**

Tools:
- **LabelImg**: https://github.com/heartexlabs/labelImg
- **CVAT**: https://cvat.ai
- **Roboflow**: https://roboflow.com

```bash
# Install LabelImg
pip install labelImg

# Run
labelImg datasets/synthetic_ppe_sd/images datasets/ppe_classes.txt
```

**Option B: Auto-annotation + Manual Review**

```bash
# Use pre-trained YOLO model for initial annotations
python scripts/auto_annotate.py --input datasets/synthetic_ppe_sd/images

# Then manually review and correct
```

### Step 3: Augment with Copy-Paste (Optional)

```bash
# Prepare backgrounds and foregrounds
# Then run copy-paste augmentation
python copy_paste_augmentation.py
```

### Step 4: Combine Datasets

```bash
# Merge annotations from multiple sources
python scripts/merge_datasets.py \
    --input1 datasets/synthetic_ppe_sd \
    --input2 datasets/synthetic_ppe_copypaste \
    --output datasets/ppe_training_final
```

### Step 5: Split into Train/Val/Test

```python
# Use script to split dataset
from pathlib import Path
import shutil
import random

def split_dataset(input_dir, output_dir, split=(0.7, 0.2, 0.1)):
    """Split dataset into train/val/test"""
    images = list(Path(input_dir).glob("*.jpg"))
    random.shuffle(images)

    n = len(images)
    train_n = int(n * split[0])
    val_n = int(n * split[1])

    train_imgs = images[:train_n]
    val_imgs = images[train_n:train_n + val_n]
    test_imgs = images[train_n + val_n:]

    # Create directories and copy files
    for split_name, img_list in [("train", train_imgs), ("val", val_imgs), ("test", test_imgs)]:
        (Path(output_dir) / split_name / "images").mkdir(parents=True, exist_ok=True)
        (Path(output_dir) / split_name / "labels").mkdir(parents=True, exist_ok=True)

        for img in img_list:
            # Copy image
            shutil.copy(img, Path(output_dir) / split_name / "images" / img.name)
            # Copy label
            label = img.with_suffix(".txt")
            if label.exists():
                shutil.copy(label, Path(output_dir) / split_name / "labels" / label.name)

# Usage
split_dataset("datasets/ppe_training_final/images", "datasets/ppe_final_split")
```

### Step 6: Train Model

```bash
# Train YOLOv8 on synthetic data
python scripts/train_ppe_detector.py \
    --data configs/ppe_dataset.yaml \
    --epochs 100 \
    --batch 16 \
    --imgsz 1280
```

---

## Tips for High-Quality Synthetic Data

### 1. Diversity is Key

Generate images with:
- Multiple PPE combinations
- Various lighting conditions (50-500 lux)
- Different worker poses and orientations
- Varying distances from camera (2-20 meters)
- Occlusions (pipes, equipment)

### 2. Industrial Realism

Include:
- Clutter (pipes, valves, equipment)
- Low-light conditions
- Metal reflections
- Steam/vapor
- Warning signs and labels

### 3. PPE Visibility

Ensure:
- PPE items clearly visible
- Not fully occluded
- Realistic sizes relative to distance
- Proper colors (yellow PVC, blue IFR, gray Arc)

### 4. Camera Angles

Simulate:
- 2-5 meter height
- 30-60 degree downward tilt
- Wide FOV (90-110 degrees)
- Multiple people in frame

### 5. Annotation Quality

- Tight bounding boxes
- Consistent labeling
- Include partial occlusions
- Mark difficult examples

---

## Expected Dataset Statistics

**Target for Production:**
- Total images: 50,000-100,000
- Annotations: 500,000+
- PPE instances per class: 2,000-5,000

**Minimum for Initial Training:**
- Total images: 10,000-20,000
- Annotations: 100,000+
- PPE instances per class: 500-1,000

---

## Troubleshooting

### Stable Diffusion Issues

**Out of Memory:**
```python
# Reduce image size
height=720, width=1280  # Instead of 1080p

# Enable optimizations
pipe.enable_attention_slicing()
pipe.enable_vae_slicing()
```

**Low Quality Images:**
- Increase `num_inference_steps` to 50
- Adjust `guidance_scale` (try 7.5-9.0)
- Use better prompts with more details

### Copy-Paste Issues

**Poor Blending:**
- Improve color matching algorithm
- Add shadows under workers
- Use better segmentation masks

**Unrealistic Placement:**
- Respect depth (closer = larger)
- Avoid overlap with obstacles
- Use perspective warping

---

## Additional Resources

### Free Industrial Background Images
- Unsplash: https://unsplash.com/s/photos/industrial
- Pexels: https://www.pexels.com/search/factory/
- Pixabay: https://pixabay.com/images/search/industrial/

### PPE Segmentation Tools
- Remove.bg: https://www.remove.bg (API available)
- Segment Anything (SAM): https://segment-anything.com
- U2-Net: https://github.com/xuebinqin/U-2-Net

### Annotation Tools
- LabelImg: https://github.com/heartexlabs/labelImg
- CVAT: https://cvat.ai
- Roboflow: https://roboflow.com
- Label Studio: https://labelstud.io

---

## Next Steps

1. **Choose approach**: Start with Stable Diffusion for quick dataset
2. **Generate images**: Run `generate_with_stable_diffusion.py`
3. **Review quality**: Filter out poor images
4. **Annotate**: Use LabelImg or CVAT
5. **Train model**: Use `scripts/train_ppe_detector.py`
6. **Evaluate**: Test on real images
7. **Iterate**: Generate more data for failure cases

---

## Support

For questions or issues:
1. Check the main documentation: `SYNTHETIC_DATA_GENERATION.md`
2. Review training guide: `TRAINING_GUIDE.md` (if available)
3. See examples in `examples/synthetic_data/`

Good luck with your PPE detection dataset! 🏭🦺
