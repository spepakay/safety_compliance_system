# Hugging Face Inference API - Complete Setup Guide

This guide walks you through using the Hugging Face Inference API to generate synthetic PPE training images **completely free**.

---

## Step 1: Create Hugging Face Account (2 minutes)

1. **Go to Hugging Face**: https://huggingface.co
2. **Click "Sign Up"** in the top right
3. **Fill in details**:
   - Email address
   - Username
   - Password
4. **Verify your email** (check inbox)

✅ **Done!** You now have a free Hugging Face account.

---

## Step 2: Get Your API Token (1 minute)

1. **Log in** to Hugging Face
2. **Click your profile picture** (top right)
3. **Select "Settings"** from dropdown
4. **Go to "Access Tokens"** (left sidebar): https://huggingface.co/settings/tokens
5. **Click "New token"** button
6. **Configure token**:
   - **Name**: `ppe_image_generation` (or any name)
   - **Role**: Select **"Read"** (sufficient for Inference API)
   - **Optional**: Set expiration date (or leave as "No expiration")
7. **Click "Generate token"**
8. **Copy the token** - it looks like: `hf_xxxxxxxxxxxxxxxxxxxxxxxxxx`

⚠️ **Important**: Save this token somewhere safe! You won't be able to see it again.

---

## Step 3: Set Environment Variable (1 minute)

### On Linux/Mac:

```bash
# Temporary (current terminal session only)
export HF_TOKEN='hf_xxxxxxxxxxxxxxxxxxxxxxxxxx'

# Permanent (add to shell profile)
echo 'export HF_TOKEN="hf_xxxxxxxxxxxxxxxxxxxxxxxxxx"' >> ~/.bashrc

# For zsh users (Mac default)
echo 'export HF_TOKEN="hf_xxxxxxxxxxxxxxxxxxxxxxxxxx"' >> ~/.zshrc

# Reload shell
source ~/.bashrc  # or source ~/.zshrc
```

### On Windows (Command Prompt):

```cmd
# Temporary
set HF_TOKEN=hf_xxxxxxxxxxxxxxxxxxxxxxxxxx

# Permanent (System Environment Variable)
setx HF_TOKEN "hf_xxxxxxxxxxxxxxxxxxxxxxxxxx"
```

### On Windows (PowerShell):

```powershell
# Temporary
$env:HF_TOKEN="hf_xxxxxxxxxxxxxxxxxxxxxxxxxx"

# Permanent
[Environment]::SetEnvironmentVariable("HF_TOKEN", "hf_xxxxxxxxxxxxxxxxxxxxxxxxxx", "User")
```

### Verify it's set:

```bash
# Linux/Mac/Windows (Git Bash)
echo $HF_TOKEN

# Windows (Command Prompt)
echo %HF_TOKEN%

# Windows (PowerShell)
echo $env:HF_TOKEN
```

You should see your token printed.

---

## Step 4: Test the API (Optional, 1 minute)

Let's verify your token works with a quick test:

```bash
# Create test script
cat > test_hf_api.py << 'EOF'
import os
import requests

# Get token
token = os.environ.get("HF_TOKEN")
if not token:
    print("❌ HF_TOKEN not set!")
    exit(1)

print(f"✅ Token found: {token[:8]}...{token[-4:]}")

# Test API with a simple model
api_url = "https://api-inference.huggingface.co/models/black-forest-labs/FLUX.1-schnell"
headers = {"Authorization": f"Bearer {token}"}

print("\n🧪 Testing API connection...")
response = requests.post(
    api_url,
    headers=headers,
    json={"inputs": "a photo of an astronaut riding a horse on mars"},
    timeout=120
)

if response.status_code == 200:
    print("✅ API working! Image generated successfully.")
    # Save test image
    with open("test_output.png", "wb") as f:
        f.write(response.content)
    print("✅ Test image saved: test_output.png")
elif response.status_code == 503:
    print("⏳ Model is loading... (this is normal for first request)")
    print("✅ API token is valid, model just needs to warm up")
elif response.status_code == 401:
    print("❌ Authentication failed - check your token")
else:
    print(f"⚠️  Status: {response.status_code}")
    print(f"Response: {response.text[:200]}")
EOF

# Run test
python test_hf_api.py
```

