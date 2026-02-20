# Multi-GPU Synthetic Data Generation Guide

This guide explains how to use multiple GPUs for faster synthetic data generation.

---

## 🚀 Quick Start (Multi-GPU)

### Your Setup
- **GPUs:** 2x NVIDIA GeForce RTX 4090 (24GB each)
- **Total VRAM:** 48GB
- **Performance:** ~2x faster than single GPU

### Run Multi-GPU Version

```bash
conda activate safety_system

# Run the multi-GPU optimized script
python scripts/synthetic_data/generate_with_stable_diffusion_multigpu.py
```

**What it does:**
- Automatically detects and uses both GPUs
- Distributes prompts evenly across GPUs
- Generates images in parallel
- Manages memory efficiently to avoid OOM errors

---

## 📊 Performance Comparison

| Configuration | Images/Hour | Time for 8,500 Images |
|--------------|-------------|----------------------|
| **Single GPU (RTX 4090)** | ~800-1,000 | 8-10 hours |
| **Dual GPU (2x RTX 4090)** | ~1,600-2,000 | 4-5 hours |

**Speedup:** ~2x faster with 2 GPUs

---

## 🔧 How It Works

### Architecture

```
Main Process
    ↓
    ├─ GPU 0 Worker Process
    │  ├─ Load Model (12GB VRAM)
    │  ├─ Generate Images (Queue)
    │  └─ Send Results → Result Queue
    │
    └─ GPU 1 Worker Process
       ├─ Load Model (12GB VRAM)
       ├─ Generate Images (Queue)
       └─ Send Results → Result Queue

Result Collector Thread
    ↓
Save Images to Disk
```

### Work Distribution

For 85 prompts x 100 images = 8,500 total images:
- **GPU 0:** Generates 50 images per prompt = 4,250 images
- **GPU 1:** Generates 50 images per prompt = 4,250 images
- **Total:** 8,500 images in parallel

### Memory Management

Each GPU uses:
- **Model:** ~12GB VRAM
- **Generation buffer:** ~8-10GB VRAM
- **Total per GPU:** ~20-22GB VRAM

**Safety margin:** 2-4GB free for system operations

**Optimizations:**
- `enable_attention_slicing()` - Reduces memory for attention layers
- `enable_vae_slicing()` - Reduces memory for VAE decoder
- `enable_xformers_memory_efficient_attention()` - Uses xformers if available
- Batch size: 2 images per GPU call
- Periodic CUDA cache clearing

---

## 🎛️ Configuration Options

### Edit Script Parameters

Open `generate_with_stable_diffusion_multigpu.py` and modify:

```python
# Number of GPUs to use (default: 2)
NUM_GPUS = 2

# Images to generate per prompt (default: 100)
NUM_IMAGES_PER_PROMPT = 100

# Images per GPU batch (reduce if OOM)
IMAGES_PER_GPU_BATCH = 2  # Try 1 if still getting OOM

# Output directory
OUTPUT_DIR = Path("./datasets/synthetic_ppe_sd")

# Model (can use different models)
# "runwayml/stable-diffusion-v1-5"  # Default
# "stabilityai/stable-diffusion-2-1"  # Newer, better quality
# "stabilityai/stable-diffusion-xl-base-1.0"  # XL version (needs more VRAM)
```

### Use Only One GPU

If you want to use only GPU 1 (leaving GPU 0 free):

```bash
# Set CUDA_VISIBLE_DEVICES to use only GPU 1
CUDA_VISIBLE_DEVICES=1 python scripts/synthetic_data/generate_with_stable_diffusion_multigpu.py
```

Or use both specific GPUs:
```bash
# Use both GPUs
CUDA_VISIBLE_DEVICES=0,1 python scripts/synthetic_data/generate_with_stable_diffusion_multigpu.py
```

---

## 🛠️ Troubleshooting

### Issue 1: CUDA Out of Memory (OOM)

**Symptoms:**
```
RuntimeError: CUDA out of memory. Tried to allocate 3.86 GiB...
```

**Solutions:**

