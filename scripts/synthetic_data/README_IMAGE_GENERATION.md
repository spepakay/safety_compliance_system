# Synthetic PPE Image Generation - Alternatives to OpenAI

This guide provides **free and cost-effective alternatives** to OpenAI DALL-E for generating synthetic PPE training images.

## Quick Comparison

| Option | Cost | Setup Time | Quality | Speed | Best For |
|--------|------|------------|---------|-------|----------|
| **Replicate (Flux Schnell)** | **FREE** | 5 min | ⭐⭐⭐⭐ | Fast | **RECOMMENDED - Best overall** |
| **Hugging Face (Free tier)** | FREE | 5 min | ⭐⭐⭐⭐ | Slow (rate limited) | Budget-conscious, no rush |
| **Replicate (SDXL)** | $0.002/img | 5 min | ⭐⭐⭐⭐⭐ | Fast | High quality needed |
| **Local Stable Diffusion** | FREE | 30 min | ⭐⭐⭐⭐⭐ | Fast | Have GPU, full control |
| **OpenAI DALL-E 3** | $0.04/img | 5 min | ⭐⭐⭐⭐⭐ | Fast | Credit management issues |

---

## Option 1: Replicate API (RECOMMENDED)

**✅ Best choice for most users**

### Why Replicate?
- ✅ **FREE** option available (Flux Schnell model)
- ✅ **No credit management** - simple pay-per-use billing
- ✅ High-quality results
- ✅ Fast generation
- ✅ Easy setup (5 minutes)
- ✅ Paid options available for even higher quality

### Setup

1. **Sign up** (free): https://replicate.com
2. **Get API token**: https://replicate.com/account/api-tokens
3. **Set environment variable**:
   ```bash
   export REPLICATE_API_TOKEN='your-token-here'
   # Or add to ~/.bashrc for persistence
   echo 'export REPLICATE_API_TOKEN="your-token-here"' >> ~/.bashrc
   ```
4. **Install package**:
   ```bash
   pip install replicate
   ```

### Usage

```bash
# Free model (Flux Schnell)
python scripts/synthetic_data/generate_with_replicate.py

# For higher quality, edit the script and change MODEL to:
# MODEL = "stability-ai/sdxl:latest"  # $0.002/image
# MODEL = "black-forest-labs/flux-dev"  # $0.003/image
```

### Cost Estimation

For **100 prompts × 4 images = 400 images**:

| Model | Cost per Image | Total Cost |
|-------|---------------|------------|
| Flux Schnell | **$0.00** | **$0.00** |
| SDXL | $0.002 | $0.80 |
| Flux Dev | $0.003 | $1.20 |

Compare to OpenAI DALL-E 3: **$16.00** for same 400 images

### Script Configuration

Edit `scripts/synthetic_data/generate_with_replicate.py`:

```python
# Choose model (line 25-30)
MODEL = "black-forest-labs/flux-schnell"  # FREE
# MODEL = "stability-ai/sdxl:latest"  # High quality, $0.002/img

# Number of images per prompt (line 21)
NUM_IMAGES_PER_PROMPT = 4
```

---

## Option 2: Hugging Face Inference API

**✅ Completely free with rate limits**

### Why Hugging Face?
- ✅ **100% FREE** (with rate limits)
- ✅ No payment method needed
- ✅ Good quality
- ⚠️ Slower due to rate limits (~100 images/hour)
- ⚠️ Models may take time to load

### Setup

1. **Sign up** (free): https://huggingface.co
2. **Get API token**: https://huggingface.co/settings/tokens
3. **Set environment variable**:
   ```bash
   export HF_TOKEN='your-token-here'
   # Or add to ~/.bashrc
   echo 'export HF_TOKEN="your-token-here"' >> ~/.bashrc
   ```
4. **No package installation needed** (uses requests)

### Usage

```bash
python scripts/synthetic_data/generate_with_huggingface.py
```

### Considerations

- **Rate limits**: ~100 requests/hour on free tier
- **Time estimate**: For 400 images, expect ~4-5 hours
- **Workaround**: Run script overnight or across multiple days
- **Pro tier**: $9/month for faster rates (still cheaper than OpenAI)

### Script Configuration

Edit `scripts/synthetic_data/generate_with_huggingface.py`:

```python
# Choose model (line 21)
MODEL = "black-forest-labs/FLUX.1-schnell"  # Fast, free
# MODEL = "stabilityai/stable-diffusion-xl-base-1.0"  # SDXL

# Number of images per prompt (line 20)
NUM_IMAGES_PER_PROMPT = 4
```

---

## Option 3: Local Stable Diffusion (Advanced)

**✅ Best for users with GPU**

### Why Local SD?
- ✅ **Completely FREE** (no API costs)
- ✅ **Full control** over models and parameters
- ✅ **Fastest** (if you have good GPU)
- ✅ **No rate limits**
- ⚠️ Requires GPU with 8GB+ VRAM
- ⚠️ More complex setup

### Requirements

- GPU: RTX 3060 (12GB), RTX 4080, or better
- Disk space: ~20GB for models
- Python 3.10+

### Setup Options

#### A. ComfyUI (Recommended for beginners)

1. **Install ComfyUI**:
   ```bash
   git clone https://github.com/comfyanonymous/ComfyUI
   cd ComfyUI
   pip install -r requirements.txt
   ```

2. **Download models**:
   ```bash
   # SDXL model (~7GB)
   cd models/checkpoints
   wget https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/resolve/main/sd_xl_base_1.0.safetensors
   ```