**Expected outcomes**:
- ✅ **Success (200)**: API is working, image saved
- ⏳ **Model loading (503)**: Normal for first request, try again in 30s
- ❌ **Auth error (401)**: Token is wrong, check Step 2

---

## Step 5: Run PPE Image Generation (Main Script)

Now you're ready to generate PPE images!

### A. Quick Start (Default Settings)

```bash
cd /home/pc/Data/product/security/safety_compliance_system
python scripts/synthetic_data/generate_with_huggingface.py
```

### B. Customize Settings (Optional)

Edit `scripts/synthetic_data/generate_with_huggingface.py` to change:

```python
# Line 19-21: Output and image counts
OUTPUT_DIR = Path("./datasets/synthetic_ppe_huggingface")
NUM_IMAGES_PER_PROMPT = 4  # Change to 1, 2, or more
SEED = 42

# Line 29: Choose model
MODEL = "black-forest-labs/FLUX.1-schnell"  # Fast, good quality (RECOMMENDED)
# Or try these:
# MODEL = "stabilityai/stable-diffusion-xl-base-1.0"  # SDXL, very high quality
# MODEL = "runwayml/stable-diffusion-v1-5"  # Classic SD, faster but lower quality
# MODEL = "stabilityai/stable-diffusion-2-1"  # SD 2.1, balanced
```

### C. What Happens When You Run It

```
================================================================================
Synthetic PPE Data Generation with Hugging Face Inference API
================================================================================

✅ API token found: hf_xxxxx...xxxx

✅ Hugging Face client initialized

📝 Generating prompts...
✅ Created 27 unique prompts

📋 Sample prompts:

1. Category: generic_ppe_vest_hardhat
   Prompt: Industrial worker wearing orange high-visibility safety vest...

2. Category: generic_ppe_hardhat_goggles
   Prompt: Factory worker with yellow hard hat, transparent safety goggles...

3. Category: generic_ppe_coveralls
   Prompt: Construction worker wearing green coveralls, white safety helmet...

📊 Generation Plan:
   Total prompts: 27
   Images per prompt: 4
   Total images: 108
   Model: black-forest-labs/FLUX.1-schnell

💰 Cost: FREE (with rate limits)
   Model: black-forest-labs/FLUX.1-schnell
   Images to generate: 108
   Free tier limits: ~100 requests/hour
   ⏱️  This will take approximately 1.1 hours due to rate limits

Press Enter to continue or Ctrl+C to cancel...
```

Press **Enter** to start generation.

---

## Understanding Rate Limits

### Free Tier Limits

| Limit Type | Free Tier | Pro Tier ($9/month) |
|------------|-----------|---------------------|
| Requests/hour | ~100 | ~1,000 |
| Requests/day | ~1,000 | ~10,000 |
| Model loading | May queue | Priority |

### How Long Will It Take?

| Images | Free Tier Time | Pro Tier Time |
|--------|----------------|---------------|
| 100 | ~1 hour | ~10 minutes |
| 400 | ~4 hours | ~40 minutes |
| 1,000 | ~10 hours | ~2 hours |

**Tip**: Run overnight or across multiple days for large datasets!

### If You Hit Rate Limits

The script automatically handles rate limits:
```python
# In the script, it will:
# 1. Detect rate limit (HTTP 429)
# 2. Wait 30 seconds
# 3. Retry up to 5 times with exponential backoff
```

You'll see:
```
  ⚠️  Rate limited, waiting before retry
  ⏳ Waiting 30s before retry...
```

Just let it run - it will recover automatically.

---

## Step 6: Monitor Progress

While the script runs, you'll see:

```
================================================================================
Prompt 1/27
Category: generic_ppe_vest_hardhat
Prompt: Industrial worker wearing orange high-visibility safety vest...
================================================================================

  Generating image 1/4... (attempt 1)
  ✅ Saved: img_000000.png
  Generating image 2/4... (attempt 1)
  ✅ Saved: img_000001.png
  Generating image 3/4... (attempt 1)
  ✅ Saved: img_000002.png
  Generating image 4/4... (attempt 1)
  ✅ Saved: img_000003.png

📊 Progress Summary:
   Generated: 4/108 (3.7%)
   Errors: 0
   Rate: 2.5 images/minute
   ETA: 41.6 minutes (0.7 hours)
  💾 Metadata saved (checkpoint)
```

