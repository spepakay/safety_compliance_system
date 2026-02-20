# Installing GroundingDINO for Food Detection

## ⚠️ Installation Issue and Solution

The source installation of GroundingDINO has dependency conflicts with `timm`. Here are the working solutions:

## ✅ Solution 1: Use pip package (Recommended for now)

The simplest solution is to use the pip package:

```bash
conda activate safety_system
pip install groundingdino-py
```

**Note:** The code has been updated to automatically add the GroundingDINO source path if it exists, so either method works.

## ✅ Solution 2: Install from source (if you need latest features)

If you need the latest features from source, follow these steps:

### Step 1: Clone and modify setup.py

```bash
cd /tmp
git clone https://github.com/IDEA-Research/GroundingDINO.git
cd GroundingDINO
```

### Step 2: Fix setup.py to skip torch installation

Edit `setup.py` and modify the `install_torch()` function around line 30-37:

```python
def install_torch():
    try:
        import torch
    except ImportError:
        # Skip torch installation during build - it should already be installed
        pass

# Only install torch if it's not already installed
try:
    import torch
except ImportError:
    install_torch()
```

### Step 3: Install in editable mode

```bash
conda activate safety_system
pip install -e .
```

### Step 4: Fix timm compatibility (if needed)

If you get `ImportError: cannot import name 'RotaryEmbedding'`, try:

```bash
# Option A: Install compatible timm version
pip install "timm==0.9.12"

# Option B: Or use the pip package instead
pip uninstall groundingdino
pip install groundingdino-py
```

## ✅ Solution 3: Add to PYTHONPATH (Already implemented)

The code automatically adds GroundingDINO to the path if it's installed at:
- `/home/pc/Data/tmp/GroundingDINO`
- `~/Data/tmp/GroundingDINO`

So you can just clone it and the code will find it automatically.

## ✅ Solution 4: PyTorch 2.6+ Compatibility Fix

If you're using PyTorch 2.6+, you need to handle the `weights_only` security change:

**The code automatically handles this**, but if you encounter issues:

1. **For GroundingDINO checkpoint loading**: The code uses `weights_only=False` when loading model checkpoints.

2. **For YOLOv8 fallback**: The code automatically adds safe globals for ultralytics models:
   ```python
   from ultralytics.nn.tasks import DetectionModel
   torch.serialization.add_safe_globals([DetectionModel])
   ```

3. **Manual fix if needed**: If you need to manually load models:
   ```python
   import torch
   checkpoint = torch.load(model_path, map_location='cpu', weights_only=False)
   ```

## Download Pretrained Model

After installation, download the pretrained model checkpoint:

```bash
# Create models directory
mkdir -p /home/pc/Data/product/security/safety_compliance_system/models/pretrained

# Download the SwinT model (recommended for food detection)
cd /home/pc/Data/product/security/safety_compliance_system/models/pretrained
wget https://github.com/IDEA-Research/GroundingDINO/releases/download/v0.1.0-alpha/groundingdino_swint_ogc.pth
```

## Update Configuration

Update your `configs/edge/food_inspection_config.yaml`:

```yaml
food_detection:
  enabled: true
  model_type: "dino"
  model_path: "models/pretrained/groundingdino_swint_ogc.pth"  # Update this path
  food_prompts: "burger . bun . french fries . sandwich . packaging . drink . nuggets . patty . meat"
  box_threshold: 0.35
  text_threshold: 0.25
  confidence_threshold: 0.5
```

## Verify Installation

Test the installation:

```bash
conda activate safety_system
python -c "
import sys
sys.path.insert(0, '/home/pc/Data/tmp/GroundingDINO')  # If using source
from groundingdino.models import build_model
from groundingdino.util.slconfig import SLConfig
print('✓ GroundingDINO imports successful')
"
```

## Troubleshooting

### Issue: timm ImportError
**Error:** `ImportError: cannot import name 'RotaryEmbedding'`

**Solution:** Install compatible timm version:
```bash
pip install "timm==0.9.12"
```

### Issue: CUDA not found
If you get CUDA errors, ensure CUDA is properly installed:
```bash
nvcc --version
export CUDA_HOME=/usr/local/cuda
```

### Issue: Model not loading
- Ensure the model path in config is correct
- Check that the `.pth` file was downloaded completely
- Verify file permissions

## Current Status

✅ **GroundingDINO is installed** at `/home/pc/Data/tmp/GroundingDINO`  
✅ **timm compatibility fixed** - Installed `timm==0.9.12` for compatibility  
✅ **PyTorch 2.6+ compatibility** - Code handles `weights_only` security changes automatically  
✅ **Code updated** to automatically find GroundingDINO in common locations  
✅ **YOLOv8 fallback** - Works with PyTorch 2.6+ using safe globals

## Recommendation

For production use, **use `pip install groundingdino-py`** as it handles all dependencies correctly. However, if you need the latest features from source, the installation is now working with `timm==0.9.12` and PyTorch 2.6+ compatibility fixes.
