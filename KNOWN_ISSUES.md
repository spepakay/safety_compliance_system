# Known Installation Issues

This document lists known issues during installation and their solutions.

## Issue 1: ByteTrack Dependencies Fail to Compile

**Packages affected**: `lap`, `cython-bbox`

**Error message**:
```
error: Command "g++ ..." failed with exit status 1
ERROR: Failed building wheel for lap
```

**Cause**: These packages need to be compiled from source and may fail due to:
- Missing C++ compiler
- Incompatible NumPy version
- Compiler optimization flags

**Solutions**:

### Solution A: Use Minimal Environment (Recommended)
```bash
# Remove failed environment
conda env remove -n safety_system -y

# Use minimal environment (without ByteTrack deps)
conda env create -f environment_minimal.yml
conda activate safety_system

# Install project
pip install -e .

# Try to install ByteTrack dependencies separately
./install_bytetrack_deps.sh
```

The system will fall back to SORT tracker if ByteTrack dependencies fail.

### Solution B: Install from Conda-Forge
```bash
conda activate safety_system

# Try conda version first
conda install -c conda-forge lap

# Or try pip with no build isolation
pip install --no-build-isolation lap==0.4.0
```

### Solution C: Use Pre-built Wheels (if available)
```bash
conda activate safety_system

# For lap
pip install https://github.com/gatagat/lap/releases/download/0.4.0/lap-0.4.0-cp310-cp310-linux_x86_64.whl

# Note: URL may need updating based on your platform
```

### Solution D: Skip ByteTrack
ByteTrack is optional. The system can use SORT tracker instead:

```yaml
# In configs/system_config.yaml
tracking:
  type: 'sort'  # instead of 'bytetrack'
```

## Issue 2: CUDA Version Mismatch

**Error**: `torch.cuda.is_available()` returns `False`

**Solution**:
```bash
# Check your CUDA version
nvidia-smi  # Look at CUDA Version in top-right

# Install matching PyTorch
conda install pytorch torchvision pytorch-cuda=11.8 -c pytorch -c nvidia  # For CUDA 11.8
# or
conda install pytorch torchvision pytorch-cuda=12.1 -c pytorch -c nvidia  # For CUDA 12.1
```

## Issue 3: OpenCV Import Error

**Error**: `ImportError: libGL.so.1: cannot open shared object file`

**Solution**:
```bash
# Ubuntu/Debian
sudo apt-get install -y libgl1-mesa-glx libglib2.0-0

# Or use headless OpenCV
pip uninstall opencv-python
pip install opencv-python-headless==4.8.0.74
```

## Issue 4: MongoDB Connection Failed

**Error**: `pymongo.errors.ServerSelectionTimeoutError`

**Solution**:
```bash
# Start MongoDB
sudo systemctl start mongod

# Check status
sudo systemctl status mongod

# Enable auto-start
sudo systemctl enable mongod

# If MongoDB not installed, install it:
# Ubuntu:
wget -qO - https://www.mongodb.org/static/pgp/server-6.0.asc | sudo apt-key add -
echo "deb [ arch=amd64,arm64 ] https://repo.mongodb.org/apt/ubuntu focal/mongodb-org/6.0 multiverse" | sudo tee /etc/apt/sources.list.d/mongodb-org-6.0.list
sudo apt-get update
sudo apt-get install -y mongodb-org
sudo systemctl start mongod
```

## Issue 5: Conda Channel Warnings

**Warning**: `FutureWarning: Adding 'defaults' to channel list implicitly is deprecated`

**Solution**:
```bash
# Add defaults channel explicitly (one time)
conda config --add channels defaults

# Or ignore the warning - it won't affect functionality
```

## Issue 6: Permission Denied on Scripts

**Error**: `bash: ./setup.sh: Permission denied`

**Solution**:
```bash
# Make scripts executable
chmod +x setup.sh
chmod +x scripts/*.sh
chmod +x install_bytetrack_deps.sh
```

## Issue 7: Out of Disk Space

**Error**: `No space left on device`

**Solution**:
```bash
# Clean conda cache
conda clean --all -y

# Clean pip cache
pip cache purge

# Remove unnecessary environments
conda env list
conda env remove -n <old_env_name>

# Check disk space
df -h
```

## Issue 8: Package Conflicts in Conda

**Error**: `LibMambaUnsatisfiableError` or `PackagesNotFoundError`

**Solution**:
```bash
# Try minimal environment
conda env create -f environment_minimal.yml

# Or use pip only
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

## Recommended Installation Paths

Based on common issues, here's the recommended installation order to try:

### Path 1: Automated Setup (Try First)
```bash
./setup.sh
```
Falls back automatically if there are issues.

### Path 2: Minimal Environment (Most Reliable)
```bash
conda env create -f environment_minimal.yml
conda activate safety_system
pip install -e .
./install_bytetrack_deps.sh  # Optional, for ByteTrack
```

### Path 3: Pure Pip (Fallback)
```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

## Getting Help

If none of these solutions work:

1. Run system check:
   ```bash
   ./scripts/check_system.sh
   ```

2. Check the full installation log:
   ```bash
   # If using conda
   cat /tmp/conda_install.log

   # If using pip
   pip install -r requirements.txt -v 2>&1 | tee pip_install.log
   ```

3. Check for system-specific requirements:
   - **Jetson**: May need JetPack SDK and specific PyTorch builds
   - **Mac M1/M2**: Use ARM-native builds
   - **Windows**: May need Visual Studio Build Tools

4. Open an issue on GitHub with:
   - Error message
   - Output of `./scripts/check_system.sh`
   - Python version: `python --version`
   - OS: `uname -a` (Linux/Mac) or `ver` (Windows)
   - CUDA version: `nvidia-smi` (if applicable)

## Summary: Quick Fixes

| Issue | Quick Fix |
|-------|-----------|
| ByteTrack deps fail | Use `environment_minimal.yml` |
| CUDA not found | `conda install pytorch pytorch-cuda=11.8 -c pytorch` |
| OpenCV error | `sudo apt-get install libgl1-mesa-glx` |
| MongoDB error | `sudo systemctl start mongod` |
| Permission denied | `chmod +x setup.sh scripts/*.sh` |
| Disk space | `conda clean --all -y` |
| Package conflicts | Use `environment_minimal.yml` or pip |

## Testing Your Installation

After fixing issues, verify everything works:

```bash
# Check system
./scripts/check_system.sh

# Test imports
python -c "import torch, cv2, pymongo; print('All core packages imported!')"

# Test CUDA
python -c "import torch; print('CUDA available:', torch.cuda.is_available())"

# Run tests
pytest tests/ -v
```