**Progress indicators**:
- ✅ **Saved**: Image generated successfully
- ⏳ **Waiting**: Handling rate limit
- ⚠️ **Error**: Temporary issue, will retry
- ❌ **Failed**: Max retries reached (rare)

---

## Step 7: Review Generated Images

### While Script is Running

```bash
# In another terminal
cd datasets/synthetic_ppe_huggingface/images
ls -lh  # See files and sizes

# View images with image viewer
eog img_000000.png  # Linux
open img_000000.png  # Mac
start img_000000.png  # Windows
```

### After Generation Completes

```bash
# Start local web server to browse images
cd datasets/synthetic_ppe_huggingface/images
python -m http.server 8000

# Open browser: http://localhost:8000
```

### Check Metadata

```bash
cd datasets/synthetic_ppe_huggingface
cat metadata.json | head -50  # View first entries

# Or use jq for pretty printing
cat metadata.json | jq '.[0:3]'  # First 3 images
```

**Metadata format**:
```json
[
  {
    "image_id": 0,
    "file_name": "img_000000.png",
    "prompt": "Industrial worker wearing orange high-visibility safety vest...",
    "category": "generic_ppe_vest_hardhat",
    "width": 1792,
    "height": 1024,
    "model": "black-forest-labs/FLUX.1-schnell",
    "generated_at": "2025-10-28T10:30:45.123456"
  },
  ...
]
```

---

## Common Issues and Solutions

### Issue 1: "Model is loading" (HTTP 503)

**What it means**: First request to a model triggers loading (30-120s)

**Solution**: Wait and retry
```bash
# Script automatically retries with 30s delay
  ⚠️  Model is loading, please wait and retry
  ⏳ Waiting 30s before retry...
```

**Manual retry if needed**:
```bash
# Just wait 1-2 minutes and run script again
python scripts/synthetic_data/generate_with_huggingface.py
```

---

### Issue 2: "Rate limited" (HTTP 429)

**What it means**: Hit the 100 requests/hour limit

**Solution**: Script auto-handles this, or wait 1 hour

```bash
# Option A: Let script handle it (recommended)
# It will wait and retry automatically

# Option B: Upgrade to Pro ($9/month)
# Go to: https://huggingface.co/pricing

# Option C: Wait 1 hour and resume
# Script saves checkpoints every 10 prompts
# Re-run script to continue from last checkpoint
```

---

### Issue 3: "Authentication failed" (HTTP 401)

**What it means**: Token is invalid or not set

**Solution**: Check token
```bash
# Verify token is set
echo $HF_TOKEN

# If empty, set it again
export HF_TOKEN='hf_xxxxxxxxxxxxxxxxxxxxxxxxxx'

# Verify token is correct at:
# https://huggingface.co/settings/tokens
```

---

### Issue 4: Script Interrupted (Ctrl+C)

**What it means**: You stopped the script

**Solution**: Resume from checkpoint
```bash
# Script saves metadata.json every 10 prompts
# To resume: just run the script again
python scripts/synthetic_data/generate_with_huggingface.py

# It will generate new images (not skip existing ones)
# To truly resume, you'd need to modify the script to check existing files
```

**To modify script for true resume** (optional):
```python
# Add at line 266, after output_dir.mkdir():
existing_files = set(f.name for f in output_dir.glob("*.png"))
if existing_files:
    print(f"📂 Found {len(existing_files)} existing images, starting from {len(existing_files)}")
    image_counter = len(existing_files)
```

---

### Issue 5: Poor Image Quality

**Solution**: Try different models

Edit `scripts/synthetic_data/generate_with_huggingface.py` line 29:

