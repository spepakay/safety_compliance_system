# Installation Success Guide

## Working Installation Method ✓

The **environment_minimal.yml** method is confirmed working!

### Step-by-Step Installation

```bash
# 1. Create the environment
conda env create -f environment_minimal.yml

# 2. Activate it
conda activate safety_system

# 3. Verify installation
python -c "import torch, cv2, pymongo, numpy, ultralytics; print('✓ Success!')"
python -c "import torch; print(f'CUDA available: {torch.cuda.is_available()}')"

# 4. Install the package
pip install -e .

# 5. (Optional) Try to install ByteTrack dependencies
./install_bytetrack_deps.sh
```

### What's Included in Minimal Environment

✓ Python 3.10
✓ PyTorch 2.5.1 with CUDA 11.8 support
✓ TorchVision
✓ OpenCV 4.8.0
✓ NumPy 1.26.4 (pinned to 1.x for OpenCV compatibility)
✓ All required Python packages (pymongo, aiohttp, pytest, etc.)
✓ Ultralytics (YOLO)
✓ Development tools (black, flake8, pytest)
✓ Jupyter and IPython

### What's NOT Included (Optional)

⚠ ByteTrack dependencies (lap, cython-bbox, filterpy, motmetrics)
- These require C++ compilation and may fail
- Run `./install_bytetrack_deps.sh` to try installing them
- System will fall back to SORT tracker if they fail

### Verified Working

```
✓ All core packages imported successfully
PyTorch: 2.5.1
OpenCV: 4.8.0
NumPy: 1.26.4
CUDA available: True
```

## Key Fixes Applied

1. **NumPy Version**: Pinned to `numpy<2` for OpenCV compatibility
2. **Removed Problematic Packages**: ByteTrack deps moved to separate script
3. **Channel Order**: pytorch → nvidia → conda-forge → defaults
4. **Build Tools**: Added gcc_linux-64, gxx_linux-64, cython

## Quick Start After Installation

```bash
# Activate environment
conda activate safety_system

# Check system
./scripts/check_system.sh

# Download models
python scripts/download_models.py

# Run tests
pytest tests/ -v

# Start system
./scripts/start_system.sh
```

## Troubleshooting

### If ByteTrack Installation Fails

That's okay! The system will use SORT tracker instead.

Edit `configs/system_config.yaml`:
```yaml
tracking:
  type: 'sort'  # instead of 'bytetrack'
```

### If CUDA Shows False

Check your CUDA version and install matching PyTorch:
```bash
nvidia-smi  # Check CUDA version
conda install pytorch torchvision pytorch-cuda=11.8 -c pytorch -c nvidia
```

### If MongoDB Not Running

```bash
sudo systemctl start mongod
sudo systemctl enable mongod
```

## Alternative Methods

If minimal environment doesn't work:

### Method 2: Pure Pip
```bash
python -m venv venv
source venv/bin/activate
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu118
pip install -r requirements.txt
pip install -e .
```

### Method 3: CPU Only
```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements_cpu.txt
pip install -e .
```

## Files for Installation

- **environment_minimal.yml** - Recommended (no ByteTrack deps)
- **environment.yml** - Full environment (may fail on ByteTrack deps)
- **environment_simple.yml** - Same as minimal
- **requirements.txt** - Pure pip installation
- **requirements_cpu.txt** - CPU-only version
- **install_bytetrack_deps.sh** - Optional ByteTrack installation

## Next Steps

1. ✓ Environment created and verified
2. Read [QUICKSTART.md](QUICKSTART.md) for usage
3. Read [CLAUDE.md](CLAUDE.md) for development details
4. Read [KNOWN_ISSUES.md](KNOWN_ISSUES.md) if you encounter problems
5. Configure your system in `configs/system_config.yaml`
6. Add your cameras and start monitoring!

## Success Checklist

- [x] Conda environment created
- [x] Python 3.10 installed
- [x] PyTorch with CUDA support
- [x] OpenCV working
- [x] All core packages importable
- [ ] MongoDB running (start with `sudo systemctl start mongod`)
- [ ] Models downloaded (run `python scripts/download_models.py`)
- [ ] Tests passing (run `pytest tests/ -v`)
- [ ] System configured (`configs/system_config.yaml`)
- [ ] Ready to add cameras!

---

**Congratulations! Your environment is ready.** 🎉

Run `./scripts/check_system.sh` to verify everything is working.
