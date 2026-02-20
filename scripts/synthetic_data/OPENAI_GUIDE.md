# OpenAI DALL-E Guide for PPE Data Generation

Complete guide for generating synthetic PPE training data using OpenAI's DALL-E 3.

---

## 🌟 Why OpenAI DALL-E?

### Advantages Over Stable Diffusion

| Feature | OpenAI DALL-E 3 | Stable Diffusion |
|---------|-----------------|------------------|
| **Setup** | ✅ Simple (just API key) | ❌ Complex (GPU, models, dependencies) |
| **Quality** | ✅ Excellent | ⚠️ Variable |
| **Reliability** | ✅ Very stable | ❌ OOM errors, crashes |
| **Consistency** | ✅ High | ⚠️ Needs fine-tuning |
| **Speed** | ✅ Fast (API call) | ⚠️ Depends on GPU |
| **Cost** | 💰 Pay per image | ✅ Free (if you have GPU) |
| **Prompt Understanding** | ✅ Excellent | ⚠️ Good |
| **PPE Details** | ✅ Accurate | ⚠️ Needs specific prompts |

**Best For:** Quick, high-quality generation without GPU hassles

---

## 🚀 Quick Start

### Step 1: Get OpenAI API Key (5 minutes)

1. **Sign up / Log in:**
   - Go to: https://platform.openai.com/
   - Create account or log in

2. **Add credits:**
   - Go to: https://platform.openai.com/account/billing
   - Add $10-20 for testing (can add more later)
   - **Cost:** $0.04 per image (standard) or $0.08 (HD)

3. **Create API key:**
   - Go to: https://platform.openai.com/api-keys
   - Click "Create new secret key"
   - Copy the key (starts with `sk-...`)
   - **⚠️ Save it securely - you won't see it again!**

### Step 2: Set Environment Variable (2 minutes)

**Linux/Mac:**
```bash
# Temporary (current session only)
export OPENAI_API_KEY='sk-your-key-here'

# Permanent (add to ~/.bashrc or ~/.zshrc)
echo 'export OPENAI_API_KEY="sk-your-key-here"' >> ~/.bashrc
source ~/.bashrc
```

**Windows:**
```cmd
# Command Prompt
set OPENAI_API_KEY=sk-your-key-here

# PowerShell
$env:OPENAI_API_KEY="sk-your-key-here"

# Permanent (System Environment Variables)
setx OPENAI_API_KEY "sk-your-key-here"
```

**Verify:**
```bash
echo $OPENAI_API_KEY
# Should print: sk-your-key-here
```

### Step 3: Install Required Package (1 minute)

```bash
conda activate safety_system
pip install openai
```

### Step 4: Generate Images (Start!)

```bash
cd /home/pc/Data/product/security/safety_compliance_system

python scripts/synthetic_data/generate_with_openai.py
```

---

## 💰 Cost Calculation

### Pricing (as of 2024)

**DALL-E 3:**
- **Standard quality:** $0.040 per image (1024x1024 or 1792x1024)
- **HD quality:** $0.080 per image

### Examples

| Images | Quality | Cost |
|--------|---------|------|
| 100 | Standard | $4.00 |
| 500 | Standard | $20.00 |
| 1,000 | Standard | $40.00 |
| 2,000 | Standard | $80.00 |
| 5,000 | Standard | $200.00 |
| 100 | HD | $8.00 |
| 500 | HD | $40.00 |

### Our Script Configuration

**Default settings:**
- 60+ unique prompts
- 4 images per prompt = 240 images
- Standard quality
- **Total cost: ~$9.60**

**Recommended for training:**
- 2,000-5,000 images
- **Cost: $80-200**

### Cost Optimization Tips

1. **Start small:** Generate 100-200 images first, verify quality
2. **Use standard quality:** HD is 2x cost, often unnecessary
3. **Batch prompts:** Our script automatically handles this
4. **Review and iterate:** Don't generate all at once

---

## 📊 Generation Plan

### Default Configuration

```python
# In generate_with_openai.py

MODEL = "dall-e-3"           # Latest model
QUALITY = "standard"          # standard or hd
SIZE = "1792x1024"           # Wide format for camera view
NUM_IMAGES_PER_PROMPT = 4    # 4 variations per prompt
```