**A. Reduce Batch Size**
```python
# In the script, change:
IMAGES_PER_GPU_BATCH = 1  # Generate 1 image at a time per GPU
```

**B. Reduce Image Resolution**
```python
# In worker_process(), change:
result = pipe(
    ...
    height=720,   # Instead of 1080
    width=1280,   # Instead of 1920
)
```

**C. Use Model Offloading**
```python
# In worker_process(), add after loading pipe:
pipe.enable_model_cpu_offload()
```

**D. Clear Existing GPU Memory**
```bash
# Kill any processes using GPU
nvidia-smi

# Find process IDs using GPU
ps aux | grep python

# Kill them
kill -9 <PID>

# Or restart Python kernel if in Jupyter
```

### Issue 2: One GPU Not Being Used

**Check GPU utilization:**
```bash
# Monitor GPUs in real-time
watch -n 1 nvidia-smi
```

**Verify script sees both GPUs:**
```python
import torch
print(f"GPUs available: {torch.cuda.device_count()}")
for i in range(torch.cuda.device_count()):
    print(f"  GPU {i}: {torch.cuda.get_device_name(i)}")
```

### Issue 3: Slow Generation Speed

**Possible causes:**

**A. Model not using float16**
```python
# Ensure in script:
torch_dtype=torch.float16  # Not float32
```

**B. xformers not installed**
```bash
# Install xformers for 30% speed boost
pip install xformers

# Verify
python -c "import xformers; print('xformers OK')"
```

**C. CPU bottleneck**
```bash
# Monitor CPU usage
htop

# If CPU at 100%, reduce worker processes
```

### Issue 4: Images Not Saving

**Check permissions:**
```bash
# Create output directory with correct permissions
mkdir -p datasets/synthetic_ppe_sd/images
chmod 755 datasets/synthetic_ppe_sd/images
```

**Check disk space:**
```bash
df -h .
# Need ~20GB free for 8,500 images
```

---

## 📈 Optimization Tips

### 1. Install xformers (30% speedup)

```bash
conda activate safety_system
pip install xformers
```

**Benefit:** Reduces memory usage and increases speed

### 2. Use Faster Scheduler

The script uses `DPMSolverMultistepScheduler` which is 2-3x faster than default.

**Alternative schedulers:**
```python
from diffusers import EulerDiscreteScheduler, LMSDiscreteScheduler

# Faster but slightly lower quality
pipe.scheduler = EulerDiscreteScheduler.from_config(pipe.scheduler.config)
```

### 3. Reduce Inference Steps

```python
# In worker_process():
result = pipe(
    ...
    num_inference_steps=20,  # Default is 30, try 20-25
)
```

**Trade-off:** Faster but slightly lower quality

### 4. Use Better Model (Optional)

```python
# Stable Diffusion XL (better quality, needs more VRAM)
model_id = "stabilityai/stable-diffusion-xl-base-1.0"

# Adjust settings:
IMAGES_PER_GPU_BATCH = 1  # XL needs more memory
```

### 5. Batch Processing

The script already batches prompts. For maximum efficiency:

```python
# Generate many small batches
NUM_IMAGES_PER_PROMPT = 100  # Good balance
IMAGES_PER_GPU_BATCH = 2     # 2 images per GPU call
```

---

## 📊 Monitoring Performance

### Real-time GPU Monitoring

**Terminal 1: Run generation**
```bash
python scripts/synthetic_data/generate_with_stable_diffusion_multigpu.py
```

**Terminal 2: Monitor GPUs**
```bash
watch -n 1 nvidia-smi
```

**Expected GPU utilization:**
- GPU Utilization: 95-100%
- Memory Used: 20-22GB / 24GB
- Power: 350-450W (RTX 4090 max)
- Temp: 70-85°C

### Check Progress

The script shows real-time progress:
```
📊 Progress: 1234/8500 (14.5%) | Rate: 2.3 img/s | ETA: 52.4 min
```

**Rate:** Images per second
- Single GPU: 1.0-1.3 img/s
- Dual GPU: 1.8-2.5 img/s

---