3. **Run ComfyUI**:
   ```bash
   python main.py
   # Open http://127.0.0.1:8188
   ```

4. **Use workflow**:
   - Import workflow from `scripts/synthetic_data/comfyui_ppe_workflow.json` (create custom)
   - Load prompts from `scripts/synthetic_data/generate_with_openai.py`
   - Generate images via UI

#### B. Automatic1111 WebUI

1. **Install A1111**:
   ```bash
   git clone https://github.com/AUTOMATIC1111/stable-diffusion-webui
   cd stable-diffusion-webui
   ./webui.sh  # Linux/Mac
   # Or webui.bat on Windows
   ```

2. **Download models**: Same as ComfyUI

3. **Use API**:
   ```bash
   # Enable API: webui.sh --api
   # Then use Python script with A1111 API
   ```

#### C. Diffusers (Python library)

```bash
pip install diffusers transformers accelerate
```

Create script:
```python
from diffusers import StableDiffusionXLPipeline
import torch

pipe = StableDiffusionXLPipeline.from_pretrained(
    "stabilityai/stable-diffusion-xl-base-1.0",
    torch_dtype=torch.float16,
    use_safetensors=True
)
pipe.to("cuda")

# Use prompts from generate_with_openai.py
prompt = "Industrial worker wearing orange vest..."
image = pipe(prompt=prompt, num_inference_steps=30).images[0]
image.save("output.png")
```

### Local Generation Script

I can create a local Stable Diffusion script if you want. Let me know your GPU specs!

---

## Option 4: Other Cloud Services

### Stability AI API
- **Cost**: $0.002-0.01/image
- **Quality**: Excellent (official SDXL provider)
- **Setup**: https://platform.stability.ai
- Similar to Replicate but official Stability AI

### Leonardo.ai
- **Free tier**: 150 images/day
- **Quality**: Very good
- **UI-based**: Good for testing prompts
- https://leonardo.ai

### Midjourney (Discord-based)
- **Cost**: $10/month for ~200 images
- **Quality**: Excellent
- **UI-based**: Discord bot
- Not ideal for batch generation

---

## Recommended Workflow

### For Quick Start (5 minutes)
```bash
# 1. Sign up for Replicate (free)
# 2. Get API token
export REPLICATE_API_TOKEN='your-token-here'

# 3. Install and run
pip install replicate
python scripts/synthetic_data/generate_with_replicate.py
```

### For Budget-Conscious (free but slower)
```bash
# 1. Sign up for Hugging Face (free)
# 2. Get API token
export HF_TOKEN='your-token-here'

# 3. Run (will take several hours)
python scripts/synthetic_data/generate_with_huggingface.py
```

### For Power Users (one-time setup, then free forever)
```bash
# 1. Setup ComfyUI or A1111
# 2. Download SDXL model
# 3. Generate unlimited images locally
```

---

## Cost Breakdown for 1000 Images

| Service | Cost | Time | Notes |
|---------|------|------|-------|
| **Replicate (Flux Schnell)** | **$0** | ~2 hours | **BEST CHOICE** |
| **Hugging Face Free** | $0 | ~10 hours | Rate limited |
| **Replicate (SDXL)** | $2 | ~2 hours | High quality |
| **Local SD** | $0 | ~1-2 hours | Requires GPU |
| **OpenAI DALL-E 3** | $40 | ~2 hours | Credit management issues |

---

## Tips for Best Results

### 1. Prompt Engineering
All scripts use the same prompts from `generate_with_openai.py`, which are optimized for:
- Overhead camera angles (security camera view)
- Industrial environments
- Specific PPE types
- Lighting conditions
- Multiple workers

### 2. Model Selection
- **Fast prototyping**: Flux Schnell (free, fast)
- **Production quality**: SDXL or Flux Dev
- **Maximum control**: Local Stable Diffusion

### 3. Post-Processing
After generation:
```bash
# Review images
cd datasets/synthetic_ppe_replicate/images
python -m http.server 8000
# Open http://localhost:8000

# Annotate with LabelImg or CVAT
# Train YOLOv8 detector
```

### 4. Combining Services
Mix and match for best results:
- Use **Replicate (free)** for bulk generation
- Use **SDXL paid** for specific high-quality images
- Use **Local SD** for iterations and fine-tuning

---

## Troubleshooting

### Replicate Issues
```bash
# Error: "No API token"
export REPLICATE_API_TOKEN='your-token'

# Error: "Model loading"
# Wait 30s and retry - first request warms up model
```

### Hugging Face Issues
```bash
# Error: "Rate limited"
# Wait 1 hour or upgrade to Pro ($9/month)

# Error: "Model loading"
# First request takes 1-2 minutes, subsequent faster
```

### Local SD Issues
```bash
# Error: "CUDA out of memory"
# Reduce resolution or use --lowvram flag

# Error: "No module named 'xformers'"
pip install xformers  # Speeds up generation
```

---

## Next Steps

1. **Choose your option** based on the comparison table
2. **Run the generation script**
3. **Review generated images**
4. **Annotate images** with LabelImg or CVAT
5. **Train YOLOv8 detector** using annotated data

For training, see: `scripts/train_ppe_detector.py`

---

## Questions?

- **Replicate docs**: https://replicate.com/docs
- **Hugging Face docs**: https://huggingface.co/docs/api-inference
- **ComfyUI docs**: https://github.com/comfyanonymous/ComfyUI
- **A1111 docs**: https://github.com/AUTOMATIC1111/stable-diffusion-webui

**Recommendation**: Start with **Replicate (Flux Schnell)** - it's free, fast, and produces excellent results without any credit management headaches!