### Prompt Coverage

**60+ unique prompts covering:**

1. **Generic PPE (20 prompts)**
   - Hard hat + vest + goggles
   - Coveralls + boots
   - Various combinations

2. **PVC Chemical Suit (10 prompts)**
   - With BA set
   - With respirator
   - Multiple workers

3. **IFR Flame Retardant Suit (10 prompts)**
   - Welding scenarios
   - Hot work
   - Multiple workers

4. **Arc Flash Suit (8 prompts)**
   - Electrical work
   - High voltage areas
   - Maintenance

5. **Breathing Apparatus (6 prompts)**
   - BA sets
   - SCBA
   - Emergency response

6. **Airline Mask (4 prompts)**
   - Painting areas
   - Chemical processing

7. **Multiple Workers (6 prompts)**
   - 3-5 workers
   - Mixed PPE
   - Various distances

8. **PPE Violations (6 prompts)**
   - Missing hard hat
   - Missing goggles
   - Missing vest

9. **Low-Light Conditions (8 prompts)**
   - Night shift
   - Dim lighting
   - Occlusions

10. **Close-ups (6 prompts)**
    - PPE details
    - Suit textures
    - Equipment focus

### Camera Specifications in Prompts

All prompts include:
- **Height:** 2.5-5 meters
- **Angle:** Overhead/ceiling view
- **FOV:** Wide industrial view
- **Environment:** Chemical plants, manufacturing, warehouses
- **Lighting:** Low to medium (50-500 lux)
- **Clutter:** Pipes, equipment, machinery

---

## 🎯 Usage

### Basic Usage

```bash
# Run with defaults (60 prompts × 4 images = 240 images)
python scripts/synthetic_data/generate_with_openai.py
```

**Expected output:**
```
================================================================================
Synthetic PPE Data Generation with OpenAI DALL-E 3
================================================================================

✅ API key found: sk-proj-Ua...2lGv

✅ OpenAI client initialized

📝 Generating prompts...
✅ Created 64 unique prompts

📋 Sample prompts:

1. Category: generic_ppe_vest_hardhat
   Prompt: Industrial worker wearing orange high-visibility safety vest, white hard hat, and safety glasses in chemical plant...

💰 Cost Estimation:
   Model: dall-e-3
   Quality: standard
   Size: 1792x1024
   Images to generate: 256
   Cost per image: $0.04
   Estimated total cost: $10.24

⚠️  Make sure you have sufficient OpenAI credits!

Press Enter to continue or Ctrl+C to cancel...

🚀 Starting generation of 256 images...

================================================================================
Prompt 1/64
Category: generic_ppe_vest_hardhat
Prompt: Industrial worker wearing orange high-visibility safety vest, white hard hat...
================================================================================

  Generating image 1/4...
  ✅ Saved: img_000000.png
  Generating image 2/4...
  ✅ Saved: img_000001.png
  ...
```

### Customize Generation

**Edit the script to customize:**

```python
# Change number of images per prompt
NUM_IMAGES_PER_PROMPT = 10  # More variations

# Change quality (costs 2x more)
QUALITY = "hd"  # High definition

# Change size
SIZE = "1024x1024"  # Square format
SIZE = "1024x1792"  # Portrait format
SIZE = "1792x1024"  # Landscape format (default)
```

### Generate Specific Categories Only

```python
# In generate_with_openai.py, modify generate_prompts():

def generate_prompts(self):
    ppe_scenarios = [
        # Keep only PVC suit prompts
        {
            "prompt": "Worker in bright yellow PVC chemical protection suit...",
            "category": "pvc_suit_ba_set"
        },
        # ... more PVC suit prompts
    ]
    return ppe_scenarios
```

---

## 📁 Output Structure

```
datasets/synthetic_ppe_openai/
├── images/
│   ├── img_000000.png  (1792×1024, ~2-3MB)
│   ├── img_000001.png
│   ├── img_000002.png
│   └── ... (240-5000 images)
└── metadata.json
```

### Metadata Format