## 🎯 Best Practices

### 1. Start Small, Scale Up

```bash
# Test with 1 prompt first
# Edit script: NUM_IMAGES_PER_PROMPT = 10

python scripts/synthetic_data/generate_with_stable_diffusion_multigpu.py

# If successful, scale to full:
# NUM_IMAGES_PER_PROMPT = 100
```

### 2. Use Screen/Tmux for Long Runs

```bash
# Start screen session
screen -S data_gen

# Run script
python scripts/synthetic_data/generate_with_stable_diffusion_multigpu.py

# Detach: Ctrl+A, then D
# Reattach: screen -r data_gen
```

### 3. Monitor Disk Space

```bash
# 8,500 images @ ~2MB each = ~17GB
df -h datasets/synthetic_ppe_sd/
```

### 4. Save Checkpoints

The script saves images as they're generated, so you can stop/resume:
- Already generated images are saved
- Restart script to continue where left off
- No duplicate generation

---

## 🔍 Verify Multi-GPU Setup

### Quick Test

```python
import torch
import torch.multiprocessing as mp

def worker(gpu_id):
    torch.cuda.set_device(gpu_id)
    print(f"Worker {gpu_id} on GPU: {torch.cuda.current_device()}")
    x = torch.randn(1000, 1000, device=f'cuda:{gpu_id}')
    y = x @ x.T
    print(f"Worker {gpu_id} done! Result shape: {y.shape}")

if __name__ == "__main__":
    mp.set_start_method('spawn')
    processes = []
    for i in range(2):
        p = mp.Process(target=worker, args=(i,))
        p.start()
        processes.append(p)

    for p in processes:
        p.join()

    print("✅ Multi-GPU test passed!")
```

**Expected output:**
```
Worker 0 on GPU: 0
Worker 1 on GPU: 1
Worker 0 done! Result shape: torch.Size([1000, 1000])
Worker 1 done! Result shape: torch.Size([1000, 1000])
✅ Multi-GPU test passed!
```

---

## 📝 Summary

### Single-GPU vs Multi-GPU

| Feature | Single GPU | Multi-GPU |
|---------|-----------|-----------|
| **Script** | `generate_with_stable_diffusion.py` | `generate_with_stable_diffusion_multigpu.py` |
| **GPUs Used** | 1 | 2 |
| **Speed** | 1.0-1.3 img/s | 1.8-2.5 img/s |
| **Time (8,500 imgs)** | 8-10 hours | 4-5 hours |
| **Memory** | 20-22GB VRAM | 20-22GB per GPU |
| **Complexity** | Simple | Moderate |

### When to Use Multi-GPU

✅ **Use Multi-GPU when:**
- You need to generate 5,000+ images
- Time is important (overnight vs 2 days)
- Both GPUs are available
- You have experience with Python multiprocessing

❌ **Use Single-GPU when:**
- Generating < 2,000 images
- Testing/prototyping
- One GPU is busy with other work
- Prefer simpler setup

---

## 🚀 Quick Commands

```bash
# Run multi-GPU version
python scripts/synthetic_data/generate_with_stable_diffusion_multigpu.py

# Monitor GPUs
watch -n 1 nvidia-smi

# Check output
ls -lh datasets/synthetic_ppe_sd/images/ | wc -l

# View sample images
cd datasets/synthetic_ppe_sd/images
python -m http.server 8000
# Open: http://localhost:8000
```

---

## 🆘 Getting Help

If you encounter issues:

1. **Check GPU status:** `nvidia-smi`
2. **Check CUDA:** `python -c "import torch; print(torch.cuda.is_available())"`
3. **Check memory:** `nvidia-smi --query-gpu=memory.used,memory.free --format=csv`
4. **Kill stuck processes:** `pkill -f stable_diffusion`
5. **Clear CUDA cache:** `python -c "import torch; torch.cuda.empty_cache()"`

---

**Your next command:**
```bash
python scripts/synthetic_data/generate_with_stable_diffusion_multigpu.py
```

Good luck with your multi-GPU data generation! 🚀⚡⚡