```python
# Higher quality (slower)
MODEL = "stabilityai/stable-diffusion-xl-base-1.0"

# Or adjust parameters (line 75-81)
payload = {
    "inputs": prompt,
    "parameters": {
        "width": 1792,
        "height": 1024,
        "num_inference_steps": 30,  # Increase for better quality (default: 20)
        "guidance_scale": 8.0,      # Increase for prompt adherence (default: 7.5)
    }
}
```

---

## Tips for Success

### 1. Start Small
```bash
# Test with just 1 image per prompt first
# Edit line 20 in script:
NUM_IMAGES_PER_PROMPT = 1

# Run to verify everything works
python scripts/synthetic_data/generate_with_huggingface.py
```

### 2. Run Overnight
```bash
# For large datasets, use nohup or screen
nohup python scripts/synthetic_data/generate_with_huggingface.py > generation.log 2>&1 &

# Or with screen (better)
screen -S ppe_generation
python scripts/synthetic_data/generate_with_huggingface.py
# Press Ctrl+A then D to detach
# Reattach: screen -r ppe_generation
```

### 3. Monitor Progress
```bash
# In another terminal
tail -f generation.log  # If using nohup
# Or reattach screen

# Check images being created
watch -n 10 'ls -lh datasets/synthetic_ppe_huggingface/images | tail'
```

### 4. Batch Processing
```bash
# Split into smaller batches
# Edit generate_prompts() to return subset:

# In script, after line 421:
prompts = generator.generate_prompts()
prompts = prompts[0:10]  # First 10 prompts only
# Or prompts = prompts[10:20]  # Next 10, etc.
```

---

## Upgrading to Pro Tier (Optional)

If you need faster generation:

1. **Go to pricing**: https://huggingface.co/pricing
2. **Select "Pro" tier** - $9/month
3. **Enter payment details**
4. **Benefits**:
   - 10x higher rate limits (~1,000 requests/hour)
   - Priority model loading
   - Faster inference
   - Still much cheaper than OpenAI!

**When to upgrade**:
- ✅ You need >100 images/hour
- ✅ You're on a tight deadline
- ✅ You want to avoid waiting
- ❌ You're okay with free tier rate limits (most users)

---

## Next Steps After Generation

### 1. Review Images
```bash
cd datasets/synthetic_ppe_huggingface/images
python -m http.server 8000
# Browse at http://localhost:8000
```

### 2. Annotate with LabelImg
```bash
# Install LabelImg
pip install labelImg

# Launch
labelImg datasets/synthetic_ppe_huggingface/images

# Or use CVAT (web-based): https://cvat.org
```

### 3. Train YOLOv8 Detector
```bash
# See training script
python scripts/train_ppe_detector.py
```

---

## Summary Checklist

- [ ] Created Hugging Face account
- [ ] Generated API token
- [ ] Set `HF_TOKEN` environment variable
- [ ] Verified token with test script
- [ ] Ran `generate_with_huggingface.py`
- [ ] Reviewed generated images
- [ ] Ready for annotation and training

---

## Quick Reference Commands

```bash
# 1. Setup (one-time)
export HF_TOKEN='hf_xxxxxxxxxxxxxxxxxxxxxxxxxx'
echo 'export HF_TOKEN="your-token"' >> ~/.bashrc

# 2. Generate images
python scripts/synthetic_data/generate_with_huggingface.py

# 3. Monitor progress (in another terminal)
tail -f generation.log  # If using nohup
ls -lh datasets/synthetic_ppe_huggingface/images | wc -l  # Count images

# 4. Review images
cd datasets/synthetic_ppe_huggingface/images
python -m http.server 8000

# 5. Check metadata
cat datasets/synthetic_ppe_huggingface/metadata.json | jq '.'
```

---

## Getting Help

- **Hugging Face Docs**: https://huggingface.co/docs/api-inference
- **Community Forum**: https://discuss.huggingface.co
- **Model Card**: https://huggingface.co/black-forest-labs/FLUX.1-schnell

**Still stuck?** Check the logs:
```bash
python scripts/synthetic_data/generate_with_huggingface.py 2>&1 | tee debug.log
# Send debug.log for troubleshooting
```

---

**You're all set!** The Hugging Face API is completely free and will generate high-quality PPE training images. Just be patient with the rate limits, and consider running overnight for large datasets.