```json
[
  {
    "image_id": 0,
    "file_name": "img_000000.png",
    "prompt": "Industrial worker wearing orange high-visibility...",
    "revised_prompt": "A realistic photograph of an industrial worker...",
    "category": "generic_ppe_vest_hardhat",
    "width": 1792,
    "height": 1024,
    "model": "dall-e-3",
    "quality": "standard",
    "generated_at": "2024-01-15T10:30:45.123456"
  },
  ...
]
```

---

## ⚡ Performance

### Speed

**Single-threaded (API rate limits):**
- DALL-E 3: ~5 images per minute (12 seconds per image)
- Rate limit: 5 requests per minute (standard tier)

**Total time:**
| Images | Time |
|--------|------|
| 100 | 20 minutes |
| 250 | 50 minutes |
| 500 | 100 minutes (~1.7 hours) |
| 1,000 | 200 minutes (~3.3 hours) |
| 2,000 | 400 minutes (~6.7 hours) |

**Comparison:**
- Stable Diffusion (2x RTX 4090): 2.0 img/s = 120 img/min
- OpenAI DALL-E 3: 0.083 img/s = 5 img/min

**Trade-off:** Slower but much easier setup and higher quality

---

## 🛠️ Troubleshooting

### Issue 1: API Key Not Found

**Error:**
```
❌ Error: OPENAI_API_KEY environment variable not set
```

**Solution:**
```bash
# Set environment variable
export OPENAI_API_KEY='sk-your-key-here'

# Verify
echo $OPENAI_API_KEY
```

### Issue 2: Insufficient Credits

**Error:**
```
Error: You exceeded your current quota, please check your plan and billing details
```

**Solution:**
1. Go to: https://platform.openai.com/account/billing
2. Add credits ($10-20 minimum)
3. Wait 2-5 minutes for credits to appear
4. Retry generation

### Issue 3: Rate Limit Error

**Error:**
```
Error: Rate limit exceeded
```

**Solution:**
- Script automatically waits 12 seconds between requests
- If error persists, you're on free tier with lower limits
- Upgrade to paid tier: https://platform.openai.com/account/billing

### Issue 4: Content Policy Violation

**Error:**
```
Error: Your request was rejected as a result of our safety system
```

**Solution:**
- Some prompts may be flagged (rare for industrial safety)
- Script will skip failed prompts and continue
- Review prompt to ensure it's work-related

### Issue 5: Download Failed

**Error:**
```
❌ Failed to download image
```

**Solution:**
- Check internet connection
- Retry generation (script will resume)
- Check disk space

---

## 💡 Best Practices

### 1. Start Small, Iterate

```bash
# Generate 50 images first (costs ~$2)
# Edit script: NUM_IMAGES_PER_PROMPT = 1

python scripts/synthetic_data/generate_with_openai.py

# Review quality, then scale up
```

### 2. Use Standard Quality First

- Standard: $0.04/image - Good for most use cases
- HD: $0.08/image - Only if you need extra detail

**Test both:**
```python
# Generate 10 standard
QUALITY = "standard"
NUM_IMAGES_PER_PROMPT = 1

# Then 10 HD
QUALITY = "hd"
NUM_IMAGES_PER_PROMPT = 1

# Compare quality vs cost
```

### 3. Review Generated Prompts

DALL-E 3 often revises your prompts for better results:

```python
# Check metadata.json
{
  "prompt": "Industrial worker...",  # Your prompt
  "revised_prompt": "A realistic photograph of..."  # DALL-E's revision
}
```

Use revised prompts to improve future generations.

### 4. Batch Generation with Checkpoints

Script automatically saves metadata every 10 prompts:

```python
# If interrupted, resume from where you left off
# Already generated images won't be regenerated
```

### 5. Monitor Costs

```bash
# Check spending: https://platform.openai.com/account/usage

# Set usage limit:
# Settings → Billing → Usage limits
# Set monthly cap (e.g., $50)
```

---

## 📈 Quality Comparison

### DALL-E 3 vs Stable Diffusion

**Industrial Realism:**
- DALL-E 3: ✅ Excellent understanding of industrial environments
- Stable Diffusion: ⚠️ Needs fine-tuning

**PPE Accuracy:**
- DALL-E 3: ✅ Accurate colors, details (yellow PVC, blue IFR, gray Arc)
- Stable Diffusion: ⚠️ Variable accuracy

**Camera Angles:**
- DALL-E 3: ✅ Understands "overhead camera at 3 meters"
- Stable Diffusion: ⚠️ May need multiple attempts

**Lighting:**
- DALL-E 3: ✅ Good low-light rendering
- Stable Diffusion: ⚠️ Needs specific prompts

**Consistency:**
- DALL-E 3: ✅ Highly consistent across prompts
- Stable Diffusion: ⚠️ Varies with seed

---

## 🎓 Advanced Usage

### Custom Prompts

Add your own prompts to the script:

```python
# In generate_prompts():
custom_prompts = [
    {
        "prompt": "Your detailed prompt here, viewed from overhead camera at X meters, in industrial setting, photorealistic",
        "category": "custom_category_name"
    },
]
```

### Different Sizes

```python
# Square (cheaper on DALL-E 2)
SIZE = "1024x1024"

# Portrait (good for individual workers)
SIZE = "1024x1792"

# Landscape (default, best for camera view)
SIZE = "1792x1024"
```

### Parallel Generation (Advanced)

For faster generation with multiple API keys:

```python
# Use multiple API keys in parallel
# (Not included in default script)
# Contact OpenAI for higher rate limits
```

---

## 📊 Workflow Integration

### Step 1: Generate with OpenAI

```bash
python scripts/synthetic_data/generate_with_openai.py
```

### Step 2: Review Images

```bash
cd datasets/synthetic_ppe_openai/images
python -m http.server 8000
# Open: http://localhost:8000
```

### Step 3: Annotate

Use LabelImg, CVAT, or Roboflow:

```bash
pip install labelImg
labelImg datasets/synthetic_ppe_openai/images
```

### Step 4: Train Model

```bash
python scripts/train_ppe_detector.py \
    --data configs/ppe_dataset.yaml \
    --epochs 100
```

---

## 🆚 Comparison: OpenAI vs Local Generation

### Use OpenAI When:

✅ You need high-quality images quickly
✅ Don't have powerful GPU (or GPU has issues)
✅ Want consistent, reliable results
✅ Budget allows ($40-200 for full dataset)
✅ Prefer simple setup (just API key)

### Use Stable Diffusion When:

✅ Need 10,000+ images (cost prohibitive on API)
✅ Have 2x RTX 4090 GPUs (or similar)
✅ Want zero recurring costs
✅ Need complete control over generation
✅ Have time to debug OOM errors

### Hybrid Approach (Recommended):

1. Generate 500-1,000 with OpenAI ($20-40)
2. Train baseline model
3. Generate 5,000-10,000 with Stable Diffusion (free)
4. Fine-tune on OpenAI images + Stable Diffusion images

**Best of both worlds:** Quality + Quantity

---

## 📝 Summary

### Quick Commands

```bash
# 1. Set API key
export OPENAI_API_KEY='sk-your-key-here'

# 2. Install package
pip install openai

# 3. Generate images
python scripts/synthetic_data/generate_with_openai.py

# 4. Review
cd datasets/synthetic_ppe_openai/images
python -m http.server 8000
```

### Cost Estimates

- **Test run:** 50 images = $2
- **Small dataset:** 500 images = $20
- **Medium dataset:** 2,000 images = $80
- **Large dataset:** 5,000 images = $200

### Time Estimates

- 100 images: 20 minutes
- 500 images: 100 minutes (~1.7 hours)
- 2,000 images: ~6.7 hours

### Quality

✅ Excellent industrial realism
✅ Accurate PPE details
✅ Good camera angle understanding
✅ Consistent results

---

## 🚀 Get Started Now

```bash
# 1. Get API key: https://platform.openai.com/api-keys
# 2. Add credits: https://platform.openai.com/account/billing
# 3. Set environment variable:
export OPENAI_API_KEY='your-key-here'

# 4. Run generation:
python scripts/synthetic_data/generate_with_openai.py
```

**Total setup time: 10 minutes**
**First 100 images: 20 minutes**
**Cost: $4**

Simple, fast, high-quality! 🎉
